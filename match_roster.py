"""Project the player's recorded units into chat facts and local panel cards."""

from __future__ import annotations

from collections import defaultdict

from .board_equipment import SCREEN_INVENTORY_TTL
from .catalogue_entries import champion_name_and_form, name_key_for, normalize, reported_champion
from .match_state import FACT_TTL
from .pool import catalogue_roster
from .reference_pack import ReferencePack
from .synergies import MEMBER_LIMITS


def recorded_roster(facts: dict, provenance: dict) -> dict:
    roster = {}
    for location in MEMBER_LIMITS:
        if not facts.get(location):
            continue
        updates = provenance[location].get("player_updates", [])
        roster[location] = {
            "members": facts[location], "age_seconds": provenance[location]["age_seconds"],
            "complete": location == "board" and facts.get("board_complete") is True,
            **({"player_updates": updates} if updates else {}),
            **({"screen_age": provenance[location].get("screen_age", provenance[location]["age_seconds"])}
               if provenance[location]["source"] == "screen" else {}),
        }
    return roster


def equipment_icons(catalogue, names: set[str]) -> dict[str, str]:
    pack = catalogue.pack
    if not isinstance(pack, ReferencePack) or not catalogue.pack_compatible():
        return {}
    name_key = name_key_for(pack.season)
    rows = catalogue.cached_rows("equipurl") or pack.tables["equipurl"]
    urls = {name_key(row["name"]): url for row in rows.values()
            if row.get("name") and (url := pack.images.get(row.get("picture")))}
    return {name: url for name in names if (url := urls.get(name_key(name)))}


def _image_indexes(catalogue, *, guide=False):
    pack = catalogue.pack
    if not isinstance(pack, ReferencePack) or not catalogue.pack_compatible():
        return {}, {}, normalize
    name_key = name_key_for(pack.season)
    portraits = defaultdict(set)
    items = {}
    heroes = catalogue.cached_rows("herourl") or pack.tables["herourl"]
    entries = heroes if guide else catalogue_roster(heroes)
    for row_id, row in entries.items():
        name, form = champion_name_and_form(row.get("name"))
        # Include missing URLs in the ambiguity check. A missing portrait
        # for one form must never make another form stand in for it.
        url = pack.images.get(row.get("picture"))
        # Guide candidates come exclusively from tiles present in this pack.
        if guide and row.get("picture") not in pack.signatures:
            continue
        if guide:
            portraits[name_key(name), normalize(form), row_id].add(url)
        portraits[name_key(name), ""].add(url)
        if form:
            portraits[name_key(name), normalize(form)].add(url)
    equipment = catalogue.cached_rows("equipurl") or pack.tables["equipurl"]
    for row in equipment.values():
        if row.get("name") and (url := pack.images.get(row.get("picture"))):
            items[name_key(row["name"])] = {"name": row["name"], "url": url}
    return {key: next(iter(urls)) for key, urls in portraits.items() if len(urls) == 1}, items, name_key


def roster_cards(roster: dict, catalogue, wall_now: float, *, guide_deadline: int | None = None,
                 shop_plan: dict | None = None) -> dict:
    if not roster and not shop_plan:
        return {}
    portraits, items, name_key = _image_indexes(catalogue, guide=guide_deadline is not None)
    if shop_plan:
        for row in (*shop_plan["buys"], *shop_plan["deferred"]):
            if picture := portraits.get((name_key(row["name"]), normalize(row["form"]))):
                row["portrait_url"] = picture
    result = {}
    for location, group in roster.items():
        members = []
        updates = {row["index"]: row["ages"] for row in group.get("player_updates", ())}
        for index, member in enumerate(group["members"]):
            identity = reported_champion(member["name"], member.get("form", ""))
            if not identity:
                continue
            name, form = identity
            unit = {**member, "name": name}
            if index in updates:
                fields = [field for field in updates[index] if field in member]
                if fields:
                    unit["confirmed_fields"] = fields
            if form:
                unit["form"] = form
            key = (name_key(name), normalize(form))
            if variant := unit.pop("portrait_id", None):
                key = (*key, variant)
            if portrait := portraits.get(key):
                unit["portrait_url"] = portrait
            worn = list(member.get("equipment", ()))
            known = {name_key(item) for item in worn}
            worn.extend(emblem for emblem in member.get("emblems", ()) if name_key(emblem) not in known)
            unit["items"] = [items.get(name_key(item), {"name": item, "url": None}) for item in worn[:3]]
            members.append(unit)
        # Integer ages round down. Hide early when the client cannot poll
        # rather than extending a 55-second record by one more second.
        remaining = max(0, FACT_TTL.get(location, SCREEN_INVENTORY_TTL) - group["age_seconds"] - 1)
        until = guide_deadline if guide_deadline is not None else int((wall_now + remaining) * 1000)
        result[location] = {**group, "members": members, "until_ms": until}
        if "screen_age" in group:
            gear_life = max(0, SCREEN_INVENTORY_TTL - group["screen_age"] - 1)
            result[location]["gear_until_ms"] = int((wall_now + gear_life) * 1000)
    return result


def guide_cards(reading: dict, catalogue, deadline: int) -> dict:
    groups = {"guide": {"members": reading.get("guide_units", []), "age_seconds": reading["age"], "complete": False}}
    for option in reading.get("guide_options", ()):
        groups[option["row"]] = {**groups["guide"], **option}
    cards = roster_cards(groups, catalogue, 0, guide_deadline=deadline)
    guide = cards.pop("guide")
    if cards:
        guide["options"] = list(cards.values())
    if steps := reading.get("guide_steps"):
        guide["steps"] = steps
    return guide


def local_lineups(entries: list[dict], catalogue) -> list[dict]:
    """Use the packaged file only for the exact image URL of this guide."""
    pack = catalogue.pack
    if not isinstance(pack, ReferencePack) or not catalogue.pack_compatible():
        return entries
    localized = []
    for entry in entries:
        board = []
        for unit in entry.get("board", ()):
            member = dict(unit)
            if url := member.get("portrait_url"):
                member["portrait_url"] = pack.images.get(url, url)
            if unit.get("item_icons"):
                member["item_icons"] = [
                    {**icon, "url": pack.images.get(icon["url"], icon["url"])} for icon in unit["item_icons"]
                ]
            board.append(member)
        localized.append({**entry, "board": board} if board else entry)
    return localized
