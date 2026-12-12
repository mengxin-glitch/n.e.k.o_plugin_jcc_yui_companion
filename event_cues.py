"""Turn confirmed match changes into bounded, player-facing event cues."""

from __future__ import annotations


def coalesce_event_cues(events: list[dict[str, str]]) -> list[dict[str, str]]:
    """Merge same-kind cues before exposing them to the model or panel."""

    grouped: dict[str, dict[str, str]] = {}
    order: list[str] = []
    priority_rank = {"normal": 0, "critical": 1}
    for event in events:
        key = event.get("coalesce_key") or event.get("type") or "event"
        current = grouped.get(key)
        if current is None:
            grouped[key] = dict(event)
            order.append(key)
            continue
        incoming_priority = priority_rank.get(event.get("priority", "normal"), 0)
        current_priority = priority_rank.get(current.get("priority", "normal"), 0)
        first, second = current["summary"], event["summary"]
        if incoming_priority > current_priority:
            first, second = second, first
            current["priority"] = event["priority"]
        summaries = dict.fromkeys(filter(None, [*first.split("；"), *second.split("；")]))
        current["summary"] = "；".join(list(summaries)[:3])
        if current.get("source") != event.get("source"):
            current["source"] = "mixed"
    return [grouped[key] for key in order]


def atmosphere_hint(events: list[dict[str, str]]) -> dict[str, str] | None:
    """Choose one bounded emotional direction for the next Yui reply.

    Event cues describe facts. This separate result lets the model add a
    short cheer or consolation without turning every detected change into an
    unsolicited message or exposing a long list of competing emotions.
    """

    if not events:
        return None
    event_types = {event.get("type") for event in events}
    if "match_loss" in event_types:
        return {
            "tone": "comfort",
            "instruction": "先接住玩家输掉本局的情绪，简短安慰，再给一个可执行的复盘方向。",
        }
    if "match_win" in event_types:
        return {
            "tone": "cheer",
            "instruction": "玩家这局拿了第一名。用符合当前人设的短句为吃鸡欢呼，先让玩家享受胜利。",
        }
    if any(
        event.get("type") == "star_up"
        and "3 星" in event.get("summary", "")
        for event in events
    ):
        return {
            "tone": "cheer",
            "instruction": "明显庆祝三星完成，短句欢呼一句，再接当前最重要的操作。",
        }
    if any(
        event.get("priority") == "critical"
        and event.get("type") == "health_drop"
        for event in events
    ):
        return {
            "tone": "alert",
            "instruction": "先提醒血量或战况已经危险，语气紧凑，随后给保血建议。",
        }
    if "star_up" in event_types or "augment_picked" in event_types:
        return {
            "tone": "positive",
            "instruction": "用一句轻量的正向反馈承接这次成长，再回答玩家的问题。",
        }
    return {
        "tone": "acknowledge",
        "instruction": "用一句简短播报承接已确认的局面变化，不要主动展开无关内容。",
    }


def _number(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _names(values: object) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        return ()
    return tuple(str(value).strip() for value in values if str(value).strip())


def _members(values: object) -> dict[tuple[str, str], int]:
    if not isinstance(values, (list, tuple)):
        return {}
    result: dict[tuple[str, str], int] = {}
    for member in values:
        if not isinstance(member, dict):
            continue
        name = str(member.get("name") or "").strip()
        if not name:
            continue
        form = str(member.get("form") or "").strip()
        stars = _number(member.get("stars"))
        if stars is not None:
            key = (name, form)
            result[key] = max(stars, result.get(key, 0))
    return result


def _lineup_stars(facts: dict) -> dict[tuple[str, str], int]:
    result = _members(facts.get("board"))
    for member, stars in _members(facts.get("bench")).items():
        result[member] = max(stars, result.get(member, 0))
    return result


def _event(
    event_type: str,
    *,
    priority: str,
    coalesce_key: str,
    summary: str,
    source: str,
) -> dict[str, str]:
    return {
        "type": event_type,
        "priority": priority,
        "coalesce_key": coalesce_key,
        "summary": summary,
        "source": source,
    }


def match_event_cues(
    previous: dict,
    current: dict,
    *,
    source: str,
) -> list[dict[str, str]]:
    """Return high-confidence changes between two confirmed fact views.

    Broad board diffs are intentionally ignored because animations, shop
    rerolls and opponent views can change a screenshot without a stable event.
    """

    if not previous:
        return []

    events: list[dict[str, str]] = []
    previous_round = previous.get("round")
    current_round = current.get("round")
    if current_round and current_round != previous_round:
        events.append(
            _event(
                "round_changed",
                priority="normal",
                coalesce_key="jcc-event-round",
                summary=f"进入 {current_round}。",
                source=source,
            )
        )

    previous_health = _number(previous.get("health"))
    current_health = _number(current.get("health"))
    if previous_health is not None and current_health is not None and current_health != previous_health:
        delta = current_health - previous_health
        if current_health == 0 and previous_health > 0:
            events.append(
                _event(
                    "match_loss",
                    priority="critical",
                    coalesce_key="jcc-event-match-result",
                    summary="血量归零，本局已经结束。",
                    source=source,
                )
            )
        elif delta < 0:
            priority = "critical" if current_health <= 20 or delta <= -8 else "normal"
            summary = f"血量从 {previous_health} 变为 {current_health}，掉了 {abs(delta)} 点。"
            events.append(_event(
                "health_drop", priority=priority, coalesce_key="jcc-event-health", summary=summary, source=source,
            ))
        else:
            events.append(
                _event(
                    "health_recovered",
                    priority="normal",
                    coalesce_key="jcc-event-health-recovered",
                    summary=f"血量从 {previous_health} 回到 {current_health}。",
                    source=source,
                )
            )

    previous_level = _number(previous.get("level"))
    current_level = _number(current.get("level"))
    if previous_level is not None and current_level is not None and current_level > previous_level:
        events.append(
            _event(
                "level_up",
                priority="normal",
                coalesce_key="jcc-event-level",
                summary=f"人口从 {previous_level} 升到 {current_level}。",
                source=source,
            )
        )

    previous_members = _lineup_stars(previous)
    current_members = _lineup_stars(current)
    for member, current_stars in current_members.items():
        previous_stars = previous_members.get(member)
        if previous_stars is not None and current_stars > previous_stars:
            name, form = member
            label = f"{form}{name}" if form else name
            events.append(
                _event(
                    "star_up",
                    priority="critical" if current_stars >= 3 else "normal",
                    coalesce_key="jcc-event-star",
                    summary=f"{label}升到 {current_stars} 星。",
                    source=source,
                )
            )

    previous_picks = set(_names(previous.get("augment_picks")))
    current_picks = set(_names(current.get("augment_picks")))
    new_picks = sorted(current_picks - previous_picks)
    if new_picks:
        events.append(
            _event(
                "augment_picked",
                priority="normal",
                coalesce_key="jcc-event-augment-pick",
                summary=f"确认选过强化：{'、'.join(new_picks[:3])}。",
                source=source,
            )
        )

    previous_items = set(_names(previous.get("items")))
    current_items = set(_names(current.get("items")))
    new_items = sorted(current_items - previous_items)
    if new_items:
        events.append(
            _event(
                "item_changed",
                priority="normal",
                coalesce_key="jcc-event-item",
                summary=f"新增确认装备：{'、'.join(new_items[:3])}。",
                source=source,
            )
        )

    return coalesce_event_cues(events)

