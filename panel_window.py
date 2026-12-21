"""Open the local tactics window from an accepted desktop invitation."""

from __future__ import annotations

import ctypes
import ntpath
import os
import sys
import time
from contextlib import contextmanager
from ctypes import wintypes
from threading import Event, RLock, Thread

from .capture import is_board_target, normalize_executable, windows_api
from .host_ports import panel_port

PANEL_TITLES = {"金铲铲 · Yui 陪伴", "Golden Spatula · Yui Companion"}
PANEL_PERMISSION = "system.process:spawn"
MANUAL_OPEN = "可以从猫娘计划的「金铲铲陪伴」页打开专属面板。"
LAYOUTS = ("compact", "strip", "full")
WINDOW_ACTIONS = ("open", "attach", "pin", "unpin", *LAYOUTS)
NO_FOCUS = 0x0010 | 0x0200 | 0x4000  # NOACTIVATE | NOOWNERZORDER | ASYNCWINDOWPOS


def panel_titles(port):
    # Only the --app startup route adds the HUD marker. Regular tabs never opt in.
    return {f"{name} [{port}] · HUD" for name in PANEL_TITLES}


def panel_rect(work, dpi, layout, board=None, anchor=None):
    """Map logical sizes onto a monitor's physical work area, including negative origins."""
    left, top, right, bottom = work
    width, height = right - left, bottom - top
    if min(width, height) <= 0 or layout not in LAYOUTS:
        raise ValueError("Invalid display bounds or panel layout")
    scale = max(1, min(dpi / 96, 4))
    margin = min(round(scale * 16), width // 12, height // 12)

    def fit(value, available):
        return max(1, min(round(value), available - margin * 2))

    if layout == "full":
        w, h = fit(1120 * scale, width), fit(820 * scale, height)
        return left + (width - w) // 2, top + (height - h) // 2, w, h

    w = fit(max(348 * scale, min(416 * scale, width * .19)), width)
    h = fit(116 * scale if layout == "strip" else max(316 * scale, min(390 * scale, height * .34)), height)
    x, y = right - margin, bottom - margin
    if anchor:
        x, y = anchor
    elif board:
        bx, by, br, bb = board
        # Keep the lower shop row clickable when the game occupies the right edge.
        if br > x - w and bx < x and bb > y - h and by < y:
            y = min(y, by + round((bb - by) * .77) - margin)
            if y - top - margin >= 160 * scale:
                h = min(h, y - top - margin)
    return (max(left + margin, min(x - w, right - w - margin)),
            max(top + margin, min(y - h, bottom - h - margin)), w, h)


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("screen", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


class PanelWindows:
    """Narrow Win32 surface. No foreground selection or input simulation."""

    def __init__(self):
        user = ctypes.WinDLL("user32", use_last_error=True)

        def bind(name, result, *args):
            fn = getattr(user, name)
            fn.argtypes, fn.restype = args, result
            return fn

        hwnd, num, flag = wintypes.HWND, ctypes.c_int, wintypes.BOOL
        self.pos = bind("SetWindowPos", flag, hwnd, hwnd, num, num, num, num, wintypes.UINT)
        self.get_rect = bind("GetWindowRect", flag, hwnd, ctypes.POINTER(wintypes.RECT))
        self.monitor = bind("MonitorFromWindow", wintypes.HANDLE, hwnd, wintypes.DWORD)
        self.info = bind("GetMonitorInfoW", flag, wintypes.HANDLE, ctypes.POINTER(MonitorInfo))
        self.dpi = bind("GetDpiForWindow", wintypes.UINT, hwnd)
        self.dpi_context = bind("SetThreadDpiAwarenessContext", ctypes.c_void_p, ctypes.c_void_p)
        self.maximized = bind("IsZoomed", flag, hwnd)
        self.style = bind("GetWindowLongW", wintypes.LONG, hwnd, num)
        self.neighbor = bind("GetWindow", hwnd, hwnd, wintypes.UINT)
        self.restore = bind("ShowWindowAsync", flag, hwnd, num)

    @contextmanager
    def physical(self):
        previous = self.dpi_context(-4)  # PER_MONITOR_AWARE_V2, only for this call
        try:
            yield
        finally:
            if previous:
                self.dpi_context(previous)

    def rect(self, window):
        box = wintypes.RECT()
        if not self.get_rect(window.handle, ctypes.byref(box)):
            raise ctypes.WinError(ctypes.get_last_error())
        return box.left, box.top, box.right, box.bottom

    def work(self, window):
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        if not self.info(self.monitor(window.handle, 2), ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        rect = info.work
        return (rect.left, rect.top, rect.right, rect.bottom), self.dpi(window.handle) or 96

    def resize(self, window, rect):
        if self.maximized(window.handle):
            self.restore(window.handle, 4)  # SW_SHOWNOACTIVATE restores the normal size
        if not self.pos(window.handle, None, *rect, NO_FOCUS | 0x0004):
            raise ctypes.WinError(ctypes.get_last_error())

    def pinned(self, window):
        return bool(self.style(window.handle, -20) & 8)

    def covered_by_game(self, window, game):
        # Topmost windows can exchange order without a foreground change.
        # Only inspect handles above the panel, bounding work if windows vanish.
        handle = window.handle
        for _ in range(32):
            handle = self.neighbor(handle, 3)  # GW_HWNDPREV
            if not handle or handle == window.handle:
                break
            if handle == game.handle:
                return True
        return False

    def pin(self, window, enabled):
        if not self.pos(window.handle, -1 if enabled else -2, 0, 0, 0, 0, NO_FOCUS | 3):
            raise ctypes.WinError(ctypes.get_last_error())


class PanelDock:
    """Track only the current host's verified standalone Edge window."""

    def __init__(self, session, logger):
        self.lock = RLock()
        self.session, self.logger = session, logger
        self.stopping = Event()
        self.thread = None
        self.window = None
        self.game = None
        self.api = self.native = None
        self.edge = ""
        self.port = None
        self.layout = "compact"
        self.follow = True
        self.owned = False
        self.anchor = None
        self.display = None
        self.last_bounds = None
        self.front = None
        self.next_order_check = 0.0

    def _valid(self):
        w = self.window
        return bool(w and self.api.window(w.handle) == w
                    and self.api.title(w) in panel_titles(self.port)
                    and normalize_executable(self.api.executable(w)) == self.edge)

    def _board(self, w):
        return bool(w and self.api.window(w.handle) == w and self.api.is_visible(w.handle)
                    and not self.api.is_iconic(w.handle) and not self.session.path_error
                    and is_board_target(self.api, w, self.session.game_executable))

    def _display(self):
        # Some games report 96 DPI even on a scaled display. Once Edge is on
        # the same monitor its per-monitor DPI corresponds to the actual UI.
        work, dpi = self.native.work(self.window)
        if not self.game:
            return work, dpi, None
        screen, game_dpi = self.native.work(self.game)
        return screen, dpi if screen == work else game_dpi, self.native.rect(self.game)

    def _apply(self, layout):
        w = self.window
        if not self._valid() or self.api.is_iconic(w.handle):
            return
        with self.native.physical():
            work, dpi, board = self._display()
            if self.display and self.display[:2] != (work, dpi):
                self.anchor = None
            elif self.layout != "full" and self.last_bounds and not self.native.maximized(w.handle):
                current = self.native.rect(w)
                if current[:2] != self.last_bounds[:2]:
                    self.anchor = current[2:]
            bounds = panel_rect(work, dpi, layout, board, self.anchor)
            if self._valid():
                self.native.resize(w, bounds)
                self.layout, self.display = layout, (work, dpi, board)
                self.last_bounds = bounds

    def _pin(self, enabled, *, reorder=False):
        if not self._valid():
            return
        if enabled and (not self.native.pinned(self.window) or (reorder and self.owned)):
            self.native.pin(self.window, True)
            self.owned = True
        elif not enabled and self.owned:
            self.native.pin(self.window, False)
            self.owned = False

    def command(self, action):
        if sys.platform != "win32" or action not in WINDOW_ACTIONS or action == "open":
            return None
        with self.lock:
            if self.stopping.is_set():
                return None
            api, edge, port = windows_api(), edge_executable(), panel_port()
            if self.window and (self.port != port or not self._valid()):
                self.close()
            window = find_panel(api, edge, port)
            if not window:
                return None
            fresh = self.window != window
            if fresh:
                self.close()
                self.api, self.native = api, PanelWindows()
                self.window, self.edge, self.port = window, edge, port
                self.layout, self.anchor, self.display, self.last_bounds = "compact", None, None, None
                front = api.foreground()
                self.game = front if self._board(front) else next((w for w in api.visible_windows() if self._board(w)), None)
            if action in LAYOUTS:
                self._apply(action)
            elif action in ("pin", "unpin"):
                self.follow = action == "pin"
            elif fresh:
                self._apply("compact")
            if self.thread is None or not self.thread.is_alive():
                self.thread = Thread(target=self._watch, name="jcc-panel", daemon=True)
                self.thread.start()
            self.update()
            return {"follow": self.follow, "layout": self.layout}

    def _watch(self):
        # Independent of the high-frequency mouse guard, including on older hosts.
        warned = False
        while not self.stopping.wait(.18):
            try:
                with self.lock:
                    if not self.window:
                        self.thread = None
                        return
                    self.update()
                warned = False
            except Exception as error:
                if not warned:
                    self.logger.warning(f"金铲铲面板跟随暂时不可用（{type(error).__name__}）")
                warned = True

    def update(self):
        with self.lock:
            if not self.window:
                return
            try:
                current_port = panel_port()
            except (ImportError, ValueError, OSError):
                current_port = None
            if not self._valid() or self.port != current_port:
                self.close()
                return
            front = self.api.foreground()
            if self._board(front):
                self.game = front
            elif self.game and not self._board(self.game):
                self.game = None
            visible = self.api.is_visible(self.window.handle) and not self.api.is_iconic(self.window.handle)
            active = bool(self.game and front in (self.game, self.window) and visible)
            if active and self.follow and self.api.mouse_button_down():
                return
            reorder = False
            if active and self.follow and self.owned and front == self.game and self.native.pinned(self.game):
                now = time.monotonic()
                if front != self.front or now >= self.next_order_check:
                    self.next_order_check = now + .55
                    reorder = self.native.covered_by_game(self.window, self.game) and self.api.foreground() == front
            self._pin(self.follow and active, reorder=reorder)
            self.front = front
            if active and self.layout != "full" and not self.native.maximized(self.window.handle):
                with self.native.physical():
                    display = self._display()
                if display != self.display:
                    self._apply(self.layout)

    def close(self):
        with self.lock:
            if self.owned and self.window and self.api.window(self.window.handle) == self.window:
                # Even a navigation or locale change must release a pin we set.
                if normalize_executable(self.api.executable(self.window)) == self.edge:
                    self.native.pin(self.window, False)
            self.window = self.game = self.front = None
            self.owned = False
            self.next_order_check = 0.0

    def stop(self):
        self.stopping.set()
        with self.lock:
            thread = self.thread
            for attempt in range(3):
                try:
                    self.close()
                    break
                except OSError:
                    if attempt == 2:
                        self.logger.warning("金铲铲面板未能解除置顶，请关闭独立窗口。")
                    else:
                        time.sleep(.05)
        if thread:
            thread.join(timeout=1)


def edge_executable() -> str:
    import winreg

    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as entry:
        path, _ = winreg.QueryValueEx(entry, "")
    path = normalize_executable(path)
    if not ntpath.isabs(path) or path.startswith("\\") or ntpath.basename(path) != "msedge.exe":
        raise ValueError("Invalid system Edge registration")
    return path


def raise_panel(handle: int) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    show = user32.ShowWindowAsync
    show.argtypes = [wintypes.HWND, ctypes.c_int]
    show.restype = wintypes.BOOL
    # Restore a minimized panel without asking Windows to redirect keyboard input.
    if not show(handle, 4):  # SW_SHOWNOACTIVATE
        raise ctypes.WinError(ctypes.get_last_error())
    position = user32.SetWindowPos
    position.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                         ctypes.c_int, ctypes.c_int, wintypes.UINT]
    position.restype = wintypes.BOOL
    if not position(handle, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x4000):
        raise ctypes.WinError(ctypes.get_last_error())


def find_panel(api, edge: str, port: int):
    # Different N.E.K.O. instances can have the same character and locale.
    titles = panel_titles(port)
    for window in api.visible_windows():
        if (api.title(window) in titles and normalize_executable(api.executable(window)) == edge
                and api.window(window.handle) == window):
            return window
    return None


def attach_panel(host):
    try:
        host.panel_dock.command("attach")
    except Exception as error:
        host.logger.warning(f"窗口已打开，暂时无法调整大小（{type(error).__name__}）")


def open_panel(host) -> str:
    """Return a player-facing fallback if the host cannot show the window."""
    if sys.platform != "win32" or host.dedicated_panel_available is not True:
        return MANUAL_OPEN
    try:
        port = panel_port()
        edge = edge_executable()
        api = windows_api()
        existing = find_panel(api, edge, port)
        if existing:
            raise_panel(existing.handle)
            attach_panel(host)
            host.logger.info("金铲铲战术面板已复用")
            return ""
        # Older N.E.K.O. desktops have no permissions facade. On newer hosts
        # the optional grant must exist before starting the system browser.
        permissions = getattr(host.ctx, "permissions", None)
        if permissions is not None and permissions.get(PANEL_PERMISSION).status != "granted":
            return "自动打开面板需要在插件权限里允许启动外部程序。" + MANUAL_OPEN
        url = f"http://127.0.0.1:{port}/plugin/jcc_yui_companion/ui/#overlay"
        os.startfile(edge, arguments=f"--app={url}", show_cmd=4)
        # Shell acceptance alone cannot confirm that Edge created the window.
        for delay in (0.15, 0.25, 0.45, 0.75):
            time.sleep(delay)
            if find_panel(api, edge, port):
                attach_panel(host)
                host.logger.info("已检测到金铲铲战术面板窗口")
                return ""
        host.logger.warning("暂未检测到金铲铲战术面板窗口")
        return "战术面板还在启动，若窗口没有出现，" + MANUAL_OPEN
    except Exception as error:
        host.logger.warning(f"金铲铲战术窗口打开失败（{type(error).__name__}）")
        return "战术窗口暂时打不开。" + MANUAL_OPEN
