import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, capture, companion, observation, voice_status
from plugin.plugins.jcc_yui_companion.capture import Frame, MouseBusy, Window
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.look_feedback import LOOK_ACK_SECONDS, VISION_NOTICE, LookStatus
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

BOARD = Window(1, 11)
NEXT_BOARD = Window(2, 22)


@pytest.mark.parametrize("end_action", ["stop", "finish"])
def test_single_look_after_session_ends_uses_the_reopened_board(monkeypatch, end_action):
    frame = Frame(b"new-board", bytes([50] * 336), NEXT_BOARD)
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=frame))
    session.launch = SimpleNamespace(number=1, is_open=True, board_pid=BOARD.process_id)

    async def check():
        await session.companion(action="start")
        assert session.match_board_pid == BOARD.process_id
        await session.companion(action=end_action)
        session.launch.number = 2
        session.launch.board_pid = NEXT_BOARD.process_id
        clock.now += 1
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        host.ctx.images.upload.assert_awaited_once()
        assert host.ctx.images.upload.await_args.args[0] == frame.jpeg
        assert session.look_result == LookStatus.SENT
        assert session.mode == "idle"

    asyncio.run(check())


def test_board_hidden_during_upload_no_longer_qualifies_for_delivery(monkeypatch):
    api = Mock()
    api.window.return_value = BOARD
    api.foreground.return_value = None
    api.is_visible.side_effect = [True, False]
    monkeypatch.setattr(capture, "windows_api", lambda: api)

    assert capture.is_current_board_window(BOARD, "")
    assert not capture.is_current_board_window(BOARD, "")


def setup_observation(monkeypatch, captures):
    clock = SimpleNamespace(now=100.0)
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    monkeypatch.setattr(companion, "time", fake_time)
    monkeypatch.setattr(observation, "time", fake_time)
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "capture_game", captures)
    monkeypatch.setattr(observation, "is_current_board_window", Mock(return_value=True))
    host = Mock()
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/temporary-image"})
    host.push_message.return_value = {"submitted": True}
    session = companion.CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(voice_status, "read_connection", Mock(return_value={"is_current": True, "is_voice_mode": False}))
    return clock, host, session, observation.BoardObservation(host, session)


@pytest.mark.parametrize("status", [
    {"is_current": True, "is_voice_mode": True, "is_active": True},
    {"is_current": True, "is_voice_starting": True},
    {"is_current": False},
    {},
])
def test_timer_keeps_local_scans_without_forcing_a_voice_turn(monkeypatch, status):
    capture = Mock(return_value=Frame(b"board", bytes([20] * 336), BOARD))
    _, host, session, board = setup_observation(monkeypatch, capture)
    read = Mock(return_value=status)
    monkeypatch.setattr(voice_status, "read_connection", read)
    reader = session.local_board = Mock()
    reader.finish_timer_scan = AsyncMock()
    reader.schedule.return_value = reader.task = None
    reader.non_match_frame.return_value = False
    plugin = SimpleNamespace(session=session, observation=board)

    async def check():
        await session.companion(action="watch", from_panel=True)
        await YuiJccCompanion.observe_board(plugin)
        capture.assert_not_called()
        host.push_message.assert_not_called()
        host.ctx.images.upload.assert_not_awaited()
        reader.schedule.assert_called_once_with()
        host.bus.conversations_v2.watch.assert_not_called()
        assert not session.screen_observation
        await session.companion(action="look", from_panel=True)
        await YuiJccCompanion.observe_board(plugin)
        assert host.push_message.call_args.kwargs["coalesce_key"] == "jcc-look"
        host.ctx.images.upload.assert_awaited_once()
        read.assert_called_once_with("YUI")

    asyncio.run(check())


def test_timer_can_resume_automatic_coaching_after_voice_ends(monkeypatch):
    frame = Frame(b"board", bytes([20] * 336), BOARD)
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=frame))
    monkeypatch.setattr(voice_status, "read_connection", Mock(side_effect=[
        {"is_current": True, "is_voice_mode": True, "is_active": True},
        {"is_current": True, "is_voice_mode": False},
        {"is_current": True, "is_voice_mode": False},
    ]))
    plugin = SimpleNamespace(session=session, observation=board)

    async def check():
        await session.companion(action="watch", from_panel=True)
        await YuiJccCompanion.observe_board(plugin)
        host.push_message.assert_not_called()
        clock.now += 12
        await YuiJccCompanion.observe_board(plugin)
        host.push_message.assert_called_once()
        assert host.push_message.call_args.kwargs["coalesce_key"] == "jcc-watch"

    asyncio.run(check())


@pytest.mark.parametrize("change", ["voice_started", "permission_lost", "role_changed"])
def test_automatic_image_yields_to_a_session_change_during_upload(monkeypatch, change):
    frame = Frame(b"board", bytes([20] * 336), BOARD)
    _, host, session, board = setup_observation(monkeypatch, Mock(return_value=frame))
    host.ctx.permissions.get.return_value.status = "granted"
    host.bus.conversations_v2.watch.return_value.start = AsyncMock()
    host.bus.conversations_v2.watch.return_value.stop = AsyncMock()
    connected = {"is_current": True, "is_voice_mode": True, "is_active": True}
    if change == "permission_lost":
        voice_status.read_connection.return_value = connected

    async def upload(*args, **kwargs):
        if change == "permission_lost":
            host.ctx.permissions.get.return_value.status = "denied"
        elif change == "role_changed":
            voice_status.read_connection.return_value = {"is_current": False}
        else:
            voice_status.read_connection.return_value = connected
        return {"type": "image", "url": "/temporary-image"}

    async def check():
        await session.companion(action="watch", from_panel=True)
        await session.voice.refresh("YUI")
        host.ctx.images.upload.side_effect = upload
        await YuiJccCompanion.observe_board(SimpleNamespace(session=session, observation=board))
        host.ctx.images.upload.assert_awaited_once()
        host.push_message.assert_not_called()
        assert session.screen_observation is None and not session.last_frame
        await session.voice.close()

    asyncio.run(check())


@pytest.mark.parametrize("accepted", [False, True])
@pytest.mark.parametrize("requested", [False, True])
def test_capture_is_visible_during_host_delivery_and_failed_delivery_restores_the_previous_image(
    monkeypatch, accepted, requested,
):
    frame = Frame(b"board", bytes([50] * 336), BOARD)
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=frame))
    previous = companion.ScreenObservation("previous", clock.now - 1)
    seen = []

    def respond(**message):
        current = session.screen_observation
        assert current is not None and current is not previous
        header = message["parts"][0]["text"].split("。", 1)[0]
        assert f'{{"source":"screen","observation_id":"{current.token}"}}' in header
        seen.append(current)
        session.mark_look_read(current)
        return {"submitted": accepted}

    host.push_message.side_effect = respond

    async def check():
        await session.companion(action="look" if requested else "watch", from_panel=True)
        session.screen_observation = previous
        await board.observe_board()
        assert len(seen) == 1
        if accepted:
            assert session.screen_observation is seen[0]
            assert session.look_result == (LookStatus.READ if requested else None)
            assert session.pending_look is None
        else:
            assert session.screen_observation is previous
            if requested:
                assert session.pending_look.status == LookStatus.DELIVERY_ERROR
            else:
                assert session.next_watch == clock.now + observation.AUTOMATIC_RETRY_SECONDS
            assert session.look_result is None

    asyncio.run(check())


@pytest.mark.parametrize("setting", ["normal", "preview", "muted", "reported_first", "reported_after", "mute_after"])
def test_first_place_is_delivered_once_per_match_and_respects_player_controls(monkeypatch, setting):
    from plugin.plugins.jcc_yui_companion import coach, tactics
    from plugin.plugins.jcc_yui_companion.event_narration import NarrationSettings
    from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel

    captures = Mock()
    clock, host, session, board = setup_observation(monkeypatch, captures)
    monkeypatch.setattr(coach, "time", observation.time)
    monkeypatch.setattr(tactics, "time", observation.time)
    reviewer = MatchCoach(session, ReferenceQueries(session), host.logger)
    panel = TacticsPanel(session, reviewer.references)
    screen = {"view": "own_result", "evidence": "本人整局结算页", "placement_text": "#1", "result_owner": "personal_summary"}

    async def result(token):
        session.screen_observation = companion.ScreenObservation(token, clock.now)
        session.next_watch = clock.now + session.watch_interval
        return await reviewer.coach(source="screen", observation_id=token, screen_context=screen)

    async def check():
        await session.companion(action="watch", from_panel=True)
        muted = NarrationSettings(muted_events=frozenset({"match_win"}))
        if setting == "preview":
            session.event_narration.configure(NarrationSettings(preview=True))
        elif setting == "muted":
            session.event_narration.configure(muted)
        elif setting == "reported_first":
            await session.companion(action="reaction", outcome="match_win")
        first = await result("first")
        assert bool(first["events"]) == (setting != "reported_first")
        if setting in ("normal", "preview"):
            assert panel.state()["reaction_delivery"]["status"] == "pending"
        revision = session.match_revision
        if setting == "reported_after":
            await session.companion(action="reaction", outcome="match_win")
        elif setting == "mute_after":
            session.event_narration.configure(muted)
        await board.observe_board()
        delivery = panel.state()["reaction_delivery"]
        if setting in ("reported_after", "reported_first"):
            assert delivery is None
        else:
            expected = {"normal": "submitted", "preview": "previewed"}.get(setting, "muted")
            assert delivery["status"] == expected
            assert delivery["submitted"] is (setting == "normal")
        if setting == "preview":
            assert session.event_narration.view()["last_outcome"]["status"] == "previewed"
        clock.now += 95
        assert (await result("again"))["events"] == []
        assert session.match_revision == revision
        await board.observe_board()
        assert host.push_message.call_count == int(setting == "normal")
        if setting == "normal":
            message = host.push_message.call_args.kwargs
            assert message["ai_behavior"] == "respond" and "吃鸡" in message["parts"][0]["text"]
        await session.companion(action="new_match")
        session.event_narration.configure(NarrationSettings())
        assert (await result("new"))["events"][0]["type"] == "match_win"
        await board.observe_board()
        assert host.push_message.call_count == 1 + int(setting == "normal")
        captures.assert_not_called()

    asyncio.run(check())


def test_registered_watch_requires_its_own_confirmation_and_stops_at_original_deadline(monkeypatch):
    captures = Mock()
    clock, host, session, board = setup_observation(monkeypatch, captures)
    refs = ReferenceQueries(session)
    register_tools(host, session, refs, MatchCoach(session, refs, host.logger))
    chat = next(call.kwargs["handler"] for call in host.register_llm_tool.call_args_list
                if call.kwargs["name"] == "jcc_companion")

    async def check():
        assert "vision_tokens" not in await chat(action="status", from_panel=True)
        assert (await chat(action="look"))["status"] == "vision_confirmation"
        offered = await chat(action="watch", confirm_vision=True, from_panel=True)
        assert offered["status"] == "vision_confirmation" and VISION_NOTICE in offered["message"]
        clock.now += companion.LOOK_CONFIRM_SECONDS + 1
        assert (await chat(action="watch", confirm_vision=True))["status"] == "vision_confirmation"
        await board.observe_board()
        captures.assert_not_called()
        host.ctx.images.upload.assert_not_awaited()
        assert (await chat(action="watch", confirm_vision=True))["mode"] == "watching"
        deadline = session.watch_until
        clock.now += 20
        await chat(action="new_match")
        assert session.watch_until == deadline
        clock.now = deadline
        assert (await chat(action="watch", confirm_vision=True))["status"] == "vision_confirmation"
        assert session.mode == "quiet"
        await chat(action="stop")
        assert (await chat(action="watch", confirm_vision=True))["status"] == "vision_confirmation"

    asyncio.run(check())


def test_panel_vision_does_not_accept_generic_controls_cross_action_or_stale_tokens(monkeypatch):
    _, host, session, _ = setup_observation(monkeypatch, Mock())
    plugin = SimpleNamespace(session=session, dedicated_panel_available=True, references=ReferenceQueries(session))

    async def check():
        await session.companion(action="start")
        state = await YuiJccCompanion.companion_state(plugin)
        tokens = state["vision_tokens"]
        for action in ("look", "watch"):
            assert (await YuiJccCompanion.companion_control(plugin, action)).is_err()
        assert (await YuiJccCompanion.companion_vision(plugin, "watch", tokens["look"])).is_err()
        assert session.mode == "quiet" and session.pending_look is None
        result = await YuiJccCompanion.companion_vision(plugin, "look", tokens["look"])
        assert result.unwrap()["status"] == "waiting_for_window"
        assert (await YuiJccCompanion.companion_vision(plugin, "watch", tokens["watch"])).is_err()
        assert (await session.companion(action="watch"))["status"] == "vision_confirmation"
        tokens = (await YuiJccCompanion.companion_state(plugin))["vision_tokens"]
        assert (await YuiJccCompanion.companion_vision(plugin, "watch", tokens["watch"])).unwrap()["mode"] == "watching"
        await session.companion(action="quiet")
        assert (await YuiJccCompanion.companion_vision(plugin, "watch", tokens["watch"])).is_err()
        assert session.mode == "quiet"
        host.ctx.images.upload.assert_not_awaited()

    asyncio.run(check())


def test_stopping_inside_host_delivery_cannot_restore_a_stale_frame(monkeypatch):
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=Frame(b"x", b"abc", BOARD)))
    locked = []

    def stop(**message):
        locked.append(session.lock.locked())
        if not locked[-1]:
            with session.lock:
                session.reset_match()
                session.set_mode("idle")
        return {"submitted": True}

    host.push_message.side_effect = stop
    asyncio.run(session.companion(action="look", from_panel=True))
    asyncio.run(board.observe_board())
    assert locked == [False]
    assert session.mode == "idle" and not session.capturing
    assert session.screen_observation is session.look_result is session.last_frame is None
    assert session.voice.view({}, clock.now)["activity"] == "idle"


@pytest.mark.parametrize("mode", ["idle", "quiet", "watching"])
def test_exit_during_explicit_look_retires_pending_capture_and_old_receipts(monkeypatch, mode):
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=Frame(b"x", b"abc", BOARD)))
    session.mode = mode
    session.watch_until = clock.now + 300
    session.match.update({"round": "4-2", "gold": 27}, "player", clock.now)

    async def exit_during_upload(*args, **kwargs):
        session.pause_for_game_exit()
        return {"type": "image", "url": "/old"}

    host.ctx.images.upload.side_effect = exit_during_upload

    async def check():
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        host.ctx.images.upload.assert_awaited_once()
        host.push_message.assert_not_called()
        assert session.pending_look is session.screen_observation is session.look_result is None
        assert session.match.view(clock.now)[0] == {"round": "4-2", "gold": 27}
        assert session.mode == ("quiet" if mode == "watching" else mode)

    asyncio.run(check())


def test_automatic_watch_skips_small_changes_and_explicit_look_sends_anyway(monkeypatch):
    original = Frame(b"first-frame", bytes([50] * 336), BOARD)
    similar = Frame(b"slight-change", bytes([52] * 336), BOARD)
    changed = Frame(b"different-board", bytes([95] * 336), BOARD)
    captures = Mock(side_effect=[original, similar, changed, changed])
    clock, host, session, board = setup_observation(monkeypatch, captures)

    async def check():
        assert (await session.companion(action="status"))["vision_acknowledged"] is False
        assert VISION_NOTICE in (await session.companion(action="watch", from_panel=True))["message"]
        assert VISION_NOTICE not in (await session.companion(action="watch"))["message"]
        await board.observe_board()
        assert host.ctx.images.upload.await_count == 1

        clock.now += session.watch_interval - 1
        await board.observe_board()
        assert captures.call_count == 1
        clock.now += 1
        await board.observe_board()
        assert captures.call_count == 2
        assert host.ctx.images.upload.await_count == 1
        assert host.push_message.call_count == 1

        clock.now += observation.AUTOMATIC_RETRY_SECONDS
        await board.observe_board()
        assert host.ctx.images.upload.await_count == 2
        assert host.ctx.images.upload.await_args.args[0] == changed.jpeg

        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        assert host.ctx.images.upload.await_count == 3
        assert (await session.companion(action="status"))["look_status"] == "sent"

    asyncio.run(check())


@pytest.mark.parametrize("busy_at", ["capture", "upload"])
@pytest.mark.parametrize("requested", [False, True])
def test_observation_defers_automatic_comment_if_player_asks_during_capture_or_upload(monkeypatch, busy_at, requested):
    captures = Mock(return_value=Frame(b"board", bytes([50] * 336), BOARD))
    clock, host, session, board = setup_observation(monkeypatch, captures)
    session.live.clock = lambda: clock.now
    ask = session.live.wrap("jcc_knowledge", AsyncMock(return_value={"status": "ok"}))

    async def capture_frame(capture, *args):
        if busy_at == "capture":
            await ask()
        return capture(*args)

    async def upload_frame(*args, **kwargs):
        if busy_at == "upload":
            await ask()
        return {"type": "image", "url": "/temporary-image"}

    monkeypatch.setattr(observation, "asyncio", SimpleNamespace(to_thread=capture_frame, timeout=asyncio.timeout))
    host.ctx.images.upload.side_effect = upload_frame

    async def check():
        await session.companion(action="watch", from_panel=True)
        if requested:
            await session.companion(action="look", from_panel=True)
        await board.observe_board()

        assert session.live.total == 1
        if requested:
            host.ctx.images.upload.assert_awaited_once()
            assert host.push_message.call_args.kwargs["coalesce_key"] == "jcc-look"
            assert session.screen_observation.requested and session.live.deferred == 0
        else:
            assert host.ctx.images.upload.await_count == (busy_at == "upload")
            host.push_message.assert_not_called()
            assert session.screen_observation is None
            assert session.live.deferred == 1
            assert session.next_watch == clock.now + observation.AUTOMATIC_RETRY_SECONDS

    asyncio.run(check())


def test_stalled_upload_releases_capture_and_only_the_retry_reaches_the_host(monkeypatch):
    frame = Frame(b"board", bytes([50] * 336), BOARD)
    clock, host, session, board = setup_observation(monkeypatch, Mock(return_value=frame))
    monkeypatch.setattr(observation, "UPLOAD_TIMEOUT_SECONDS", 0.03)

    async def blocked(*args, **kwargs):
        await asyncio.Event().wait()

    async def check():
        await session.companion(action="look", from_panel=True)
        host.ctx.images.upload.side_effect = blocked
        await asyncio.wait_for(board.observe_board(), timeout=1)
        assert not session.capturing and not session.screen_observation
        assert session.pending_look.status == LookStatus.PROCESSING_ERROR
        host.push_message.assert_not_called()
        host.ctx.images.upload.side_effect = None
        clock.now += 2
        await board.observe_board()
        assert session.pending_look is None and session.screen_observation.requested
        host.push_message.assert_called_once()

    asyncio.run(check())


@pytest.mark.parametrize("playback_starts", ["before_observation", "during_preparation"])
def test_voice_playback_defers_capture_and_narration_until_the_player_can_hear(monkeypatch, playback_starts):
    captures = Mock()
    clock, host, session, board = setup_observation(monkeypatch, captures)
    busy = Mock(return_value=playback_starts == "before_observation")
    monkeypatch.setattr(session.voice, "busy", busy)
    prepare = board._narration_text

    def prepare_during_playback(decision):
        text = prepare(decision)
        busy.return_value = True
        return text

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.record_events([{"type": "star_up", "priority": "critical", "summary": "甲升到 3 星。"}],
                              clock.now, narrate=True)
        with monkeypatch.context() as patch:
            if playback_starts == "during_preparation":
                patch.setattr(board, "_narration_text", prepare_during_playback)
            await board.observe_board()
        captures.assert_not_called()
        host.push_message.assert_not_called()
        assert session.event_narration.view()["pending_count"] == 1
        busy.return_value = False
        clock.now += 2
        await board.observe_board()
        host.push_message.assert_called_once()
        assert session.event_narration.view()["pending_count"] == 0

    asyncio.run(check())


def test_event_narration_flushes_without_starting_a_second_screenshot_turn(monkeypatch):
    captures = Mock(return_value=Frame(b"board", bytes([50] * 336), BOARD))
    clock, host, session, board = setup_observation(monkeypatch, captures)
    session.mode = "watching"
    session.watch_until = float("inf")
    session.next_watch = clock.now + session.watch_interval
    session.record_events(
        [
            {
                "type": "match_loss",
                "priority": "critical",
                "coalesce_key": "jcc-event-match-result",
                "summary": "血量归零，本局已经结束。",
                "source": "screen",
            }
        ],
        clock.now,
        narrate=True,
    )
    # Ordinary snapshot updates advance the fact revision without starting a new match.
    session.match_revision += 1
    clock.now += 1

    async def check():
        await board.observe_board()

    asyncio.run(check())
    assert captures.call_count == 0
    assert host.push_message.call_count == 1
    message = host.push_message.call_args.kwargs
    assert message["coalesce_key"] == "jcc-event-narration"
    assert message["ai_behavior"] == "respond"
    assert "血量归零" in message["parts"][0]["text"]
    assert "简短安慰" in message["parts"][0]["text"]
    assert session.next_watch == 100.0 + session.watch_interval
    assert (asyncio.run(session.companion(action="status"))["event_narration"]["pending_count"]) == 0


def test_narration_formatting_failure_does_not_strand_the_batch(monkeypatch):
    clock, host, session, board = setup_observation(monkeypatch, Mock())
    monkeypatch.setattr(board, "_narration_text", Mock(side_effect=[ValueError("bad cue"), "好耶！"]))

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.record_events([{"type": "match_win", "summary": "第一名"}], clock.now, narrate=True)
        await board.observe_board()
        assert session.event_narration.delivery_status("match_win") == "retry_wait"
        clock.now += session.event_narration.retry_seconds
        await board.observe_board()
        assert session.event_narration.delivery_status("match_win") == "submitted"
        host.push_message.assert_called_once()

    asyncio.run(check())


@pytest.mark.parametrize("outcome", ["success", "retry", "new_match"])
def test_narration_acknowledges_only_its_own_batch(monkeypatch, outcome):
    captures = Mock()
    clock, host, session, board = setup_observation(monkeypatch, captures)
    first = {"type": "star_up", "priority": "critical", "summary": "甲升到 3 星。"}
    second = {"type": "star_up", "priority": "critical", "summary": "乙升到 3 星。"}
    locked = []

    def submit(**message):
        locked.append(session.lock.locked())
        if len(locked) == 1 and not locked[-1]:
            with session.lock:
                if outcome == "new_match":
                    session.reset_match()
                session.record_events([second], clock.now, narrate=True)
            return {"submitted": outcome != "retry"}
        return {"submitted": True}

    host.push_message.side_effect = submit

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.next_watch = clock.now + session.watch_interval
        session.record_events([first], clock.now, narrate=True)
        await board.observe_board()
        assert locked == [False]
        state = session.event_narration.view(clock.now)
        assert state["pending_count"] == 1
        if outcome == "new_match":
            assert state["last_submission"] is None
            assert session.voice.view({}, clock.now)["activity"] == "idle"
        if outcome == "retry":
            await board.observe_board()
            assert len(locked) == 1
            clock.now += session.event_narration.retry_seconds
        await board.observe_board()
        assert locked == [False, False]
        assert session.voice.view({}, clock.now)["activity"] == "waiting"
        text = host.push_message.call_args.kwargs["parts"][0]["text"]
        assert second["summary"] in text
        assert (first["summary"] in text) is (outcome == "retry")
        assert session.event_narration.view()["pending_count"] == 0
        captures.assert_not_called()

    asyncio.run(check())


def test_first_chat_look_waits_for_permission_and_reports_if_read_is_unconfirmed(monkeypatch):
    captures = Mock(return_value=Frame(b"board", bytes([50] * 336), BOARD))
    clock, host, session, board = setup_observation(monkeypatch, captures)

    async def check():
        offered = await session.companion(action="look", details="帮我看前排")
        assert offered["status"] == "vision_confirmation" and VISION_NOTICE in offered["message"]
        await board.observe_board()
        captures.assert_not_called()
        host.ctx.images.upload.assert_not_awaited()

        assert (await session.companion(action="look", confirm_vision=True))["status"] == "waiting_for_window"
        assert session.pending_look.question == "帮我看前排"
        await board.observe_board()
        assert (await session.companion(action="status"))["look_status"] == "sent"
        clock.now += LOOK_ACK_SECONDS
        waiting = await session.companion(action="status")
        assert waiting["look_status"] == "ack_timeout" and not waiting["look_failed"]
        session.mark_look_read(session.screen_observation)
        assert (await session.companion(action="status"))["look_status"] == "read"

    asyncio.run(check())


def test_unanswered_request_keeps_its_id_and_local_reader_until_manual_retry(monkeypatch):
    captures = Mock(return_value=Frame(b"board", bytes([50] * 336), BOARD))
    clock, host, session, board = setup_observation(monkeypatch, captures)
    session.local_board = Mock()

    async def check():
        await session.companion(action="watch", from_panel=True)
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        first = session.screen_observation
        session.local_board.schedule.reset_mock()
        for elapsed in (23, 100, 180):
            clock.now += elapsed
            await board.observe_board()
        assert session.screen_observation is first
        assert session.local_board.schedule.call_count == 3
        assert session.look_result == LookStatus.ACK_TIMEOUT
        host.ctx.images.upload.assert_awaited_once()
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        assert session.screen_observation is not first and host.ctx.images.upload.await_count == 2
        session.mark_look_read(session.screen_observation)
        assert not session.waiting_for_analysis(clock.now)

    asyncio.run(check())


def test_wording_is_shown_again_if_the_first_confirmation_expires(monkeypatch):
    clock, host, session, board = setup_observation(monkeypatch, Mock())

    async def check():
        await session.companion(action="look", details="看看羁绊")
        clock.now += companion.LOOK_CONFIRM_SECONDS + 1
        stale = await session.companion(action="look", confirm_vision=True)
        assert stale["status"] == "vision_confirmation"
        await board.observe_board()
        host.ctx.images.upload.assert_not_awaited()

    asyncio.run(check())


def test_look_timeout_preserves_the_cause_without_starting_a_character_turn(monkeypatch):
    captures = Mock(side_effect=[MouseBusy(LookStatus.MOUSE_BUSY), None])
    clock, host, session, board = setup_observation(monkeypatch, captures)

    async def check():
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        waiting = await session.companion(action="status")
        assert waiting["look_status"] == "mouse_busy"
        assert waiting["look_failed"] is False
        clock.now += 2
        await board.observe_board()
        clock.now += companion.LOOK_WINDOW_SECONDS + 1
        await board.observe_board()
        timeout = await session.companion(action="status")
        assert timeout["look_status"] == "mouse_busy"
        assert timeout["look_failed"] is True
        host.ctx.images.upload.assert_not_awaited()
        notice = host.push_message.call_args.kwargs
        assert notice["ai_behavior"] == "blind" and "chat" in notice["visibility"]
        assert "松开鼠标" in notice["parts"][0]["text"]

    asyncio.run(check())


@pytest.mark.parametrize("switch_at", ["capture", "upload"])
def test_board_switch_cannot_deliver_a_frame_to_the_old_match(monkeypatch, switch_at):
    window = NEXT_BOARD if switch_at == "capture" else BOARD
    captures = Mock(return_value=Frame(b"board", bytes([50] * 336), window))
    _, host, session, board = setup_observation(monkeypatch, captures)
    observation.is_current_board_window.side_effect = [True, False]

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.match_board_pid = BOARD.process_id
        await session.companion(action="look", from_panel=True)
        await board.observe_board()
        assert host.ctx.images.upload.await_count == (switch_at == "upload")
        host.push_message.assert_not_called()
        assert session.screen_observation is None
        assert session.pending_look is not None

    asyncio.run(check())
