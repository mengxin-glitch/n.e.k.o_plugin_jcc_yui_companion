import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import (
    YuiJccCompanion,
    coach,
    companion,
    game_chat,
    invitation,
    observation,
    tactics,
)
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.look_feedback import VISION_NOTICE
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

LOBBY = Window(1, 11)
BOARD = Window(2, 21)
NEXT_BOARD = Window(3, 31)


class GameWindows:
    def __init__(self, window=LOBBY):
        self.current = window
        self.background = []
        self.hidden = []

    def foreground(self):
        return self.current

    def visible_windows(self):
        return [*self.background, self.current] if self.current else self.background

    def is_iconic(self, handle):
        return False

    def window(self, handle):
        return next((window for window in [*self.visible_windows(), *self.hidden] if window.handle == handle), None)

    def title(self, window):
        return "金铲铲之战 PC版" if window == LOBBY else "jkchess_hd"

    def executable(self, window):
        return r"C:\Game\金铲铲之战PC版.exe" if window == LOBBY else r"C:\Game\jkchess_hd.exe"


def test_lobby_to_board_keeps_launch_identity_and_waits_for_stable_foreground():
    windows = GameWindows()
    launch = invitation.GameLaunch()

    assert not launch.poll(windows, "", 0.0, enabled=True)
    assert launch.poll(windows, "", 2.0, enabled=True)
    assert launch.number == 1
    windows.current = None
    assert not launch.poll(windows, "", 3.0, enabled=True)
    windows.current = BOARD
    assert not launch.poll(windows, "", 4.0, enabled=True)
    assert launch.poll(windows, "", 6.0, enabled=True)
    assert launch.number == 1


def test_reload_with_running_game_offers_once_without_starting_capture(monkeypatch):
    windows = GameWindows(None)
    windows.background = [LOBBY, BOARD]
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    host.ctx.create_card = AsyncMock()
    session = CompanionSession(host)
    session.game_chat.detected_game = "jcc"
    capture = Mock()
    monkeypatch.setattr(observation, "capture_game", capture)

    async def check():
        await invitation.check_launch_invitation(host, session, 0)
        host.ctx.create_card.assert_not_awaited()
        await invitation.check_launch_invitation(host, session, 2)
        host.ctx.create_card.assert_awaited_once()
        assert session.launch.board_pid == BOARD.process_id
        assert session.mode == "idle" and not session.vision_acknowledged
        await observation.BoardObservation(host, session).observe_board()
        capture.assert_not_called()
        host.ctx.images.upload.assert_not_called()
        token = session.invitation.token
        await invitation.answer_launch_invitation(session, token, "skip")
        windows.current, windows.background = BOARD, [LOBBY]
        for now in (4, 6):
            await invitation.check_launch_invitation(host, session, now)
        host.ctx.create_card.assert_awaited_once()

    asyncio.run(check())


@pytest.mark.parametrize("reason", ["minimized", "multiple", "daily", "unverified", "other_game", "lobby"])
def test_background_invitation_requires_one_visible_board_and_auto_detection(monkeypatch, reason):
    windows = GameWindows(None)
    windows.background = {"multiple": [BOARD, NEXT_BOARD], "lobby": [LOBBY]}.get(reason, [BOARD])
    monkeypatch.setattr(windows, "is_iconic", lambda _: reason == "minimized")
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    host.ctx.create_card = AsyncMock()
    session = CompanionSession(host)
    session.game_chat.detected_game = "lol" if reason == "other_game" else "jcc"
    session.game_chat.preference = "daily" if reason == "daily" else "auto"
    session.game_chat.check_unavailable = reason == "unverified"

    async def check():
        for now in (0, 2, 4):
            await invitation.check_launch_invitation(host, session, now)
        host.ctx.create_card.assert_not_awaited()
        assert session.invitation is None and not session.vision_acknowledged

    asyncio.run(check())


@pytest.mark.parametrize("choice, expected", [("watch", "watching"), ("accept", "quiet"), ("skip", "quiet")])
def test_quiet_launch_pops_once_and_preserves_the_players_board(monkeypatch, choice, expected):
    windows = GameWindows()
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    view = SimpleNamespace(close=AsyncMock())
    host.ctx.create_view = AsyncMock(return_value=view)
    open_panel = Mock(return_value="")
    monkeypatch.setattr(invitation, "open_panel", open_panel)
    session = CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(session.voice, "refresh", AsyncMock())

    async def check():
        await session.companion(action="start")
        session.match.update({"round": "3-2", "gold": 35}, "player", time.monotonic())
        generation = session.match_generation
        await invitation.check_launch_invitation(host, session, 0)
        host.ctx.create_view.assert_not_awaited()
        await invitation.check_launch_invitation(host, session, 2)
        token = (await session.companion(action="status", from_panel=True))["launch_invitation"]
        fields = host.ctx.create_view.await_args.kwargs
        assert fields["target_lanlan"] == "YUI" and VISION_NOTICE in fields["html"]
        assert set(fields["actions"]) == {"watch", "accept", "skip"}
        assert {value["args"]["token"] for value in fields["actions"].values()} == {token}
        windows.current = BOARD
        for now in (4, 6):
            await invitation.check_launch_invitation(host, session, now)
        assert session.mode == "quiet" and not session.vision_acknowledged
        args = fields["actions"][choice]["args"]
        assert args["show_panel"] == (choice != "skip")
        assert (await invitation.answer_launch_invitation(session, **args)).is_ok()
        view.close.assert_awaited_once()
        assert session.mode == expected and session.vision_acknowledged == (choice == "watch")
        assert session.match_generation == generation and session.match.view(time.monotonic())[0]["gold"] == 35
        assert session.invitation is None
        await invitation.answer_launch_invitation(session, token, "watch", show_panel=True)
        assert open_panel.call_count == (0 if choice == "skip" else 1)
        assert session.mode == expected
        await invitation.check_launch_invitation(host, session, 8)
        host.ctx.create_view.assert_awaited_once()
        host.ctx.create_card.assert_not_called()
        host.ctx.images.upload.assert_not_called()

    asyncio.run(check())


def test_chat_card_panel_failure_preserves_watching_and_reports_manual_entry(monkeypatch):
    monkeypatch.setattr(invitation, "windows_api", lambda: GameWindows(BOARD))
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    host.ctx.create_card = AsyncMock()
    session = CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")

    def unavailable(owner):
        assert owner is host and not session.lock.locked()
        return "请手动打开专属面板。"

    monkeypatch.setattr(invitation, "open_panel", unavailable)

    async def check():
        for now in (0, 2):
            await invitation.check_launch_invitation(host, session, now)
        args = host.ctx.create_card.await_args.kwargs["actions"]["watch"]["args"]
        result = await invitation.answer_launch_invitation(session, **args)
        assert "请手动打开" in result.unwrap()["message"] and session.mode == "watching"
        assert host.push_message.call_args.kwargs["coalesce_key"] == "jcc-panel-open"

    asyncio.run(check())


def test_quiet_skip_and_reopen_invites_again_only_for_a_fresh_launch(monkeypatch):
    windows = GameWindows()
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    host.ctx.create_view = AsyncMock(side_effect=RuntimeError("view unsupported"))
    host.ctx.create_card = AsyncMock()
    session = CompanionSession(host)

    async def check():
        await session.companion(action="start")
        for now in (0, 2):
            await invitation.check_launch_invitation(host, session, now)
        token = session.invitation.token
        await invitation.answer_launch_invitation(session, token, "skip")
        await invitation.check_launch_invitation(host, session, 4)
        host.ctx.create_card.assert_awaited_once()
        windows.current = None
        await invitation.check_launch_invitation(host, session, 6)
        await invitation.check_launch_invitation(host, session, 27)
        windows.current = LOBBY
        for now in (28, 30):
            await invitation.check_launch_invitation(host, session, now)
        assert host.ctx.create_card.await_count == 2
        assert not session.match_needs_confirmation and session.invitation.token != token
        await invitation.answer_launch_invitation(session, token, "watch")
        assert session.mode == "quiet"

    asyncio.run(check())


def test_late_floating_invitation_closes_if_player_already_started_watching(monkeypatch):
    monkeypatch.setattr(invitation, "windows_api", lambda: GameWindows(BOARD))
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    session = CompanionSession(host)
    view = SimpleNamespace(close=AsyncMock())
    monkeypatch.setattr(session, "_capture_problem", lambda: "")

    async def open_view(**kwargs):
        assert not session.lock.locked()
        await session.companion(action="watch", from_panel=True)
        return view

    host.ctx.create_view = AsyncMock(side_effect=open_view)

    async def check():
        for now in (0, 2, 4, 6):
            await invitation.check_launch_invitation(host, session, now)
        host.ctx.create_view.assert_awaited_once()
        view.close.assert_awaited_once()
        assert session.mode == "watching" and session.invitation is None

    asyncio.run(check())


def test_invitation_to_game_exit_keeps_own_facts_and_delivers_each_event_once(monkeypatch):
    windows = GameWindows()
    clock = SimpleNamespace(now=100.0)
    for module in (coach, companion, game_chat, invitation, observation, tactics):
        monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: clock.now))
    for module in (game_chat, invitation):
        monkeypatch.setattr(module, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(game_chat, "running_game", lambda _: ("jcc" if windows.current == BOARD else None, True))
    frames = iter(bytes([shade] * 336) for shade in (25, 80, 140))
    monkeypatch.setattr(observation, "capture_game", lambda path, scope: Frame(b"mock", next(frames), BOARD))
    monkeypatch.setattr(observation, "is_current_board_window", lambda *_: windows.current == BOARD)
    host = Mock()
    host.push_message.return_value = {"submitted": True}
    host.ctx.create_card = AsyncMock()
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/mock"})
    session = CompanionSession(host)
    session.live.clock = lambda: clock.now
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    references = ReferenceQueries(session)
    references.warm = AsyncMock()
    panel = TacticsPanel(session, references)
    panel.lineups = {"mode": "browse", "entries": [{"lineup_id": "7", "name": "开局目标", "units": ["金克丝"]}]}
    assert panel.pick_lineup("7")["status"] == "ok"
    register_tools(host, session, references, coach.MatchCoach(session, references, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    observer = observation.BoardObservation(host, session)
    plugin = SimpleNamespace(session=session, references=references, push_message=host.push_message,
                             plugin_id="jcc_yui_companion", logger=host.logger)

    async def read_board(view, name, stars):
        await observer.observe_board()
        return await tools["jcc_coach"](
            source="screen", focus="position", observation_id=session.screen_observation.token,
            screen_context={"view": view, "evidence": "棋盘归属标识"},
            snapshot={"round": "3-2", "board": [{"name": name, "stars": stars}]},
        )

    async def check():
        await YuiJccCompanion.detect_game_chat(plugin)
        await observer.observe_board()
        clock.now += 2
        await observer.observe_board()
        assert not session.game_chat.active
        host.ctx.create_card.assert_awaited_once()
        host.ctx.images.upload.assert_not_awaited()
        token = host.ctx.create_card.await_args.kwargs["actions"]["watch"]["args"]["token"]
        assert (await invitation.answer_launch_invitation(session, token, "watch")).is_ok()
        assert panel.state()["target_lineup"]["lineup"]["lineup_id"] == "7"
        assert session.mode == "watching"
        windows.current = BOARD
        clock.now += 2
        await YuiJccCompanion.detect_game_chat(plugin)
        references.warm.assert_not_awaited()
        assert session.game_chat.playing_jcc()
        ours = await read_board("own_board", "金克丝", 2)
        assert ours["facts"]["board"] == [{"name": "金克丝", "stars": 2}]
        clock.now += session.watch_interval
        enemy = await read_board("opponent_board", "法师", 3)
        assert enemy["rules"]["priority"] == "scouting"
        # The old board has expired for advice. It can still be used for a later comparison.
        assert "board" not in enemy["facts"]
        clock.now += session.watch_interval
        upgraded = await read_board("own_board", "金克丝", 3)
        assert upgraded["facts"]["board"][0]["stars"] == 3
        clock.now += 11
        await observer.observe_board()
        await observer.observe_board()
        pushes = [call.kwargs for call in host.push_message.call_args_list
                  if call.kwargs["coalesce_key"] == "jcc-event-narration"]
        assert len(pushes) == 1 and "金克丝升到 3 星" in pushes[0]["parts"][0]["text"]
        windows.current = None
        await YuiJccCompanion.detect_game_chat(plugin)
        clock.now += game_chat.EXIT_GRACE_SECONDS
        await YuiJccCompanion.detect_game_chat(plugin)
        assert not session.game_chat.active and session.mode == "quiet"
        assert session.match.current_round == "3-2"
        assert host.ctx.images.upload.await_count == 3

    asyncio.run(check())


def test_idle_panel_detects_board_with_invitations_off_after_stop(monkeypatch):
    windows = GameWindows(BOARD)
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    host.ctx.create_card = AsyncMock()
    session = CompanionSession(host)
    session.invite_on_launch = False

    async def check():
        await session.companion(action="start")
        await session.companion(action="stop")
        for now in (0, 2, 4):
            await invitation.check_launch_invitation(host, session, now)
        status = await session.companion(action="status")
        assert status["game_detected"] and status["board_window_available"]
        assert status["mode"] == "idle" and not status["mouse_assist"]
        assert "launch_invitation" not in status
        assert session.invitation is None
        host.ctx.create_card.assert_not_awaited()
        host.push_message.assert_not_called()

    asyncio.run(check())


def test_game_reopened_after_handoff_window_gets_new_launch_identity():
    windows = GameWindows(BOARD)
    launch = invitation.GameLaunch()
    launch.poll(windows, "", 0.0, enabled=True)
    windows.current = None
    launch.poll(windows, "", 3.0, enabled=True)
    windows.current = LOBBY

    assert not launch.poll(windows, "", 3.0 + invitation.HANDOFF_SECONDS, enabled=True)
    assert launch.number == 2


def test_existing_hidden_window_keeps_launch_identity_after_the_handoff_timeout():
    windows = GameWindows(BOARD)
    launch = invitation.GameLaunch()
    launch.poll(windows, "", 1.0, enabled=True)
    windows.current, windows.hidden = None, [BOARD]
    launch.poll(windows, "", 3.0, enabled=True)
    launch.poll(windows, "", 25.0, enabled=True)

    assert not launch.is_open and launch.tracking
    windows.current, windows.hidden = BOARD, []
    assert not launch.poll(windows, "", 27.0, enabled=True)
    assert launch.poll(windows, "", 29.0, enabled=True)
    assert launch.number == 1 and launch.board_pid == BOARD.process_id


def test_watching_waits_for_the_same_board_and_preserves_an_explicit_look(monkeypatch):
    windows = GameWindows(BOARD)
    clock = SimpleNamespace(now=100.0)
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    for module in (companion, invitation, observation):
        monkeypatch.setattr(module, "time", fake_time)
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    capture = Mock(return_value=Frame(b"fresh-board", bytes([64] * 336), BOARD))
    monkeypatch.setattr(observation, "capture_game", capture)
    monkeypatch.setattr(observation, "is_current_board_window", lambda *_: True)
    host = Mock()
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/test"})
    host.push_message.return_value = {"submitted": True}
    session = CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    board = observation.BoardObservation(host, session)

    async def check():
        await session.companion(action="watch", from_panel=True)
        await board.observe_board()
        assert session.screen_observation is not None
        session.match.update({"round": "4-2", "gold": 32}, "player", clock.now)
        prior_watch = session.next_watch
        capture.reset_mock()
        host.ctx.images.upload.reset_mock()
        host.push_message.reset_mock()
        windows.current, windows.hidden = None, [BOARD]
        clock.now = 102
        await board.observe_board()
        assert (await session.companion(action="status"))["waiting_for_board"]
        assert session.screen_observation is None
        assert session.next_watch == prior_watch
        await session.companion(action="look", from_panel=True)
        request = session.pending_look

        clock.now = 124
        await board.observe_board()
        assert session.pending_look is request
        capture.assert_not_called()

        windows.current, windows.hidden = BOARD, []
        clock.now = 125
        await board.observe_board()
        status = await session.companion(action="status")
        assert not status["waiting_for_board"] and not status["match_needs_confirmation"]
        assert status["look_status"] == "sent"
        assert session.match.view(clock.now)[0]["gold"] == 32
        host.ctx.images.upload.assert_awaited_once()
        assert host.push_message.call_count == 1
        assert host.push_message.call_args.kwargs["ai_behavior"] == "respond"

    asyncio.run(check())


def test_invitation_card_retry_reuses_token_then_removes_actions_after_accepting(monkeypatch):
    windows = GameWindows(BOARD)
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(invitation, "time", SimpleNamespace(monotonic=lambda: clock.now))
    card = SimpleNamespace(update=AsyncMock())
    host = Mock()
    open_panel = Mock(return_value="")
    monkeypatch.setattr(invitation, "open_panel", open_panel)
    host.ctx.create_card = AsyncMock(side_effect=[OSError("test card transport error"), card])
    session = CompanionSession(host)

    async def poll(now):
        clock.now = now
        await invitation.check_launch_invitation(host, session, now)

    async def check():
        await poll(0)
        await poll(2)
        token = session.invitation.token
        assert "launch_invitation" not in await session.companion(action="status")
        assert (await session.companion(action="status", from_panel=True))["launch_invitation"] == token
        await poll(4)
        assert host.ctx.create_card.await_count == 1
        await poll(2 + invitation.CARD_RETRY_SECONDS)
        actions = host.ctx.create_card.await_args.kwargs["actions"]
        assert {action["args"]["token"] for action in actions.values()} == {token}
        assert VISION_NOTICE in host.ctx.create_card.await_args.kwargs["html"]

        await invitation.answer_launch_invitation(session, token, "accept")
        open_panel.assert_not_called()
        assert session.mode == "quiet"
        await poll(13)
        assert card.update.await_args.kwargs["actions"] == {}
        assert session.invitation is None
        assert (await invitation.answer_launch_invitation(session, token, "watch")).unwrap()["message"] == "这张邀请已结束。"

    asyncio.run(check())


def test_second_board_asks_once_while_launcher_remains_open(monkeypatch):
    windows = GameWindows()
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    session = CompanionSession(host)
    panel = SimpleNamespace(session=session)

    async def check():
        await session.companion(action="start")
        await invitation.check_launch_invitation(host, session, 1)
        windows.current, windows.background = BOARD, [LOBBY]
        await invitation.check_launch_invitation(host, session, 3)
        assert session.match_board_pid == BOARD.process_id
        assert not session.match_needs_confirmation
        session.match.update({"round": "4-7", "gold": 10}, "player", time.monotonic())
        session.screen_observation = ScreenObservation("old", time.monotonic(), True)

        windows.current, windows.background = LOBBY, []
        await invitation.check_launch_invitation(host, session, 5)
        assert not session.match_needs_confirmation
        assert session.waiting_for_board
        await YuiJccCompanion.companion_control(panel, "resume_match")
        assert session.match_board_pid == BOARD.process_id
        windows.current, windows.background = NEXT_BOARD, [LOBBY]
        await invitation.check_launch_invitation(host, session, 7)
        await invitation.check_launch_invitation(host, session, 9)
        assert session.launch.number == 1
        assert session.match_needs_confirmation and session.screen_observation is None
        assert not session.waiting_for_board
        assert session.match.current_round == "4-7"
        assert host.push_message.call_count == 1
        assert host.ctx.create_card.call_count == 0

        await YuiJccCompanion.companion_control(panel, "new_match")
        await invitation.check_launch_invitation(host, session, 11)
        assert not session.match_needs_confirmation
        assert session.match_board_pid == NEXT_BOARD.process_id
        assert session.match.current_round is None
        assert host.push_message.call_count == 1

    asyncio.run(check())


@pytest.mark.parametrize("choice", ["resume_match", "new_match"])
def test_process_exit_with_lobby_open_requires_one_choice_for_the_returning_board(monkeypatch, choice):
    windows = GameWindows(BOARD)
    windows.background = [LOBBY]
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    session = CompanionSession(host)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    panel = TacticsPanel(session, ReferenceQueries(session))

    async def check():
        await session.companion(action="watch", from_panel=True)
        await invitation.check_launch_invitation(host, session, 1)
        session.match.update({"round": "4-2", "gold": 27}, "player", time.monotonic())
        windows.current, windows.background = LOBBY, []
        await invitation.check_launch_invitation(host, session, 3)
        assert session.pause_for_game_exit()
        await invitation.check_launch_invitation(host, session, 11)
        assert not session.match_needs_confirmation
        windows.current, windows.background = NEXT_BOARD, [LOBBY]
        for now in (13, 15):
            await invitation.check_launch_invitation(host, session, now)
        assert session.match_needs_confirmation and panel.state()["facts"] == {}
        assert session.match.current_round == "4-2"
        assert host.push_message.call_count == 1
        assert host.push_message.call_args.kwargs["coalesce_key"] == "jcc-match-change"
        await session.companion(action=choice)
        await invitation.check_launch_invitation(host, session, 17)
        assert not session.match_needs_confirmation and session.match_board_pid == NEXT_BOARD.process_id
        assert panel.state()["facts"] == ({"round": "4-2", "gold": 27} if choice == "resume_match" else {})
        assert host.push_message.call_count == 1

    asyncio.run(check())


def test_reopened_window_holds_old_facts_until_panel_selects_resume_or_new_match(monkeypatch):
    windows = GameWindows(BOARD)
    monkeypatch.setattr(invitation, "windows_api", lambda: windows)
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    host = Mock()
    session = CompanionSession(host)
    session.invite_on_launch = False
    panel = SimpleNamespace(session=session)

    async def reopen(missing_at, reopens_at):
        windows.current = None
        await invitation.check_launch_invitation(host, session, missing_at)
        windows.current = LOBBY if reopens_at == 30 else BOARD
        await invitation.check_launch_invitation(host, session, reopens_at)
        assert (await session.companion(action="status"))["match_needs_confirmation"] is True

    async def check():
        await session.companion(action="start")
        await invitation.check_launch_invitation(host, session, 1)
        session.match.update({"round": "4-2", "gold": 32}, "player", time.monotonic())
        session.screen_observation = ScreenObservation("old", time.monotonic(), True)
        await reopen(3, 30)
        assert session.screen_observation is None
        assert session.match.view(time.monotonic())[0]["gold"] == 32
        await YuiJccCompanion.companion_control(panel, "resume_match")
        assert session.match_needs_confirmation is False
        assert session.match.view(time.monotonic())[0]["gold"] == 32

        await reopen(35, 60)
        await YuiJccCompanion.companion_control(panel, "new_match")
        assert session.match_needs_confirmation is False
        assert session.mode == "quiet"
        assert session.match.view(time.monotonic())[0] == {}
        host.push_message.assert_not_called()

    asyncio.run(check())
