"""Match visible equipment against small RGB signatures of official icons."""

from __future__ import annotations

import asyncio
import hashlib
import io
import re
import urllib.request

from .catalogue import RejectRedirects
from .lineups import official_asset

MAX_ICON_BYTES = 256 * 1024
GRID = 6
ICON_KEY = "jcc.public-item-signatures.v1"


def icon_signature(data: bytes) -> bytes:
    from PIL import Image

    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
        if not 24 <= image.width <= 512 or image.width != image.height:
            raise ValueError("Unexpected icon dimensions")
        return image.convert("RGB").resize((GRID, GRID), Image.Resampling.BOX).tobytes()


def _fetch(url: str) -> bytes:
    opener = urllib.request.build_opener(RejectRedirects())
    with opener.open(url, timeout=2.5) as response:
        data = response.read(MAX_ICON_BYTES + 1)
    if len(data) > MAX_ICON_BYTES:
        raise ValueError("Oversized equipment icon")
    return icon_signature(data)


def icon_sources(rows: dict) -> dict[str, str]:
    urls: dict[str, str] = {}
    for row in rows.values():
        name = row.get("name")
        if row.get("type") not in ("基础装备", "成型装备") or not isinstance(name, str) or not name:
            continue
        url = official_asset(row.get("picture"))
        if re.fullmatch(r"https://game\.gtimg\.cn/images/lol/act/jkzlk/[\w/-]+\.(?:png|jpg|webp)", url):
            urls[name] = url
            if len(urls) == 64:
                break
    return urls


async def load_icons(rows: dict, active) -> dict[str, bytes]:
    icons = {}
    pairs = list(icon_sources(rows).items())
    for offset in range(0, len(pairs), 3):
        if not active():
            break
        batch = pairs[offset:offset + 3]
        results = await asyncio.gather(*(asyncio.to_thread(_fetch, url) for _, url in batch), return_exceptions=True)
        for (name, _), result in zip(batch, results):
            if isinstance(result, bytes):
                icons[name] = result
    return icons


def icon_set_id(season) -> str:
    return f"{season.mode}:{season.season_id}:{season.version}"


def signature_record(url: str, data: bytes) -> dict[str, str]:
    return {"url": url, "rgb": data.hex(), "sha256": hashlib.sha256(data).hexdigest()}


def read_signatures(record: object, season, sources: dict[str, str]) -> dict[str, bytes]:
    if not isinstance(record, dict) or record.get("season") != icon_set_id(season):
        return {}
    entries = record.get("items")
    if not isinstance(entries, dict):
        return {}
    icons = {}
    for name, url in sources.items():
        item = entries.get(name)
        if not isinstance(item, dict) or item.get("url") != url:
            continue
        code = item.get("rgb")
        if isinstance(code, str) and len(code) == GRID * GRID * 3 * 2 and re.fullmatch(r"[a-f0-9]+", code):
            data = bytes.fromhex(code)
            if hashlib.sha256(data).hexdigest() == item.get("sha256"):
                icons[name] = data
    return icons


def item_bar_icons(image, icons: dict[str, bytes]) -> list[str]:
    """Read separate slots in the PC client's left rail, without assigning ownership."""
    import numpy as np
    from PIL import Image

    if not icons or image.height < 360 or not 1.70 <= image.width / image.height <= 1.85:
        return []
    names = list(icons)
    templates = np.frombuffer(b"".join(icons.values()), np.uint8).reshape(len(names), -1).astype(np.int16)
    # The client scales the rail with board height. Search around each center
    # independently so two adjacent copies remain two candidates.
    height = image.height
    offset = max(1, round(height / 360))
    slots = []
    for index in range(10):
        samples = []
        for ratio in (0.035, 0.038, 0.041):
            side = round(height * ratio)
            x = round(height * 0.047 - side / 2)
            y = round(height * (0.604 - index * 0.0502) - side / 2)
            for dy in (-offset, 0, offset):
                for dx in (-offset, 0, offset):
                    bounds = (x + dx, y + dy, x + dx + side, y + dy + side)
                    with image.resize((GRID, GRID), Image.Resampling.BOX, box=bounds) as patch:
                        samples.append(patch.tobytes())
        pixels = np.frombuffer(b"".join(samples), np.uint8).reshape(len(samples), -1)
        errors = np.abs(templates[:, None, :] - pixels).mean(axis=2).min(axis=1)
        best = int(errors.argmin())
        if errors[best] > 19 or (len(names) > 1 and np.partition(errors, 1)[1] - errors[best] < 7):
            continue
        slots.append(names[best])
    return slots[::-1]


def visible_icons(image, icons: dict[str, bytes]) -> list[str]:
    """Use a cheap color screen before comparing the full 6x6 patches at several scales."""
    import numpy as np
    from PIL import Image

    matches = []
    names = list(icons)
    templates = np.frombuffer(b"".join(icons.values()), np.uint8).reshape(-1, GRID, GRID, 3).astype(np.int16)
    # Board equipment, bench equipment and the larger inventory tiles.
    for ratio in (0.023, 0.028, 0.034, 0.044, 0.055, 0.068):
        side = max(12, round(image.height * ratio))
        w, h = round(image.width * GRID / side), round(image.height * GRID / side)
        if w < GRID or h < GRID:
            continue
        scaled = np.asarray(image.resize((w, h), Image.Resampling.BOX)).astype(np.int16)
        rows, cols = h - GRID + 1, w - GRID + 1
        anchors = [(1, 1), (4, 4), (1, 4), (4, 1)]
        # Only examine colorful tiles with a visible local contrast.
        contrast = np.abs(scaled[1:rows+1, 1:cols+1] - scaled[4:rows+4, 4:cols+4])
        y, x = np.where(contrast.max(axis=2) >= 35)
        if not len(x):
            continue
        features = np.stack([scaled[y + dy, x + dx] for dy, dx in anchors], axis=1)
        for index, template in enumerate(templates):
            reference = np.stack([template[dy, dx] for dy, dx in anchors])
            distance = np.abs(features - reference).sum(axis=(1, 2))
            candidates = np.flatnonzero(distance < 300)
            if not len(candidates):
                continue
            best = candidates[distance[candidates].argsort()[:3]]
            for position in best:
                top, left = y[position], x[position]
                patch = scaled[top:top + GRID, left:left + GRID]
                errors = np.abs(templates - patch).mean(axis=(1, 2, 3))
                if errors[index] > 22 or errors.argmin() != index:
                    continue
                if len(errors) > 1 and np.partition(errors, 1)[1] < errors[index] + 6:
                    continue
                matches.append((float(errors[index]), names[index]))
                break
    return list(dict.fromkeys(name for _, name in sorted(matches)))[:12]
