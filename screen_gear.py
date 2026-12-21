"""Corroborate screen-reported units and equipped items before writing match memory."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .catalogue_entries import NameKey, champion_name_and_form, normalize
from .match_input import WORN_FIELDS


@dataclass(frozen=True)
class GearReading:
    context: tuple
    observed_at: float
    claims: dict[tuple, dict]


def _near(marker: dict, group: dict) -> bool:
    return abs(marker["x"] - group["x"]) <= 2 and abs(marker["y"] - group["y"]) <= 3


def _unique_group(name: str, markers: list[dict], groups: list[dict], name_key: NameKey) -> dict | None:
    anchors = [marker for marker in markers if name_key(marker["name"]) == name]
    if len(anchors) != 1:
        return None
    nearby = [group for group in groups if _near(anchors[0], group)]
    if len(nearby) != 1 or nearby[0].get("crowded") or sum(_near(marker, nearby[0]) for marker in markers) != 1:
        return None
    return nearby[0]


def _claims(unit: dict, name_key: NameKey) -> tuple[str, ...]:
    worn = [name_key(item) for item in unit.get("equipment", ())]
    for emblem in unit.get("emblems", ()):
        if name_key(emblem) not in worn:
            worn.append(name_key(emblem))
    return tuple(sorted(worn))


def check_wearers(snapshot: dict, screen: dict, values: dict, heroes: dict, name_key: NameKey,
                  previous: GearReading | None, context: tuple, observed_at: float) -> GearReading:
    """Use an exact-frame location or a second, independently observed unique loadout."""
    markers = screen.pop("wearers", [])
    located = {name_key(marker["name"]) for marker in markers}
    groups = values.get("worn_groups", [])
    names = [champion_name_and_form(row["name"]) for row in heroes.values() if row.get("name")]
    known = {name_key(name) for name, _ in names}
    forms = {(name_key(name), normalize(form)) for name, form in names if form}
    distinct = {name for name, _ in forms}
    counts = Counter(name_key(unit["name"]) for area in ("board", "bench") for unit in snapshot.get(area, ()))
    loadouts = Counter(_claims(unit, name_key) for unit in snapshot.get("board", ()))
    claims, uncertain = {}, []
    repeated = previous and context == previous.context and .2 <= observed_at - previous.observed_at <= 15
    # A separate summary without a verifiable holder could reintroduce rejected equipment.
    snapshot.pop("carry_items", None)
    for area in ("board", "bench"):
        if area not in snapshot:
            continue
        members = []
        for unit in snapshot[area]:
            name = name_key(unit["name"])
            form = normalize(unit.get("form", ""))
            if (known and name not in known) or (form and name in distinct and (name, form) not in forms):
                if area == "board":
                    snapshot["board_complete"] = False
                continue
            member = {k: v for k, v in unit.items() if k not in WORN_FIELDS}
            members.append(member)
            gear = _claims(unit, name_key)
            identity = (area, name, form)
            if not gear:
                if (area == "board" and counts[name] == 1 and snapshot.get("round") and not (unit.keys() & set(WORN_FIELDS))
                        and (group := _unique_group(name, markers, groups, name_key))):
                    claims[identity] = group
                    prior = previous.claims.get(identity) if repeated else None
                    if prior and _near(prior, group) and _claims(prior, name_key) == _claims(group, name_key):
                        member["equipment"] = group["equipment"].copy()
                    else:
                        uncertain.append(unit["name"])
                continue
            if counts[name] != 1 or area != "board" or not groups:
                uncertain.append(unit["name"])
                continue
            group = _unique_group(name, markers, groups, name_key)
            if group is not None:
                if _claims(group, name_key) != gear:
                    uncertain.append(unit["name"])
                    continue
                if snapshot.get("round"):
                    claims[identity] = group
            else:
                # A marker for another unit doesn't disqualify this one. Never
                # override a conflicting position or borrow a marked health bar.
                if name in located or loadouts[gear] != 1 or not snapshot.get("round"):
                    uncertain.append(unit["name"])
                    continue
                matches = [row for row in groups if _claims(row, name_key) == gear]
                if (len(matches) != 1 or matches[0].get("crowded")
                        or any(_near(marker, matches[0]) for marker in markers)):
                    uncertain.append(unit["name"])
                    continue
                candidate = matches[0]
                claims[identity] = candidate
                prior = previous.claims.get(identity) if repeated else None
                if not prior or not _near(prior, candidate) or _claims(prior, name_key) != gear:
                    uncertain.append(unit["name"])
                    continue
            member["equipment"] = list(unit.get("equipment", ()))
            if "emblems" in unit:
                member["emblems"] = unit["emblems"]
            if unit.get("equipment_complete") and len(gear) == 3:
                member["equipment_complete"] = True
        if snapshot[area] and not members:
            snapshot.pop(area)
            if area == "board":
                snapshot.pop("board_complete", None)
        else:
            snapshot[area] = tuple(members)
    if known:
        for field in ("units", "pairs"):
            if field in snapshot:
                snapshot[field] = tuple(name for name in snapshot[field]
                                        if name_key(champion_name_and_form(name)[0]) in known)
    if uncertain:
        screen["unverified_wearers"] = list(dict.fromkeys(uncertain))
    return GearReading(context, observed_at, claims)
