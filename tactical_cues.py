"""Choose one immediate, evidence-backed move for an automatic board observation."""

from __future__ import annotations

from .lineups import lineup_advice
from .personas import Persona
from .tactical_dialogue import Decision, analysis_decision, lineup_decision
from .turn_advice import pace_advice


def tactical_decision(facts: dict, previous: dict, result: dict, persona: Persona) -> tuple[Decision, bool] | None:
    pace = pace_advice(facts, "auto")
    rules = result["rules"]
    if pace["priority"] == "ended" or rules.get("priority") == "confirm_number":
        return None
    candidates = {}
    if rules.get("priority") == "buy_upgrade" and "spend_gold" in rules:
        candidates["upgrade"] = Decision("upgrade", rules["next"], rules.get("reason", ""), rules.get("alternative", ""))
    equipment = result.get("automatic_equipment")
    if equipment:
        data, move = equipment
        rows = data.get("actions", [])
        if (not data.get("stale") and rows and move.get("priority") == "equipment_pick"
                and rows[0].get("availability") == "craft" and rows[0].get("location") == "board"):
            if decision := analysis_decision("equipment", data, move):
                candidates["craft"] = decision
    pressure = pace["priority"] in ("survive", "stabilize", "improve_board")
    if pressure:
        if (previous.get("health") == facts.get("health") and previous.get("round") == facts.get("round")
                and not candidates):
            return None
        choice = candidates.get("upgrade") or candidates.get("craft")
        if not choice:
            if rules.get("priority") in ("hold_shop_offer", "bench_upgrade", "recheck_after_upgrade"):
                topic = "upgrade" if rules["priority"] == "hold_shop_offer" else "survive"
                choice = Decision(topic, rules["next"], rules.get("reason", ""))
            else:
                choice = Decision("survive", "血量吃紧，先上最强的牌，把能用的成装给上场弈子。", pace.get("reason", ""))
    else:
        reference = result.get("official_lineups", {})
        choices = reference.get("options", [])
        if choices and not reference.get("stale"):
            fit = choices[0].get("fit", {})
            if (fit.get("carry_in_hand") and len(fit.get("matching_units", [])) >= 2
                    and (fit.get("equipped_items") or fit.get("ready_items") or fit.get("craftable_items"))):
                route = lineup_advice(reference, result["chat_names"])
                if route.get("next") and (lineup := lineup_decision(choices[0], choices)):
                    candidates["transition"] = Decision(
                        "lineup", route["next"], lineup.reason, lineup.alternative, lineup.recipient,
                        lineup.alternative_recipient, lineup.alternative_reason,
                    )
        choice = next((candidates[key] for key in persona.tactical_order if key in candidates), None)
    if not choice:
        return None
    return choice.spoken(result["chat_names"]), pressure


def tactical_cue(decision: Decision, pressure: bool) -> dict:
    # Shop evidence expires in six seconds, before the normal eight-second merge window.
    immediate = pressure or decision.topic == "upgrade"
    return {
        "type": "tactical_tip", "source": "screen", "priority": "critical" if immediate else "normal",
        "coalesce_key": "jcc-event-tactical", "summary": decision.action[:220],
    }
