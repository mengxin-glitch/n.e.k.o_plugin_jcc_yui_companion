import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.event_narration import EventNarrationArbiter, NarrationSettings
from plugin.sdk.plugin import SdkError


def event(event_type="health_drop", *, priority="normal", summary="血量变化", key="health"):
    return {
        "type": event_type,
        "priority": priority,
        "coalesce_key": f"jcc-event-{key}",
        "summary": summary,
        "source": "screen",
    }


def test_normal_events_wait_for_the_merge_window_and_then_ready():
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(summary="掉了 2 点")], 100.0, 3)

    waiting = arbiter.tick(
        107.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=3,
    )
    assert waiting.action == "deferred"
    assert waiting.reason == "merge_window"

    ready = arbiter.tick(
        108.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=3,
    )
    assert ready.action == "ready"
    assert ready.priority == "normal"


def test_events_in_the_merge_window_are_coalesced_and_same_fingerprint_is_dropped():
    arbiter = EventNarrationArbiter()
    first = event(summary="血量从 34 变为 30", key="health")
    second = event(summary="血量从 30 变为 26", key="health")
    arbiter.offer([first], 100.0, 4)
    arbiter.offer([second], 104.0, 4)
    arbiter.offer([second], 105.0, 4)

    state = arbiter.view(105.0)
    assert state["pending_count"] == 1
    assert state["dropped_duplicates"] == 1
    combined = arbiter.tick(
        108.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=4,
    ).events[0]["summary"]
    assert "血量从 34 变为 30" in combined
    assert "血量从 30 变为 26" in combined


def test_user_busy_defers_then_idle_flushes():
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(event_type="round_changed", summary="进入 3-3", key="round")], 100.0, 5)

    deferred = arbiter.tick(
        110.0,
        user_busy=True,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=5,
    )
    assert deferred.action == "deferred"
    assert deferred.reason == "player_or_voice_busy"
    assert arbiter.view()["deferred_count"] == 1

    ready = arbiter.tick(
        111.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=5,
    )
    assert ready.action == "ready"


def test_critical_events_preempt_the_merge_window():
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(event_type="round_changed", summary="进入 3-3", key="round")], 100.0, 6)
    arbiter.offer(
        [
            event(
                event_type="match_loss",
                priority="critical",
                summary="血量归零，本局已经结束",
                key="match-result",
            )
        ],
        101.0,
        6,
    )

    decision = arbiter.tick(
        101.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=6,
    )
    assert decision.action == "ready"
    assert decision.priority == "critical"
    assert {item["type"] for item in decision.events} == {"round_changed", "match_loss"}


def test_environment_events_stay_out_of_active_narration():
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(event_type="unknown_change", summary="普通面板变化", key="environment")], 100.0, 7)

    decision = arbiter.tick(
        120.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=7,
    )
    assert decision.action == "idle"
    assert arbiter.view()["ignored_environment"] == 1


@pytest.mark.parametrize("priority", ["normal", "critical"])
def test_failed_submission_keeps_events_for_retry(priority):
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(summary="掉了 8 点", priority=priority)], 100.0, 8)
    decision = arbiter.tick(
        108.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=8,
    )

    arbiter.mark_submitted(decision, False, 108.0)
    assert arbiter.view()["pending_count"] == 1
    assert arbiter.view()["submission_failures"] == 1
    arbiter.offer([event(summary="掉了 9 点", priority=priority)], 110.0, 8)
    assert arbiter.view(110.0)["next_flush_in_seconds"] == 8.0
    assert arbiter.tick(
        117.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=8,
    ).reason == "retry_wait"
    assert arbiter.tick(
        118.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=8,
    ).action == "ready"


def test_match_generation_change_blocks_and_clears_old_events():
    arbiter = EventNarrationArbiter()
    arbiter.offer([event(summary="旧局事件")], 100.0, 9)

    decision = arbiter.tick(
        101.0,
        user_busy=False,
        mode="watching",
        match_needs_confirmation=False,
        match_generation=10,
    )
    assert decision.action == "blocked"
    assert decision.reason == "match_generation_changed"
    assert arbiter.view()["pending_count"] == 0


def test_busy_player_only_hears_new_events_even_when_the_same_type_is_merged():
    arbiter = EventNarrationArbiter()
    options = dict(mode="watching", match_needs_confirmation=False, match_generation=1)
    arbiter.offer([event(summary="旧掉血")], 0, 1)
    assert arbiter.tick(10, user_busy=True, **options).action == "deferred"
    arbiter.offer([event(summary="新掉血")], 70, 1)
    assert arbiter.tick(75, user_busy=False, **options).reason == "merge_window"
    decision = arbiter.tick(80, user_busy=False, **options)
    assert decision.action == "ready"
    assert [item["summary"] for item in decision.events] == ["新掉血"]
    arbiter.mark_submitted(decision, False, 80)
    assert arbiter.tick(150, user_busy=False, **options).action == "idle"
    assert arbiter.view()["last_outcome"]["status"] == "failed"


def test_result_stops_after_three_retries_without_dropping_a_new_batch():
    arbiter = EventNarrationArbiter()
    options = dict(mode="watching", match_needs_confirmation=False, match_generation=2, user_busy=False)
    arbiter.offer([event("match_win", summary="第一名", key="result")], 0, 2)
    for attempt in range(4):
        now = 90 + attempt * 10
        decision = arbiter.tick(now, **options)
        assert arbiter.begin_submission(decision)
        if attempt == 3:
            arbiter.offer([event("level_up", summary="刚升级", key="level")], now, 2)
        arbiter.mark_submitted(decision, False, now)
    assert arbiter.delivery_status("match_win") == "failed"
    assert arbiter.delivery_status("level_up") == "pending"
    assert arbiter.view()["submission_failures"] == 4
    fresh = arbiter.tick(130, **options)
    assert [item["type"] for item in fresh.events] == ["level_up"]
    arbiter.mark_submitted(fresh, True, 130)
    assert arbiter.tick(200, **options).action == "idle"


def test_session_narration_settings_persist_and_reload():
    host = Mock()
    host.config.set = AsyncMock()
    host.config.dump = AsyncMock(
        return_value={
            "companion": {
                "narration": {
                    "preview": True,
                    "muted_events": ["health_drop"],
                }
            }
        }
    )
    session = CompanionSession(host)
    session.event_narration.configure(
        NarrationSettings(preview=False, muted_events=frozenset({"health_drop"}))
    )

    async def check():
        enabled = await session.set_event_narration("health_drop", True)
        assert enabled.unwrap() == {"preview": False, "muted_events": []}
        assert host.config.set.await_args.args == (
            "companion.narration",
            {"preview": False, "muted_events": []},
        )

        preview = await session.set_event_narration("preview", True)
        assert preview.unwrap() == {"preview": True, "muted_events": []}

        reloaded = CompanionSession(host)
        await reloaded.load_settings()
        assert reloaded.event_narration.settings.view() == {
            "preview": True,
            "muted_events": ["health_drop"],
        }

    asyncio.run(check())


def test_session_narration_settings_keep_runtime_state_when_save_fails():
    host = Mock()
    host.config.set = AsyncMock(side_effect=SdkError("offline"))
    session = CompanionSession(host)
    session.event_narration.configure(
        NarrationSettings(preview=True, muted_events=frozenset({"health_drop"}))
    )

    result = asyncio.run(session.set_event_narration("health_drop", True))

    assert result.is_err()
    assert session.event_narration.settings.view() == {
        "preview": True,
        "muted_events": ["health_drop"],
    }
