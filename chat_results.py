"""Keep the full reference records in the panel and send focused evidence to chat."""

from __future__ import annotations

import json

from .prompts import COACH_GUIDE, LIVE_COACH_GUIDE


def _lineups(reference: dict) -> dict:
    summary = {key: value for key, value in reference.items() if key != "answer_guide"}
    if not reference.get("options"):
        return summary
    fields = ("lineup_id", "name", "units", "carries", "fit", "reference_url", "leveling", "positioning")
    summary["options"] = [
        {key: row[key] for key in fields if key in row} for row in reference["options"]
    ]
    return summary


def _traits(reference: dict) -> dict:
    summary = {key: value for key, value in reference.items() if key != "answer_guide"}
    if not reference.get("traits"):
        return summary
    fields = ("name", "count", "count_basis", "possible_count", "active_tier", "possible_active_tier",
              "next_tier", "missing")
    summary["traits"] = [
        {key: row[key] for key in fields if row.get(key) is not None} for row in reference["traits"]
    ]
    return summary


def chat_result(result: dict, *, focus: str = "") -> dict:
    answer = result.copy()
    if "official_lineups" in answer:
        answer["official_lineups"] = _lineups(answer["official_lineups"])
    if "official_synergies" in answer and focus == "lineup":
        answer["official_synergies"] = _traits(answer["official_synergies"])
    if focus and "answer_guide" in answer:
        answer["answer_guide"] = answer["answer_guide"].replace(COACH_GUIDE, LIVE_COACH_GUIDE)
    if aliases := answer.get("chat_names"):
        del answer["chat_names"]
        text = json.dumps(answer, ensure_ascii=False, default=str)
        answer["chat_names"] = {name: alias for name, alias in aliases.items() if name in text}
    return answer
