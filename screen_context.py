"""Validate screenshot perspective and decide which facts can enter match memory."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, TypeGuard

from .catalogue import clean
from .catalogue_entries import NameKey, canonical_name, normalize
from .synergies import MEMBER_LIMITS, MEMBER_SCHEMA, clean_members

if TYPE_CHECKING:
    from .companion import ScreenObservation

SCREEN_OBSERVATION_SECONDS = 55
SCREEN_VIEWS = ("own_board", "own_combat", "opponent_board", "own_augment_panel", "own_result", "lobby", "reference", "unknown")
SCREEN_CONTEXT_SCHEMA = {
    "type": "object",
    "properties": {
        "view": {
            "type": "string",
            "enum": list(SCREEN_VIEWS),
            "description": (
                "own_board 为自己的备战棋盘，own_combat 为有玩家参战的这场战斗，包括客场。"
                "在侦察其他玩家时填 opponent_board。自己的强化三选一填 own_augment_panel。"
                "本人整局结算页用 own_result。游戏大厅、组队房间和匹配等待页填 lobby。阵容攻略或战绩回顾填 reference。归属看不清填 unknown。"
            ),
        },
        "evidence": {
            "type": "string", "maxLength": 120,
            "description": "填写能核对的归属线索，例如玩家明确说正在看谁，或可辨认的棋盘归属标识。棋盘或战斗视角必填。",
        },
        "result_owner": {
            "type": "string", "enum": ["personal_summary", "marked_self_row"],
            "description": "仅用于 own_result。本人整局结算摘要填 personal_summary，榜单中明确标为自己的行填 marked_self_row。",
        },
        "placement_text": {
            "type": "string", "maxLength": 24,
            "description": "仅用于 own_result，照抄本人整局最终名次的原文。看不清时省略。",
        },
        "wearers": {
            "type": "array", "maxItems": MEMBER_LIMITS["board"],
            "description": "仅我方备战画面。已认出弈子的名字和血条中心，含无装备者。x、y 分别为从左、从上算的百分数，位置不明就省略。",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["name", "x", "y"],
                "properties": {
                    "name": MEMBER_SCHEMA["properties"]["name"],
                    "x": {"type": "integer", "minimum": 0, "maximum": 100},
                    "y": {"type": "integer", "minimum": 0, "maximum": 100},
                },
            },
        },
        "own_units": {
            "type": "array", "items": MEMBER_SCHEMA, "maxItems": MEMBER_LIMITS["board"],
            "description": "own_combat 时，填写这张图中确定属于玩家的战斗棋子。同图追问可以补报新确认的棋子。",
        },
        "opponent_units": {
            "type": "array", "items": MEMBER_SCHEMA, "maxItems": MEMBER_LIMITS["board"],
            "description": "own_combat 或 opponent_board 时，填写这张图中确定属于对手的棋子。同图追问可以补报新确认的棋子。",
        },
    },
    "required": ["view"],
    "additionalProperties": False,
}
SCREEN_FACT_FIELDS = {
    "own_board": {
        "round", "health", "gold", "level", "open_slots", "board", "board_complete", "bench", "shop",
        "units", "pairs", "components", "items", "carry_items", "targets", "chase", "win_streak", "loss_streak",
    },
    "own_combat": {"round", "health", "gold", "level", "win_streak", "loss_streak"},
    "own_augment_panel": {"round", "augment_options", "augment_offer_rarity", "opening_encounter"},
}


def clean_screen_context(value: object) -> dict:
    if not isinstance(value, dict):
        return {"view": "unknown"}
    view = value.get("view")
    if view not in SCREEN_VIEWS:
        return {"view": "unknown"}
    evidence = value.get("evidence")
    if view in ("own_board", "own_combat", "opponent_board", "own_result") and (
        not isinstance(evidence, str) or not normalize(clean(evidence)[:120])
    ):
        return {"view": "unknown"}
    if view == "own_result":
        owner = value.get("result_owner")
        placement = value.get("placement_text")
        if (owner not in ("personal_summary", "marked_self_row") or value.get("own_units")
                or value.get("opponent_units") or not isinstance(placement, str) or len(placement) > 24):
            return {"view": "unknown"}
        label = re.sub(r"\s+", "", unicodedata.normalize("NFKC", placement)).casefold()
        if label not in ("第1名", "第一名", "第1位", "第一位", "#1", "1st", "no.1"):
            return {"view": "unknown"}
        return {"view": view, "placement": 1}
    own_units = clean_members(value.get("own_units"), MEMBER_LIMITS["board"])
    opponent_units = clean_members(value.get("opponent_units"), MEMBER_LIMITS["board"])
    if (view == "own_board" and opponent_units) or (view == "opponent_board" and own_units):
        return {"view": "unknown"}
    context = {"view": view}
    if view == "own_board" and isinstance(value.get("wearers"), list):
        context["wearers"] = [
            {"name": clean(row["name"])[:36], "x": row["x"], "y": row["y"]}
            for row in value["wearers"][:MEMBER_LIMITS["board"]]
            if isinstance(row, dict) and isinstance(row.get("name"), str) and normalize(row["name"][:36])
            and all(type(row.get(axis)) is int and 0 <= row[axis] <= 100 for axis in ("x", "y"))
        ]
    if view == "own_combat":
        context["own_units"] = list(own_units)
    if view in ("own_combat", "opponent_board"):
        context["opponent_units"] = list(opponent_units)
    return context


def extend_screen_context(previous: dict, incoming: dict, *, name_key: NameKey) -> dict:
    """Add observations from the same perspective without changing the match snapshot."""
    if incoming["view"] != previous["view"]:
        return previous
    combined = previous.copy()
    for side in ("own_units", "opponent_units"):
        if not incoming.get(side):
            continue
        members = list(previous[side])
        unmatched = list(range(len(members)))
        for unit in sorted(incoming[side], key=len, reverse=True):
            name = name_key(unit["name"])
            form = normalize(unit.get("form", ""))
            stars = unit.get("stars")
            compatible = [
                index for index in unmatched
                if name_key(members[index]["name"]) == name
                and (not form or "form" not in members[index] or normalize(members[index]["form"]) == form)
                and (stars is None or "stars" not in members[index] or members[index]["stars"] == stars)
            ]
            if compatible:
                index = max(compatible, key=lambda match: sum(
                    members[match].get(key) == unit[key] for key in unit if key != "name"
                ))
                members[index] = {**unit, **members[index]}
                unmatched.remove(index)
            elif len(members) < MEMBER_LIMITS["board"]:
                members.append(unit)
        combined[side] = members
    return combined


def _matches_visible_board(board: list[dict], visible: tuple[dict, ...], name_key: NameKey) -> bool:
    remaining = list(board)
    # Match the units with more visible details before name-only matches.
    for seen in sorted(visible, key=len, reverse=True):
        name = name_key(seen["name"])
        for index, remembered in enumerate(remaining):
            if name_key(remembered["name"]) == name and all(
                remembered.get(key) == value for key, value in seen.items() if key != "name"
            ):
                remaining.pop(index)
                break
        else:
            return False
    return True


def is_current_observation(
    observation: ScreenObservation | None, observation_id: str, now: float,
) -> TypeGuard[ScreenObservation]:
    return (
        observation is not None and observation.token == observation_id
        and now - observation.observed_at <= SCREEN_OBSERVATION_SECONDS
    )


def clarification_rules(screen: dict, focus: str, *, requested: bool) -> dict | None:
    view = screen["view"]
    sides_unclear = view == "own_combat" and focus == "position" and not (
        screen["own_units"] or screen["opponent_units"]
    )
    if view != "unknown" and not sides_unclear:
        return None
    if not requested:
        return {"priority": "screen_unidentified", "next": "这张图只回应能确认的画面变化。"}
    question = (
        "画面里哪几只弈子是你这边的？" if sides_unclear
        else "你现在看的是自己的棋盘，还是其他玩家的棋盘？"
    )
    return {"priority": "clarify", "question": question}


def screen_facts(screen: dict, snapshot: dict, remembered: dict, *, name_key: NameKey = canonical_name) -> tuple[dict, bool]:
    """Filter the new facts and annotate the screen when the last full board still applies."""
    view = screen["view"]
    allowed = SCREEN_FACT_FIELDS.get(view, ())
    snapshot = {key: value for key, value in snapshot.items() if key in allowed}
    if "chase" in snapshot:
        chase = {key: value for key, value in snapshot.pop("chase").items() if key in ("champion", "own", "opponents")}
        if "champion" in chase:
            snapshot["chase"] = chase
    if view != "own_board" or "board" not in snapshot:
        return snapshot, False
    screen["visible_board"] = list(snapshot["board"])
    if snapshot["board_complete"]:
        return snapshot, False
    preserve_board = (
        bool(remembered.get("board_complete"))
        and "board" in remembered
        and snapshot.get("round", remembered.get("round")) == remembered.get("round")
        and all(snapshot[key] == remembered[key] for key in ("level", "open_slots")
                if key in snapshot and key in remembered)
        and _matches_visible_board(remembered["board"], snapshot["board"], name_key)
    )
    if preserve_board:
        screen["board_basis"] = "last_confirmed"
    return snapshot, preserve_board
