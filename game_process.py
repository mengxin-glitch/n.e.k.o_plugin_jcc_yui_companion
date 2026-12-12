"""Read Windows process identity for automatic game-chat switching."""

from __future__ import annotations

import ctypes
import ntpath
import os
import re
import sys
from ctypes import wintypes
from functools import cache

from .capture import RENDERER_EXECUTABLE, is_pc_launcher, launcher_renderer_paths, normalize_executable, windows_api
from .game_profiles import JCC_PROFILE, GameProfile


class ProcessEntry(ctypes.Structure):
    _fields_ = (
        ("session_id", wintypes.DWORD),
        ("process_id", wintypes.DWORD),
        ("name", wintypes.LPWSTR),
        ("user_sid", wintypes.LPVOID),
    )


class WindowsProcesses:
    def __init__(self):
        wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
        self.enumerate = wts.WTSEnumerateProcessesW
        self.enumerate.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(ProcessEntry)), ctypes.POINTER(wintypes.DWORD),
        ]
        self.enumerate.restype = wintypes.BOOL
        self.release = wts.WTSFreeMemory
        self.release.argtypes = [wintypes.LPVOID]
        self.release.restype = None
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        session_id = kernel.ProcessIdToSessionId
        session_id.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        session_id.restype = wintypes.BOOL
        session = wintypes.DWORD()
        if not session_id(os.getpid(), ctypes.byref(session)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.own_session = session.value

    def matching(self, names: set[str]) -> dict[int, str]:
        entries = ctypes.POINTER(ProcessEntry)()
        count = wintypes.DWORD()
        if not self.enumerate(None, 0, 1, ctypes.byref(entries), ctypes.byref(count)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            matches = {}
            for index in range(count.value):
                entry = entries[index]
                if entry.session_id == self.own_session and (name := (entry.name or "").casefold()) in names:
                    matches[entry.process_id] = name
            return matches
        finally:
            self.release(entries)


@cache
def windows_processes() -> WindowsProcesses:
    return WindowsProcesses()


def configured_game_paths(value: object) -> frozenset[str]:
    paths = set()
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, str) or not item.strip():
            continue
        path = normalize_executable(item)
        drive, tail = ntpath.splitdrive(path)
        if drive and tail.startswith("\\") and tail.endswith(".exe"):
            paths.add(path)
    return frozenset(paths)


def _extract_executable(value: object) -> str:
    if not isinstance(value, str):
        return ""
    quoted = re.search(r'"([^"]+\.exe)"', value, re.IGNORECASE)
    if quoted:
        return normalize_executable(quoted.group(1))
    candidate = value.strip()
    return normalize_executable(candidate) if candidate.lower().endswith(".exe") else ""


def registry_jcc_paths() -> tuple[str, ...]:
    """Read launcher paths advertised by Windows uninstall entries."""

    if sys.platform != "win32":
        return ()
    try:
        import winreg
    except ImportError:
        return ()

    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    paths: list[str] = []
    for hive, root_path in roots:
        try:
            with winreg.OpenKey(hive, root_path) as root:
                count = winreg.QueryInfoKey(root)[0]
                subkeys = [winreg.EnumKey(root, index) for index in range(count)]
        except OSError:
            continue
        for subkey in subkeys:
            try:
                with winreg.OpenKey(hive, ntpath.join(root_path, subkey)) as key:
                    display_name = winreg.QueryValueEx(key, "DisplayName")[0]
                    if not isinstance(display_name, str) or "金铲铲" not in display_name:
                        continue
                    values = [
                        winreg.QueryValueEx(key, name)[0]
                        for name in ("InstallLocation", "DisplayIcon", "UninstallString")
                        for _ in (0,)
                        if _value_exists(key, name, winreg)
                    ]
            except OSError:
                continue
            for value in values:
                path = _extract_executable(value)
                if (
                    path
                    and not re.search(r"(?:卸载|uninstall)", ntpath.basename(path), re.IGNORECASE)
                    and path not in paths
                ):
                    paths.append(path)
    return tuple(paths)


def _value_exists(key, name: str, winreg) -> bool:
    try:
        return bool(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return False


def jcc_installation_status(configured_path: str = "") -> dict[str, str]:
    """Describe local launcher and board files without starting the game."""

    if sys.platform != "win32":
        return {"status": "unsupported", "launcher_path": "", "board_path": ""}

    candidates = []
    if configured_path:
        candidates.append(normalize_executable(configured_path))
    candidates.extend(
        path
        for path in registry_jcc_paths()
        if path not in candidates
        and not re.search(r"(?:卸载|uninstall)", ntpath.basename(path), re.IGNORECASE)
    )

    launcher = next(
        (path for path in candidates if is_pc_launcher(path) and os.path.isfile(path)),
        "",
    )
    direct_board = next(
        (
            path for path in candidates
            if ntpath.basename(path) == RENDERER_EXECUTABLE and os.path.isfile(path)
        ),
        "",
    )
    if direct_board:
        return {"status": "board_available", "launcher_path": launcher, "board_path": direct_board}
    if launcher:
        board = next(
            (path for path in launcher_renderer_paths(launcher) if os.path.isfile(path)),
            "",
        )
        if board:
            return {"status": "board_available", "launcher_path": launcher, "board_path": board}
        return {"status": "launcher_only", "launcher_path": launcher, "board_path": ""}
    return {"status": "not_found", "launcher_path": "", "board_path": ""}


def running_game(profiles: tuple[GameProfile, ...]) -> tuple[str | None, bool]:
    """Return the first running game in profile order and whether the answer is certain.

    ``(None, False)`` means a candidate process exists but its image path could not be read.
    """
    names = set()
    for profile in profiles:
        names |= profile.executables
        names |= {ntpath.basename(path) for path in profile.paths}
    if not names:
        return None, True
    processes = windows_processes().matching(names)
    running_names = set(processes.values())
    image_paths: dict[int, str] = {}
    uncertain = False
    for profile in profiles:
        if profile.executables & running_names:
            return profile.id, True
        wanted = {ntpath.basename(path) for path in profile.paths}
        for pid, name in processes.items():
            if name not in wanted:
                continue
            if pid not in image_paths:
                image_paths[pid] = windows_api().process_executable(pid) or ""
            if not image_paths[pid]:
                uncertain = True
            elif normalize_executable(image_paths[pid]) in profile.paths:
                return profile.id, True
    return None, not uncertain


def game_process_running(extra_paths: frozenset[str]) -> bool | None:
    profiles = (JCC_PROFILE, GameProfile("paths", "", paths=frozenset(extra_paths)))
    game, certain = running_game(profiles)
    if game:
        return True
    return False if certain else None
