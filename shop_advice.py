"""Bind spoken shop advice to the same short-lived evidence as the panel."""

from __future__ import annotations

from .catalogue_entries import name_key_for
from .shop_plan import lineup_holdings, purchase_plan
from .tactical_dialogue import Decision


def current_shop(session, now: float, facts: dict, provenance: dict) -> bool:
    if not facts.get("shop") or session.match_needs_confirmation or session.match_outcome:
        return False
    observation = session.screen_observation
    window = session.match.shop_window()
    if not window or now >= window[1]:
        return False
    at = window[0]
    if session.pending_look and now < session.pending_look.expires_at:
        return False
    reader = session.local_board
    if reader and reader.reading and reader.reading.observed_at > at:
        return False
    if observation and observation.observed_at > at:
        return False
    if provenance["shop"]["source"] == "player":
        return True
    return bool(observation and observation.observed_at == at and observation.screen
                and observation.screen["view"] == "own_board" and observation.match_round == session.match.current_round)


def verified_balance(session, facts: dict, provenance: dict) -> bool:
    if not session.match.shop_gold_current():
        return False
    if provenance.get("gold", {}).get("source") == "player":
        return True
    reader = session.local_board
    reading = reader.reading if reader else None
    window = session.match.shop_window()
    if reading and window and reading.observed_at == window[0]:
        return reading.values.get("gold", facts.get("gold")) == facts.get("gold")
    return True


def _shop_row(cards) -> str:
    return Decision("shop", "row").token((cards,))


def shopping_context(session, catalogue, now: float, facts: dict, provenance: dict, *, example=False) -> dict:
    if not example and (session.match_needs_confirmation or session.match_outcome or facts.get("health") == 0):
        return {}
    target = session.shop_target() if not example and session.shop_target else None
    target_id = target and target.get("lineup_id")
    name_key = name_key_for(catalogue.cached_season())
    result = {"target_progress": lineup_holdings(target, facts, name_key)} if target else {}
    record = None if example else session.match.review.shop_feedback(facts.get("round"))
    if record and record["target"] == target_id:
        token = Decision("shop", "report").token((session.match_generation, facts["round"], record, facts.get("gold")))
        result["shop_feedback"] = {"token": token, **{key: record[key] for key in ("round", "status", "picks", "outcome")}}
        if facts.get("shop") and record["round"] == facts["round"] and record["row"] == _shop_row(facts["shop"]):
            return result
    if not example and (session.match.number_conflicts() or not current_shop(session, now, facts, provenance)):
        return result
    if not facts.get("shop"):
        return result
    if not example and not verified_balance(session, facts, provenance):
        facts = {key: value for key, value in facts.items() if key != "gold"}
    heroes = catalogue.cached_rows("herourl")
    plan = purchase_plan(
        facts,
        target,
        heroes if isinstance(heroes, dict) else {},
        name_key,
        progress=result.get("target_progress"),
        stabilize=result.get("shop_feedback", {}).get("outcome") == "still_losing",
    )
    if plan:
        result["shop_plan"] = plan
        if not example and facts.get("round") and plan["buys"]:
            # Hash the shared plan before the panel attaches artwork and wall-clock deadlines.
            result["shop_token"] = Decision("shop", "buy").token((
                session.match_generation, facts["round"], session.match.shop_window()[0], target_id, plan,
                result.get("shop_feedback", {}).get("token"),
            ))
    return result


def report_shop(session, catalogue, now: float, token: str, status: str, gold: int | None) -> str:
    """Validate and commit a single report while the caller holds the match lock."""
    match = session.match
    facts, provenance = match.view(now)
    context = shopping_context(session, catalogue, now, facts, provenance)
    feedback = context.get("shop_feedback")
    action = status in ("bought", "skipped")
    if action and token and token == context.get("shop_token"):
        target = session.shop_target() if session.shop_target else None
        record = {
            "round": facts["round"], "target": target and target.get("lineup_id"),
            "row": _shop_row(facts["shop"]), "status": status, "outcome": "",
            "picks": [{key: row[key] for key in ("name", "form", "count")} for row in context["shop_plan"]["buys"]],
        }
        if status == "bought":
            match.bought_shop(record["picks"], now)
    elif feedback and token == feedback["token"]:
        record = match.review.shop_feedback(facts["round"]).copy()
        if action:
            if status == record["status"]:
                return "updated"
            if (status == "bought" and record["round"] == facts["round"] and record["row"]
                    and (not facts.get("shop") or record["row"] == _shop_row(facts["shop"]))):
                match.bought_shop(record["picks"], now)
            record["status"] = status
        elif status in ("stabilized", "still_losing", "pending"):
            record["outcome"] = "" if status == "pending" else status
        elif status == "balance" and type(gold) is int and 0 <= gold <= 999:
            match.update({"gold": gold}, "player", now)
        else:
            return "invalid"
    else:
        return "updated"
    session.match_revision += 1
    record["revision"] = session.match_revision
    match.review.update(record["round"], {"shop_feedback": record})
    return "ok"


def target_rules(progress: dict | None) -> dict:
    if not progress:
        return {"priority": "clarify", "question": "这局准备玩哪套？可以先在阵容页选为目标。"}
    if not progress["has_records"]:
        return {"priority": "clarify", "question": f"目标是{progress['name']}。你场上和备战席都有哪些牌？"}
    parts = [title + "、".join(progress[key]) for key, title in (
        ("board", "场上有"), ("bench", "备战席有"), ("reported", "另已确认"), ("pending", "还没核对到"),
    ) if progress[key]]
    if progress["gaps"]:
        gaps = [f"{item['name']}到{item['stars']}星差{item['count']}张" for item in progress["gaps"]]
        parts.append("按已记录持牌，" + "、".join(gaps))
    return {"priority": "target_progress", "next": f"{progress['name']}，" + "。".join(parts) + "。"}


def _label(row: dict) -> str:
    return " ".join(filter(None, (row["form"], row["name"])))


def _defer_text(row: dict, floor: int) -> str:
    name = _label(row)
    return {
        "budget": f"要留 {floor} 金，再拿{name}还差 {row.get('short')} 金。",
        "space": f"备战席空格不够，先放过{name}。",
        "price": f"{name}的实际买价还要核对。",
        "pressure": f"先保血，{name}暂时不能直接升星。",
        "form": f"先看清{name}是哪种形态。",
        "held": f"已记到{name}，暂时没核实到能升星。",
        "unverified": f"{name}还要核对当季弈子名单。",
        "other": f"{name}暂时没对上目标阵容或已确认的升星机会。",
    }.get(row["reason"], "")


def shop_rules(plan: dict | None, feedback: dict | None = None) -> dict:
    if not plan and feedback:
        picks = "、".join(f"{_label(pick)} ×{pick['count']}" for pick in feedback["picks"])
        action = "买了" if feedback["status"] == "bought" else "跳过了"
        follow = {"still_losing": "还在掉血，下一排先找能直接升星的牌。",
                  "stabilized": "稳住了，下一排按留钱线找升星和缺的阵容牌。"}.get(
                      feedback["outcome"], "这轮打完稳住了吗？")
        return {"priority": "shop_feedback", "next": f"{feedback['round']} 你{action}{picks}。{follow}"}
    if not plan:
        return {"priority": "clarify", "question": "能再看一眼你这轮的商店，或者告诉我现在有哪些牌吗？"}
    if plan["gold"] is None:
        return {"priority": "clarify", "question": "你现在手里还剩多少金？"}
    buys, floor = plan["buys"], plan["floor"]
    deferred = plan["deferred"]
    reason = _defer_text(deferred[0], floor) if deferred else ""
    if feedback and feedback["outcome"] == "still_losing" and any(row["reason"] == "pressure" for row in deferred):
        reason = f"你说 {feedback['round']} 还在掉血，先不花钱补一星牌。" + reason
    if not buys:
        if deferred and deferred[0]["reason"] == "price":
            return {"priority": "clarify", "question": f"商店的{_label(deferred[0])}现在每张多少金？"}
        if deferred and deferred[0]["reason"] == "budget":
            reason += "可以先锁住这排，等金币够了再看。"
        return {"priority": "hold_shop_offer", "next": reason or "先留钱，再核对这排牌。",
                "reason": f"这轮有 {plan['gold']} 金，留钱线是 {floor} 金。"}
    picks = []
    for row in buys:
        label = _label(row)
        prices = "、".join(f"{amount} 金" for amount in row["prices"])
        if row["available"] > 1:
            label += f"（{prices}）"
        if row["stars"] > 1:
            picks.append(f"买 {row['count']} 张{label}合 {row['stars']} 星")
        else:
            picks.append(f"{label}还没拿到的话补一张")
    slots = plan["check_slots"]
    prefix = f"备战席有 {slots} 个空格的话，" if slots else ""
    action = prefix + "，".join(picks) + f"。共花 {plan['spend']} 金，剩 {plan['remaining']} 金。"
    first = buys[0]
    if first["stars"] > 1:
        why = "优先给场上弈子升星。" if first["on_board"] else "这排有能直接凑齐升星的牌。"
    else:
        why = "优先补目标阵容里的主力。" if first["carry"] else "按目标阵容补还没核对到的牌。"
    return {"priority": "buy_upgrade" if first["stars"] > 1 else "shop_plan", "next": action,
            "reason": why + reason, "spend_gold": plan["spend"], "stop_gold": floor,
            "champion": first["name"], "copies_to_buy": first["count"], "upgrade_stars": first["stars"],
            "recheck": "买过、刷新或换回合后重新核对。"}


def shop_decision(rules: dict) -> Decision | None:
    if rules.get("next") and rules["priority"] != "shop_feedback":
        return Decision("shop", rules["next"], rules.get("reason", ""))
    return None
