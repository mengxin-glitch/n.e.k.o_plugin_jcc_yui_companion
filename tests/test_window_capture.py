import asyncio
import sys
import threading
import time
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image, ImageGrab
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, capture, window_capture
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.sdk.plugin import SdkError

BOARD = capture.Window(10, 41)


def _scene(black):
    image = Image.new("RGB", (640, 360), "#000000")
    image.paste("#fffdda", (0, 0, 640, 22))
    if not black:
        image.paste("#f0c389", (170, 80, 480, 260))
    return image


@pytest.fixture
def desktop(monkeypatch):
    api = Mock()
    api.foreground.return_value = BOARD
    api.mouse_button_down.return_value = False
    api.title.return_value = "jkchess_hd"
    api.executable.return_value = r"D:\game\jkchess_hd.exe"
    monkeypatch.setattr(capture, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(capture, "windows_api", lambda: api)
    primary = Mock(side_effect=lambda **kw: _scene(True))
    fallback = Mock(side_effect=lambda *args: _scene(False))
    monkeypatch.setattr(ImageGrab, "grab", primary)
    monkeypatch.setattr(capture, "grab_window", fallback)
    return api, primary, fallback


@pytest.mark.parametrize("fingerprint_only", [False, True])
def test_black_client_with_bright_border_uses_only_the_same_window(desktop, fingerprint_only):
    api, primary, fallback = desktop
    frame = capture.capture_game(fingerprint_only=fingerprint_only)
    assert frame.window == BOARD and len(frame.fingerprint) == 336
    assert bool(frame.jpeg) is not fingerprint_only
    primary.assert_called_once_with(window=BOARD.handle)
    fallback.assert_called_once_with(api, BOARD)


def test_ordinary_frame_does_not_open_a_second_capture_session(desktop):
    _, primary, fallback = desktop
    primary.side_effect = lambda **kw: _scene(False)
    assert capture.capture_game().jpeg
    fallback.assert_not_called()


@pytest.mark.parametrize("watching", [False, True])
@pytest.mark.parametrize("scenario", ["read", "timeout", "copy_error", "open_error"])
def test_graphics_wrappers_are_gone_before_winrt_uninitializes(desktop, monkeypatch, watching, scenario):
    api, _, _ = desktop
    refs, released = [], []

    class Resource:
        def __init__(self):
            refs.append(weakref.ref(self))

        def close(self):
            pass

        def try_get_next_frame(self):
            if scenario == "timeout":
                return None
            frame = Resource()
            frame.content_size = (640, 360)
            return frame

    @contextmanager
    def resources(window, ready):
        pool = Resource()
        if scenario == "open_error":
            raise OSError("device unavailable")
        yield [pool, (640, 360)]

    async def copy_frame(frame, size, ready):
        if scenario == "copy_error":
            raise OSError("surface unavailable")
        return _scene(False)

    runtime = SimpleNamespace(ApartmentType=SimpleNamespace(MULTI_THREADED=1), init_apartment=lambda kind: None,
                              uninit_apartment=lambda: released.append(all(ref() is None for ref in refs)))
    monkeypatch.setitem(sys.modules, "winrt.runtime", runtime)
    monkeypatch.setattr(window_capture, "_window_resources", resources)
    monkeypatch.setattr(window_capture, "_copy_frame", copy_frame)
    monkeypatch.setattr(window_capture, "FRAME_TIMEOUT", 0.06)
    scope = window_capture.WindowCapture(lambda window: True, watching=watching, plain_only=False)
    try:
        frame = scope.grab(api, BOARD)
        assert (frame is not None) == (scenario == "read")
        if frame is not None:
            frame.close()
    finally:
        scope.stop()
        scope.join()
    assert refs and released == [True]


@pytest.mark.parametrize("case", ["unsupported", "black", "switch", "drag", "lost_target", "launcher"])
def test_no_image_escapes_on_unverified_or_unreadable_window(desktop, case):
    api, primary, fallback = desktop
    if case == "launcher":
        api.title.return_value = "金铲铲之战PC版（BETA测试）"
        api.executable.return_value = r"D:\game\金铲铲之战PC版（BETA测试）.exe"
    elif case == "lost_target":
        api.executable.side_effect = [r"D:\game\jkchess_hd.exe", r"D:\other.exe"]
        assert capture.capture_game() is None
        fallback.assert_not_called()
        return
    else:
        def change(*args):
            if case == "switch":
                api.foreground.return_value = capture.Window(20, 42)
            if case == "drag":
                api.mouse_button_down.return_value = True
            return None if case == "unsupported" else _scene(case == "black")
        fallback.side_effect = change
    if case == "switch":
        assert capture.capture_game() is None
        return
    with pytest.raises(capture.CaptureUnavailable) as exc:
        capture.capture_game()
    expected = {"drag": LookStatus.MOUSE_BUSY, "launcher": LookStatus.LAUNCHER}
    assert exc.value.status == expected.get(case, LookStatus.DARK_FRAME)
    if case == "launcher":
        primary.assert_not_called()
        fallback.assert_not_called()


@pytest.fixture
def watch(desktop, monkeypatch):
    """Model a black GDI client with live GPU frames, without ever opening a real window."""
    api, primary, _ = desktop
    session = CompanionSession(Mock())
    session.host.config.set = AsyncMock()
    session.mode = "watching"
    session.vision_acknowledged = True
    session.match_board_pid = BOARD.process_id
    session.watch_until = time.monotonic() + 90
    scope = session.capture_scope()
    state = SimpleNamespace(api=api, session=session, scope=scope, primary=primary, opened=[], closed=[],
                            released=threading.Event(), frames=[], copies=[], owners=set(), failure=None)

    @contextmanager
    def open_window(window, ready):
        assert ready()
        state.owners.add(threading.get_ident())
        state.opened.append(window)
        size = (640, 360)

        def next_frame():
            if state.failure == "timeout":
                return None
            timestamp = 0 if state.failure in ("stale", "queued") else time.perf_counter()
            if state.failure == "queued":
                state.failure = None
            frame = SimpleNamespace(content_size=(500, 200) if state.failure == "resize" else size,
                                    system_relative_time=timedelta(seconds=timestamp), close=Mock())
            state.frames.append(frame)
            return frame

        try:
            yield SimpleNamespace(try_get_next_frame=next_frame), size
        finally:
            state.owners.add(threading.get_ident())
            state.closed.append(window)
            state.released.set()

    async def copy_frame(frame, size, ready):
        state.owners.add(threading.get_ident())
        state.copies.append(frame)
        image = _scene(False)
        image.paste("#007dee", (20, 80, 40 + 8 * len(state.copies), 260))
        return image

    monkeypatch.setattr(window_capture, "_open_window", open_window)
    monkeypatch.setattr(window_capture, "_copy_frame", copy_frame)
    monkeypatch.setattr(window_capture, "FOCUS_CHECK", 0.01)
    try:
        yield state
    finally:
        scope.stop()
        scope.join()
        session.retire_capture()
        assert state.opened == state.closed
        assert all(frame.close.call_count == 1 for frame in state.frames)


def test_ten_checks_use_one_session_and_ten_distinct_frames(watch):
    fingerprints = set()
    for index in range(10):
        only = index % 2 == 0
        frame = capture.capture_game("", watch.scope, fingerprint_only=only)
        assert bool(frame.jpeg) is not only
        fingerprints.add(frame.fingerprint)
    assert len(fingerprints) == 10
    watch.primary.assert_called_once_with(window=BOARD.handle)
    assert watch.opened == [BOARD] and not watch.closed
    stats = watch.scope.diagnostics()
    assert stats["dark"] == stats["opened"] == 1 and stats["reused"] == 9 and stats["graphics"] == 10
    assert stats["active"] and all(type(v) in (bool, int) for v in stats.values())


def test_voice_and_timer_from_different_threads_share_a_single_gpu_owner(watch):
    with ThreadPoolExecutor(2) as executor:
        futures = [executor.submit(capture.capture_game, "", watch.scope, fingerprint_only=only) for only in (True, False)]
        assert [bool(f.result().jpeg) for f in futures] == [False, True]
    watch.scope.stop()
    watch.scope.join()
    assert len(watch.owners) == 1 and watch.opened == watch.closed == [BOARD]


def test_old_queued_frame_is_closed_and_replaced_by_a_fresh_shop(watch):
    assert capture.capture_game("", watch.scope).jpeg
    watch.failure = "queued"
    assert capture.capture_game("", watch.scope).jpeg
    assert len(watch.frames) == 3 and watch.copies == [watch.frames[0], watch.frames[2]]
    assert watch.opened == [BOARD] and not watch.closed


def test_black_graphics_frame_releases_the_pool_and_retries_ordinary_capture(watch, monkeypatch):
    assert capture.capture_game("", watch.scope).jpeg
    monkeypatch.setattr(window_capture, "_copy_frame", AsyncMock(return_value=_scene(True)))
    with pytest.raises(capture.CaptureUnavailable) as exc:
        capture.capture_game("", watch.scope)
    assert exc.value.status == LookStatus.DARK_FRAME and watch.released.wait(1)
    assert watch.scope.diagnostics()["failed"] == 1
    watch.primary.side_effect = lambda **kw: _scene(False)
    assert capture.capture_game("", watch.scope).jpeg
    assert watch.opened == watch.closed == [BOARD]


def test_one_look_releases_the_session_before_returning_and_only_applies_to_its_request(watch, monkeypatch):
    session = watch.session
    session.set_mode("quiet")
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    asyncio.run(session.companion(action="look", from_panel=True))
    scope = session.capture_scope()
    assert not scope.watching and capture.capture_game("", scope).jpeg
    assert watch.opened == watch.closed == [BOARD]
    assert scope.diagnostics()["opened"] == 1 and not scope.active(BOARD)
    session.pending_look = None
    assert capture.capture_game("", scope) is None
    watch.primary.assert_called_once()


def test_rechecking_a_question_does_not_restart_capture_or_extend_watch(watch, monkeypatch):
    session = watch.session
    until = session.watch_until
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    assert capture.capture_game("", watch.scope).jpeg
    asyncio.run(session.companion(action="look", from_panel=True))
    assert session.capture_scope() is watch.scope and session.watch_until == until
    assert capture.capture_game("", watch.scope).jpeg
    assert watch.opened == [BOARD]


@pytest.mark.parametrize("event", ["quiet", "exit", "reset", "expired", "lost_focus", "revoked", "idle", "outcome", "confirm"])
def test_release_without_another_capture_request(watch, event, monkeypatch):
    session = watch.session
    assert capture.capture_game("", watch.scope).jpeg
    if event == "quiet":
        session.set_mode("quiet")
    elif event == "exit":
        session.pause_for_game_exit()
    elif event == "reset":
        session.reset_match()
    elif event == "expired":
        session.expire_watch(session.watch_until)
    elif event == "lost_focus":
        watch.api.foreground.return_value = None
    elif event == "revoked":
        session.vision_acknowledged = False
    elif event == "idle":
        monkeypatch.setattr(window_capture, "IDLE_SECONDS", 0)
    elif event == "outcome":
        session.match_outcome = "match_loss"
    else:
        session.require_match_confirmation()
    assert watch.released.wait(1) and not watch.scope.active(BOARD)
    if event != "idle":
        assert capture.capture_game("", watch.scope) is None
    assert watch.opened == watch.closed == [BOARD]


def test_drag_skips_all_reads_and_reuses_only_after_release(watch):
    assert capture.capture_game("", watch.scope).jpeg
    watch.api.mouse_button_down.return_value = True
    with pytest.raises(capture.MouseBusy):
        capture.capture_game("", watch.scope)
    assert len(watch.frames) == 1 and not watch.closed
    watch.api.mouse_button_down.return_value = False
    assert capture.capture_game("", watch.scope).jpeg
    assert len(watch.copies) == 2 and watch.opened == [BOARD]


def test_drag_interrupting_first_copy_does_not_reopen_the_system_border(watch, monkeypatch):
    original = window_capture._copy_frame

    async def click_during_copy(*args):
        watch.api.mouse_button_down.return_value = True
        return _scene(False)

    monkeypatch.setattr(window_capture, "_copy_frame", click_during_copy)
    with pytest.raises(capture.MouseBusy):
        capture.capture_game("", watch.scope)
    assert not watch.released.wait(.08)
    monkeypatch.setattr(window_capture, "_copy_frame", original)
    watch.api.mouse_button_down.return_value = False
    assert capture.capture_game("", watch.scope).jpeg
    assert watch.opened == [BOARD] and watch.scope.diagnostics()["reused"] == 1


def test_system_only_bypasses_basic_grabs_and_ends_with_the_watch(watch):
    session = watch.session
    plugin = SimpleNamespace(session=session)
    assert asyncio.run(YuiJccCompanion.companion_control(plugin, "capture_system")).is_ok()
    scope = session.capture_scope()
    try:
        assert scope.system_only and session.system_capture_only
        assert not watch.scope.allowed(BOARD)
        assert capture.capture_game("", scope).jpeg
        assert capture.capture_game("", scope).jpeg
        assert watch.opened == [BOARD] and scope.diagnostics()["reused"] == 1
        watch.primary.assert_not_called()
        assert asyncio.run(YuiJccCompanion.companion_control(plugin, "capture_system")).is_ok()
        assert session.capture_scope() is scope
        session.expire_watch(session.watch_until)
        assert not session.system_capture_only and not scope.allowed(BOARD)
        assert watch.released.wait(1)
        session.host.config.set.assert_not_awaited()
    finally:
        scope.stop()
        scope.join()


def test_system_only_does_not_fall_back_on_timeout_or_skip_mouse_guard(watch, monkeypatch):
    session = watch.session
    assert asyncio.run(session.set_capture_method("capture_system")).is_ok()
    scope = session.capture_scope()
    monkeypatch.setattr(window_capture, "FRAME_TIMEOUT", .06)
    watch.api.mouse_button_down.return_value = True
    with pytest.raises(capture.MouseBusy):
        capture.capture_game("", scope)
    assert not watch.opened
    watch.api.mouse_button_down.return_value = False
    watch.failure = "timeout"
    for _ in range(2):
        with pytest.raises(capture.CaptureUnavailable):
            capture.capture_game("", scope)
    assert watch.opened == [BOARD]
    watch.primary.assert_not_called()
    assert asyncio.run(session.set_capture_method("capture_auto")).is_ok()
    assert not session.system_capture_only and session.mode == "watching"
    assert scope is not session.capture_scope()
    session.host.config.set.assert_not_awaited()


@pytest.mark.parametrize("block", ["quiet", "idle", "expired", "revoked", "plain_only", "new_match", "waiting", "ended"])
def test_system_only_cannot_grant_permission_or_override_an_opt_out(watch, block):
    session = watch.session
    if block in ("quiet", "idle"):
        session.set_mode(block)
    elif block == "expired":
        session.watch_until = time.monotonic() - 1
    elif block == "revoked":
        session.vision_acknowledged = False
    elif block == "plain_only":
        session.plain_capture_only = True
    elif block == "new_match":
        session.require_match_confirmation()
    elif block == "waiting":
        session.waiting_for_board = True
    else:
        session.match_outcome = "match_win"
    assert asyncio.run(session.set_capture_method("capture_system")).is_err()
    assert not session.system_capture_only and not watch.opened
    session.host.config.set.assert_not_awaited()


def test_process_change_or_reused_handle_never_gets_a_frame_from_the_old_game(watch):
    assert capture.capture_game("", watch.scope).jpeg
    watch.api.foreground.return_value = capture.Window(BOARD.handle, 1234)
    assert capture.capture_game("", watch.scope) is None
    assert watch.released.wait(1)
    watch.primary.assert_called_once()
    replacement = capture.Window(900, BOARD.process_id)
    watch.api.foreground.return_value = replacement
    assert capture.capture_game("", watch.scope).window == replacement
    assert watch.opened == [BOARD, replacement]


@pytest.mark.parametrize("failure", ["timeout", "resize", "stale"])
def test_failed_pool_discards_old_frames_and_does_not_flash_on_immediate_retry(watch, failure, monkeypatch):
    assert capture.capture_game("", watch.scope).jpeg
    monkeypatch.setattr(window_capture, "FRAME_TIMEOUT", 0.06)
    watch.failure = failure
    for _ in range(2):
        with pytest.raises(capture.CaptureUnavailable) as exc:
            capture.capture_game("", watch.scope)
        assert exc.value.status == LookStatus.DARK_FRAME
    assert len(watch.copies) == 1 and watch.opened == watch.closed == [BOARD]
    watch.primary.side_effect = lambda **kw: _scene(False)
    assert capture.capture_game("", watch.scope).jpeg


def test_stop_during_copy_drops_inflight_pixels_without_deadlock(watch, monkeypatch):
    entered, resume = threading.Event(), threading.Event()

    async def copy_frame(*args):
        entered.set()
        assert resume.wait(1)
        return _scene(False)

    monkeypatch.setattr(window_capture, "_copy_frame", copy_frame)
    with ThreadPoolExecutor(1) as executor:
        pending = executor.submit(capture.capture_game, "", watch.scope)
        assert entered.wait(1)
        with watch.session.lock:
            watch.session.set_mode("quiet")
        resume.set()
        assert pending.result(timeout=2) is None
    assert watch.released.wait(1)


def test_panel_plain_only_is_persistent_stops_pool_and_never_opens_another(watch):
    session = watch.session
    plugin = SimpleNamespace(session=session)
    assert capture.capture_game("", watch.scope).jpeg
    assert asyncio.run(YuiJccCompanion.companion_control(plugin, "capture_plain")).is_ok()
    assert session.mode == "watching" and watch.closed == [BOARD]
    session.host.config.set.assert_awaited_once_with("companion.plain_capture_only", True, timeout=3.0)
    session.host.config.dump = AsyncMock(return_value={"companion": {"plain_capture_only": True}})
    restored = CompanionSession(session.host)
    assert asyncio.run(restored.load_settings()) and restored.plain_capture_only
    assert restored.mode == "idle" and not restored.vision_acknowledged
    with pytest.raises(capture.CaptureUnavailable):
        capture.capture_game("", session.capture_scope())
    assert watch.opened == [BOARD]
    session.host.config.set.side_effect = SdkError("offline")
    assert asyncio.run(YuiJccCompanion.companion_control(plugin, "capture_auto")).is_err()
    assert session.plain_capture_only
    session.host.config.set.side_effect = None
    assert asyncio.run(YuiJccCompanion.companion_control(plugin, "capture_auto")).is_ok()
    assert not session.plain_capture_only
    assert not session.capture_scope().active(BOARD)
