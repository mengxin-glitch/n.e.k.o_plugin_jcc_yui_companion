"""Match N.E.K.O.'s most recent voice frame to the foreground board, locally."""

from __future__ import annotations

import asyncio
import base64
import inspect
import io
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .capture import CaptureUnavailable, Frame, Window, capture_game, is_board_target, windows_api
from .host_ports import main_port
from .voice_status import connection_state, read_connection
from .window_capture import WindowCapture

MAX_FRAME_AGE = 5.0
READ_TIMEOUT = 0.35
CHECK_INTERVAL = 6.0
MIN_COMMENT_INTERVAL = 20.0


@dataclass(frozen=True)
class SharedBoard:
    frame_id: str
    observed_at: float
    fingerprint: bytes
    window: Window
    jpeg: bytes = field(default=b"", repr=False)


@dataclass
class WindowCheck:
    """One observation only. The fallback is always from the verified local game window."""
    attempted: bool = False
    frame: Frame | None = field(default=None, repr=False)
    observed_at: float = 0.0


def frame_reader(host):
    try:
        return host.bus.frames.get
    except (AttributeError, RuntimeError):
        return None


def foreground_board(path: str, pid: int | None) -> Window | None:
    api = windows_api()
    window = api.foreground()
    if not window or pid not in (None, window.process_id) or api.mouse_button_down():
        return None
    return window if is_board_target(api, window, path) else None


def _fingerprint(encoded: str) -> bytes | None:
    from PIL import Image

    if not isinstance(encoded, str) or not 0 < len(encoded) <= 1024 * 1024:
        return None
    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True)), formats=["JPEG"]) as image:
        if image.width < 320 or image.height < 180 or image.width * image.height > 4096 * 2160:
            return None
        image.draft("RGB", (192, 108))
        with image.resize((24, 14), Image.Resampling.BOX).convert("L") as sample:
            low, high = sample.getextrema()
            if high - low < 25:
                return None
            return sample.tobytes()


def matches_board(shared: bytes, local: bytes) -> bool:
    # A screen frame has no window ID. Require a similar board AND similar HUD
    # on all four edges, allowing JPEG artifacts and a few animated tiles.
    if len(shared) != 336 or len(local) != 336:
        return False
    delta = [abs(a - b) for a, b in zip(shared, local)]
    if sum(delta) > 12 * len(delta):
        return False
    edges = (delta[:48], delta[-48:], delta[::24] + delta[1::24], delta[22::24] + delta[23::24])
    return all(sum(edge) <= 18 * len(edge) for edge in edges)


def major_change(current: bytes, previous: bytes | None) -> bool:
    if previous is None or len(previous) != len(current):
        return False
    delta = [abs(a - b) for a, b in zip(current, previous)]
    # Large scene transitions, the shop strip and the central choice panel.
    choices = [value for index, value in enumerate(delta) if 3 <= index // 24 <= 9 and 3 <= index % 24 <= 20]
    return any(sum(region) >= 18 * len(region) for region in (delta, delta[-48:], choices) if region)


async def read_shared_board(host, role: str, path: str, pid: int | None, *, since: float,
                            authorized: Callable[[], bool], scope: WindowCapture,
                            check: WindowCheck | None = None) -> SharedBoard | None:
    """Only inspect an authorized, recent screen frame. Never forward the received pixels."""
    try:
        read = frame_reader(host)
        if not callable(read) or not authorized():
            return None
        port = main_port()
        if port is None:
            return None

        def still_authorized():
            return port == main_port() and authorized()

        window = foreground_board(path, pid)
        if window is None:
            return None
        async with asyncio.timeout(READ_TIMEOUT):
            # Some realtime clients omit lanlan_name. Always check the active voice role.
            state = connection_state(await asyncio.to_thread(read_connection, role))
            if state != "connected" or not still_authorized():
                return None
            # The SDK facade can return a list directly, or an awaitable.
            options = dict(max_count=1, filter={"source": "screen"}, timeout=READ_TIMEOUT,
                           since_ts=max(time.time() - MAX_FRAME_AGE, since))
            if inspect.iscoroutinefunction(read):
                records = await read(**options)
            else:
                records = await asyncio.to_thread(read, **options)
                if inspect.isawaitable(records):
                    records = await records
        if hasattr(records, "unwrap_or"):
            records = records.unwrap_or([])
        if not records or not still_authorized():
            return None
        record = records[0]
        if (record.source != "screen" or getattr(record, "lanlan_name", None) not in (role, None, "")
                or record.mime != "image/jpeg"
                or not isinstance(record.frame_id, str) or not 0 < len(record.frame_id) <= 160
                or type(record.captured_at) not in (float, int) or record.captured_at < since
                or not 0 <= time.time() - record.captured_at <= MAX_FRAME_AGE):
            return None
        fingerprint = await asyncio.to_thread(_fingerprint, record.image_base64)
        if not fingerprint or not still_authorized() or foreground_board(path, pid) != window:
            return None
        if check is not None:
            check.attempted = True
        local = await asyncio.to_thread(capture_game, path, scope, fingerprint_only=check is None)
        if (local is None or local.window != window or not still_authorized()
                or foreground_board(path, pid) != window or not scope.allowed(window)):
            return None
        age = time.time() - record.captured_at
        if not 0 <= age <= MAX_FRAME_AGE or not matches_board(fingerprint, local.fingerprint):
            if check is not None and local.jpeg:
                check.frame = local
                check.observed_at = time.monotonic()
            return None
        return SharedBoard(record.frame_id, time.monotonic() - age, fingerprint, window,
                           base64.b64decode(record.image_base64, validate=True))
    except CaptureUnavailable:
        if check is not None:
            raise
        return None
    except Exception as error:
        # This interface is optional in older hosts. Never log image data or exception text.
        host.logger.debug(f"金铲铲共享画面暂不可用（{type(error).__name__}）")
        return None
