"""Read visible reference layouts on the PC client without projecting them onto a match."""

from __future__ import annotations

from collections import Counter, defaultdict

from .board_portraits import Templates, starred_row

GUIDE_FIELDS = ("guide_units", "guide_steps", "guide_options")


def _positions(image, portraits: Templates, cards: list[dict], scale: float):
    """Only bind a hex to a unique matching portrait in the summary strip."""
    counts = Counter(card["name"] for card in cards)
    locations = defaultdict(list)
    for row, center_y in enumerate((591, 671, 747, 819)):
        for col in range(7):
            center_x = 640.5 + 74.9 * col + 34 * (row % 2)
            tile = portraits.card(image, (center_x - 31) * scale, (center_y - 31) * scale, 62 * scale)
            if tile and counts[tile["name"]] == 1:
                locations[tile["name"]].append((row + 1, col + 1, tile.get("portrait_id")))
    verified = []
    for card in cards:
        matches = locations[card["name"]]
        if len(matches) == 1 and matches[0][2] == card.get("portrait_id"):
            verified.append((card, *matches[0][:2]))
    if len(verified) >= 3:
        for card, row, col in verified:
            card.update(row=row, col=col)


def _steps(image, portraits: Templates, scale: float) -> list[dict]:
    steps = []
    for index in range(3):
        top = (612 + 66.7 * index) * scale
        units = []
        for col in range(10):
            left = (102 + 46.91 * col) * scale
            if name := portraits.match(image, left, top, 33.5 * scale, portrait=True):
                units.append(name)
        if len(units) >= 3:
            steps.append({"step": index + 1, "units": units})
    return steps


def read_levels(image, steps: list[dict], recognize):
    """Counts can include summons. Read two crops of the printed digit instead."""
    import numpy as np
    from PIL import Image, ImageOps

    if not callable(recognize):
        return
    scale = image.height / 1144
    samples = []
    for step in steps:
        y = 639 + 66.8 * (step["step"] - 1)
        for x0, x1, dy in ((49, 59, 9), (47, 59, 10)):
            bounds = tuple(round(v * scale) for v in (x0, y - dy, x1, y + dy))
            with image.crop(bounds).resize((32, 48), Image.Resampling.BICUBIC) as patch:
                digit = ImageOps.invert(ImageOps.autocontrast(patch.convert("L"))).convert("RGB")
                samples.append(np.asarray(digit).copy())
    try:
        results, _ = recognize(samples)
        if len(results) != len(samples):
            return
        levels = []
        for index in range(len(steps)):
            (first, a), (second, b) = results[index * 2:index * 2 + 2]
            if first == second and first in ("3", "4", "5", "6", "7", "8", "9") and min(a, b) >= .85:
                levels.append((index, int(first)))
        # Repeated or reversed labels indicate an ambiguous crop.
        numbers = [level for _, level in levels]
        if numbers == sorted(set(numbers)):
            for index, level in levels:
                steps[index]["level"] = level
    except (TypeError, ValueError, IndexError, RuntimeError, OSError):
        return


def read_guide(image, portraits: Templates | None, items: Templates | None) -> dict:
    if not portraits or image.height < 500 or not 1.70 <= image.width / image.height <= 1.87:
        return {}
    h = image.height
    # A detail page has a wider gap after the first portrait. All coordinates
    # scale with client height, including the staggered rows of the 4 x 7 grid.
    centers = [h * .0738] + [h * (.1547 + .069 * slot) for slot in range(12)]
    cards = starred_row(image, portraits, items, centers, h * .2107, h * .0576)
    if cards:
        detail = {"reference": True, "guide_units": cards}
        scale = h / 1144
        _positions(image, portraits, cards, scale)
        if steps := _steps(image, portraits, scale):
            detail["guide_steps"] = steps
        return detail

    scale = h / 1130
    centers = [(69.8 + 79.8 * slot) * scale for slot in range(13)]
    options = []
    for row in range(4):
        top = (259.9 + 215.37 * row) * scale
        members = starred_row(image, portraits, items, centers, top, 66.2 * scale)
        if members:
            options.append({"row": row + 1, "members": members})
    return {"reference": True, "guide_options": options} if len(options) >= 2 else {}
