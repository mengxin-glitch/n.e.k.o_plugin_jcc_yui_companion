"""Extract a small allowlist of HUD values from a verified game window."""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass

from .board_augments import read_augments
from .board_guides import read_guide, read_levels
from .board_portraits import Templates
from .board_shop import read_shop
from .board_wearers import health_bars, worn_groups
from .catalogue_entries import normalize
from .match_input import clean_round

ROUND_LABEL = re.compile(r"(?:阶段|回合)?[:：]?([1-9][-–—][1-7])")
HUD_DASHES = str.maketrans("−﹣‐‑", "----")


@dataclass(frozen=True)
class Label:
    text: str
    score: float
    left: int
    top: int
    right: int
    bottom: int

    @property
    def x(self):
        return (self.left + self.right) / 2

    @property
    def y(self):
        return (self.top + self.bottom) / 2


def labels(output, width: int, height: int, *, minimum: float = .85) -> list[Label]:
    result = []
    for points, text, score, *_ in (output or [])[:160]:
        if not isinstance(text, str) or not minimum <= float(score) <= 1 or len(points) != 4:
            continue
        text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).translate(HUD_DASHES)
        if not 1 <= len(text) <= 30:
            continue
        xs, ys = zip(*points)
        left, right = max(0, round(min(xs))), min(width, round(max(xs)))
        top, bottom = max(0, round(min(ys))), min(height, round(max(ys)))
        if right > left and bottom > top:
            result.append(Label(text, float(score), left, top, right, bottom))
    return result


def _gold_icon(image, label: Label) -> bool:
    side = label.bottom - label.top
    # A gold coin immediately left of the number distinguishes cash from the streak counter.
    bounds = (max(0, label.left - round(1.55 * side)), label.top, label.left, label.bottom)
    if bounds[2] - bounds[0] < side * 0.6:
        return False
    with image.crop(bounds).resize((12, 10)) as patch:
        pixels = patch.load()
        colors = (pixels[x, y] for x in range(12) for y in range(10))
        gold = sum(r >= 160 and g >= 123 and r - b >= 48 and g - b >= 24 for r, g, b in colors)
        return 10 <= gold <= 96


def _unique(values: set):
    return next(iter(values)) if len(values) == 1 else None


def is_match_lobby(boxes: list[Label], width: int, height: int) -> bool:
    """The PC room and the match use the same executable and window title."""
    tabs = {
        box.text for box in boxes
        if box.score >= 0.9 and box.y < height * 0.08 and box.x < width * 0.55
    }
    if "大厅" not in tabs or tabs.isdisjoint(("活动", "商城", "魔典", "藏品")):
        return False
    return any(
        box.score >= 0.9 and box.x > width * 0.75 and box.y > height * 0.84
        and (box.text in ("开始游戏", "取消匹配") or "自动接受匹配" in box.text)
        for box in boxes
    )


def _reference_page(boxes: list[Label], height: int) -> bool:
    return any(any(word in box.text for word in ("阵容详情", "阵容推荐", "推荐阵容", "阵容排行", "战绩详情", "对局回顾"))
               for box in boxes if box.y < height * 0.25)


def parse_board(image, boxes: list[Label], heroes: dict, equipment: dict, *, recognize_prices=None,
                header_round: str | None = None) -> dict:
    """Use local coordinates for digits and exact seasonal names. Discard all other text."""
    w, h = image.size
    if is_match_lobby(boxes, w, h):
        return {"lobby": True}
    if _reference_page(boxes, h):
        return {}
    items = {normalize(row["name"]): row["name"] for row in equipment.values()
             if row.get("name") and str(row.get("type")) != "-1"}
    rounds, gold, health = set(), set(), set()
    if header_round:
        rounds.add(header_round)
    visible = []
    for box in boxes:
        x, y, text = box.x / w, box.y / h, box.text
        if 0.18 < x < 0.82 and y < 0.17 and box.score >= 0.92:
            match = ROUND_LABEL.fullmatch(text)
            if match and (stage := clean_round(match[1])):
                rounds.add(stage)
        if y > 0.60 and box.score >= 0.93:
            if match := re.fullmatch(r"(?:金币|金钱|金)[:：]?(\d{1,3})", text):
                gold.add(int(match[1]))
            # The PC shop also displays a gold coin next to each card price.
            elif (re.fullmatch(r"(?:0|[1-9]\d{0,2})", text) and 0.36 < x < 0.59 and 0.70 < y < 0.89
                  and _gold_icon(image, box)):
                gold.add(int(text))
        if box.score >= 0.94:
            match = re.fullmatch(r"(?:我的血量|我方血量|当前血量|本人|我|血量|生命值|HP)[:：]?(\d{1,3})", text, re.I)
            if match and 1 <= int(match[1]) <= 150 and (x > 0.68 or y > 0.65 or y < 0.16):
                health.add(int(match[1]))
            elif x > 0.76 and re.fullmatch(r"[1-9]\d{0,2}", text) and int(text) <= 150:
                if any(marker.text in ("我", "本人", "我方", "我的血量") and marker.x > w * 0.67
                       and 0 < box.x - marker.x < w * 0.25 and abs(marker.y - box.y) < h * 0.016
                       for marker in boxes):
                    health.add(int(text))
        key = normalize(text)
        if key in items and box.score >= 0.87 and len(key) >= 2:
            visible.append(items[key])
    result = {key: value for key, values in (("round", rounds), ("gold", gold), ("health", health))
              if (value := _unique(values)) is not None}
    if "round" not in result and "gold" not in result:
        return {}
    result.update(read_shop(image, boxes, heroes, recognize_prices))
    if visible:
        result["equipment"] = list(dict.fromkeys(visible))[:12]
    return result


class BoardOCR:
    """One CPU engine per plugin worker. Load lazily, outside the voice event loop."""

    def __init__(self):
        self.engine = None

    def prepare(self):
        if self.engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self.engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1,
                                   det_limit_type="max", det_limit_side_len=1280)

    def self_test(self) -> bool:
        """Exercise the packaged detector, recognizer and parser on an in-memory fixture."""
        from PIL import Image, ImageDraw, ImageFont

        with Image.new("RGB", (640, 360), "#152637") as image, io.BytesIO() as buf:
            draw = ImageDraw.Draw(image)
            font = ImageFont.load_default(size=32)
            draw.text((295, 4), "3-2", font=font, fill="#fffccc")
            draw.ellipse((288, 292, 312, 318), fill="#ebc241")
            draw.text((319, 285), "54", font=font, fill="#f8f3d8")
            image.save(buf, "PNG")
            return self.read(buf.getvalue(), {}, {}, {}) == {"round": "3-2", "gold": 54}

    def _missing_round(self, image, boxes: list[Label]) -> str | None:
        """Retry a missed short stage label once, never resolve a disputed reading by cropping."""
        from PIL import Image

        w, h = image.size
        left, right, bottom = round(w * 0.18), round(w * 0.82), round(h * 0.17)
        if any(left < box.x < right and box.y < bottom and re.search(r"阶段|回合|[-–—]", box.text)
               for box in boxes):
            return None
        # Short labels such as 4-1 can fall below the detector's text size in a
        # small window. Scale only the existing header pass to the 720p HUD size.
        if bottom < 1 or right <= left:
            return None
        scale = min(2.5, max(1.25, 960 / h))
        size = (round((right - left) * scale), round(bottom * scale))
        with image.resize(size, Image.Resampling.LANCZOS, box=(left, 0, right, bottom)) as header:
            output, _ = self.engine(header, use_cls=False)
            candidates = [(match[1], box.score) for box in labels(output, *header.size)
                          if (match := ROUND_LABEL.fullmatch(box.text))]
        if len(candidates) != 1 or candidates[0][1] < 0.96:
            return None
        return clean_round(candidates[0][0])

    def read(self, data: bytes, heroes: dict, equipment: dict, icons: dict, *, on_slots=None, atlas=None, on_groups=None,
             augments=None, augment_tiles=None, on_figures=None) -> dict:
        from PIL import Image

        from .board_icons import item_bar_icons, visible_icons

        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as raw:
            if raw.width * raw.height > 4096 * 2160:
                return {}
            raw.thumbnail((1600, 1280), Image.Resampling.LANCZOS)
            image = raw.convert("RGB")
        with image:
            items = Templates.select(equipment, atlas) if atlas else None
            portraits = Templates.select(heroes, atlas) if atlas else None
            if guide := read_guide(image, portraits, items):
                if guide.get("guide_steps") and image.height >= 660:
                    try:
                        self.prepare()
                        read_levels(image, guide["guide_steps"], getattr(self.engine, "text_rec", None))
                    except (ImportError, RuntimeError, OSError):
                        pass  # Missing OCR must not erase a verified board layout.
                return guide
            extra_bars = [] if on_figures else None
            bars = health_bars(image, figure_only=extra_bars) if items is not None or on_figures else []
            groups = worn_groups(image, items, bars=bars)
            if on_groups and groups:
                on_groups(groups)
            slots = item_bar_icons(image, icons) if icons else []
            if on_slots and len(slots) >= 2:
                on_slots(slots)
            self.prepare()
            output, _ = self.engine(image, use_cls=False)
            boxes = labels(output, *image.size)
            result = parse_board(image, boxes, heroes, equipment, recognize_prices=getattr(self.engine, "text_rec", None))
            if _reference_page(boxes, image.height):
                return {"reference": True}
            if not result.get("lobby"):
                choices = labels(output, *image.size, minimum=.60) if augments else boxes
                cards = read_augments(image, choices, augments, augment_tiles, recognize=getattr(self.engine, "text_rec", None))
                if cards is not None:
                    return {"augment_cards": cards, **({"round": result["round"]} if "round" in result else {})}
            # If both counters were missed, a full shop row, equipped units or multiple health
            # bars can justify a single enlarged header pass. Never accept these as a stage.
            if "round" not in result and not result.get("lobby"):
                shop = result.get("shop") or (read_shop(image, boxes, heroes).get("shop") if not result else None)
                corroborated = (bool(shop) and ("gold" in result or len(shop) >= 3)
                                or len(bars) + len(extra_bars or []) >= 2 or bool(groups) or len(slots) >= 2)
                if corroborated and (stage := self._missing_round(image, boxes)):
                    if not result:
                        result = parse_board(image, boxes, heroes, equipment, header_round=stage,
                                             recognize_prices=getattr(self.engine, "text_rec", None))
                    result["round"] = stage
            has_hud = bool(result)
            if (on_figures and (bars or extra_bars) and result.get("round") and not result.get("lobby")
                    and ("gold" in result or "health" in result or result.get("shop") or slots or groups
                         or len(bars) + len(extra_bars or []) >= 2)):
                on_figures(image, bars + extra_bars)
            if not result.get("lobby") and groups:
                result["worn_groups"] = groups
            if not icons or result.get("lobby"):
                return result
            if result:
                named = result.get("equipment", [])
                matched = visible_icons(image, icons)
                if matched:
                    result["equipment"] = list(dict.fromkeys([*named, *matched]))[:12]
            # With neither counter available require corroboration from a second slot.
            if slots and (has_hud or len(slots) >= 2):
                result["item_bar"] = slots
                other = [name for name in result.get("equipment", []) if name not in slots]
                if other:
                    result["equipment"] = other
                else:
                    result.pop("equipment", None)
            return result
