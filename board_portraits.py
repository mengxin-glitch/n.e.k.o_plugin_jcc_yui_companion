"""Identify portrait cards on the PC client’s lineup page and the items below each card."""

from __future__ import annotations

import io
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

    @classmethod
    def select(cls, rows: dict, signatures: dict[str, bytes]) -> Templates | None:
        import numpy as np

        by_url = {}
        for row in rows.values():
            url = row.get("picture")
            name = row.get("name")
            if url in signatures and isinstance(name, str) and name and row.get("type") != "-1":
                by_url.setdefault(url, set()).add(name)
        pairs = [(next(iter(names)), signatures[url]) for url, names in by_url.items() if len(names) == 1]
        if len(pairs) < 2:
            return None
        data = np.frombuffer(b"".join(tile for _, tile in pairs), np.uint8).reshape(-1, GRID, GRID, 3)
        return cls(tuple(name for name, _ in pairs), data.astype(np.int16))

    def match(self, image, left: float, top: float, side: float, *, portrait=False) -> str | None:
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
        return self.names[best]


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


def lineup_cards(image, portraits: Templates | None, items: Templates | None) -> list[dict]:
    """Read only the starred summary strip on a single lineup's detail page."""
    if not portraits or image.height < 500 or not 1.70 <= image.width / image.height <= 1.87:
        return []
    h = image.height
    side, top = h * .0576, h * .2107
    cards = []
    for slot in range(13):
        # A wider gap follows the designated carry. Subsequent cards share a pitch.
        x = h * (.0738 if slot == 0 else .1547 + .069 * (slot - 1))
        name = portraits.match(image, x - side / 2, top, side, portrait=True)
        if not name:
            continue
        card = {"name": name}
        if stars := _stars(image, x, top, side):
            card["stars"] = stars
        if items and (gear := items_at(image, items, x - .515 * side, top + .84 * side, .35 * side, .333 * side)):
            card["equipment"] = gear
        cards.append(card)
    if len(cards) < 3 or sum("stars" in card for card in cards) < 2:
        return []
    return cards
