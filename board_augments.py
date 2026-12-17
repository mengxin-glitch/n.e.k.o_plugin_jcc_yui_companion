"""Cross-check OCR labels against the icons above a horizontal augment choice row."""

from __future__ import annotations

import io
from collections import defaultdict

from .catalogue_entries import AUGMENT_RARITY, augment_name_key, normalize

GRID = 16
HEADINGS = {"强化符文", "选择强化符文", "选择一个强化符文", "选择你的强化符文", "选择强化", "选择海克斯强化"}


def augment_tile(data: bytes) -> bytes:
    """Preserve the silhouette and tier colour of transparent catalogue art."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "WEBP"]) as icon:
            if not 24 <= icon.width <= 512 or icon.width != icon.height:
                return b""
            tile = Image.new("RGB", (GRID, GRID))
            rgba = icon.convert("RGBA").resize(tile.size, Image.Resampling.BOX)
            tile.paste(rgba, mask=rgba.getchannel("A"))
            return tile.tobytes()
    except (OSError, ValueError, Image.DecompressionBombError):
        return b""


def _locate(image, label, tile: bytes) -> tuple[float, float, float]:
    """Search locally at several scales. Never infer an option from an icon alone."""
    import numpy as np
    from PIL import Image

    template = np.frombuffer(tile, np.uint8).reshape(GRID, GRID, 3).astype(np.float32)
    template -= template.mean(axis=(0, 1))
    length = np.linalg.norm(template)
    if length < GRID * 12:
        return 0, 0, 0
    template /= length
    best = (0, 0, 0, 0)
    for ratio in (.07, .08, .092, .105, .12, .138, .158, .18):
        side = image.height * ratio
        # Leave a small horizontal allowance for punctuation and OCR padding.
        pitch = side / GRID
        width = GRID + 6
        height = round(min(.32 * image.height, label.top) / pitch)
        if height < GRID:
            continue
        left = label.x - pitch * width / 2
        top = label.top - pitch * height
        if left < 0 or top < 0 or left + pitch * width > image.width:
            continue
        with image.resize((width, height), Image.Resampling.BOX, box=(left, top, left + pitch * width, label.top)) as area:
            pixels = np.asarray(area, dtype=np.float32)
        # Limit work to a narrow strip above a known name. Local contrast
        # normalization allows the same icon over different card backgrounds.
        patches = np.lib.stride_tricks.sliding_window_view(pixels, (GRID, GRID), axis=(0, 1))
        centered = patches - patches.mean(axis=(3, 4), keepdims=True)
        norm = np.sqrt(np.einsum("...ijk,...ijk->...", centered, centered))
        score = np.einsum("...ijk,jki->...", centered, template) / np.maximum(norm, GRID * 22)
        y, x = np.unravel_index(score.argmax(), score.shape)
        best = max(best, (float(score[y, x]), top + (y + GRID / 2) * pitch, side, left + x * pitch))
    score, center, side, left = best
    if .72 <= score < .95:
        # A half-cell alignment error matters at small resolutions. Refine just
        # the best window rather than lowering the acceptance threshold.
        offset = side / (2 * GRID)
        for dx in (-offset, 0, offset):
            for dy in (-offset, 0, offset):
                x0, y0 = left + dx, center - side / 2 + dy
                if x0 < 0 or y0 < 0 or x0 + side > image.width or y0 + side > image.height:
                    continue
                with image.resize((GRID, GRID), Image.Resampling.BOX, box=(x0, y0, x0 + side, y0 + side)) as patch:
                    pixels = np.asarray(patch, dtype=np.float32)
                pixels -= pixels.mean(axis=(0, 1))
                refined = (pixels * template).sum() / max(np.linalg.norm(pixels), GRID * 22)
                score = max(score, float(refined))
    return score, center, side


def _verified_icon(image, box, candidates: list[dict], tiles: dict[str, bytes]):
    scores = []
    seen = set()
    for row in candidates:
        rarity = AUGMENT_RARITY.get(str(row.get("level")))
        key = (row["name"], rarity, row.get("icon"))
        if not rarity or key in seen or not (tile := tiles.get(row.get("icon"))):
            continue
        seen.add(key)
        score, y, size = _locate(image, box, tile)
        scores.append((score, y, size, row["name"], rarity))
    scores.sort(reverse=True)
    if not scores or scores[0][0] < .87 or (len(scores) > 1 and scores[0][0] - scores[1][0] < .065):
        return None
    _, y, size, name, rarity = scores[0]
    return y, size, {"name": name, "rarity": rarity}


def read_augments(image, boxes: list, rows: dict, tiles: dict[str, bytes]) -> list[dict] | None:
    """Retain physical slot numbers on partial panels. Discard the raw OCR text."""
    w, h = image.size
    if not tiles or not rows or h < 480 or not 1.45 <= w / h <= 2.45:
        return None
    by_name = defaultdict(list)
    for row in rows.values():
        if row.get("name") and row.get("icon") in tiles:
            by_name[augment_name_key(row["name"])].append(row)
    heading = any(box.y < h * .30 and abs(box.x - w * .5) < w * .19
                  and normalize(box.text) in HEADINGS for box in boxes)
    candidates = []
    for box in boxes:
        if not (.27 * h < box.y < .70 * h and .12 * w < box.x < .88 * w and box.score >= .91):
            continue
        if options := by_name.get(augment_name_key(box.text)):
            candidates.append((box, options))
    if not 2 <= len(candidates) <= 6:
        return None
    # An empty list explicitly vetoes guesses on a detected but unreadable panel.
    unclear = [] if heading else None
    matched = {}
    for box, options in candidates:
        if abs(box.x / w - .5) <= .046:
            slot = 2
        elif .145 <= abs(box.x / w - .5) <= .36:
            slot = 1 if box.x < w / 2 else 3
        else:
            continue
        verified = _verified_icon(image, box, options, tiles)
        if verified:
            if slot in matched:
                return unclear
            matched[slot] = (box, *verified)
    if len(matched) < (2 if heading else 3):
        return unclear
    labels, centers, sizes, entries = zip(*matched.values())
    if (max(label.y for label in labels) - min(label.y for label in labels) > h * .035
            or max(centers) - min(centers) > h * .04 or max(sizes) > min(sizes) * 1.4
            or len({augment_name_key(entry["name"]) for entry in entries}) != len(matched)):
        return unclear
    if 1 in matched and 3 in matched and abs(matched[1][0].x + matched[3][0].x - w) > .065 * w:
        return unclear
    return [{"slot": slot, **matched[slot][-1]} for slot in sorted(matched)]


def panel_options(panel: dict) -> tuple[dict, ...]:
    return tuple({"name": card["name"], "rarity": card["rarity"]} for card in panel["augment_cards"])
