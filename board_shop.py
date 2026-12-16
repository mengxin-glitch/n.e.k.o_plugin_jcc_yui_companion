"""Read only seasonal champion labels and their adjacent purchase prices."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import TYPE_CHECKING

from .catalogue_entries import champion_name_and_form, normalize
from .pool import catalogue_roster
from .shop import SHOP_SIZE, clean_shop, completing_offers, price_offers, shop_floor, unique_shop_prices
from .turn_advice import pace_advice

if TYPE_CHECKING:
    from .board_ocr import Label


def _names(heroes: dict) -> dict[str, str]:
    names = {}
    for hero in catalogue_roster(heroes).values():
        name, form = champion_name_and_form(hero["name"])
        names[normalize(name)] = name
        if form:
            names[normalize(name + form)] = f"{name}({form})"
    return names


def _candidates(boxes: list[Label], names: dict, width: int, height: int) -> list[tuple[Label, str]]:
    labels = sorted(
        (box for box in boxes if box.score >= 0.92 and box.y >= height * 0.79
         and width * 0.075 < box.x < width * 0.96),
        key=lambda box: box.left,
    )
    offers = []
    for i, box in enumerate(labels):
        key = normalize(box.text)
        if key in names:
            offers.append((box, names[key]))
            continue
        # Some clients join the price and title in one OCR box. The digits
        # alone are not sufficient evidence for how much the player will pay.
        title = re.fullmatch(r"([\u3400-\u9fff·]{2,12})[0-9]{1,2}金?", box.text)
        if title and box.score >= 0.96 and normalize(title[1]) in names:
            offers.append((box, names[normalize(title[1])]))
            continue
        if not key or key.isdecimal():
            continue
        for other in labels[i + 1:]:
            gap = other.left - box.right
            if gap > min(height * 0.014, (box.bottom - box.top) * 0.65):
                break
            if (gap < -2 or abs(box.y - other.y) > height * 0.008
                    or other.right - box.left > width * 0.135 or normalize(other.text) in names):
                continue
            combined = key + normalize(other.text)
            if combined in names:
                offers.append((replace(box, right=other.right), names[combined]))
                break
    return offers


def _row(offers: list[tuple[Label, str]], width: int, height: int) -> list[tuple[Label, str]]:
    if not offers:
        return []
    # Treat overlapping OCR boxes as a single slot. A second, different
    # reading of the same slot disqualifies it, even on a row with five names.
    rows = [[pair for pair in offers if abs(pair[0].y - label.y) < height * 0.025] for label, _ in offers]
    best = max(rows, key=lambda row: (len(row), row[0][0].y))
    groups = []
    for label, name in sorted(best, key=lambda pair: pair[0].x):
        if not groups or label.x - groups[-1][0][0].x >= width * 0.065:
            groups.append([])
        groups[-1].append((label, name))
    if len(groups) > SHOP_SIZE:
        return []
    return [
        max(group, key=lambda pair: pair[0].score) for group in groups
        if len({name for _, name in group}) == 1
    ]


def _price_crop(image, label: Label, next_left: int):
    """Find a single gold coin to the right of this name, within the same card."""
    import numpy as np

    width, height = image.size
    if label.y < height * 0.89:
        return None
    radius = round(height * 0.022)
    x0 = label.right + 2
    x1 = min(next_left - 2, label.left + round(width * 0.143), width)
    y0, y1 = round(label.y) - radius, min(height, round(label.y) + radius)
    if x1 - x0 < radius * 1.6 or y1 - y0 < radius * 1.5:
        return None
    with image.crop((x0, y0, x1, y1)) as tile:
        rgb = np.asarray(tile).astype(np.int16)
    r, g, b = rgb.transpose(2, 0, 1)
    gold = (r >= 170) & (g >= 126) & (r - b >= 78) & (g - b >= 63)
    ys, xs = np.where(gold)
    if not len(xs):
        return None
    dx, dy = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
    if (not height * .009 <= dx <= height * .033 or not .68 <= dx / dy <= 1.45
            or len(xs) < dx * dy * .48 or abs(ys.mean() - radius) > radius * .6):
        return None
    start = int(xs.max()) + 2
    light = (r[:, start:] > 163) & (g[:, start:] > 148) & (b[:, start:] > 110)
    ys, xs = np.where(light)
    if not len(xs) or xs.min() > dx * 1.15 or xs.max() - xs.min() > dx * 2.3:
        return None
    top, bottom = int(ys.min()), int(ys.max()) + 1
    if top == 0 or bottom == len(rgb) or not .55 <= (bottom - top) / dy <= 1.8:
        return None
    left, right = start + int(xs.min()), start + int(xs.max()) + 1
    if right >= len(rgb[0]):
        return None
    return [
        rgb[max(0, top - pad):bottom + pad, max(start, left - pad):right + pad, ::-1].astype(np.uint8)
        for pad in (1, max(2, round(dy * .22)))
    ]


def _prices(image, row: list[tuple[Label, str]], recognize) -> list[int | None]:
    prices = [None] * len(row)
    if not callable(recognize) or len(row) < 2:
        return prices
    samples, indices = [], []
    for index, (box, _) in enumerate(row):
        boundary = row[index + 1][0].left if index + 1 < len(row) else image.width
        if variants := _price_crop(image, box, boundary):
            samples.extend(variants)
            indices.append(index)
    if not samples:
        return prices
    try:
        results, _ = recognize(samples)
        if len(results) != len(samples):
            return prices
        for offset, index in enumerate(indices):
            first, second = results[2 * offset:2 * offset + 2]
            if (first[0] == second[0] and min(first[1], second[1]) >= .96
                    and re.fullmatch(r"(?:[0-9]|1[0-9]|20)", first[0])):
                prices[index] = int(first[0])
    except (TypeError, ValueError, IndexError, RuntimeError, OSError):
        return [None] * len(row)
    return prices


def read_shop(image, boxes: list[Label], heroes: dict, recognize=None) -> dict:
    if not heroes:
        return {}
    candidates = _candidates(boxes, _names(heroes), *image.size)
    row = _row(candidates, *image.size)
    if not row:
        return {}
    result = {"shop": [name for _, name in row]}
    prices = _prices(image, row, recognize)
    if any(price is not None for price in prices):
        result["shop_prices"] = prices
    return result


def local_offers(values: dict) -> tuple[dict, ...]:
    names = values.get("shop", [])
    prices = values.get("shop_prices", [])
    if len(prices) != len(names):
        return clean_shop(names)
    return clean_shop([{"name": name, "cost": price} for name, price in zip(names, prices)])


def checked_offers(values: dict, reported: tuple[dict, ...] | None) -> tuple[dict, ...]:
    """Use matching cards only, accounting for each duplicate and its own price."""
    cards = local_offers(values)
    if reported is None or tuple(reported) == cards:
        return cards

    def identity(card):
        return card["name"], card.get("form")

    # The model may repeat the whole row without reporting any prices. Keep
    # each physical slot when the per-champion counts match exactly.
    if (all("cost" not in card for card in reported)
            and Counter(map(identity, reported)) == Counter(map(identity, cards))):
        return cards
    remaining = list(cards)
    accepted = []
    for offer in reported:
        matches = [card for card in remaining if identity(card) == identity(offer)]
        if "cost" in offer:
            matches = [card for card in matches if card.get("cost", offer["cost"]) == offer["cost"]]
        if not matches:
            continue
        card = next((candidate for candidate in matches if candidate.get("cost") == offer.get("cost")), matches[0])
        remaining.remove(card)
        # A partial report can omit which of two same-name prices it meant.
        if "cost" not in offer and len({match.get("cost") for match in matches}) > 1:
            card = {key: value for key, value in card.items() if key != "cost"}
        accepted.append(card)
    return tuple(accepted)


def shop_upgrades(facts: dict, values: dict, heroes: dict, name_key) -> list[dict]:
    """Show the cost of a visible upgrade, using the same holdings as the coach."""
    if (not facts.get("shop") or values.get("gold") != facts.get("gold") or "gold" not in values
            or facts.get("health") == 0):
        return []
    current = checked_offers(values, facts["shop"])
    offers = completing_offers({**facts, "shop": current}, name_key=name_key)
    if not offers:
        return []
    names = {name_key(offer["cards"][0]["name"]) for offer in offers}
    prices = unique_shop_prices(catalogue_roster(heroes), names, name_key)
    floor = shop_floor(facts, pace_advice(facts, "auto"), offers)
    upgrades = []
    for offer in price_offers(offers, prices, name_key=name_key):
        if not offer["confirmed_prices"]:
            continue
        cost = sum(offer["confirmed_prices"])
        upgrades.append({
            "name": offer["name"], "form": offer.get("form", ""), "stars": offer["stars"],
            "count": offer["need"], "cost": cost, "remaining": facts["gold"] - cost, "floor": floor,
        })
    return upgrades
