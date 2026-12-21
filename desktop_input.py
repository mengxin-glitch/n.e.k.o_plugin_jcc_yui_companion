"""Let mouse input reach the game through the N.E.K.O. desktop overlays."""

from __future__ import annotations

import asyncio
import ctypes
import sys
import time
from collections.abc import Collection
from ctypes import wintypes
from pathlib import Path
from threading import Event, Thread
from typing import TYPE_CHECKING

from .board_drag import BoardDrag, BoardPointer
from .capture import Window, Windows, is_board_target, normalize_executable, windows_api

if TYPE_CHECKING:
    from .companion import CompanionSession

PET_CLASS = "Chrome_WidgetWin_1"
PET_TITLE = "Project N.E.K.O."
CHAT_TITLE_SUFFIX = " Terminal - Project N.E.K.O."
TOUCH_CLASS = "Static"
TOUCH_TITLE = "N.E.K.O. touch input"
GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
MOUSE_PASSTHROUGH = WS_EX_LAYERED | WS_EX_TRANSPARENT
STYLE_PROPERTY = "jcc_yui_companion.mouse.original_style.v1"
# A saved zero mask still needs a non-null window property.
SAVED_STYLE = 1
ERROR_INVALID_WINDOW_HANDLE = 1400
INPUT_RETRY_SECONDS = 0.5
MAX_UNEXPECTED_FAILURES = 4
MONITOR_RESTART_SECONDS = 30
HWND_BOTTOM = 1
HWND_TOPMOST = -1
POSITION_WITHOUT_ACTIVATING = 0x0001 | 0x0002 | 0x0010 | 0x0200


def desktop_executable(worker: str) -> Path | None:
    path = Path(worker).resolve()
    if (
        path.name.casefold() != "projectneko_server.exe"
        or path.parent.name.casefold() != "bin"
        or path.parent.parent.name.casefold() != "resources"
    ):
        return None
    desktop = path.parents[2] / "N.E.K.O.exe"
    return desktop if desktop.is_file() else None


class DesktopWindows:
    def __init__(self, capture: Windows, executable: Path):
        self.capture = capture
        self.executable = normalize_executable(str(executable))
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.pointer = BoardPointer(capture, user32)
        self.find_window = user32.FindWindowExW
        self.find_window.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        self.find_window.restype = wintypes.HWND
        self.get_window = user32.GetWindow
        self.get_window.argtypes = [wintypes.HWND, wintypes.UINT]
        self.get_window.restype = wintypes.HWND
        self.is_visible = user32.IsWindowVisible
        self.is_visible.argtypes = [wintypes.HWND]
        self.is_visible.restype = wintypes.BOOL
        self.get_rect = user32.GetWindowRect
        self.get_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.get_rect.restype = wintypes.BOOL
        self.get_window_long = user32.GetWindowLongW
        self.get_window_long.argtypes = [wintypes.HWND, ctypes.c_int]
        self.get_window_long.restype = wintypes.LONG
        self.set_window_long = user32.SetWindowLongW
        self.set_window_long.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        self.set_window_long.restype = wintypes.LONG
        self.set_window_pos = user32.SetWindowPos
        self.set_window_pos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        self.set_window_pos.restype = wintypes.BOOL
        self.get_prop = user32.GetPropW
        self.get_prop.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        self.get_prop.restype = wintypes.HANDLE
        self.set_prop = user32.SetPropW
        self.set_prop.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE]
        self.set_prop.restype = wintypes.BOOL
        self.remove_prop = user32.RemovePropW
        self.remove_prop.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        self.remove_prop.restype = wintypes.HANDLE

    def style(self, window: Window) -> int | None:
        if self.capture.window(window.handle) != window:
            return None
        ctypes.set_last_error(0)
        style = self.get_window_long(window.handle, GWL_EXSTYLE)
        if not style and (code := ctypes.get_last_error()):
            if code == ERROR_INVALID_WINDOW_HANDLE:
                return None
            raise ctypes.WinError(code)
        return style

    def set_style(self, window: Window, style: int) -> bool:
        if self.capture.window(window.handle) != window:
            return False
        ctypes.set_last_error(0)
        previous = self.set_window_long(window.handle, GWL_EXSTYLE, style)
        if not previous and (code := ctypes.get_last_error()):
            if code == ERROR_INVALID_WINDOW_HANDLE:
                return False
            raise ctypes.WinError(code)
        return True

    def saved_style(self, window: Window) -> int:
        if self.capture.window(window.handle) != window:
            return 0
        saved = self.get_prop(window.handle, STYLE_PROPERTY) or 0
        allowed = SAVED_STYLE | MOUSE_PASSTHROUGH | WS_EX_TOPMOST
        return saved if saved & SAVED_STYLE and not saved & ~allowed else 0

    def save_style(self, window: Window, style: int) -> bool:
        if self.capture.window(window.handle) != window:
            return False
        ctypes.set_last_error(0)
        if self.set_prop(window.handle, STYLE_PROPERTY, style):
            return True
        code = ctypes.get_last_error()
        if code == ERROR_INVALID_WINDOW_HANDLE:
            return False
        raise ctypes.WinError(code)

    def forget_style(self, window: Window):
        if self.capture.window(window.handle) != window:
            return
        ctypes.set_last_error(0)
        if not self.remove_prop(window.handle, STYLE_PROPERTY):
            code = ctypes.get_last_error()
            if code and code != ERROR_INVALID_WINDOW_HANDLE:
                raise ctypes.WinError(code)

    def overlaps(self, pet: Window, game: Window) -> bool:
        pet_bounds, game_bounds = wintypes.RECT(), wintypes.RECT()
        return (
            self.is_visible(pet.handle)
            and self.get_rect(pet.handle, ctypes.byref(pet_bounds))
            and self.get_rect(game.handle, ctypes.byref(game_bounds))
            and max(pet_bounds.left, game_bounds.left) < min(pet_bounds.right, game_bounds.right)
            and max(pet_bounds.top, game_bounds.top) < min(pet_bounds.bottom, game_bounds.bottom)
        )

    def _position(self, window: Window, after: int) -> bool:
        if self.capture.window(window.handle) != window:
            return False
        ctypes.set_last_error(0)
        if not self.set_window_pos(window.handle, after, 0, 0, 0, 0, POSITION_WITHOUT_ACTIVATING):
            code = ctypes.get_last_error()
            # Without an error code there is nothing to report; keep the saved style so a later pass retries.
            if code in (0, ERROR_INVALID_WINDOW_HANDLE):
                return False
            raise ctypes.WinError(code)
        return True

    def is_chat(self, window: Window) -> bool:
        return self.capture.title(window).endswith(CHAT_TITLE_SUFFIX)

    def lower_chat(self, window: Window) -> bool:
        return self.is_chat(window) and self._position(window, HWND_BOTTOM)

    def restore_chat(self, window: Window) -> bool:
        return self._position(window, HWND_TOPMOST)

    def windows_by_class(self, window_class: str, title: str | None = None):
        handle = None
        while handle := self.find_window(None, handle, window_class, title):
            if window := self.capture.window(handle):
                yield window

    def belongs_to_host(self, window: Window) -> bool:
        path = self.capture.executable(window)
        return bool(path and normalize_executable(str(Path(path).resolve())) == self.executable)

    def host_windows(self):
        for window in self.windows_by_class(PET_CLASS):
            if (self.capture.title(window) == PET_TITLE or self.is_chat(window)) and self.belongs_to_host(window):
                yield window

    def touch_windows(self, owners: Collection[Window]):
        for touch in self.windows_by_class(TOUCH_CLASS, TOUCH_TITLE):
            owner = self.capture.window(self.get_window(touch.handle, GW_OWNER))
            if owner is not None and owner in owners and owner.process_id == touch.process_id:
                yield touch

    def recovery_windows(self) -> set[Window]:
        owners = set(self.host_windows())
        return owners.union(self.touch_windows(owners))

    def visible_overlays(self, game: Window, managed: Collection[Window] = ()) -> set[Window]:
        owners = set(self.host_windows())
        visible = {
            window for window in owners
            if self.overlaps(window, game) and (window in managed or (self.style(window) or 0) & WS_EX_TOPMOST)
        }
        # The host positions its touch surface independently of the character window.
        return visible.union(touch for touch in self.touch_windows(owners) if self.overlaps(touch, game))


class GameMousePassthrough:
    def __init__(self, desktop: DesktopWindows, game_executable: str):
        self.desktop = desktop
        self.game_executable = game_executable
        self.foreground: Window | None = None
        self.game: Window | None = None
        self.overlays: set[Window] = set()
        self.rescan_at = 0.0
        self.adjusting = False
        self.drag = BoardDrag()

    @classmethod
    def for_current_host(cls, game_executable: str) -> GameMousePassthrough | None:
        if sys.platform == "win32" and (executable := desktop_executable(sys.executable)):
            return cls(DesktopWindows(windows_api(), executable), game_executable)
        return None

    def _restore_overlay(self, window: Window):
        saved = self.desktop.saved_style(window)
        if saved and (style := self.desktop.style(window)) is not None:
            restored = (style & ~MOUSE_PASSTHROUGH) | (saved & MOUSE_PASSTHROUGH)
            if restored == style or self.desktop.set_style(window, restored):
                needs_topmost = saved & WS_EX_TOPMOST and not style & WS_EX_TOPMOST and self.desktop.is_chat(window)
                if not needs_topmost or self.desktop.restore_chat(window):
                    self.desktop.forget_style(window)
        # A destroyed window loses its marker. A live one can transiently reject a read or write.
        if saved and self.desktop.saved_style(window):
            raise OSError("Desktop overlay restore is still pending")
        self.overlays.discard(window)

    def recover(self):
        """Restore changes marked on live host windows before accepting a new board."""
        self.overlays.update(window for window in self.desktop.recovery_windows() if self.desktop.saved_style(window))
        self.restore()

    def restore(self):
        failure = None
        for overlay in tuple(self.overlays):
            try:
                self._restore_overlay(overlay)
            except OSError as error:
                failure = error
        if failure is not None:
            raise failure

    def _leave_board(self):
        # End ownership before restoring windows. A failed restore must not revive the old drag.
        self.drag.leave_board()
        self.game = None
        self.rescan_at = 0.0
        self.restore()

    def update(self, enabled: bool, now: float, *, adjust_until: float = 0.0, always_pass: bool = False) -> bool:
        api = self.desktop.capture
        foreground = api.foreground() if enabled else None
        if foreground != self.foreground or (self.game is None and self.overlays):
            self._leave_board()
            self.foreground = foreground
        if not enabled:
            self.adjusting = False
            return False
        if self.game is None and (self.drag.held or self.adjusting) and not api.mouse_button_down():
            self.drag.held = False
            self.adjusting = False
        if foreground is None:
            return False
        if now >= self.rescan_at:
            # The board can acquire its title after its foreground window is created.
            if not is_board_target(api, foreground, self.game_executable):
                self._leave_board()
                self.rescan_at = now + 0.25
                return False
            self.game = foreground
        if self.game is None:
            return False
        # Avoid changing the target of a drag that is already in progress.
        held = api.mouse_button_down()
        requested = now < adjust_until or api.position_chord()
        if requested != self.adjusting and not held:
            self.adjusting = requested
            self.rescan_at = 0.0
        if self.adjusting:
            self.drag.held = held
            self.drag.leave_board()
            self.restore()
            if now >= self.rescan_at:
                self.rescan_at = now + 0.25
            return False
        was_passing = self.drag.passing
        passing = self.drag.update(self.game, self.desktop.pointer, held, always_pass)
        if not passing:
            if self.overlays:
                self.restore()
            if now >= self.rescan_at:
                self.rescan_at = now + 0.25
            return True
        if now >= self.rescan_at or not was_passing:
            self.rescan_at = now + 0.25
            visible = self.desktop.visible_overlays(foreground, self.overlays)
            for disappeared in self.overlays - visible:
                self._restore_overlay(disappeared)
            self.overlays.update(visible)
        if api.foreground() != self.game:
            self._leave_board()
            return False
        # Enumerating the overlays can outlast a quick drop on the right side of the board.
        if held and not always_pass and not api.mouse_button_down():
            self.drag.update(self.game, self.desktop.pointer, False, False)
            self.restore()
            return True
        return self._pass_overlays()

    def _pass_overlays(self) -> bool:
        protected = bool(self.overlays)
        for overlay in tuple(self.overlays):
            style = self.desktop.style(overlay)
            if style is None:
                if not self.desktop.saved_style(overlay):
                    self.overlays.discard(overlay)
                protected = False
                continue
            lower_chat = bool(style & WS_EX_TOPMOST) and self.desktop.is_chat(overlay)
            if not lower_chat and style & MOUSE_PASSTHROUGH == MOUSE_PASSTHROUGH:
                continue
            if not self.desktop.saved_style(overlay):
                original = SAVED_STYLE | (style & MOUSE_PASSTHROUGH) | (WS_EX_TOPMOST if lower_chat else 0)
                if not self.desktop.save_style(overlay, original):
                    protected = False
                    continue
            if lower_chat:
                if not self.desktop.lower_chat(overlay) or (style := self.desktop.style(overlay)) is None:
                    protected = False
                    continue
            if style & MOUSE_PASSTHROUGH != MOUSE_PASSTHROUGH:
                protected = self.desktop.set_style(overlay, style | MOUSE_PASSTHROUGH) and protected
        return protected


class GameInputMonitor:
    def __init__(self, session: CompanionSession, logger):
        self.session = session
        self.logger = logger
        self._shutdown = Event()
        self._thread: Thread | None = None

    def start(self):
        if sys.platform == "win32":
            if self._thread is not None and self._thread.is_alive():
                # A thread left over from a slow stop would otherwise resume once the event clears.
                return
            self._shutdown.clear()
            self._thread = Thread(target=self._run, name="jcc-desktop-input", daemon=True)
            self._thread.start()

    async def stop(self):
        self._shutdown.set()
        if self._thread is not None:
            await asyncio.to_thread(self._thread.join, 2.0)
            if not self._thread.is_alive():
                self._thread = None

    def _run(self):
        while not self._shutdown.is_set():
            self._watch_game_input()
            with self.session.lock:
                if self.session.input_issue != "failed":
                    return
            # Recreate the guard only after the previous one has restored its windows.
            if self._shutdown.wait(MONITOR_RESTART_SECONDS):
                return

    def _watch_game_input(self):
        session = self.session
        guard = None
        protected = False
        try:
            guard = GameMousePassthrough.for_current_host(session.game_executable)
            if guard is None:
                with session.lock:
                    session.input_issue = "host_layout"
                self.logger.info("猫娘计划版本或安装目录与桌宠鼠标放行不匹配")
                return
            self.logger.info("金铲铲桌宠鼠标穿透已就绪")
            recovered = False
            unexpected_failures = 0
            while not self._shutdown.is_set():
                now = time.monotonic()
                with session.lock:
                    active = session.input_enabled and not session.path_error
                    adjust_until = session.position_until
                    always_pass = session.input_always_pass
                try:
                    if not recovered:
                        guard.recover()
                        recovered = True
                    current = guard.update(active, now, adjust_until=adjust_until, always_pass=always_pass)
                except Exception as error:
                    if not isinstance(error, OSError):
                        unexpected_failures += 1
                        if unexpected_failures >= MAX_UNEXPECTED_FAILURES:
                            raise
                    with session.lock:
                        first_failure = session.input_issue != "failed"
                        session.input_issue = "failed"
                        session.input_game_pid = None
                        session.position_active = False
                    if first_failure:
                        detail = getattr(error, "winerror", None) or type(error).__name__
                        self.logger.warning(f"金铲铲桌宠鼠标放行遇到临时错误，正在重试（{detail}）")
                    protected = False
                    self._shutdown.wait(INPUT_RETRY_SECONDS * 2 ** max(0, unexpected_failures - 1))
                    continue
                unexpected_failures = 0
                if current != protected:
                    self.logger.info("金铲铲拖动保护已就绪" if current else "金铲铲拖动保护已暂停")
                    protected = current
                with session.lock:
                    session.input_game_pid = guard.game.process_id if current and guard.game else None
                    session.position_active = guard.adjusting is True
                    session.input_issue = ""
                if active and guard.game:
                    self._shutdown.wait(0.012)
                else:
                    self._shutdown.wait(0.05 if active else 0.25)
        except OSError as error:
            with session.lock:
                session.input_issue = "failed"
            detail = getattr(error, "winerror", None) or type(error).__name__
            self.logger.warning(f"金铲铲桌宠鼠标穿透不可用（{detail}）")
        except Exception as error:
            with session.lock:
                session.input_issue = "failed"
            self.logger.warning(f"金铲铲桌宠鼠标保护暂停，将在 {MONITOR_RESTART_SECONDS} 秒后重试（{type(error).__name__}）")
        finally:
            with session.lock:
                session.input_game_pid = None
                session.position_active = False
            if guard is not None:
                for _ in range(3):
                    try:
                        guard.restore()
                        break
                    except Exception:
                        # The shutdown event is usually already set here, so waiting on it would not pause.
                        time.sleep(0.05)
                else:
                    with session.lock:
                        session.input_issue = "failed"
                    self.logger.warning("金铲铲未能恢复桌宠鼠标设置")
