import asyncio
import ctypes
import sys
from ctypes import wintypes
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, companion, desktop_input
from plugin.plugins.jcc_yui_companion.board_drag import BoardPointer
from plugin.plugins.jcc_yui_companion.capture import Window, windows_api
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.desktop_input import (
    CHAT_TITLE_SUFFIX,
    MOUSE_PASSTHROUGH,
    PET_CLASS,
    PET_TITLE,
    TOUCH_TITLE,
    WS_EX_LAYERED,
    WS_EX_TOPMOST,
    DesktopWindows,
    GameInputMonitor,
    GameMousePassthrough,
    desktop_executable,
)

BOARD = Window(1, 11)
PET = Window(2, 21)
TOUCH = Window(3, 21)
UNRELATED = Window(4, 31)
CHAT = Window(5, 21)
APP_WINDOW = 0x00040000


class Desktop:
    def __init__(self):
        self.capture = SimpleNamespace(
            foreground=lambda: self.foreground,
            title=lambda _: "jkchess_hd",
            executable=lambda _: r"C:\Games\jkchess_hd.exe",
            position_chord=lambda: self.chord,
            mouse_button_down=lambda: self.held,
        )
        self.chord = self.held = False
        self.foreground = BOARD
        self.point = (10, 10)
        self.target = BOARD
        self.pointer = SimpleNamespace(
            position=lambda: self.point,
            started_on_board=lambda board, point: self.target == board,
        )
        self.styles = {PET: WS_EX_TOPMOST, TOUCH: WS_EX_LAYERED, UNRELATED: APP_WINDOW}
        self.visible = {PET, TOUCH}
        self.saved = {}

    def visible_overlays(self, _board, _managed=()):
        return self.visible.copy()

    def style(self, window):
        return self.styles.get(window)

    def set_style(self, window, style):
        self.styles[window] = style
        return True

    def saved_style(self, window):
        return self.saved.get(window, 0) if window in self.styles else 0

    def save_style(self, window, value):
        self.saved[window] = value
        return True

    def forget_style(self, window):
        self.saved.pop(window, None)

    def recovery_windows(self):
        return self.visible.copy()

    def is_chat(self, window):
        return window == CHAT

    def lower_chat(self, window):
        if window != CHAT:
            return False
        self.styles[window] &= ~WS_EX_TOPMOST
        return True

    def restore_chat(self, window):
        if window in self.styles:
            self.styles[window] |= WS_EX_TOPMOST
        return True


@pytest.mark.parametrize("target", [PET, TOUCH, CHAT, UNRELATED, None])
def test_native_drag_stays_interactive_when_it_crosses_the_board(target):
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1)
    assert desktop.styles == original and not desktop.saved
    desktop.target, desktop.held = target, True
    assert guard.update(True, 2)
    desktop.point, desktop.target = (800, 300), BOARD
    assert guard.update(True, 23)
    assert desktop.styles == original and not desktop.saved
    desktop.held = False
    assert guard.update(True, 24)
    assert desktop.styles == original


def test_board_drag_passes_through_both_overlays_only_until_release():
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1)
    desktop.held = True
    assert guard.update(True, 1.01)
    desktop.point = (11, 12)
    assert guard.update(True, 1.02)
    assert desktop.styles == original
    desktop.point, desktop.target = (450, 64), CHAT
    assert guard.update(True, 1.03)
    assert all(desktop.styles[w] & MOUSE_PASSTHROUGH == MOUSE_PASSTHROUGH for w in (PET, CHAT, TOUCH))
    assert not desktop.styles[CHAT] & WS_EX_TOPMOST
    desktop.styles[PET] = WS_EX_TOPMOST
    assert guard.update(True, 1.04)
    assert desktop.styles[PET] & MOUSE_PASSTHROUGH == MOUSE_PASSTHROUGH
    desktop.held = False
    assert guard.update(True, 1.05)
    assert desktop.styles == original and not desktop.saved
    desktop.held = True
    assert guard.update(True, 1.06)
    desktop.point = (0, 0)
    assert guard.update(True, 1.07)
    assert desktop.styles == original


def test_release_during_overlay_discovery_cannot_make_the_next_pet_drag_pass_through():
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    desktop.held = True
    assert guard.update(True, 1)

    def release_over_chat(*_):
        desktop.held = False
        desktop.target = CHAT
        return desktop.visible.copy()

    desktop.visible_overlays = release_over_chat
    desktop.save_style = Mock(wraps=desktop.save_style)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.02)
    desktop.save_style.assert_not_called()
    assert not guard.drag.held and not guard.drag.passing and guard.drag.origin is None
    desktop.held = True
    assert guard.update(True, 1.04)
    desktop.point, desktop.target = (500, 300), BOARD
    assert guard.update(True, 1.06)
    assert desktop.styles == original and not desktop.saved


@pytest.mark.parametrize("boundary", ["focus", "title", "disabled", "during_scan"])
def test_interrupted_board_drag_does_not_resume_after_a_temporary_restore_failure(boundary):
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST | WS_EX_LAYERED
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    desktop.held = True
    assert guard.update(True, 1)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.02)
    assert desktop.saved_style(CHAT) & WS_EX_TOPMOST

    restore = desktop.restore_chat
    desktop.restore_chat = lambda _: False
    if boundary == "focus":
        desktop.foreground = None
    elif boundary == "title":
        desktop.capture.title = lambda _: "Other app"
    elif boundary == "during_scan":
        desktop.capture.foreground = Mock(side_effect=[BOARD, None])
    with pytest.raises(OSError):
        guard.update(boundary != "disabled", 1.4)
    assert not guard.drag.passing and guard.drag.origin is None and guard.game is None
    assert guard.overlays == {CHAT}

    desktop.restore_chat = restore
    desktop.foreground = BOARD
    desktop.capture.title = lambda _: "jkchess_hd"
    desktop.capture.foreground = lambda: desktop.foreground
    desktop.point = (1400, 600)
    assert guard.update(True, 1.9)
    assert desktop.styles == original and not desktop.saved and not guard.overlays
    desktop.held = False
    assert guard.update(True, 2)
    desktop.held = True
    assert guard.update(True, 2.02)
    desktop.point = (1760, 300)
    assert guard.update(True, 2.04) and desktop.saved
    desktop.held = False
    assert guard.update(True, 2.06)
    assert desktop.styles == original and not desktop.saved


def test_disabling_and_reenabling_mid_drag_waits_for_release_without_sampling_disabled_input():
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")
    desktop.held = True
    assert guard.update(True, 1)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.02) and desktop.saved
    desktop.capture.mouse_button_down = Mock(side_effect=lambda: desktop.held)
    assert not guard.update(False, 1.04)
    assert not guard.update(False, 1.1)
    desktop.capture.mouse_button_down.assert_not_called()
    assert not desktop.saved
    assert guard.update(True, 1.2)
    desktop.point = (1400, 500)
    assert guard.update(True, 1.22)
    assert not desktop.saved and guard.drag.origin is None
    desktop.held = False
    assert guard.update(True, 1.24)
    desktop.held = True
    assert guard.update(True, 1.26)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.28) and desktop.saved


@pytest.mark.parametrize("failure", ["read", "write", "forget"])
def test_release_retries_a_temporary_style_failure_only_while_the_window_still_has_our_marker(monkeypatch, failure):
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    desktop.held = True
    assert guard.update(True, 1)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.02)
    desktop.held = False
    with monkeypatch.context() as patch:
        if failure == "read":
            style = desktop.style
            patch.setattr(desktop, "style", lambda window: None if window == CHAT else style(window))
        elif failure == "write":
            set_style = desktop.set_style
            patch.setattr(desktop, "set_style", lambda window, value: window != CHAT and set_style(window, value))
        else:
            forget = desktop.forget_style
            patch.setattr(desktop, "forget_style", lambda window: None if window == CHAT else forget(window))
        with pytest.raises(OSError):
            guard.update(True, 1.04)
    assert guard.overlays == {CHAT} and desktop.saved_style(CHAT)
    assert guard.update(True, 1.55)
    assert desktop.styles == original and not desktop.saved and not guard.overlays


def test_temporary_loss_of_a_saved_overlay_during_drag_still_restores_it_on_release(monkeypatch):
    desktop = Desktop()
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    desktop.held = True
    assert guard.update(True, 1)
    desktop.point = (1750, 400)
    assert guard.update(True, 1.02)
    with monkeypatch.context() as patch:
        style = desktop.style
        patch.setattr(desktop, "style", lambda window: None if window == TOUCH else style(window))
        assert not guard.update(True, 1.03)
    desktop.held = False
    assert guard.update(True, 1.04)
    assert desktop.styles == original and not desktop.saved and not guard.overlays


def test_drag_source_uses_capture_before_child_hit_and_checks_process():
    pointer = BoardPointer.__new__(BoardPointer)
    pointer.capture = SimpleNamespace(window={1: BOARD, 2: PET}.get)
    pointer.root = lambda hwnd, _: {11: 1, 22: 2}[hwnd]
    pointer.window_at = lambda _: 22

    def captured(_, info):
        info._obj.hwndCapture = 11
        return True

    pointer.thread_info = captured
    assert pointer.started_on_board(BOARD, (30, 30))
    assert not pointer.started_on_board(Window(1, 999), (30, 30))
    pointer.thread_info = lambda *_: False
    assert not pointer.started_on_board(BOARD, (30, 30))
    pointer.window_at = lambda _: 11
    assert pointer.started_on_board(BOARD, (30, 30))


def test_focus_change_during_pet_drag_waits_for_release_before_accepting_a_board_drag():
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")
    desktop.target, desktop.held = PET, True
    assert guard.update(True, 1)
    desktop.foreground = None
    assert not guard.update(True, 1.1)
    desktop.target = desktop.foreground = BOARD
    assert guard.update(True, 1.2)
    desktop.point = (200, 50)
    assert guard.update(True, 1.3)
    assert not desktop.saved and guard.drag.origin is None
    desktop.held = False
    assert guard.update(True, 1.4)
    desktop.held = True
    assert guard.update(True, 1.5)
    desktop.point = (100, 50)
    assert guard.update(True, 1.6)
    assert desktop.saved
    desktop.foreground = None
    assert not guard.update(True, 1.7)
    assert not desktop.saved and guard.drag.origin is None


@pytest.mark.parametrize("exit_path", ["switch_window", "end_companion", "shutdown"])
def test_restore_clears_only_bits_added_by_the_plugin(exit_path):
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")

    desktop.held = True
    assert guard.update(True, 0.95)
    desktop.point = (40, 60)
    assert guard.update(True, 1.0)
    assert desktop.styles[PET] == WS_EX_TOPMOST | MOUSE_PASSTHROUGH
    assert desktop.styles[TOUCH] == MOUSE_PASSTHROUGH
    desktop.styles[PET] |= APP_WINDOW

    if exit_path == "shutdown":
        guard.restore()
    else:
        desktop.foreground = None if exit_path == "switch_window" else BOARD
        assert not guard.update(exit_path == "switch_window", 2.0)

    assert desktop.styles == {PET: WS_EX_TOPMOST | APP_WINDOW, TOUCH: WS_EX_LAYERED, UNRELATED: APP_WINDOW}
    assert not guard.overlays
    assert not desktop.saved


def test_hidden_overlay_restores_and_reused_window_handle_stays_untouched():
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1.0, always_pass=True)

    replacement = Window(TOUCH.handle, UNRELATED.process_id)
    del desktop.styles[TOUCH]
    desktop.styles[replacement] = APP_WINDOW
    desktop.visible.clear()

    assert not guard.update(True, 2.0, always_pass=True)
    assert desktop.styles[PET] == WS_EX_TOPMOST
    assert desktop.styles[replacement] == APP_WINDOW
    assert not guard.overlays


def test_unrecognized_host_layout_is_visible_and_chat_still_works(tmp_path, monkeypatch):
    renamed_worker = tmp_path / "custom" / "worker.exe"
    assert desktop_executable(str(renamed_worker)) is None
    session = CompanionSession(Mock())
    monkeypatch.setattr(GameMousePassthrough, "for_current_host", lambda _: None)
    GameInputMonitor(session, session.host.logger)._watch_game_input()

    assert asyncio.run(session.companion(action="start"))["mode"] == "quiet"
    state = asyncio.run(session.companion(action="status"))
    assert state["mouse_passthrough_issue"] == "host_layout"
    assert "mouse_passthrough" not in state


@pytest.mark.parametrize("error", [OSError("window is being recreated"), RuntimeError("window not ready")])
def test_mouse_monitor_recovers_after_a_temporary_window_failure(monkeypatch, error):
    session = CompanionSession(Mock())
    session.input_enabled = True
    guard = Mock(game=BOARD)
    guard.update.side_effect = [error, True]
    monkeypatch.setattr(GameMousePassthrough, "for_current_host", lambda _: guard)
    monitor = GameInputMonitor(session, session.host.logger)

    def advance(_seconds):
        state = asyncio.run(session.companion(action="status"))
        if guard.update.call_count == 1:
            assert state["mouse_passthrough_issue"] == "failed"
            assert "mouse_passthrough" not in state
        else:
            assert "mouse_passthrough_issue" not in state
            assert state["mouse_passthrough"] is True
            monitor._shutdown.set()

    monkeypatch.setattr(monitor._shutdown, "wait", advance)
    monitor._watch_game_input()
    assert guard.update.call_count == 2
    guard.restore.assert_called_once()


def test_desktop_interaction_returns_when_the_same_window_is_no_longer_a_board():
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1.0, always_pass=True)

    desktop.capture.title = lambda _: "A different window title"
    assert not guard.update(True, 2.0, always_pass=True)
    assert desktop.styles == {PET: WS_EX_TOPMOST, TOUCH: WS_EX_LAYERED, UNRELATED: APP_WINDOW}


def test_panel_can_restore_pet_interaction_without_losing_match_or_stopping_watch(monkeypatch):
    session = CompanionSession(Mock())
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.match.update({"round": "4-2", "opening_encounter": "黄金终章"}, "player", 0)
        assert guard.update(session.input_enabled, 1)
        await session.companion(action="restore_mouse")
        assert not guard.update(session.input_enabled, 2)
        assert desktop.styles[PET] == WS_EX_TOPMOST
        assert session.mode == "watching"
        assert session.match.current_round == "4-2"

        await session.companion(action="pass_mouse")
        assert guard.update(session.input_enabled, 3, always_pass=session.input_always_pass)
        assert desktop.saved
        result = await YuiJccCompanion.companion_control(SimpleNamespace(session=session), action="auto_mouse")
        assert result.unwrap()["mouse_assist"]
        assert not (await session.companion(action="status"))["mouse_always_pass"]
        assert guard.update(session.input_enabled, 3.05, always_pass=session.input_always_pass)
        assert not desktop.saved and desktop.styles[PET] == WS_EX_TOPMOST
        await session.companion(action="quiet")
        assert guard.update(session.input_enabled, 4)
        assert session.mode == "quiet"
        await session.companion(action="stop")
        assert not guard.update(session.input_enabled, 5)
        assert desktop.styles[TOUCH] == WS_EX_LAYERED

    asyncio.run(check())


@pytest.mark.parametrize("entry", ["start", "watch"])
def test_companion_entries_enable_mouse_protection_and_keep_manual_override(entry, monkeypatch):
    session = CompanionSession(Mock())
    monkeypatch.setattr(session, "_capture_problem", lambda: "")

    async def check():
        await session.companion(action=entry, from_panel=True)
        assert session.input_enabled
        await session.companion(action="restore_mouse")
        assert not session.input_enabled
        await session.companion(action="quiet" if entry == "watch" else "watch", from_panel=True)
        assert not session.input_enabled
        await session.companion(action="pass_mouse")
        assert session.input_enabled
        session.expire_watch(float("inf"))
        assert session.input_enabled
        await session.companion(action="stop")
        assert not session.input_enabled

    asyncio.run(check())


def test_console_overlay_is_discovered_without_a_touch_window():
    other_chat = Window(6, 31)
    not_topmost = Window(7, 21)
    unrelated = Window(8, 21)
    overlay = DesktopWindows.__new__(DesktopWindows)
    overlay.capture = SimpleNamespace(
        title=lambda window: {
            PET: PET_TITLE,
            CHAT: "YUI" + CHAT_TITLE_SUFFIX,
            other_chat: "Other" + CHAT_TITLE_SUFFIX,
            not_topmost: "Hidden" + CHAT_TITLE_SUFFIX,
            unrelated: "Other N.E.K.O. window",
        }[window],
    )
    overlay.windows_by_class = lambda name, title=None: (
        [PET, CHAT, other_chat, not_topmost, unrelated] if name == PET_CLASS else []
    )
    overlay.overlaps = lambda window, game: game == BOARD
    overlay.style = lambda window: 0 if window == not_topmost else WS_EX_TOPMOST
    overlay.belongs_to_host = lambda window: window != other_chat

    assert overlay.visible_overlays(BOARD) == {PET, CHAT}


@pytest.mark.parametrize("owner_overlaps", [False, True])
def test_touch_layer_has_its_own_bounds_and_stays_bound_to_the_verified_owner(owner_overlaps):
    desktop = Desktop()
    foreign_touch = Window(6, UNRELATED.process_id)
    foreign_owner = Window(7, UNRELATED.process_id)
    overlay = DesktopWindows.__new__(DesktopWindows)
    overlay.capture = SimpleNamespace(window={PET.handle: PET, foreign_owner.handle: foreign_owner}.get)
    overlay.host_windows = lambda: iter([PET])
    overlay.windows_by_class = lambda name, title: [TOUCH, foreign_touch]
    overlay.style = lambda window: 0
    overlay.overlaps = lambda window, game: window != PET or owner_overlaps
    overlay.get_window = lambda handle, kind: PET.handle
    desktop.visible_overlays = overlay.visible_overlays
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1, always_pass=True)
    assert guard.overlays == {TOUCH}
    assert desktop.styles[TOUCH] == MOUSE_PASSTHROUGH
    assert desktop.styles[PET] == WS_EX_TOPMOST

    overlay.get_window = lambda handle, kind: foreign_owner.handle
    assert not guard.update(True, 2, always_pass=True)
    assert desktop.styles[TOUCH] == WS_EX_LAYERED
    assert not desktop.saved


def test_mouse_passthrough_can_be_enabled_before_starting_companion():
    session = CompanionSession(Mock())
    assert session.input_enabled

    async def check():
        await session.companion(action="restore_mouse")
        assert not session.input_enabled
        result = await session.companion(action="pass_mouse")
        assert result == {"mode": "idle", "mouse_assist": True}
        await session.companion(action="restore_mouse")
        assert session.mode == "idle"
        assert not session.input_enabled

    asyncio.run(check())


def test_lowered_chat_stays_behind_board_when_host_reclaims_mouse():
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1, always_pass=True)
    assert not desktop.styles[CHAT] & WS_EX_TOPMOST
    desktop.styles[CHAT] &= ~MOUSE_PASSTHROUGH
    assert guard.update(True, 2, always_pass=True)
    assert not desktop.styles[CHAT] & WS_EX_TOPMOST
    assert desktop.saved_style(CHAT) & WS_EX_TOPMOST
    assert not guard.update(False, 3)
    assert desktop.styles[CHAT] == WS_EX_TOPMOST
    assert not guard.overlays


@pytest.mark.parametrize("trigger", ["timer", "keys"])
def test_reposition_restores_pet_touch_and_chat_and_waits_for_release(trigger):
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST | WS_EX_LAYERED
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1, always_pass=True)
    protected = desktop.styles.copy()
    desktop.chord = trigger == "keys"
    until = 22 if trigger == "timer" else 0
    desktop.held = True
    assert guard.update(True, 2, adjust_until=until)
    assert desktop.styles == protected and not guard.adjusting
    desktop.held = False
    assert not guard.update(True, 2.05, adjust_until=until)
    assert desktop.styles == original and guard.adjusting and not desktop.saved
    desktop.held = True
    desktop.chord = False
    assert not guard.update(True, 23, adjust_until=until)
    assert desktop.styles == original
    desktop.foreground = CHAT
    assert not guard.update(True, 23.05)
    desktop.foreground = BOARD
    assert not guard.update(True, 23.10)
    desktop.held = False
    assert guard.update(True, 23.15, always_pass=True)
    assert not guard.adjusting and desktop.styles == protected
    guard.restore()
    assert desktop.styles == original


def test_position_chord_is_only_checked_on_the_board_and_excludes_altgr():
    desktop = Desktop()
    desktop.capture.position_chord = Mock(return_value=True)
    desktop.capture.title = lambda _: "Other app"
    guard = GameMousePassthrough(desktop, "")
    assert not guard.update(True, 0)
    assert not guard.update(False, 1)
    desktop.capture.position_chord.assert_not_called()
    pressed = {0x11, 0xA5}
    api = desktop_input.Windows.__new__(desktop_input.Windows)
    api.get_key_state = lambda code: 0x8000 if code in pressed else 0
    assert not api.position_chord()
    pressed.add(0xA4)
    assert api.position_chord()


def test_releasing_drag_on_desktop_clears_temporary_adjustment():
    desktop = Desktop()
    guard = GameMousePassthrough(desktop, "")
    desktop.chord = True
    assert not guard.update(True, 1) and guard.adjusting
    desktop.held = True
    desktop.foreground = None
    desktop.chord = False
    assert not guard.update(True, 1.1) and guard.adjusting
    desktop.held = False
    assert not guard.update(True, 1.2) and not guard.adjusting
    desktop.foreground = BOARD
    assert guard.update(True, 1.3)


def test_panel_and_voice_share_position_timer_without_restarting_match(monkeypatch):
    clock = SimpleNamespace(now=10.0)
    monkeypatch.setattr(companion, "time", SimpleNamespace(monotonic=lambda: clock.now))
    session = CompanionSession(Mock())
    plugin = SimpleNamespace(session=session)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")

    async def check():
        await session.companion(action="watch", from_panel=True)
        session.match.update({"round": "3-2", "gold": 54}, "player", clock.now)
        identity = session.decision_context()
        deadline = session.watch_until
        result = await YuiJccCompanion.companion_control(plugin, action="adjust_position")
        assert result.unwrap()["position_seconds"] == 20
        clock.now += 6.2
        assert (await session.companion(action="status"))["position_seconds"] == 14
        await session.companion(action="finish_position")
        assert session.input_enabled and session.position_until == 0
        await session.companion(action="adjust_position")
        clock.now += 21
        assert "position_seconds" not in await session.companion(action="status")
        assert session.mode == "watching" and session.watch_until == deadline
        assert session.decision_context() == identity and session.match.view(clock.now)[0]["gold"] == 54
        await session.companion(action="adjust_position")
        await session.companion(action="restore_mouse")
        assert not session.input_enabled and not session.position_until
        await session.companion(action="adjust_position")
        assert not session.input_enabled and not session.position_until
        await session.companion(action="pass_mouse")
        await session.companion(action="adjust_position")
        session.pause_for_game_exit()
        assert not session.position_until

    asyncio.run(check())


def test_disabling_passthrough_retries_failed_chat_restore(monkeypatch):
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    guard = GameMousePassthrough(desktop, "")
    assert guard.update(True, 1, always_pass=True)

    with monkeypatch.context() as patch:
        patch.setattr(desktop, "restore_chat", lambda _: False)
        with pytest.raises(OSError):
            guard.update(False, 2)
    assert guard.overlays == {CHAT}
    assert desktop.saved_style(CHAT) & WS_EX_TOPMOST
    assert not guard.update(False, 3)
    assert desktop.styles == original
    assert not desktop.saved
    assert not guard.overlays


def test_restart_recovers_saved_click_through_and_chat_order_before_the_next_board():
    desktop = Desktop()
    desktop.styles[CHAT] = WS_EX_TOPMOST
    desktop.visible.add(CHAT)
    original = desktop.styles.copy()
    first_worker = GameMousePassthrough(desktop, "")
    assert first_worker.update(True, 1, always_pass=True)
    assert desktop.saved_style(TOUCH)
    assert not desktop.styles[CHAT] & WS_EX_TOPMOST

    restarted_worker = GameMousePassthrough(desktop, "")
    restarted_worker.recover()
    assert desktop.styles == original
    assert not desktop.saved
    assert not restarted_worker.overlays


def test_failed_recovery_keeps_saved_style_for_a_retry():
    desktop = Desktop()
    original = desktop.styles.copy()
    assert GameMousePassthrough(desktop, "").update(True, 1, always_pass=True)

    restarted_worker = GameMousePassthrough(desktop, "")
    set_style = desktop.set_style
    desktop.set_style = Mock(side_effect=OSError("temporarily denied"))
    with pytest.raises(OSError):
        restarted_worker.recover()
    assert desktop.saved_style(PET)
    assert desktop.saved_style(TOUCH)

    desktop.set_style = set_style
    restarted_worker.recover()
    assert desktop.styles == original
    assert not desktop.saved


@pytest.mark.skipif(sys.platform != "win32", reason="Uses local test windows and native mouse hit testing")
def test_native_chat_overlay_passes_mouse_to_board_and_restores(monkeypatch):
    win32gui = pytest.importorskip("win32gui")
    window_class = win32gui.WNDCLASS()
    window_class.lpszClassName = "JccMousePassthroughTest"
    window_class.lpfnWndProc = win32gui.DefWindowProc
    atom = win32gui.RegisterClass(window_class)
    handles = []
    guard = None
    api = windows_api()
    foreground_before = api.foreground()
    try:
        for title, x, width in (("Jcc test board", 20, 38), ("Unrelated test overlay", 62, 18),
                                ("YUI" + CHAT_TITLE_SUFFIX, 40, 18)):
            handle = win32gui.CreateWindowEx(
                WS_EX_TOPMOST | WS_EX_LAYERED | 0x08000000,
                atom, title, 0x80000000, x, 40, width, 18, 0, 0, 0, None,
            )
            handles.append(handle)
            win32gui.SetLayeredWindowAttributes(handle, 0, 255, 2)
            win32gui.ShowWindow(handle, 4)
        board, unrelated, chat = (api.window(handle) for handle in handles)
        assert board and unrelated and chat
        capture = SimpleNamespace(
            window=api.window,
            position_chord=lambda: False,
            mouse_button_down=lambda: False,
            title=lambda window: "jkchess_hd" if window == board else api.title(window),
            executable=lambda window: r"C:\Games\jkchess_hd.exe" if window == board else api.executable(window),
            foreground=lambda: board,
        )
        monkeypatch.setattr(desktop_input, "PET_CLASS", window_class.lpszClassName)
        native = DesktopWindows(capture, Path(api.executable(chat)))
        assert native.visible_overlays(board) == {chat}
        before = native.style(chat)
        unrelated_before = native.style(unrelated)
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle

        guard = GameMousePassthrough(native, "")
        assert guard.update(True, 1)
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle
        # The machine's actual foreground thread may be capturing a mouse
        # elsewhere. Only use our own test windows for the hit test.
        native.pointer.thread_info = lambda *_: False
        native.pointer.position = lambda: (45, 45)
        capture.mouse_button_down = lambda: True
        assert guard.update(True, 1.005)
        native.pointer.position = lambda: (25, 45)
        assert guard.update(True, 1.01)
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle
        capture.mouse_button_down = lambda: False
        assert guard.update(True, 1.015)
        capture.mouse_button_down = lambda: True
        assert guard.update(True, 1.02)
        native.pointer.position = lambda: (45, 45)
        assert guard.update(True, 1.03)
        assert win32gui.WindowFromPoint((45, 45)) == board.handle
        capture.mouse_button_down = lambda: False
        assert guard.update(True, 1.04)
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle
        assert native.style(chat) == before and not native.saved_style(chat)
        assert guard.update(True, 1.05, always_pass=True)
        assert win32gui.WindowFromPoint((45, 45)) == board.handle
        assert native.style(unrelated) == unrelated_before
        assert not native.style(chat) & WS_EX_TOPMOST
        native.set_style(chat, native.style(chat) & ~MOUSE_PASSTHROUGH)
        assert win32gui.WindowFromPoint((45, 45)) == board.handle
        assert guard.update(True, 2, always_pass=True)
        assert chat in guard.overlays
        assert not guard.update(True, 2.05, adjust_until=22)
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle
        assert native.style(chat) == before
        assert guard.update(True, 22, adjust_until=22, always_pass=True)
        assert win32gui.WindowFromPoint((45, 45)) == board.handle

        GameMousePassthrough(native, "").recover()
        assert native.style(chat) == before
        assert win32gui.WindowFromPoint((45, 45)) == chat.handle
        assert api.foreground() == foreground_before
    finally:
        if guard is not None:
            guard.restore()
        for handle in reversed(handles):
            win32gui.DestroyWindow(handle)
        win32gui.UnregisterClass(atom, 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Uses native Windows hit testing")
def test_native_host_touch_surface_is_tracked_outside_the_character_bounds(monkeypatch):
    win32gui = pytest.importorskip("win32gui")
    window_class = win32gui.WNDCLASS()
    window_class.lpszClassName = "JccTouchBoundsTest"
    window_class.lpfnWndProc = win32gui.DefWindowProc
    atom = win32gui.RegisterClass(window_class)
    api = windows_api()
    handles = []
    guard = None
    try:
        for title, x, size in (
            ("Jcc touch test board", 40, 64),
            (PET_TITLE, 114, 18),
            (TOUCH_TITLE, 62, 18),
        ):
            handle = win32gui.CreateWindowEx(
                WS_EX_TOPMOST | WS_EX_LAYERED | 0x08000000,
                atom, title, 0x80000000, x, 40, size, size, handles[1] if title == TOUCH_TITLE else 0, 0, 0, None,
            )
            handles.append(handle)
            win32gui.SetLayeredWindowAttributes(handle, 0, 255, 2)
            win32gui.ShowWindow(handle, 4)
        board, pet_handle, touch_handle = handles
        board_window = api.window(board)
        pet = api.window(pet_handle)
        touch = api.window(touch_handle)
        assert board_window and pet and touch
        capture = SimpleNamespace(
            window=api.window,
            position_chord=lambda: False,
            mouse_button_down=lambda: False,
            title=lambda window: "jkchess_hd" if window == board_window else api.title(window),
            executable=lambda window: r"C:\Games\jkchess_hd.exe" if window == board_window else api.executable(window),
            foreground=lambda: board_window,
        )
        monkeypatch.setattr(desktop_input, "PET_CLASS", window_class.lpszClassName)
        monkeypatch.setattr(desktop_input, "TOUCH_CLASS", window_class.lpszClassName)
        native = DesktopWindows(capture, Path(api.executable(pet)))
        guard = GameMousePassthrough(native, "")
        touch_before = native.style(touch)
        assert not native.overlaps(pet, board_window)
        assert win32gui.WindowFromPoint((65, 45)) == touch_handle
        assert guard.update(True, 1)
        assert win32gui.WindowFromPoint((65, 45)) == touch_handle
        assert guard.update(True, 1.02, always_pass=True)
        assert win32gui.WindowFromPoint((65, 45)) == board
        assert guard.overlays == {touch}

        capture.position_chord = lambda: True
        assert not guard.update(True, 1.05)
        assert win32gui.WindowFromPoint((65, 45)) == touch_handle
        capture.position_chord = lambda: False
        assert guard.update(True, 1.1, always_pass=True)
        assert win32gui.WindowFromPoint((65, 45)) == board
        assert not guard.update(False, 2)
        assert native.style(touch) == touch_before
        assert win32gui.WindowFromPoint((65, 45)) == touch_handle
    finally:
        if guard is not None:
            guard.restore()
        for handle in reversed(handles):
            win32gui.DestroyWindow(handle)
        win32gui.UnregisterClass(atom, 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Uses a local test window and the Windows style API")
def test_native_style_restore_touches_only_passthrough_bits():
    api = windows_api()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    create = user32.CreateWindowExW
    create.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    create.restype = wintypes.HWND
    destroy = user32.DestroyWindow
    destroy.argtypes = [wintypes.HWND]
    destroy.restype = wintypes.BOOL
    handle = create(WS_EX_TOPMOST, "Static", "Mouse style test", 0x80000000, 0, 0, 100, 100, None, None, None, None)
    assert handle
    try:
        window = api.window(handle)
        assert window is not None
        native = DesktopWindows(api, Path(sys.executable))
        desktop = Desktop()
        desktop.visible_overlays = lambda *_: {window}
        desktop.style = native.style
        desktop.set_style = native.set_style
        desktop.saved_style = native.saved_style
        desktop.save_style = native.save_style
        desktop.forget_style = native.forget_style
        desktop.recovery_windows = lambda: {window}
        guard = GameMousePassthrough(desktop, "")
        before = native.style(window)
        assert before is not None
        assert guard.update(True, 1, always_pass=True)
        assert native.style(window) == before | MOUSE_PASSTHROUGH
        assert native.saved_style(window)
        GameMousePassthrough(desktop, "").recover()
        assert native.style(window) == before
        assert not native.saved_style(window)
    finally:
        destroy(handle)
