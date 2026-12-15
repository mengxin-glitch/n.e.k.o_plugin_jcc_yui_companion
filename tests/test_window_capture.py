from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageGrab
from plugin.plugins.jcc_yui_companion import capture
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus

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
