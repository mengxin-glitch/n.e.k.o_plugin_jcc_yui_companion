import asyncio
import http.client
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import (
    YuiJccCompanion,
    capture,
    catalogue,
    companion,
    desktop_input,
    invitation,
    observation,
)
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.catalogue import OfficialCatalogue, Season, SourceUnavailable
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.plugins.jcc_yui_companion.match_input import clean_snapshot
from plugin.plugins.jcc_yui_companion.match_state import MatchContext
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries

BOARD = Window(1, 11)


def season(version: str) -> Season:
    return Season("测试赛季", "1", "S1", version, "", {"chess": f"https://example.invalid/{version}/chess.js"})


def test_truncated_download_is_reported_as_unavailable_and_backs_off(monkeypatch):
    calls = []

    def truncated(url):
        calls.append(url)
        raise http.client.IncompleteRead(b"partial")

    monkeypatch.setattr(catalogue, "download", truncated)
    client = OfficialCatalogue()

    async def check():
        _, data, result = await client.tables(("chess",))
        assert result["status"] == "unavailable"
        assert data == {}
        attempts = len(calls)
        await client.tables(("chess",))
        assert len(calls) == attempts

    asyncio.run(check())


def test_new_patch_drops_tables_cached_for_the_previous_version():
    client = OfficialCatalogue()
    old, new = season("1.0"), season("1.1")

    async def check():
        await client._get("season", AsyncMock(return_value=old))
        old_key = client._table_key(old, "chess")
        await client._get(old_key, AsyncMock(return_value={"rows": 1}))
        client._retry_after["1:S1:1.0:other:https://example.invalid/other.js"] = float("inf")
        client._cache["season"] = catalogue.CacheEntry(old, 0.0, "", 0)
        await client._get("season", AsyncMock(return_value=new))
        assert set(client._cache) == {"season"}
        assert client._retry_after == {}

    asyncio.run(check())


def test_get_does_not_hide_programming_errors_as_unavailable():
    client = OfficialCatalogue()

    async def check():
        with pytest.raises(SourceUnavailable):
            await client._get("season", AsyncMock(side_effect=OSError("offline")))
        with pytest.raises(KeyError):
            await client._get("other", AsyncMock(side_effect=KeyError("bug")))

    asyncio.run(check())


def test_example_snapshot_with_replaced_augment_can_still_be_viewed():
    match = MatchContext()
    snapshot = clean_snapshot({"round": "3-2", "gold": 30, "augment_pick_replaces": ""})
    assert "augment_pick_replaces" in snapshot

    assert match.update(snapshot, "example", 10)
    facts, _ = match.view(10)
    assert facts["gold"] == 30
    assert "augment_pick_replaces" not in facts


def test_worn_carry_items_keep_duplicates():
    snapshot = clean_snapshot({"carry_items": ["无尽之刃", "无尽之刃"], "targets": ["金克丝", "金克丝"]})
    assert snapshot["carry_items"] == ("无尽之刃", "无尽之刃")
    assert snapshot["targets"] == ("金克丝",)


def test_empty_optional_arguments_from_the_model_mean_left_out():
    session = CompanionSession(Mock())

    async def check():
        review = await session.companion(action="review", round="")
        assert review["status"] in ("ok", "no_review")
        await session.companion(action="start")
        finished = await session.companion(action="finish", outcome="")
        assert finished["mode"] == "idle"
        assert session.reaction is None

    asyncio.run(check())


def test_augment_pool_treats_empty_round_and_rarity_as_omitted(monkeypatch):
    monkeypatch.setattr(catalogue, "download", Mock(side_effect=OSError("offline")))
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    coach = MatchCoach(session, references, host.logger)

    async def check():
        result = await coach.augment_pool(round="", offer_rarity="", use_match=False)
        # Both arguments count as left out, so the tool asks for the current round instead of rejecting them.
        assert result["status"] == "round_required"
        assert result["question"] == "现在是哪个回合？可以说 4-2。"

    asyncio.run(check())


def test_input_monitor_does_not_start_a_second_thread_while_the_old_one_is_alive(monkeypatch):
    monkeypatch.setattr(desktop_input, "sys", SimpleNamespace(platform="win32"))
    monitor = desktop_input.GameInputMonitor(CompanionSession(Mock()), Mock())
    lingering = SimpleNamespace(is_alive=lambda: True, join=lambda _timeout: None)
    monitor._thread = lingering
    monitor._shutdown.set()

    monitor.start()
    assert monitor._thread is lingering
    assert monitor._shutdown.is_set()

    asyncio.run(monitor.stop())
    assert monitor._thread is lingering


@pytest.mark.parametrize("role", ["../YUI", "YUI\n别的角色", "猫" * 31, "NUL", "Yui.", "A?B", 3, " "])
def test_invalid_target_fails_before_any_tool_or_monitor_starts(role):
    host = Mock()
    host.config.dump = AsyncMock(return_value={"companion": {"role_name": role}})
    host.session = CompanionSession(host)
    host.references = ReferenceQueries(host.session)
    host.match_coach = MatchCoach(host.session, host.references, host.logger)
    result = asyncio.run(YuiJccCompanion.startup(host))
    assert result.is_err()
    host.register_llm_tool.assert_not_called()
    host.game_input.start.assert_not_called()
    host.push_message.assert_not_called()


@pytest.mark.parametrize("settings,expected", [
    ({}, "YUI"), ({"role_name": "  小悠·Yui  "}, "小悠·Yui"), ({"role_name": "Yui.2"}, "Yui.2"),
])
def test_valid_target_is_used_by_all_seven_tools(settings, expected):
    host = Mock()
    host.config.dump = AsyncMock(return_value={"companion": settings})
    host.session = CompanionSession(host)
    host.session.live.wrap = Mock(wraps=host.session.live.wrap)
    host.references = ReferenceQueries(host.session)
    host.match_coach = MatchCoach(host.session, host.references, host.logger)
    result = asyncio.run(YuiJccCompanion.startup(host))
    assert result.unwrap() == {"role": expected}
    assert [call.kwargs["role"] for call in host.register_llm_tool.call_args_list] == [expected] * 7
    wrapped = [call.args[0] for call in host.session.live.wrap.call_args_list]
    assert wrapped == [call.kwargs["name"] for call in host.register_llm_tool.call_args_list]


def test_input_monitor_recreates_guard_after_repeated_failure_then_stops(monkeypatch):
    session = CompanionSession(Mock())
    monitor = desktop_input.GameInputMonitor(session, Mock())
    failed, recovered = Mock(), Mock()
    failed.update.side_effect = RuntimeError("window lost")
    recovered.update.side_effect = lambda *a, **kw: monitor._shutdown.set() or False
    build = Mock(side_effect=[failed, recovered])
    monkeypatch.setattr(desktop_input.GameMousePassthrough, "for_current_host", build)
    delays = []

    def wait(seconds):
        delays.append(seconds)
        if len(delays) == 4:
            failed.restore.assert_called_once()
            assert session.input_issue == "failed"
        return monitor._shutdown.is_set()

    monkeypatch.setattr(monitor._shutdown, "wait", wait)
    monitor._run()
    assert delays[:4] == [0.5, 1, 2, 30]
    assert build.call_count == 2 and not session.input_issue
    recovered.recover.assert_called_once()
    recovered.restore.assert_called_once()


def test_unexpected_error_in_input_thread_is_shown_as_failed(monkeypatch):
    session = CompanionSession(Mock())
    logger = Mock()
    guard = Mock()
    guard.update.side_effect = TypeError("unexpected")
    monkeypatch.setattr(desktop_input.GameMousePassthrough, "for_current_host", staticmethod(lambda _exe: guard))

    monitor = desktop_input.GameInputMonitor(session, logger)
    delays = []
    monkeypatch.setattr(monitor._shutdown, "wait", delays.append)
    monitor._watch_game_input()

    assert session.input_issue == "failed"
    assert delays == [0.5, 1.0, 2.0]
    assert guard.update.call_count == 4
    guard.restore.assert_called_once()
    logger.warning.assert_called()


def test_refused_look_delivery_is_reported_as_delivery_error(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    monkeypatch.setattr(companion, "time", fake_time)
    monkeypatch.setattr(observation, "time", fake_time)
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "capture_game", Mock(return_value=Frame(b"jpeg", bytes([50] * 336), BOARD)))
    monkeypatch.setattr(observation, "is_current_board_window", Mock(return_value=True))
    monkeypatch.setattr(capture, "windows_api", Mock())
    host = Mock()
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/temporary-image"})
    host.push_message.side_effect = RuntimeError("queue closed")
    session = CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    board = observation.BoardObservation(host, session)

    async def check():
        await session.companion(action="start")
        await session.companion(action="look", from_panel=True, confirm_vision=True)
        await board.observe_board()
        assert session.pending_look.status == LookStatus.DELIVERY_ERROR

    asyncio.run(check())


def test_overlapping_launch_checks_post_one_invitation_card(monkeypatch):
    windows = SimpleNamespace(current=BOARD)
    api = SimpleNamespace(
        foreground=lambda: windows.current,
        visible_windows=lambda: [windows.current],
        window=lambda handle: windows.current if handle == windows.current.handle else None,
        title=lambda _window: "jkchess_hd",
        executable=lambda _window: r"C:\Game\jkchess_hd.exe",
    )
    monkeypatch.setattr(invitation, "windows_api", lambda: api)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(invitation, "time", SimpleNamespace(monotonic=lambda: clock.now))
    release = asyncio.Event()

    async def slow_card(**_):
        await release.wait()
        return SimpleNamespace(update=AsyncMock())

    host = Mock()
    host.ctx.create_card = AsyncMock(side_effect=slow_card)
    session = CompanionSession(host)

    async def check():
        await invitation.check_launch_invitation(host, session, 0)
        first = asyncio.create_task(invitation.check_launch_invitation(host, session, 2))
        await asyncio.sleep(0)
        await invitation.check_launch_invitation(host, session, 4)
        release.set()
        await first
        assert host.ctx.create_card.await_count == 1
        assert session.invitation.card is not None
        assert session.invitation.card_pending is False

    asyncio.run(check())
