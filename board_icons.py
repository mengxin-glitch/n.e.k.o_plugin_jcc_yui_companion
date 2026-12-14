"""Match visible equipment against small, in-memory signatures of official icons."""

from __future__ import annotations

import asyncio
import io
import re
import urllib.request

from .catalogue import RejectRedirects
from .lineups import official_asset

MAX_ICON_BYTES = 256 * 1024
GRID = 6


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


async def load_icons(rows: dict, active) -> dict[str, bytes]:
    urls = {}
    for row in rows.values():
        if row.get("type") not in ("基础装备", "成型装备") or not row.get("name"):
            continue
        url = official_asset(row.get("picture"))
        if re.fullmatch(r"https://game\.gtimg\.cn/images/lol/act/jkzlk/[\w/-]+\.(?:png|jpg|webp)", url):
            urls[row["name"]] = url
    icons = {}
    pairs = list(urls.items())[:64]
    for offset in range(0, len(pairs), 3):
        if not active():
            break
        batch = pairs[offset:offset + 3]
        results = await asyncio.gather(*(asyncio.to_thread(_fetch, url) for _, url in batch), return_exceptions=True)
        for (name, _), result in zip(batch, results):
            if isinstance(result, bytes):
                icons[name] = result
    return icons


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
