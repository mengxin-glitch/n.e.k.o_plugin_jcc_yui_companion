"""Window-only Windows Graphics Capture, scoped to one authorized watch period."""

from __future__ import annotations

import asyncio
import time
import traceback
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import ExitStack, closing, contextmanager
from datetime import timedelta
from queue import Empty, Queue
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

    from .capture import Window, Windows

FRAME_TIMEOUT = 0.85
IDLE_SECONDS = 15.0
FOCUS_CHECK = 0.10
RETRY_SECONDS = 12.0
CAPTURE_ERRORS = (ImportError, AttributeError, OSError, RuntimeError, TypeError, ValueError)


def _release_error_frames(error: BaseException):
    # A timed-out copy can retain its surface through CancelledError even after close().
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        traceback.clear_frames(error.__traceback__)
        error = error.__context__


@contextmanager
def _open_window(window: Window, ready: Callable[[], bool]):
    """Drop every projected object before leaving its WinRT apartment, even on timeout."""
    from winrt.runtime import ApartmentType, init_apartment, uninit_apartment

    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        with _window_resources(window, ready) as source:
            try:
                yield source
            finally:
                # The caller can still hold the yielded container after __exit__. A closed
                # PyWinRT pool still owns a COM reference until the wrapper itself goes away.
                if source is not None:
                    source.clear()
    except BaseException as error:
        _release_error_frames(error)
        raise
    finally:
        uninit_apartment()


@contextmanager
def _window_resources(window: Window, ready: Callable[[], bool]):
    from winrt.windows.graphics.capture import Direct3D11CaptureFramePool, GraphicsCaptureSession
    from winrt.windows.graphics.capture.interop import create_for_window
    from winrt.windows.graphics.directx import DirectXPixelFormat
    from winrt.windows.graphics.directx.direct3d11.interop import create_direct3d11_device

    with ExitStack() as resources:
        if not GraphicsCaptureSession.is_supported() or not ready():
            yield None
            return
        target = create_for_window(window.handle)
        size = target.size
        if size.width < 320 or size.height < 180 or size.width * size.height > 4096 * 2160:
            yield None
            return
        fmt = DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED
        device = resources.enter_context(closing(create_direct3d11_device()))
        pool = resources.enter_context(closing(Direct3D11CaptureFramePool.create_free_threaded(device, fmt, 1, size)))
        session = resources.enter_context(closing(pool.create_capture_session(target)))
        if hasattr(session, "is_cursor_capture_enabled"):
            session.is_cursor_capture_enabled = False
        # The optional rate limit isn't present on older Windows builds.
        try:
            session.min_update_interval = timedelta(milliseconds=200)
        except (AttributeError, OSError, RuntimeError, ValueError):
            pass
        if not ready():
            yield None
            return
        session.start_capture()
        yield [pool, size]


async def _copy_frame(frame, size, ready: Callable[[], bool]) -> Image.Image | None:
    from PIL import Image
    from winrt.windows.graphics.imaging import SoftwareBitmap
    from winrt.windows.storage.streams import Buffer

    with closing(await SoftwareBitmap.create_copy_from_surface_async(frame.surface)) as bitmap:
        if (bitmap.pixel_width, bitmap.pixel_height) != (size.width, size.height) or not ready():
            return None
        pixels = Buffer(size.width * size.height * 4)
        bitmap.copy_to_buffer(pixels)
        return Image.frombytes("RGB", (size.width, size.height), bytes(pixels), "raw", "BGRX")


async def _read_frame(source, ready: Callable[[], bool], *, reused: bool) -> Image.Image | None:
    # Keep the pool in its revocable container. Timeout tracebacks may outlive the apartment.
    size = source[1]
    async with asyncio.timeout(FRAME_TIMEOUT):
        if not ready():
            return None
        # On Windows frame timestamps and perf_counter use QueryPerformanceCounter.
        # Discard the queued shop and any in-flight frames predating this request.
        requested_at = time.perf_counter() if reused else None
        while ready():
            frame = source[0].try_get_next_frame()
            if frame is None:
                await asyncio.sleep(0.012)
                continue
            try:
                with closing(frame):
                    if frame.content_size != size or not ready():
                        return None
                    if requested_at is None or frame.system_relative_time.total_seconds() >= requested_at:
                        return await _copy_frame(frame, size, ready)
            finally:
                del frame
            await asyncio.sleep(0.012)
    return None


def grab_window(api: Windows, window: Window, scope: WindowCapture | None = None) -> Image.Image | None:
    """A single look never retains a pool or starts a background worker."""
    def ready():
        return (not scope or scope.allowed(window)) and api.foreground() == window and not api.mouse_button_down()

    try:
        with _open_window(window, ready) as source:
            if source and scope:
                scope.note("opened")
            return asyncio.run(_read_frame(source, ready, reused=False)) if source else None
    except CAPTURE_ERRORS:
        return None


class WindowCapture:
    """Share a single native session across timer and voice workers, never across games."""

    def __init__(self, authorized: Callable[[Window], bool], *, watching: bool, plain_only: bool,
                 system_only: bool = False):
        self._authorized = authorized
        self.watching = watching
        self.plain_only = plain_only
        self.system_only = system_only and watching and not plain_only
        self._stopped = Event()
        self._requests = Queue()
        self._thread = None
        self._lock = Lock()
        self._window = None
        self._retry_at = 0.0
        self._stats = dict(ordinary=0, dark=0, opened=0, reused=0, graphics=0, failed=0, last_ms=0)

    def allowed(self, window):
        return not self._stopped.is_set() and self._authorized(window) and not self._stopped.is_set()

    def active(self, window):
        with self._lock:
            return self._window == window and not self._stopped.is_set() and time.monotonic() >= self._retry_at

    def _back_off(self):
        with self._lock:
            now = time.monotonic()
            if self._retry_at <= now:
                self._retry_at = now + RETRY_SECONDS

    def note(self, event, started=None):
        if event == "failed":
            self._back_off()
        with self._lock:
            self._stats[event] += 1
            if started is not None:
                self._stats["last_ms"] = int((time.monotonic() - started) * 1000)

    def diagnostics(self):
        with self._lock:
            return {**self._stats, "active": self._window is not None and not self._stopped.is_set(),
                    "plain_only": self.plain_only}

    def stop(self):
        # Called under the companion lock. Never wait here for a worker doing an authorization check.
        with self._lock:
            if not self._stopped.is_set():
                self._stopped.set()
                self._requests.put(None)

    def join(self):
        if self._thread is not None:
            self._thread.join(FRAME_TIMEOUT + 0.5)

    def grab(self, api: Windows, window: Window) -> Image.Image | None:
        if self.plain_only or not self.allowed(window) or time.monotonic() < self._retry_at:
            return None
        if not self.watching:
            return grab_window(api, window, self)
        result = Future()
        with self._lock:
            if self._stopped.is_set():
                return None
            if self._thread is None or not self._thread.is_alive():
                self._thread = Thread(target=self._run, name="jcc-window-capture", daemon=True)
                self._thread.start()
            self._requests.put((api, window, result))
        try:
            return result.result(timeout=FRAME_TIMEOUT + 0.6)
        except TimeoutError:
            result.cancel()
            return None

    def _run(self):
        # The host closes timer loops. Keep GPU handles and asynchronous copies on one owner thread.
        with asyncio.Runner() as runner, ExitStack() as resources:
            source = None
            last_read = 0.0

            def release():
                nonlocal source
                source = None
                with self._lock:
                    self._window = None
                try:
                    resources.close()
                except CAPTURE_ERRORS:
                    pass

            def in_scope():
                return time.monotonic() >= self._retry_at and self.allowed(window) and api.foreground() == window

            def ready():
                return not result.cancelled() and in_scope() and not api.mouse_button_down()

            while True:
                try:
                    request = self._requests.get(timeout=FOCUS_CHECK if source else None)
                except Empty:
                    try:
                        if time.monotonic() - last_read >= IDLE_SECONDS or not in_scope():
                            release()
                    except CAPTURE_ERRORS:
                        release()
                    continue
                if request is None:
                    release()
                    return
                api, window, result = request
                image = None
                try:
                    if source and (window != self._window or not in_scope() or time.monotonic() - last_read >= IDLE_SECONDS):
                        release()
                    if time.monotonic() < self._retry_at or not ready():
                        continue
                    reused = source is not None
                    if not reused:
                        source = resources.enter_context(_open_window(window, ready))
                        if source:
                            with self._lock:
                                self._window = window
                                self._stats["opened"] += 1
                            # A click can interrupt the very first copy. Count idle time
                            # from opening so the next poll doesn't close and reopen it.
                            last_read = time.monotonic()
                    if source:
                        image = runner.run(_read_frame(source, ready, reused=reused))
                    if image is not None and ready():
                        last_read = time.monotonic()
                        if reused:
                            self.note("reused")
                    else:
                        if image is not None:
                            image.close()
                            image = None
                        if ready():
                            # Gate already queued voice/timer requests before waking the caller.
                            self._back_off()
                        if not source or not in_scope():
                            release()
                except CAPTURE_ERRORS as error:
                    # This worker closes its ExitStack explicitly, outside the failing call.
                    _release_error_frames(error)
                    self._back_off()
                    if image is not None:
                        image.close()
                        image = None
                    release()
                finally:
                    if result.set_running_or_notify_cancel():
                        result.set_result(image)
                    elif image is not None:
                        image.close()
                    image = None
                    del request, result
