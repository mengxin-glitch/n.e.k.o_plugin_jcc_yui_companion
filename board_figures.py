"""Local re-identification of rendered chess pieces. Never infer ownership or stars."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex

from .catalogue_entries import champion_name_and_form, normalize
from .pool import catalogue_roster

MODEL = Path(__file__).resolve().parent / "models" / "dinov2-small-int8.onnx"
MODEL_SHA256 = "3afdc8bc63b50558d6e5770f5b799bb82455c2311183a2de43803f343a29d917"
MAX_BODIES = 12
MIN_SIMILARITY = .90
MIN_MARGIN = .065
MAX_LABEL_AGE = 24
MIN_SHAPE_WITH_COLOR = .82
MIN_COLOR = .90


def _palette(crop):
    """Soft hue histograms, weighted toward saturated pixels unlike the surrounding board."""
    import numpy as np

    with crop.resize((32, 32)) as tile:
        rgb = np.asarray(tile, dtype=np.float32)
    rim = np.concatenate((rgb[:3], rgb[-3:], rgb[:, :3].transpose(1, 0, 2), rgb[:, -3:].transpose(1, 0, 2)))
    background = np.median(rim.reshape(-1, 3), axis=0)
    rgb = rgb[4:27, 6:26]
    distance = np.linalg.norm(rgb - background, axis=-1)
    chroma = np.max(rgb, axis=-1) - np.min(rgb, axis=-1)
    weight = np.clip((distance - 32) / 60, 0, 1) * np.clip((chroma - 18) / 50, 0, 1)
    if weight.sum() < 30:
        return None
    red, green, blue = rgb.transpose(2, 0, 1)
    hue = np.arctan2(1.73205 * (green - blue), 2 * red - green - blue)
    bins = hue * (8 / np.pi)
    low = np.floor(bins).astype(int)
    blend = bins - low
    # Overlapping vertical bands retain color placement through small pose changes.
    axis = np.linspace(0, 1, len(weight))[:, None]
    hist = []
    for band in (1 - axis, axis):
        w = weight * band
        hist.append(np.bincount((low % 16).ravel(), (w * (1 - blend)).ravel(), minlength=16)
                    + np.bincount(((low + 1) % 16).ravel(), (w * blend).ravel(), minlength=16))
    return np.sqrt(np.concatenate(hist) / weight.sum()).astype(np.float32)


@dataclass(frozen=True, eq=False)
class Body:
    x: int
    y: int
    vector: object = field(repr=False)
    palette: object = field(default=None, repr=False)
    crop_key: bytes = field(default=b"", repr=False)

    def near(self, marker: dict) -> bool:
        return abs(self.x - marker["x"]) <= 2 and abs(self.y - marker["y"]) <= 3

    def agrees(self, other: Body, shape: float) -> bool:
        if self.palette is None or other.palette is None:
            return shape >= MIN_SIMILARITY
        color = float(self.palette @ other.palette)
        return (shape >= MIN_SIMILARITY and color >= .45) or (shape >= MIN_SHAPE_WITH_COLOR and color >= MIN_COLOR)

    def resembles(self, other: Body) -> bool:
        return self.agrees(other, float(self.vector @ other.vector))


def _occlusions(bars, bar):
    """Mask the sides of a body for staggered rows. Reject any covered central column."""
    left, bottom, width = bar
    cx = left + width / 2
    masks = []
    for a, b, size in bars:
        dx = a + size / 2 - cx
        dy = b - bottom
        if (a, b, size) == bar or abs(dx) >= .93 * max(width, size) or not -.9 * width < dy < 1.76 * width:
            continue
        if abs(dx) < .68 * max(width, size):
            return None
        # Other bars and their gear can reach further sideways than the body.
        low = (dy - .2 * size) / width
        high = (dy + 1.83 * size) / width
        edge = (abs(dx) - .49 * size) / width
        if edge < .19:
            return None
        masks.append((dx < 0, edge, low, high))
    return masks


def _crops(image, bars):
    """Mask peripheral terrain, omit equipment rows and reject collisions on the body itself."""
    from PIL import Image, ImageStat

    w, h = image.size
    if h < 480 or not 1.35 <= w / h <= 2.15:
        return
    emitted = 0
    for left, bottom, width in sorted(bars, key=lambda bar: (bar[1], bar[0])):
        x = left + width / 2
        if not .13 * w < x < .86 * w or not .15 * h < bottom < .74 * h:
            continue
        masks = _occlusions(bars, (left, bottom, width))
        if masks is None:
            continue
        # The item row extends down to about 0.41 bar widths below the dark edge.
        box = (x - .68 * width, bottom + .45 * width, x + .68 * width, bottom + 1.81 * width)
        if box[0] < 0 or box[2] > w or box[3] > .84 * h:
            continue
        with image.resize((224, 224), Image.Resampling.BICUBIC, box=box) as crop:
            radius = min([74] + [round(edge * 224 / 1.36) for _, edge, _, _ in masks])
            with crop.crop((112 - radius, 25, 112 + radius, 183)).convert("L") as core:
                if ImageStat.Stat(core).stddev[0] < 13:
                    continue
            for on_left, edge, low, high in masks:
                margin = round((.68 - edge) * 224 / 1.36)
                top = max(0, round((low - .45) * 224 / 1.36))
                end = min(224, round((high - .45) * 224 / 1.36))
                if margin > 0 and end > top:
                    crop.paste((124, 116, 104), (0, top, margin, end) if on_left else (224 - margin, top, 224, end))
            yield round(100 * x / w), round(100 * (bottom - width * .09) / h), crop.copy()
        emitted += 1
        if emitted >= MAX_BODIES:
            break


class FigureEncoder:
    """Run only on isolated, textured bodies in an already authorized OCR worker."""

    def __init__(self):
        self.session = None
        self.status = "waiting"

    def _load(self):
        import numpy as np
        import onnxruntime as ort

        if self.session is not None:
            return
        if MODEL.stat().st_size != 24451943 or hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA256:
            raise ValueError("Unexpected figure model")
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = 2
        settings.inter_op_num_threads = 1
        settings.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(MODEL), sess_options=settings, providers=["CPUExecutionProvider"])
        self.mean = np.array([.485, .456, .406], dtype=np.float32)
        self.std = np.array([.229, .224, .225], dtype=np.float32)
        axis = np.linspace(-1, 1, 224, dtype=np.float32)
        self.mask = np.clip((1.12 - axis[:, None] ** 2 - axis[None, :] ** 2) * 2.5, 0, 1)[:, :, None]

    def _encode(self, crop):
        import numpy as np

        self._load()
        pixels = ((np.asarray(crop, dtype=np.float32) / 255 - self.mean) / self.std) * self.mask
        batch = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None])
        features = self.session.run(["last_hidden_state"], {"pixel_values": batch})[0][0]
        # Combine the class token with central patch features to reduce arena influence.
        center = features[1:].reshape(16, 16, -1)[3:13, 4:12].mean(axis=(0, 1))
        vector = np.concatenate([features[0] / max(np.linalg.norm(features[0]), 1e-6),
                                 center / max(np.linalg.norm(center), 1e-6)])
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm < 1:
            raise ValueError("Invalid figure embedding")
        return vector / norm

    def prepare(self, image, bars) -> tuple:
        """Keep only small, detached crops so text results don't wait for inference."""
        if self.status == "unavailable":
            return ()
        try:
            return tuple(_crops(image, bars))
        except Exception:
            return ()

    def encode(self, crops, previous=()) -> tuple[Body, ...]:
        """Reuse only byte-identical crops from the preceding authorized reading."""
        try:
            cached = {body.crop_key: body for body in previous if body.crop_key}
            bodies = []
            for x, y, crop in crops:
                key = hashlib.blake2s(crop.tobytes(), digest_size=16).digest()
                old = cached.get(key)
                if old is not None:
                    bodies.append(Body(x, y, old.vector, old.palette, key))
                else:
                    bodies.append(Body(x, y, self._encode(crop), _palette(crop), key))
                    cached[key] = bodies[-1]
            if bodies:
                self.status = "ready"
            return tuple(bodies)
        except Exception:
            # Optional ONNX kernels/model files must never take down the OCR reader.
            self.status = "unavailable"
            self.session = None
            return ()
        finally:
            for _, _, crop in crops:
                crop.close()

    def scan(self, image, bars) -> tuple[Body, ...]:
        return self.encode(self.prepare(image, bars))

    def self_test(self) -> str:
        try:
            from PIL import Image, ImageDraw, ImageEnhance

            from .board_wearers import health_bars

            # Exercise the same path as a scan, without reading a window or
            # touching a player's labels. Explicit self-tests can retry a failed load.
            self.status = "waiting"
            with Image.new("RGB", (1280, 720), "#789481") as fixture:
                draw = ImageDraw.Draw(fixture)
                draw.rectangle((320, 187, 368, 194), fill="#101426")
                draw.rectangle((322, 189, 366, 192), fill="#ed8e27")
                draw.polygon([(344, 220), (361, 271), (327, 271)], fill="#273f9c")
                draw.polygon([(344, 220), (361, 271), (344, 267)], fill="#518fec")
                draw.ellipse((335, 232, 353, 248), fill="#ffce7d")
                first = self.scan(fixture, health_bars(fixture))
                with fixture.crop((300, 170, 390, 290)) as patch:
                    draw.rectangle((300, 170, 390, 290), fill="#789481")
                    fixture.paste(patch, (660, 250))
                with ImageEnhance.Brightness(fixture).enhance(.93) as moved:
                    second = self.scan(moved, health_bars(moved))
            if (len(first) != 1 or len(second) != 1 or first[0].x == second[0].x
                    or not first[0].resembles(second[0])):
                raise ValueError("Figure fixture could not be matched")
            self.status = "ready"
        except Exception:
            self.session = None
            self.status = "unavailable"
        return self.status


def season_names(heroes: dict) -> tuple[str, ...]:
    return tuple(sorted({champion_name_and_form(row["name"])[0]
                         for row in catalogue_roster(heroes, require_cost=False).values()} - {""}))


@dataclass(frozen=True, eq=False)
class Sample:
    name: str
    body: Body
    manual: bool


@dataclass(eq=False)
class FigureFrame:
    observed_at: float
    fingerprint: bytes = field(repr=False)
    stage: str
    bodies: tuple[Body, ...]
    names: tuple[str, ...]
    token: str = field(default_factory=lambda: token_hex(12))
    labels: dict[int, str] = field(default_factory=dict)
    matches: dict[int, str] = field(default_factory=dict)

    def same_image(self, observation) -> bool:
        return (len(self.fingerprint) == 336 and self.observed_at == observation.observed_at
                and self.fingerprint == observation.fingerprint)

    def positions(self) -> list[dict]:
        return [{"x": body.x, "y": body.y, **({"name": self.matches[i]} if i in self.matches else {}),
                 **({"confirmed": self.labels[i]} if i in self.labels else {})}
                for i, body in enumerate(self.bodies)]


class FigureBook:
    """Small, session-local gallery. Matches never train themselves or write match facts."""

    def __init__(self):
        self.frame: FigureFrame | None = None
        self.held: FigureFrame | None = None
        self.samples: list[Sample] = []
        self.forgotten: set[str] = set()

    def clear(self):
        self.frame = None
        self.held = None
        self.samples.clear()
        self.forgotten.clear()

    def known(self) -> list[str]:
        return sorted({s.name for s in self.samples})

    def forget(self, name: str) -> bool:
        """Explicitly forgotten names require another manual confirmation before automatic learning."""
        if name not in self.known():
            return False
        self.samples = [s for s in self.samples if s.name != name]
        self.forgotten.add(name)
        for frame in (self.held, self.frame):
            if frame:
                frame.labels = {i: n for i, n in frame.labels.items() if n != name}
                frame.matches = {i: n for i, n in frame.matches.items() if n != name}
        return True

    def _match(self, body: Body) -> str | None:
        scores, accepted = {}, {}
        for sample in self.samples:
            score = float(body.vector @ sample.body.vector)
            scores[sample.name] = max(scores.get(sample.name, -1), score)
            if body.agrees(sample.body, score):
                accepted[sample.name] = max(accepted.get(sample.name, -1), score)
        if not accepted:
            return None
        name = max(accepted, key=accepted.get)
        scores.pop(name)
        if accepted[name] - max(scores.values(), default=0) >= MIN_MARGIN:
            return name
        return None

    def observe(self, frame: FigureFrame):
        self.frame = frame
        # Compute before receiving any labels from this capture.
        frame.matches = {i: name for i, body in enumerate(frame.bodies) if (name := self._match(body))}

    def _remember(self, index: int, name: str, *, manual: bool, frame=None):
        frame = frame or self.frame
        body = frame.bodies[index]
        if manual:
            self.forgotten.discard(name)
            frame.labels[index] = name
            frame.matches.pop(index, None)
            # A correction replaces this example, including a prior automatic attribution.
            self.samples = [s for s in self.samples if s.body is not body
                            and (s.name == name or not body.resembles(s.body)
                                 or (s.manual and float(body.vector @ s.body.vector) < .985))]
        elif (name in self.forgotten or index in frame.labels
              or any(s.manual and s.name != name and body.resembles(s.body) for s in self.samples)):
            return
        same = [s for s in self.samples if s.name == name and s.manual == manual]
        if any(float(body.vector @ s.body.vector) >= .985 and body.resembles(s.body) for s in same):
            return
        if len(same) >= 3:
            self.samples.remove(same[0])
        if len(self.samples) >= 60:
            oldest = next((s for s in self.samples if not s.manual), None)
            if oldest is None and not manual:
                return
            self.samples.remove(oldest or self.samples[0])
        self.samples.append(Sample(name, body, manual))

    def confirm(self, token: str, index: int, name: str) -> bool:
        frame = self.held or self.frame
        if (not frame or frame.token != token or type(index) is not int or not 0 <= index < len(frame.bodies)
                or name not in frame.names):
            return False
        self._remember(index, name, manual=True, frame=frame)
        # Withdraw a contradicted prediction on a later frame. A new name must
        # still pass the usual matching checks on a subsequent capture.
        if self.frame and self.frame is not frame:
            for i, candidate in list(self.frame.matches.items()):
                if candidate != self._match(self.frame.bodies[i]):
                    self.frame.matches.pop(i)
        return True

    def learn_markers(self, observation, markers: list, board, name_key, *, frame: FigureFrame | None = None):
        """Use only unique, independently named, same-frame anchors from a verified preparation view."""
        frame = frame or self.frame
        if not frame or not frame.same_image(observation):
            return
        canonical = {name_key(name): name for name in frame.names}
        reported = [name_key(unit["name"]) for unit in board]
        keys = [name_key(marker["name"]) for marker in markers]
        for marker, key in zip(markers, keys):
            if key not in canonical or reported.count(key) != 1 or keys.count(key) != 1:
                continue
            nearby = [i for i, body in enumerate(frame.bodies) if body.near(marker)]
            if len(nearby) != 1:
                continue
            index = nearby[0]
            if sum(frame.bodies[index].near(other) for other in markers) != 1:
                continue
            if index in frame.matches and normalize(frame.matches[index]) != normalize(canonical[key]):
                frame.matches.pop(index)
            self._remember(index, canonical[key], manual=False, frame=frame)
