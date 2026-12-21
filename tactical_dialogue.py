"""Short, evidence-bound explanations shared by the coach, chat tools and panel."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Callable

from .equipment_rules import worn_component_move
from .season_rules import spoken_advice

FOLLOW_UP_SECONDS = 90
FOLLOW_UPS = ("why", "alternative", "recipient", "repeat")
EXPLAIN_TOPICS = ("lineup", "equipment", "craft", "loadout", "strength", "matchup", "augments")


@dataclass(frozen=True)
class Decision:
    topic: str
    action: str
    reason: str = ""
    alternative: str = ""
    recipient: str = ""
    alternative_recipient: str = ""
    alternative_reason: str = ""

    def spoken(self, names: dict) -> Decision:
        def convert(text: str) -> str:
            return spoken_advice({"next": text}, names)["next"][:240]

        return Decision(self.topic, convert(self.action), convert(self.reason), convert(self.alternative),
                        convert(self.recipient), convert(self.alternative_recipient), convert(self.alternative_reason))

    def alternate(self) -> Decision:
        return Decision(self.topic, self.alternative, self.alternative_reason, self.action,
                        self.alternative_recipient, self.recipient, self.reason)

    def token(self, context: tuple) -> str:
        payload = json.dumps([context, asdict(self)], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:24]

    def answer(self, intent: str) -> dict:
        text = {"why": self.reason, "alternative": self.alternative,
                "recipient": self.recipient, "repeat": self.action}.get(intent)
        if not text:
            question = {
                "alternative": "还没核实到另一种合适的选择。你想比较哪一个？",
                "recipient": "你说的是哪件装备？场上谁还有空装备格？",
                "why": "刚才的资料里缺少具体理由，你想核对哪一项？",
            }.get(intent, "你想问刚才的理由、备选，还是装备给谁？")
            return {"status": "clarify", "question": question}
        return {"status": "ok", "topic": self.topic, "previous": self.action, "next": text}


@dataclass(frozen=True)
class RememberedDecision:
    decision: Decision
    context: tuple
    expires_at: float
    scout_token: str = ""
    current: Callable[[], bool] | None = None


def lineup_decision(lineup: dict, others: list[dict], progress: dict | None = None) -> Decision | None:
    if not lineup.get("name"):
        return None
    fit = lineup.get("fit", {})
    carries = lineup.get("carries", [])
    main = next((row for row in carries if row.get("hero") == fit.get("carry")), None)
    main = main or (carries[0] if carries else {})
    carry = fit.get("carry") or main.get("hero")
    title = lineup["name"]
    if title.startswith("【") and "】" in title:
        title = title[1:title.index("】")] or title
    action = f"可以看{title}。"
    recipient = ""
    if carry:
        if carry not in title:
            action += f"主力看{carry}。"
        if main.get("items"):
            recipient = f"攻略里给{carry}配的是{'、'.join(main['items'][:3])}。"
    have = progress["have"] if progress else fit.get("matching_units")
    missing = progress["missing"] if progress else fit.get("missing_units")
    reasons = []
    if have:
        reasons.append(f"你已经有{'、'.join(have[:3])}。")
    if missing:
        reasons.append(f"还缺{'、'.join(missing[:3])}。")
    if not reasons:
        reasons.append(lineup.get("early_game") or lineup.get("leveling") or recipient)
    other = next((row for row in others if row.get("name") and row.get("lineup_id") != lineup.get("lineup_id")), None)
    backup = lineup_decision(other, []) if other else None
    return Decision("lineup", action, "".join(reasons), backup.action if backup else "", recipient,
                    backup.recipient if backup else "", backup.reason if backup else "")


def _assignment(row: dict) -> str:
    if not row.get("champion") or not row.get("item") or row.get("wearable") is False:
        return ""
    if row.get("equipped_component") and row.get("components_used"):
        return worn_component_move(row) + "。"
    prefix = "等这张牌上场并确认有空格，" if row.get("location") == "bench" else "确认有空装备格后，"
    if row.get("preview_required"):
        prefix = "先核对合成预览和空格，"
    if row.get("availability") == "reference" or row.get("ready") is False and not row.get("craftable_now"):
        prefix = "后面拿到且有空格时，"
    return f"{prefix}{row['item']}可以考虑给{row['champion']}。"


def analysis_decision(topic: str, data: dict, rules: dict | None = None) -> Decision | None:
    if data.get("stale") or data.get("status", "ok") != "ok":
        return None
    rules = rules or {}
    action = rules.get("next") or data.get("advice") or data.get("next") or ""
    reason = rules.get("reason") or data.get("reason") or ""
    alternative = rules.get("alternative") or ""
    recipient = ""
    alternative_recipient = ""
    alternative_reason = ""
    if topic in ("equipment", "craft"):
        rows = data.get("actions") or data.get("plan") or data.get("comparisons") or []
        if rows:
            first = rows[0]
            if first.get("champion", "") in action and first.get("item", "") in action:
                recipient = action
            reason = reason or "，".join(first.get("reasons", [])[:2]) or first.get("timing", "")
            choices = data.get("comparisons", []) if topic == "equipment" else data.get("craftable", [])
            for row in choices:
                if (row.get("item") == first.get("item") or not row.get("champion")
                        or row.get("fit", 100) < 65 or row.get("wearable") is False
                        or row.get("recommended") is False):
                    continue
                alternative = _assignment(row)
                if alternative:
                    alternative_recipient = alternative
                    alternative_reason = "，".join(row.get("reasons", [])[:2]) or row.get("timing", "")
                    break
        elif data.get("builds"):
            build = data["builds"][0]
            plans = build.get("builds", [])
            if plans and plans[0].get("items") and build.get("free_slots") != 0:
                recipient = f"攻略给{build['champion']}的参考是{'、'.join(plans[0]['items'][:3])}。"
                reason = reason or plans[0].get("basis", "")
                if len(plans) > 1:
                    alternative = f"{build['champion']}另一套参考是{'、'.join(plans[1]['items'][:3])}。"
                    alternative_recipient = alternative
                    alternative_reason = plans[1].get("basis", "")
    elif topic == "loadout":
        rows = data.get("champions", [])
        if rows:
            worst = rows[0]
            reason = f"{worst['champion']}的装备适配分是{worst['fit']}，按已经穿上的装备估算。"
        if data.get("swaps"):
            swap = data["swaps"][0]
            alternative = f"{swap['note']}有条件时，{swap['item']}可以从{swap['from']}换给{swap['to']}。"
            alternative_recipient = alternative
            alternative_reason = f"适配分预计从{swap['fit_now']}提高到{swap['fit_after']}。"
    elif topic == "strength":
        scored = [row for row in data.get("entries", []) if row.get("score") is not None]
        if scored:
            first = scored[0]
            label = first.get("item") or first.get("name")
            parts = []
            if first.get("fit") is not None:
                parts.append(f"适配分{first['fit']}")
            if first.get("popularity") is not None:
                parts.append(f"攻略热度分{first['popularity']}")
            action = f"{label}的参考分是{first['score']}。"
            reason = "，".join(parts) or data.get("basis", "")
            notes = first.get("reasons") or first.get("notes") or []
            if notes:
                reason += "。" + notes[0]
            if len(scored) > 1:
                second = scored[1]
                alternative = f"另一个可比较的是{second.get('item') or second.get('name')}，参考分{second['score']}。"
                alternative_reason = "，".join((second.get("reasons") or second.get("notes") or [])[:2])
    elif topic == "matchup":
        action = action or data.get("threat_summary", "")
        groups = [group for group in data.get("counter_items", []) if group.get("items")]
        reason = data.get("threat_summary") or data.get("contested_note") or reason
        if groups:
            items = groups[0]["items"]
            recipient = _assignment(items[0])
            if len(items) > 1:
                alternative = _assignment(items[1]) or f"同一方向还可以留意{items[1]['item']}。"
                alternative_recipient = _assignment(items[1])
                alternative_reason = groups[0].get("reason", "")
    elif topic == "augments":
        candidates = [row for row in data.get("candidates", []) if "pairing" in row]
        if candidates:
            first = candidates[0]
            notes = first.get("pairs_well") or first.get("conflicts") or []
            reason = reason or "，".join(notes[:2])
            action = action or f"{first['name']}的搭配情况：" + (reason or "现有信息不足以分出优先级。")
            if len(candidates) > 1 and candidates[1]["pairing"] >= 0:
                alternative = f"还可以比较{candidates[1]['name']}。"
                alternative_reason = "，".join(candidates[1].get("pairs_well", [])[:2])
        if rules.get("option"):
            reason = reason or rules.get("effect", "")
            other = next((row for row in rules.get("comparison", []) if row["name"] != rules["option"]), None)
            if other:
                alternative = f"已经核对的另一项是{other['name']}。"
                alternative_reason = "，".join(other.get("notes", [])[:2])
    if not action or topic not in EXPLAIN_TOPICS:
        return None
    return Decision(topic, action, reason, alternative, recipient, alternative_recipient, alternative_reason)
