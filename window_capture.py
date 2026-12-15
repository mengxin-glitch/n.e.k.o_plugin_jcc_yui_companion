"""One bounded Windows Graphics Capture frame for an already verified game window."""

from __future__ import annotations

import asyncio
from contextlib import closing
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

    from .capture import Window, Windows


async def _read_window(api: Windows, window: Window) -> Image.Image | None:
    from PIL import Image
    from winrt.windows.graphics.capture import Direct3D11CaptureFramePool, GraphicsCaptureSession
    from winrt.windows.graphics.capture.interop import create_for_window
    from winrt.windows.graphics.directx import DirectXPixelFormat
    from winrt.windows.graphics.directx.direct3d11.interop import create_direct3d11_device
    from winrt.windows.graphics.imaging import SoftwareBitmap
    from winrt.windows.storage.streams import Buffer

    if not GraphicsCaptureSession.is_supported() or api.foreground() != window or api.mouse_button_down():
        return None
    target = create_for_window(window.handle)
    size = target.size
    if size.width < 320 or size.height < 180 or size.width * size.height > 4096 * 2160:
        return None
    fmt = DirectXPixelFormat.B8_G8_R8_A8_UINT_NORMALIZED
    async with asyncio.timeout(0.85):
        with closing(create_direct3d11_device()) as device:
            with closing(Direct3D11CaptureFramePool.create_free_threaded(device, fmt, 1, size)) as pool:
                with closing(pool.create_capture_session(target)) as session:
                    if hasattr(session, "is_cursor_capture_enabled"):
                        session.is_cursor_capture_enabled = False
                    if api.foreground() != window or api.mouse_button_down():
                        return None
                    session.start_capture()
                    while True:
                        await asyncio.sleep(0.012)
                        if api.foreground() != window or api.mouse_button_down():
                            return None
                        frame = pool.try_get_next_frame()
                        if frame is not None:
                            break
                    with closing(frame):
                        if frame.content_size != size:
                            return None
                        with closing(await SoftwareBitmap.create_copy_from_surface_async(frame.surface)) as bitmap:
                            if (bitmap.pixel_width, bitmap.pixel_height) != (size.width, size.height):
                                return None
                            pixels = Buffer(size.width * size.height * 4)
                            bitmap.copy_to_buffer(pixels)
                            return Image.frombytes("RGB", (size.width, size.height), bytes(pixels), "raw", "BGRX")


def grab_window(api: Windows, window: Window) -> Image.Image | None:
    """Called on the capture worker. Only the supplied window is eligible."""
    try:
        return asyncio.run(_read_window(api, window))
    except (ImportError, AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return None
