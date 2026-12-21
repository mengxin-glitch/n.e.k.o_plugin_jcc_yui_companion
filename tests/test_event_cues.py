import asyncio
import time
from unittest.mock import Mock

from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.event_cues import (
    atmosphere_hint,
    coalesce_event_cues,
    match_event_cues,
)


def test_match_event_cues_reports_high_confidence_changes_with_priorities():
    events = match_event_cues(
        {
            "round": "3-2",
            "health": 34,
            "level": 6,
            "board": [{"name": "金克丝", "stars": 1}],
            "items": ["弓"],
        },
        {
            "round": "3-3",
            "health": 22,
            "level": 7,
            "board": [{"name": "金克丝", "stars": 2}],
            "items": ["弓", "羊刀"],
        },
        source="screen",
    )

    by_type = {event["type"]: event for event in events}
    assert by_type["round_changed"]["priority"] == "normal"
    assert by_type["health_drop"]["priority"] == "critical"
    assert by_type["level_up"]["summary"] == "人口从 6 升到 7。"
    assert by_type["star_up"]["summary"] == "金克丝升到 2 星。"
    assert by_type["item_changed"]["summary"] == "新增确认装备：羊刀。"


def test_zero_health_is_a_critical_match_end_event():
    events = match_event_cues(
        {"round": "5-1", "health": 1},
        {"round": "5-1", "health": 0},
        source="screen",
    )
    assert events == [
        {
            "type": "match_loss",
            "priority": "critical",
            "coalesce_key": "jcc-event-match-result",
            "summary": "血量归零，本局已经结束。",
            "source": "screen",
        }
    ]


def test_same_champion_on_bench_does_not_hide_board_upgrade():
    one_star_jinx = {"name": "金克丝", "stars": 1}
    events = match_event_cues(
        {"board": [{**one_star_jinx, "stars": 2}], "bench": [one_star_jinx]},
        {"board": [{**one_star_jinx, "stars": 3}], "bench": [one_star_jinx]},
        source="screen",
    )
    assert len(events) == 1
    assert events[0]["type"] == "star_up"
    assert events[0]["priority"] == "critical"
    assert atmosphere_hint(events)["tone"] == "cheer"


def test_match_event_cues_does_not_treat_first_observation_as_changes():
    current = {
        "round": "2-1",
        "health": 100,
        "level": 4,
        "board": [{"name": "金克丝", "stars": 1}],
        "augment_picks": ["珠光莲花 I"],
    }
    assert match_event_cues({}, current, source="player") == []


def test_match_event_cues_limits_new_names_and_keeps_source():
    events = match_event_cues(
        {"augment_picks": ()},
        {"augment_picks": ("甲", "乙", "丙", "丁"), "items": ("甲", "乙", "丙", "丁")},
        source="player",
    )
    assert len(events) == 2
    assert all(event["source"] == "player" for event in events)
    assert events[0]["summary"].count("、") == 2


def test_same_kind_events_are_coalesced_and_keep_highest_priority():
    events = coalesce_event_cues(
        [
            {
                "type": "star_up",
                "priority": "normal",
                "coalesce_key": "jcc-event-star",
                "summary": "甲升到 2 星。",
                "source": "screen",
            },
            {
                "type": "star_up",
                "priority": "critical",
                "coalesce_key": "jcc-event-star",
                "summary": "乙升到 3 星。",
                "source": "player",
            },
        ]
    )
    assert len(events) == 1
    assert events[0]["priority"] == "critical"
    assert events[0]["source"] == "mixed"
    assert "甲升到 2 星。" in events[0]["summary"]
    assert "乙升到 3 星。" in events[0]["summary"]


def test_atmosphere_hint_prioritizes_consolation_over_other_events():
    hint = atmosphere_hint(
        [
            {
                "type": "match_loss",
                "priority": "critical",
                "coalesce_key": "jcc-event-match-result",
                "summary": "血量归零，本局已经结束。",
                "source": "screen",
            },
            {
                "type": "star_up",
                "priority": "critical",
                "coalesce_key": "jcc-event-star",
                "summary": "金克丝升到 3 星。",
                "source": "screen",
            },
        ]
    )
    assert hint == {
        "tone": "comfort",
        "instruction": "先接住玩家输掉本局的情绪，简短安慰，再给一个可执行的复盘方向。",
    }


def test_three_star_summary_survives_the_event_description_limit():
    events = match_event_cues(
        {"board": [{"name": name, "stars": 1} for name in ("甲", "乙", "丙", "丁")]},
        {"board": [{"name": name, "stars": stars} for name, stars in (("甲", 2), ("乙", 2), ("丙", 2), ("丁", 3))]},
        source="screen",
    )
    assert len(events) == 1
    assert "丁升到 3 星" in events[0]["summary"]
    assert atmosphere_hint(events)["tone"] == "cheer"


def test_atmosphere_hint_is_short_and_positive_for_three_star():
    hint = atmosphere_hint(
        [
            {
                "type": "star_up",
                "priority": "critical",
                "coalesce_key": "jcc-event-star",
                "summary": "金克丝升到 3 星。",
                "source": "player",
            },
        ]
    )
    assert hint is not None
    assert hint["tone"] == "cheer"
    assert "庆祝三星" in hint["instruction"]


def test_recent_events_are_visible_briefly_in_companion_status():
    session = CompanionSession(Mock())
    now = time.monotonic()
    event = {
        "type": "health_drop",
        "priority": "critical",
        "coalesce_key": "jcc-event-health",
        "summary": "血量从 34 变为 22，掉了 12 点。",
        "source": "screen",
    }
    session.record_events([event], now)

    status = asyncio.run(session.companion(action="status"))
    assert status["match_revision"] == 0
    assert status["recent_events"] == [event]

    session.recent_events_at = now - 46
    expired = asyncio.run(session.companion(action="status"))
    assert "recent_events" not in expired

    session.record_events([event], time.monotonic())
    session.reset_match()
    reset = asyncio.run(session.companion(action="status"))
    assert "recent_events" not in reset


def test_recent_events_merge_only_inside_short_observation_window():
    session = CompanionSession(Mock())
    first = {
        "type": "round_changed",
        "priority": "normal",
        "coalesce_key": "jcc-event-round",
        "summary": "进入 3-3。",
        "source": "screen",
    }
    second = {
        "type": "health_drop",
        "priority": "critical",
        "coalesce_key": "jcc-event-health",
        "summary": "血量从 34 变为 22，掉了 12 点。",
        "source": "player",
    }
    session.record_events([first], 100.0)
    session.record_events([second], 104.0)
    assert [event["type"] for event in session.recent_events] == [
        "round_changed",
        "health_drop",
    ]
    assert session.recent_events[1]["priority"] == "critical"
    assert session.recent_events[1]["source"] == "player"

    second_update = {
        **second,
        "source": "screen",
        "summary": "血量从 22 变为 15，掉了 7 点。",
    }
    session.record_events([second_update], 106.0)
    assert len(session.recent_events) == 2
    assert "血量从 34 变为 22" in session.recent_events[1]["summary"]
    assert "血量从 22 变为 15" in session.recent_events[1]["summary"]
    assert session.recent_events[1]["source"] == "mixed"

    later = {
        **second,
        "summary": "血量从 15 变为 8，掉了 7 点。",
    }
    session.record_events([later], 115.0)
    assert list(session.recent_events) == [later]


def test_companion_status_exposes_fact_provenance_for_recent_match_values():
    session = CompanionSession(Mock())
    assert session.match.update(
        {"round": "3-2", "health": 28},
        "player",
        time.monotonic(),
    )

    status = asyncio.run(session.companion(action="status"))
    assert status["match_fact_provenance"]["round"]["source"] == "player"
    assert status["match_fact_provenance"]["health"]["source"] == "player"
