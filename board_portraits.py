"""Identify portrait cards on the PC client’s lineup page and the items below each card."""

from __future__ import annotations

import io
from collections import Counter
from dataclasses import dataclass

GRID = 8


def tile_signature(data: bytes) -> bytes:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as tile:
            if not 24 <= tile.width <= 512 or abs(tile.width - tile.height) > 1:
                return b""
            return tile.convert("RGB").resize((GRID, GRID), Image.Resampling.BOX).tobytes()
    except (OSError, ValueError, Image.DecompressionBombError):
        return b""


@dataclass(frozen=True)
class Templates:
    names: tuple[str, ...]
    pixels: object
    variants: tuple[str | None, ...]

    @classmethod
    def select(cls, rows: dict, signatures: dict[str, bytes]) -> Templates | None:
        import numpy as np

        by_tile = {}
        identifiers = {}
        for key, row in rows.items():
            url = row.get("picture")
            name = row.get("name")
            if url in signatures and isinstance(name, str) and name and row.get("type") != "-1":
                tile = signatures[url]
                by_tile.setdefault(tile, set()).add(name)
                identifiers.setdefault(tile, key)
        # A form may reuse the base artwork. Different names with an identical
        # tile must still compete in the distance test and cause abstention.
        pairs = [(name, tile) for tile, names in by_tile.items() for name in names]
        if len(pairs) < 2:
            return None
        data = np.frombuffer(b"".join(tile for _, tile in pairs), np.uint8).reshape(-1, GRID, GRID, 3)
        names = tuple(name for name, _ in pairs)
        counts = Counter(names)
        variants = tuple(identifiers[tile] if counts[name] > 1 else None for name, tile in pairs)
        return cls(names, data.astype(np.int16), variants)

    def match(self, image, left: float, top: float, side: float, *, portrait=False) -> str | None:
        index = self._index(image, left, top, side, portrait=portrait)
        return self.names[index] if index is not None else None

    def card(self, image, left: float, top: float, side: float) -> dict | None:
        index = self._index(image, left, top, side, portrait=True)
        if index is None:
            return None
        unit = {"name": self.names[index]}
        if variant := self.variants[index]:
            unit["portrait_id"] = variant
        return unit

    def _index(self, image, left: float, top: float, side: float, *, portrait: bool) -> int | None:
        import numpy as np
        from PIL import Image

        x, y, size = round(left), round(top), round(side)
        if size < 9 or x < 0 or y < 0 or x + size > image.width or y + size > image.height:
            return None
        with image.resize((GRID, GRID), Image.Resampling.BOX, box=(x, y, x + size, y + size)) as tile:
            error = np.abs(self.pixels - np.asarray(tile))
        # The card frame, star strip and worn items obscure the portrait edges.
        if portrait:
            error = error[:, 1:6, 1:-1]
        scores = error.mean(axis=(1, 2, 3))
        best = int(scores.argmin())
        limit = 20 if portrait else 25
        margin = np.partition(scores, 1)[1] - scores[best]
        if not portrait and size <= 10 and margin >= 10:
            limit = 27
        if scores[best] > limit or margin < 7:
            return None
        return best


def _stars(image, x: float, y: float, side: float) -> int | None:
    """Require every separated star center and dark gaps. Omit obscured strips."""
    import numpy as np

    with image.crop((round(x - side / 2), round(y - side * .10), round(x + side / 2), round(y + side * .10))) as strip:
        rgb = np.asarray(strip.resize((40, 8))).astype(np.int16)
    r, g, b = rgb[2:6].transpose(2, 0, 1)
    gold = (r > 168) & (g > 130) & (r - b > 45)
    silver = (r > 118) & (g > 146) & (b > 163) & (b - r > 13)
    for mask, centers in ((gold, (12, 20, 28)), (silver, (16, 24))):
        if all(mask[:, center-2:center+2].sum() >= 8 for center in centers) and all(
            mask[:, center+3:center+5].sum() <= 3 for center in centers[:-1]
        ):
            return len(centers)
    return None


def items_at(image, items: Templates, left: float, top: float, step: float, size: float) -> list[str]:
    """Each physical slot contributes at most once, even when several crops match."""
    found = []
    for index in range(3):
        x = left + step * index
        matches = set()
        for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, 1), (0, -1), (-1, -1), (1, 1), (1, -1), (-1, 1)):
            if name := items.match(image, x + dx, top + dy, size):
                matches.add(name)
        if not matches:
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                if name := items.match(image, x + dx, top + dy, size - 1):
                    matches.add(name)
        if len(matches) == 1:
            found.append(matches.pop())
    return found


def _carry_badge(image, x: float, top: float, side: float) -> bool:
    import numpy as np

    bounds = (x - .575 * side, top + .15 * side, x - .35 * side, top + .41 * side)
    with image.crop(tuple(round(v) for v in bounds)) as patch:
        r, g, b = np.asarray(patch).astype(np.int16).transpose(2, 0, 1)
    yellow = (r > 170) & (g > 140) & (r - b > 90)
    ink = (r < 100) & (g < 100) & (b < 100)
    return bool(.45 <= yellow.mean() <= .85 and ink.mean() >= .07)


def starred_row(image, portraits: Templates, items: Templates | None, centers: list[float],
                top: float, side: float) -> list[dict]:
    cards = []
    for slot, x in enumerate(centers):
        card = portraits.card(image, x - side / 2, top, side)
        if not card:
            continue
        if slot == 0 and _carry_badge(image, x, top, side):
            card["carry"] = True
        if stars := _stars(image, x, top, side):
            card["stars"] = stars
        cards.append((card, x))
    if len(cards) < 3 or sum("stars" in card for card, _ in cards) < 2:
        return []
    if items:
        for card, x in cards:
            if gear := items_at(image, items, x - .515 * side, top + .84 * side, .35 * side, .333 * side):
                card["equipment"] = gear
    return [card for card, _ in cards]
