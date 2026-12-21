"""Cross-check OCR labels against the icons above a horizontal augment choice row."""

from __future__ import annotations

import io
import re
from collections import defaultdict
from dataclasses import replace

from .catalogue import clean
from .catalogue_entries import AUGMENT_RARITY, augment_name_key, normalize

GRID = 16
HEADINGS = {"强化符文", "选择强化符文", "选择一个强化符文", "选择你的强化符文", "选择强化", "选择海克斯强化",
            "选择一个强化", "选择你的强化", "请选择强化符文", "选择海克斯", "选择强化符文13", "选择强化符文23", "选择强化符文33"}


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


def _verified_icon(image, box, candidates: list[dict], tiles: dict[str, bytes], *, minimum=.87):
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
    if not scores or scores[0][0] < minimum or (len(scores) > 1 and scores[0][0] - scores[1][0] < .065):
        return None
    _, y, size, name, rarity = scores[0]
    return y, size, {"name": name, "rarity": rarity}


def _labels(boxes, by_name, h):
    """OCR often breaks the name and a roman numeral or trailing '+' into separate boxes."""
    ordered = sorted(boxes, key=lambda b: b.left)
    used = set()
    for i, box in enumerate(ordered):
        if i in used:
            continue
        for j in range(i + 1, len(ordered)):
            other = ordered[j]
            if other.left - box.right > .04 * h:
                break
            if (other.left < box.right - .006 * h or abs(other.y - box.y) > .014 * h
                    or min(box.score, other.score) < .91):
                continue
            combined = box.text + other.text
            if augment_name_key(combined) in by_name:
                box = replace(box, text=combined, right=other.right, score=min(box.score, other.score))
                used.add(j)
            elif re.fullmatch(r"[+ⅠⅡⅢiI1]+", other.text):
                # An unknown suffix must not silently turn a variant into the base card.
                box = replace(box, text="")
            break
        if box.text:
            yield box


def _family(key):
    return re.sub(r"(?:i{1,3}|l{1,3})?\+*$", "", key)


def _tier_family(key, families):
    # Never turn an ambiguous suffix into a tier by counting strokes. Use it
    # only to find a short list for independent effect and icon checks.
    base = _family(key)
    if base not in families:
        base = re.sub(r"[il1川]+\+*$", "", key)
    variants = families.get(base, ())
    if len(base) >= 2 and any(k != base for k in variants):
        return variants
    return ()


def _candidates(box, by_name, heading, families):
    key = augment_name_key(box.text)
    if heading and (variants := _tier_family(key, families)):
        return [row for k in variants for row in by_name[k]]
    if not heading and box.score < .91:
        return []
    if key in by_name:
        return by_name[key]
    if not heading or not 4 <= len(key) <= 12:
        return []
    # A single misread Chinese character is only a lead for icon verification.
    # Keep I/II/III, numbers, +/++ and other identifying suffixes distinct.
    choices = []
    for name, rows in by_name.items():
        if len(name) == len(key):
            diff = [(a, b) for a, b in zip(name, key) if a != b]
            if len(diff) == 1 and all("\u3400" <= c <= "\u9fff" for c in diff[0]):
                choices.extend(rows)
    return choices if len(choices) <= 3 else []


def _description_match(box, options, boxes, width, height, descriptions):
    """Corroborate a clean title with a distinctive line of effect text on the same card."""
    lines = sorted((line for line in boxes if line.score >= .91 and abs(line.x - box.x) < width * .088
                    and .018 * height < line.y - box.y < .25 * height), key=lambda line: line.y)
    phrases = [normalize(line.text).replace("奔子", "弈子").replace("已方", "己方") for line in lines]
    phrases += [a + b for a, b in zip(phrases, phrases[1:])]
    hits = {}
    for phrase in phrases:
        matches = [row for row, desc in descriptions
                   if (len(phrase) >= 8 and phrase in desc and not phrase[-1].isdigit())
                   or (len(phrase) >= 6 and phrase == desc)]
        if len(matches) == 1 and matches[0] in options and phrase != normalize(matches[0]["name"]):
            hits[id(matches[0])] = matches[0]
    if len(hits) == 1:
        row = next(iter(hits.values()))
        if rarity := AUGMENT_RARITY.get(str(row.get("level"))):
            return row, {"name": row["name"], "rarity": rarity, "effect": clean(row["desc"])[:550]}
    return None


def _slot(box, width):
    distance = abs(box.x / width - .5)
    if distance <= .046:
        return 2
    if .145 <= distance <= .36:
        return 1 if box.x < width / 2 else 3
    return None


def _repeated_effect(box, options, previous, width, height):
    # Some cards literally repeat the title in the effect (e.g. 获得21金币).
    # Only ignore that lower line below a verified title. Same-row duplicates
    # and competing names are still conflicts, including during a reroll.
    title, center, _, entry = previous
    key = augment_name_key(entry["name"])
    return (center is not None and .04 * height < box.y - title.y < .25 * height
            and abs(box.x - title.x) <= .035 * width
            and augment_name_key(title.text) == augment_name_key(box.text) == key
            and any(row["name"] == entry["name"] and AUGMENT_RARITY.get(str(row.get("level"))) == entry["rarity"]
                    and augment_name_key(clean(row.get("desc"))) == key for row in options))


def _retry_titles(image, candidates, recognize):
    """One limited text-only batch from the same frame, including an inverted crop for small glyphs."""
    if not callable(recognize) or not candidates:
        return {}
    import numpy as np
    from PIL import ImageOps

    samples = []
    for box in candidates:
        pad = max(1, round((box.bottom - box.top) * .18))
        rect = (max(0, box.left - pad), max(0, box.top - pad),
                min(image.width, box.right + pad), min(image.height, box.bottom + pad))
        with image.crop(rect) as patch:
            samples.append(np.asarray(patch)[:, :, ::-1].copy())
            negative = ImageOps.invert(ImageOps.autocontrast(patch.convert("L"))).convert("RGB")
            samples.append(np.asarray(negative).copy())
    try:
        results, _ = recognize(samples)
        if len(results) != len(samples):
            return {}
        return {box: [augment_name_key(text) for text, confidence, *_ in results[i*2:i*2+2]
                      if isinstance(text, str) and 1 <= len(text) <= 30 and .75 <= float(confidence) <= 1]
                for i, box in enumerate(candidates)}
    except Exception:
        # Some native OCR backends raise their own exception classes. A failed
        # optional pass must not discard cards verified on the initial pass.
        return {}


def _retry_match(image, box, options, tiles, readings, corroborated):
    """A reread cannot promote a title by itself or resolve shared art by guessing a tier."""
    if not readings:
        return None
    key = augment_name_key(box.text)
    if corroborated:
        row, entry = corroborated
        expected = augment_name_key(entry["name"])
        if not any(_family(k) == _family(expected) for k in readings):
            return None
        verified = _verified_icon(image, box, [row], tiles)
        return (*verified[:2], entry) if verified else None
    # Require distinct art across the entire family, plus a second reading
    # agreeing with the printed stem. Never resolve two shared '+' icons this way.
    if any(not tiles.get(r.get("icon")) for r in options):
        return None
    verified = _verified_icon(image, box, options, tiles, minimum=.94)
    if not verified:
        return None
    expected = augment_name_key(verified[-1]["name"])
    if expected not in readings or (key != expected and _family(key) != _family(expected)):
        return None
    return verified


def read_augments(image, boxes: list, rows: dict, tiles: dict[str, bytes], *, recognize=None) -> list[dict] | None:
    """Retain physical slot numbers on partial panels. Discard the raw OCR text."""
    w, h = image.size
    if h < 400 or not 1.45 <= w / h <= 2.45:
        return None
    heading = any(box.y < h * .30 and abs(box.x - w * .5) < w * .19 and box.score >= .91
                  and normalize(box.text) in HEADINGS for box in boxes)
    # A clearly marked choice screen must not teach the figure model even
    # while the season catalogue is still loading.
    unclear = [] if heading else None
    if not rows:
        return unclear
    tiles = tiles or {}
    by_name = defaultdict(list)
    for row in rows.values():
        if row.get("name"):
            by_name[augment_name_key(row["name"])].append(row)
    families = defaultdict(list)
    for key in by_name:
        families[_family(key)].append(key)
    candidates = []
    names = [b for b in boxes if .25 * h < b.y < .72 * h and .11 * w < b.x < .89 * w
             and b.score >= (.60 if heading and callable(recognize) else .78)]
    for box in _labels(names, by_name, h):
        if options := _candidates(box, by_name, heading, families):
            candidates.append((box, options))
    # An empty list explicitly vetoes guesses on a detected but unreadable panel.
    if not 1 <= len(candidates) <= 6:
        return unclear
    descriptions = [(r, normalize(clean(r["desc"]))) for r in rows.values() if r.get("desc")] if heading else []
    matched, pending, conflicts = {}, {}, set()
    for box, options in sorted(candidates, key=lambda pair: pair[0].y):
        slot = _slot(box, w)
        if not slot:
            continue
        if heading and slot in matched and _repeated_effect(box, options, matched[slot], w, h):
            continue
        key = augment_name_key(box.text)
        corroborated = _description_match(box, options, boxes, w, h, descriptions) if descriptions else None
        description = corroborated[1] if corroborated else None
        exact = by_name.get(key, [])
        if (heading and box.score < .91 and slot not in matched
                and 0 < box.right - box.left < .26 * w and .01*h < box.bottom - box.top < .1*h):
            if slot not in pending:
                pending[slot] = box, options, corroborated
            elif abs(pending[slot][0].y - box.y) <= .035*h:
                conflicts.add(slot)
        if box.score < .78:
            continue
        choices = [corroborated[0]] if corroborated else (exact or options)
        verified = _verified_icon(image, box, choices, tiles)
        if (box.score < .91 or (description and augment_name_key(description["name"]) != key)
                or (not exact and _tier_family(key, families))):
            if not (description and verified):
                continue
        if not verified and (not description or box.score < .95):
            continue
        if verified or description:
            if slot in matched:
                return unclear
            if verified and description and verified[-1]["rarity"] != description["rarity"]:
                continue
            if verified and not description and not exact and len(options) != 1:
                continue
            matched[slot] = (box, *(verified[:2] if verified else (None, None)), description or verified[-1])
    if pending and matched:
        anchor = next(iter(matched.values()))[0]
        retry = {slot: data for slot, data in pending.items()
                 if slot not in matched and slot not in conflicts and abs(data[0].y - anchor.y) <= .035*h}
        readings = _retry_titles(image, [data[0] for data in retry.values()], recognize)
        for slot, (box, options, corroborated) in retry.items():
            if verified := _retry_match(image, box, options, tiles, readings.get(box), corroborated):
                matched[slot] = (box, *verified)
    if not matched or (not heading and len(matched) < 3) or (len(matched) == 1 and len(candidates) >= 3):
        return unclear
    labels, centers, sizes, entries = zip(*matched.values())
    centers = [y for y in centers if y is not None]
    sizes = [s for s in sizes if s is not None]
    if (max(label.y for label in labels) - min(label.y for label in labels) > h * .035
            or (centers and max(centers) - min(centers) > h * .04) or (sizes and max(sizes) > min(sizes) * 1.4)
            or len({augment_name_key(entry["name"]) for entry in entries}) != len(matched)):
        return unclear
    if 1 in matched and 3 in matched and abs(matched[1][0].x + matched[3][0].x - w) > .065 * w:
        return unclear
    return [{"slot": slot, **matched[slot][-1]} for slot in sorted(matched)]


def panel_options(panel: dict) -> tuple[dict, ...]:
    return tuple({k: card[k] for k in ("name", "rarity", "effect") if k in card} for card in panel["augment_cards"])
