"""Check loose items against the PC equipment bar and the current catalogue."""

from __future__ import annotations

from collections import Counter

from .catalogue_entries import NameKey, equipment_recipe
from .equipment_rules import BASIC, NORMAL

SCREEN_INVENTORY_TTL = 6.0


def verified_inventory(snapshot: dict, slots: list[str], equipment: dict, name_key: NameKey) -> bool:
    """Require a matching type and a separate visible slot for each claimed copy."""
    if not slots:
        return False
    kinds = {name_key(row["name"]): row["type"] for row in equipment.values()
             if row.get("name") and row.get("type") in (BASIC, NORMAL)}
    remaining = Counter(map(name_key, slots))
    for field, kind in (("components", BASIC), ("items", NORMAL)):
        for name in snapshot.get(field, ()):
            key = name_key(name)
            if kinds.get(key) != kind or remaining[key] <= 0:
                return False
            remaining[key] -= 1
    return remaining.total() == 0


def possible_recipes(slots: list[str], equipment: dict) -> list[dict]:
    """Each option is an alternative using only the indicated component slots."""
    parts = {row.get("name") for row in equipment.values() if row.get("type") == BASIC}
    available = Counter(name for name in slots if name in parts)
    if available.total() < 2:
        return []
    options = []
    for row in equipment.values():
        if row.get("type") != NORMAL or not row.get("name"):
            continue
        recipe = equipment_recipe(row, equipment)
        if recipe and Counter(recipe) <= available:
            options.append({"item": row["name"], "recipe": recipe})
    return options[:6]
