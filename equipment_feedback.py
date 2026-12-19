"""Resolve a single, player-reported equipment move against the current match."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .board_equipment import SCREEN_INVENTORY_TTL
from .equipment_rules import apply_craft
from .knowledge import normalize
from .match_state import FACT_TTL


@dataclass(frozen=True)
class Assignment:
    update: dict
    field: str
    remaining: tuple[str, ...]


def assignment(facts: dict, choice: dict, name_key) -> Assignment | None:
    if (not facts.get("round") or facts.get("health") == 0 or choice.get("location") != "board"
            or not choice.get("wearable") or choice.get("preview_required")):
        return None
    form = normalize(choice.get("form", ""))
    matches = [
        unit for unit in facts.get("board", ())
        if name_key(unit["name"]) == name_key(choice["champion"])
        and (not form or not unit.get("form") or normalize(unit["form"]) == form)
    ]
    if len(matches) != 1:
        return None
    unit = matches[0]
    if not unit.get("equipment_complete") and not unit.get("equipment"):
        return None
    worn = list(unit.get("equipment", ()))
    crafting = choice.get("availability") == "craft"
    field = "components" if crafting else "items"
    needed = list(choice.get("components_used", ())) if crafting else [choice["item"]]
    if not needed or choice.get("availability") not in ("craft", "ready"):
        return None
    remaining = list(facts.get(field, ()))
    for part in needed:
        index = next((i for i, name in enumerate(remaining) if name_key(name) == name_key(part)), None)
        if index is None:
            return None
        remaining.pop(index)
    if crafting:
        on_unit = choice.get("equipped_component")
        if on_unit and sum(name_key(piece) == name_key(on_unit) for piece in worn) != 1:
            return None
        if Counter(needed + ([on_unit] if on_unit else [])) != Counter(choice.get("recipe", ())):
            return None
        apply_craft(choice, worn, Counter(needed), name_key)
    else:
        worn.append(choice["item"])
    update = {"name": unit["name"], "location": "board", "equipment": worn}
    if unit.get("equipment_complete"):
        update["equipment_complete"] = True
    for key in ("form", "emblems"):
        if unit.get(key):
            update[key] = unit[key]
    return Assignment(update, field, tuple(remaining))


def can_report(session, now: float) -> bool:
    if session.match_needs_confirmation or session.match_outcome or session.match.inventory_disputed:
        return False
    if session.pending_look and now < session.pending_look.expires_at:
        return False
    observation = session.screen_observation
    if observation and (observation.local_read_blocked or not observation.screen
                        or observation.screen["view"] != "own_board"):
        return False
    if session.local_board and session.local_board.non_match_frame(now):
        return False
    return True


def shared_part(result: dict, move: Assignment, name_key) -> dict | None:
    if move.field != "components":
        return None
    left = Counter(map(name_key, move.remaining))
    for choice in result.get("comparisons", ()):
        if (choice["item"] == result["actions"][0]["item"] or choice.get("availability") != "craft"
                or not choice.get("wearable")):
            continue
        used = choice["components_used"]
        missing = Counter(map(name_key, used)) - left
        if missing:
            return {"part": next(name for name in used if name_key(name) in missing), "item": choice["item"]}
    return None


def panel_equipment(session, result, facts, provenance, token, now, wall_now):
    """Project existing evidence into the panel without extending any input's lifetime."""
    if not result or result.get("stale") or result.get("status", "ok") != "ok":
        return result
    inventory = {key: facts[key] for key in ("items", "components") if key in facts}
    data = {**result, **inventory}
    observation = session.screen_observation
    if (observation and observation.screen and observation.match_round == facts.get("round")
            and 0 <= now - observation.observed_at < SCREEN_INVENTORY_TTL
            and (change := observation.screen.get("gear_change"))
            and provenance.get(change["field"], {}).get("source") == "screen"
            and session.match.name_key(change["champion"]) == session.match.name_key(result.get("request", {}).get("champion", ""))):
        data["observed_item"] = change["item"]
    if token and result.get("actions") and can_report(session, now):
        move = assignment(facts, result["actions"][0], session.match.name_key)
        if move:
            data["confirm_token"] = token
            data["remaining"] = list(move.remaining)
            data["conflict"] = shared_part(result, move, session.match.name_key)
            if not move.update.get("equipment_complete"):
                data["confirm_worn"] = move.update["equipment"]
    lives = []
    for key in inventory:
        ttl = SCREEN_INVENTORY_TTL if provenance[key]["source"] == "screen" else FACT_TTL[key]
        lives.append(ttl - provenance[key]["age_seconds"] - 1)
    if result.get("actions"):
        for key in ("board", "round"):
            if key in provenance:
                lives.append(FACT_TTL[key] - provenance[key]["age_seconds"] - 1)
    if lives:
        data["until_ms"] = int((wall_now + max(0, min(lives))) * 1000)
    return data
