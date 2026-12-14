"""Open the local tactics window from an accepted desktop invitation."""

from __future__ import annotations

import ctypes
import ntpath
import os
import sys
import time
from ctypes import wintypes
from urllib.parse import urlsplit

from .capture import normalize_executable, windows_api

PANEL_TITLES = {"金铲铲 · Yui 陪伴", "Golden Spatula · Yui Companion"}
PANEL_PERMISSION = "system.process:spawn"
MANUAL_OPEN = "可以从猫娘计划的「金铲铲陪伴」页打开专属面板。"


def panel_port() -> int:
    try:
        from config.network import resolve_user_plugin_base
    except ImportError:
        from config import USER_PLUGIN_SERVER_PORT

        port = USER_PLUGIN_SERVER_PORT
    else:
        origin = urlsplit(resolve_user_plugin_base())
        if origin.scheme != "http" or origin.hostname != "127.0.0.1":
            raise ValueError("Invalid plugin server origin")
        port = origin.port
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid plugin server port")
    return port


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
    titles = {f"{title} [{port}]" for title in PANEL_TITLES}
    for window in api.visible_windows():
        if (api.title(window) in titles and normalize_executable(api.executable(window)) == edge
                and api.window(window.handle) == window):
            return window
    return None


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
            host.logger.info("金铲铲战术面板已复用")
            return ""
        # Older N.E.K.O. desktops have no permissions facade. On newer hosts
        # the optional grant must exist before starting the system browser.
        permissions = getattr(host.ctx, "permissions", None)
        if permissions is not None and permissions.get(PANEL_PERMISSION).status != "granted":
            return "自动打开面板需要在插件权限里允许启动外部程序。" + MANUAL_OPEN
        url = f"http://127.0.0.1:{port}/plugin/jcc_yui_companion/ui/"
        os.startfile(edge, arguments=f"--app={url}", show_cmd=4)
        # Shell acceptance alone cannot confirm that Edge created the window.
        for delay in (0.15, 0.25, 0.45, 0.75):
            time.sleep(delay)
            if find_panel(api, edge, port):
                host.logger.info("已检测到金铲铲战术面板窗口")
                return ""
        host.logger.warning("暂未检测到金铲铲战术面板窗口")
        return "战术面板还在启动，若窗口没有出现，" + MANUAL_OPEN
    except Exception as error:
        host.logger.warning(f"金铲铲战术窗口打开失败（{type(error).__name__}）")
        return "战术窗口暂时打不开。" + MANUAL_OPEN
