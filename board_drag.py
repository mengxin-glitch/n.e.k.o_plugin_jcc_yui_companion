"""Identify a drag that started on the foreground board without hooking input."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from .capture import Window, Windows

GA_ROOT = 2
DRAG_DISTANCE = 4


class _GuiThreadInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class BoardPointer:
    def __init__(self, capture: Windows, user32):
        self.capture = capture
        self.get_cursor = user32.GetCursorPos
        self.get_cursor.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.get_cursor.restype = wintypes.BOOL
        self.window_at = user32.WindowFromPoint
        self.window_at.argtypes = [wintypes.POINT]
        self.window_at.restype = wintypes.HWND
        self.root = user32.GetAncestor
        self.root.argtypes = [wintypes.HWND, wintypes.UINT]
        self.root.restype = wintypes.HWND
        self.thread_info = user32.GetGUIThreadInfo
        self.thread_info.argtypes = [wintypes.DWORD, ctypes.POINTER(_GuiThreadInfo)]
        self.thread_info.restype = wintypes.BOOL

    def position(self) -> tuple[int, int] | None:
        point = wintypes.POINT()
        if self.get_cursor(ctypes.byref(point)):
            return point.x, point.y
        return None

    def started_on_board(self, board: Window, point: tuple[int, int]) -> bool:
        # The board may have captured the mouse before the pointer crossed Yui.
        info = _GuiThreadInfo()
        info.cbSize = ctypes.sizeof(info)
        has_info = self.thread_info(0, ctypes.byref(info))
        target = info.hwndCapture if has_info and info.hwndCapture else self.window_at(wintypes.POINT(*point))
        return bool(target and self.capture.window(self.root(target, GA_ROOT)) == board)


class BoardDrag:
    def __init__(self):
        self.held = False
        self.origin: tuple[int, int] | None = None
        self.passing = False

    def leave_board(self):
        # A press that began before a focus change needs a release before
        # we can assign a new owner. Drop its coordinates immediately.
        self.origin = None
        self.passing = False

    def update(self, board: Window, pointer: BoardPointer, held: bool, always_pass: bool) -> bool:
        if not held:
            self.held = False
            self.origin = None
            self.passing = always_pass
        elif not self.held:
            # Choose the owner once. A pet drag can cross the entire board.
            self.held = True
            if not self.passing:
                point = pointer.position()
                if point is not None and pointer.started_on_board(board, point):
                    self.origin = point
        elif self.origin is not None and not self.passing:
            point = pointer.position()
            if point is not None:
                dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
                self.passing = max(abs(dx), abs(dy)) >= DRAG_DISTANCE
        return self.passing
