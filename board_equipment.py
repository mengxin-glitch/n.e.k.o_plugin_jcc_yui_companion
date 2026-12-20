"""Check loose items against the PC equipment bar and the current catalogue."""

from __future__ import annotations

from collections import Counter

from .catalogue_entries import NameKey, equipment_recipe, normalize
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


def observed_assignment(previous: dict, snapshot: dict, equipment: dict, name_key: NameKey) -> dict | None:
    """Account for one new item using the bag and, for a craft, the same holder's component."""
    if not previous.get("round") or snapshot.get("round") != previous["round"]:
        return None
    spent = {}
    for field in ("components", "items"):
        before = Counter(map(name_key, previous.get(field, ())))
        after = Counter(map(name_key, snapshot.get(field, ())))
        if after - before:
            return None
        if before != after:
            spent[field] = before - after
    if len(spent) != 1:
        return None
    field, used = next(iter(spent.items()))
    changes = []
    for member in snapshot.get("board", ()):
        if not member.get("equipment"):
            continue
        name = name_key(member["name"])
        holders = [unit for unit in previous.get("board", ()) if name_key(unit["name"]) == name]
        if len(holders) != 1:
            return None
        old = holders[0]
        if (normalize(member.get("form", "")) != normalize(old.get("form", ""))
                or member.get("emblems") != old.get("emblems")):
            return None
        before = Counter(map(name_key, old.get("equipment", ())))
        after = Counter(map(name_key, member["equipment"]))
        if before == after:
            continue
        added = after - before
        if not (before or old.get("equipment_complete")) or added.total() != 1:
            return None
        removed = before - after
        if removed:
            # Completing a worn component replaces it in place. A missing finished
            # item or an ambiguous set of worn parts cannot explain that change.
            if field != "components" or used.total() != 1 or removed.total() != 1:
                return None
            basics = {name_key(row["name"]) for row in equipment.values()
                      if row.get("type") == BASIC and row.get("name")}
            if Counter(part for part in before.elements() if part in basics) != removed:
                return None
        changes.append((member["name"], next(iter(added)), removed))
    if len(changes) != 1:
        return None
    champion, added, worn_part = changes[0]
    candidates = [row for row in equipment.values() if row.get("type") == NORMAL and name_key(row.get("name", "")) == added]
    if len(candidates) != 1:
        return None
    item = candidates[0]
    recipe = equipment_recipe(item, equipment) if field == "components" else [item["name"]]
    if Counter(map(name_key, recipe)) != used + worn_part:
        return None
    return {"champion": champion, "item": item["name"], "field": field}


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
