import asyncio
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, panel_window, voice_status
from plugin.plugins.jcc_yui_companion.capture import Window

EDGE = r"c:\program files (x86)\microsoft\edge\application\msedge.exe"
REAL_PANEL_WINDOWS = panel_window.PanelWindows


@pytest.fixture
def desktop(monkeypatch):
    host, api = Mock(), Mock()
    host.dedicated_panel_available = True
    host.ctx.permissions.get.return_value.status = "granted"
    api.visible_windows.return_value = []
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(USER_PLUGIN_SERVER_PORT=48916))
    monkeypatch.delitem(sys.modules, "config.network", raising=False)
    monkeypatch.setattr(panel_window, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(panel_window, "windows_api", lambda: api)
    monkeypatch.setattr(panel_window, "edge_executable", lambda: EDGE)
    monkeypatch.setattr(panel_window, "raise_panel", Mock())
    monkeypatch.setattr(panel_window, "time", SimpleNamespace(sleep=Mock()))
    monkeypatch.setattr(panel_window, "os", SimpleNamespace(startfile=Mock()))
    return host, api


def test_invitation_opens_only_current_local_plugin_page(desktop, monkeypatch):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1)]
    api.title.return_value = "金铲铲 · Yui 陪伴 [49321] · HUD"
    api.executable.side_effect = [r"C:\other\msedge.exe", EDGE]
    api.window.return_value = Window(5, 1)
    network = SimpleNamespace(resolve_user_plugin_base=lambda: "http://127.0.0.1:49321")
    monkeypatch.setitem(sys.modules, "config.network", network)
    assert panel_window.open_panel(host) == ""
    panel_window.os.startfile.assert_called_once_with(
        EDGE, arguments="--app=http://127.0.0.1:49321/plugin/jcc_yui_companion/ui/#overlay", show_cmd=4,
    )
    panel_window.raise_panel.assert_not_called()
    host.panel_dock.command.assert_called_once_with("attach")


def test_browser_acceptance_without_a_window_reports_manual_entry(desktop):
    host, _ = desktop
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.os.startfile.assert_called_once()
    assert panel_window.time.sleep.call_count == 4


@pytest.mark.parametrize("title", sorted(panel_window.PANEL_TITLES))
def test_existing_verified_window_is_raised_once(desktop, title):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1)]
    api.window.return_value = Window(5, 1)
    api.title.return_value = f"{title} [48916] · HUD"
    api.executable.return_value = EDGE.upper()
    assert panel_window.open_panel(host) == ""
    panel_window.raise_panel.assert_called_once_with(5)
    panel_window.os.startfile.assert_not_called()


@pytest.mark.parametrize("other_title", ["金铲铲 · Yui 陪伴", "金铲铲 · Yui 陪伴 [48919] · HUD",
                                         "金铲铲 · Yui 陪伴 [48916]", "金铲铲 · Yui 陪伴 [48916] · HUD - Microsoft Edge"])
def test_other_or_unidentified_host_window_cannot_satisfy_launch(desktop, other_title):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1)]
    api.title.return_value = other_title
    api.window.return_value = Window(5, 1)
    api.executable.return_value = EDGE
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.raise_panel.assert_not_called()
    panel_window.os.startfile.assert_called_once_with(
        EDGE, arguments="--app=http://127.0.0.1:48916/plugin/jcc_yui_companion/ui/#overlay", show_cmd=4,
    )


def test_reuse_finds_the_correct_host_even_if_the_other_panel_is_first(desktop):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1), Window(6, 2)]
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48919 if win.handle == 5 else 48916}] · HUD"
    api.window.side_effect = lambda handle: Window(handle, handle - 4)
    api.executable.return_value = EDGE
    assert panel_window.open_panel(host) == ""
    panel_window.raise_panel.assert_called_once_with(6)
    panel_window.os.startfile.assert_not_called()


def test_reopen_after_port_change_leaves_the_previous_instance_alone(desktop, monkeypatch):
    host, api = desktop
    origin = Mock(side_effect=["http://127.0.0.1:48916", "http://127.0.0.1:48919"])
    monkeypatch.setitem(sys.modules, "config.network", SimpleNamespace(resolve_user_plugin_base=origin))
    windows = {5: Window(5, 1), 6: Window(6, 2)}
    api.visible_windows.return_value = list(windows.values())
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48916 if win.handle == 5 else 48919}] · HUD"
    api.window.side_effect = windows.get
    api.executable.return_value = EDGE
    assert panel_window.open_panel(host) == ""
    assert panel_window.open_panel(host) == ""
    assert [call.args[0] for call in panel_window.raise_panel.call_args_list] == [5, 6]
    panel_window.os.startfile.assert_not_called()


@pytest.mark.parametrize("has_resolver", [True, False])
def test_same_role_uses_the_current_pair_of_host_ports(desktop, monkeypatch, has_resolver):
    host, api = desktop
    sys.modules["config"].MAIN_SERVER_PORT = 49311
    if has_resolver:
        network = SimpleNamespace(resolve_user_plugin_base=lambda: "http://127.0.0.1:49316")
        monkeypatch.setitem(sys.modules, "config.network", network)
    else:
        sys.modules["config"].USER_PLUGIN_SERVER_PORT = 49316
    windows = {5: Window(5, 1), 6: Window(6, 2)}
    api.visible_windows.return_value = list(windows.values())
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48916 if win.handle == 5 else 49316}] · HUD"
    api.window.side_effect = windows.get
    api.executable.return_value = EDGE
    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = b'{"is_current":true,"is_voice_mode":true,"is_active":true}'
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)

    assert panel_window.open_panel(host) == ""
    panel_window.raise_panel.assert_called_once_with(6)
    panel_window.os.startfile.assert_not_called()
    assert voice_status.connection_state(voice_status.read_connection("YUI")) == "connected"
    connect.assert_called_once_with("127.0.0.1", 49311, timeout=0.65)


@pytest.mark.parametrize("has_resolver", [True, False])
def test_custom_panel_with_no_known_main_port_cannot_query_the_default_instance(desktop, monkeypatch, has_resolver):
    if has_resolver:
        network = SimpleNamespace(resolve_user_plugin_base=lambda: "http://127.0.0.1:49316")
        monkeypatch.setitem(sys.modules, "config.network", network)
    else:
        sys.modules["config"].USER_PLUGIN_SERVER_PORT = 49316
    connect = Mock()
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert voice_status.read_connection("YUI") == {}
    connect.assert_not_called()


@pytest.mark.parametrize("status", ["denied", "undecided", "unavailable"])
def test_no_browser_launch_without_grant(desktop, status):
    host, _ = desktop
    host.ctx.permissions.get.return_value.status = status
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.os.startfile.assert_not_called()


@pytest.mark.parametrize("bad_port", [0, 65536, "48916/other", "48916 --profile-directory=Other"])
def test_invalid_port_never_reaches_launcher(desktop, bad_port):
    host, _ = desktop
    sys.modules["config"].USER_PLUGIN_SERVER_PORT = bad_port
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.os.startfile.assert_not_called()


def test_external_address_never_reaches_launcher(desktop, monkeypatch):
    host, _ = desktop
    network = SimpleNamespace(resolve_user_plugin_base=lambda: "http://example.org:48916")
    monkeypatch.setitem(sys.modules, "config.network", network)
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.os.startfile.assert_not_called()


def test_legacy_desktop_reports_launch_error(desktop):
    host, _ = desktop
    host.ctx = SimpleNamespace()
    panel_window.os.startfile.side_effect = OSError()
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.os.startfile.assert_called_once()


@pytest.mark.parametrize("work,dpi", [
    ((0, 0, 2560, 1392), 96), ((-1920, -50, 0, 1030), 144), ((80, 10, 1366, 720), 120),
    ((0, 0, 1280, 720), 192), ((0, 0, 3840, 2100), 192), ((-500, 0, -180, 600), 96),
])
def test_dock_fits_monitor_and_avoids_shop(work, dpi):
    left, top, right, bottom = work
    board = left, top, right, bottom + 40
    for layout in panel_window.LAYOUTS:
        x, y, width, height = panel_window.panel_rect(work, dpi, layout, board)
        assert left <= x < x + width <= right
        assert top <= y < y + height <= bottom
        if layout != "full":
            assert y + height <= top + round((board[3] - top) * .77)
        x, y, width, height = panel_window.panel_rect(work, dpi, layout, board, (30000, -30000))
        assert left <= x < x + width <= right and top <= y < y + height <= bottom


@pytest.fixture
def docked(desktop, monkeypatch):
    host, api = desktop
    panel, game, other = Window(5, 2), Window(6, 3), Window(7, 4)
    windows = {w.handle: w for w in (panel, game, other)}
    api.visible_windows.return_value = list(windows.values())
    api.window.side_effect = windows.get
    api.title.side_effect = {panel: "金铲铲 · Yui 陪伴 [48916] · HUD", game: "jkchess_hd", other: "other"}.get
    api.executable.side_effect = {panel: EDGE, game: r"C:\Game\jkchess_hd.exe", other: r"C:\Other.exe"}.get
    api.foreground.return_value = game
    api.is_visible.return_value = True
    api.is_iconic.return_value = api.mouse_button_down.return_value = False
    native = Mock()
    native.physical.side_effect = nullcontext
    native.work.return_value = (0, 0, 2560, 1392), 96
    native.maximized.return_value = False
    native.covered_by_game.return_value = False
    pinned = set()
    rects = {game: (0, 0, 2560, 1440), panel: (0, 0, 1265, 1372)}

    def resize(w, bounds):
        x, y, width, height = bounds
        rects[w] = x, y, x + width, y + height

    native.resize.side_effect = resize
    native.rect.side_effect = rects.get
    native.pinned.side_effect = pinned.__contains__
    native.pin.side_effect = lambda w, add: pinned.add(w) if add else pinned.discard(w)
    monkeypatch.setattr(panel_window, "PanelWindows", lambda: native)
    monkeypatch.setattr(panel_window, "Thread", Mock())
    dock = panel_window.PanelDock(SimpleNamespace(path_error=False, game_executable=""), host.logger)
    return SimpleNamespace(dock=dock, api=api, native=native, panel=panel, game=game, other=other,
                           windows=windows, pinned=pinned, rects=rects)


def test_follow_purchases_and_equipment_drags_without_moving_manual_position(docked):
    d = docked
    assert d.dock.command("attach") == {"layout": "compact", "follow": True}
    assert d.pinned == {d.panel}
    d.native.resize.assert_called_once_with(d.panel, (2128, 703, 416, 390))
    manual = (2116, 981, 2532, 1371)
    d.rects[d.panel] = manual
    for foreground in (d.panel, d.game, d.game):
        d.api.foreground.return_value = foreground
        d.api.mouse_button_down.return_value = foreground == d.game
        d.dock.update()
        assert d.pinned == {d.panel} and d.rects[d.panel] == manual
    d.api.mouse_button_down.return_value = False
    d.dock.command("attach")
    d.native.resize.assert_called_once()
    d.dock.command("strip")
    assert d.rects[d.panel] == (2116, 1255, 2532, 1371)
    d.dock.command("full")
    d.dock.command("compact")
    assert d.rects[d.panel] == manual
    d.api.foreground.return_value = d.other
    d.dock.update()
    assert not d.pinned
    d.api.foreground.return_value = d.game
    d.dock.update()
    assert d.pinned == {d.panel}
    assert d.dock.command("unpin")["follow"] is False
    d.dock.update()
    assert not d.pinned
    d.dock.command("pin")
    d.dock.stop()
    assert not d.pinned and not d.dock.command("attach")


def test_game_can_cover_pinned_panel_without_changing_focus(docked, monkeypatch):
    d = docked
    d.pinned.add(d.game)
    clock = Mock(return_value=10)
    monkeypatch.setattr(panel_window, "time", SimpleNamespace(monotonic=clock))
    d.dock.command("attach")
    d.native.pin.reset_mock()
    d.dock.update()
    d.native.pin.assert_not_called()
    d.native.covered_by_game.return_value = True
    clock.return_value += 1
    d.api.mouse_button_down.return_value = True
    d.dock.update()
    d.native.pin.assert_not_called()
    d.api.mouse_button_down.return_value = False
    d.dock.update()
    d.dock.update()
    d.native.pin.assert_called_once_with(d.panel, True)
    d.native.covered_by_game.return_value = False
    clock.return_value += 1
    d.dock.update()
    d.native.pin.assert_called_once_with(d.panel, True)
    d.native.resize.assert_called_once()
    d.api.mouse_button_down.return_value = True
    d.dock.command("unpin")
    assert d.pinned == {d.game}


def test_check_layer_only_traverses_handles_above_hud():
    d = SimpleNamespace(native=Mock(), panel=Window(5, 2), game=Window(6, 3))
    check = REAL_PANEL_WINDOWS.covered_by_game
    d.native.neighbor.side_effect = [47, d.game.handle]
    assert check(d.native, d.panel, d.game)
    d.native.neighbor.side_effect = [47, None]
    assert not check(d.native, d.panel, d.game)
    d.native.neighbor.side_effect = None
    d.native.neighbor.return_value = 47
    d.native.neighbor.reset_mock()
    assert not check(d.native, d.panel, d.game) and d.native.neighbor.call_count == 32


def test_game_restart_minimize_and_monitor_change(docked):
    d = docked
    d.dock.command("attach")
    for window in (d.panel, d.game):
        d.api.is_iconic.side_effect = lambda handle, w=window: handle == w.handle
        d.dock.update()
        assert not d.pinned
        d.api.is_iconic.side_effect = None
        d.dock.update()
        assert d.pinned == {d.panel}
    del d.windows[d.game.handle]
    d.dock.update()
    assert not d.pinned
    d.windows[d.game.handle] = d.game
    d.rects[d.game] = (-1920, 0, 0, 1080)
    d.native.work.return_value = (-1920, 0, 0, 1040), 144
    d.dock.update()
    assert d.pinned == {d.panel}
    assert -1920 < d.rects[d.panel][0] < d.rects[d.panel][2] < 0


def test_unowned_pin_and_reused_handles_are_untouched(docked):
    d = docked
    d.pinned.add(d.panel)
    d.dock.command("attach")
    d.dock.command("unpin")
    d.dock.close()
    d.native.pin.assert_not_called()
    d.pinned.clear()
    d.dock.command("pin")
    d.windows[d.panel.handle] = Window(d.panel.handle, 100)
    d.dock.update()
    d.native.pin.assert_called_once_with(d.panel, True)
    assert d.dock.window is None


def test_port_change_and_navigation_release_only_our_pin(docked):
    d = docked
    d.dock.command("attach")
    sys.modules["config"].USER_PLUGIN_SERVER_PORT = 49116
    d.dock.update()
    assert not d.pinned and d.dock.window is None
    sys.modules["config"].USER_PLUGIN_SERVER_PORT = 48916
    d.dock.command("attach")
    d.api.title.side_effect = None
    d.api.title.return_value = "another page"
    d.dock.update()
    assert not d.pinned and d.dock.window is None
    assert d.dock.command("compact") is None


def test_dpi_unaware_game_uses_edge_scale_and_releases_on_bad_port(docked):
    d = docked
    d.native.work.side_effect = lambda w: ((0, 0, 2560, 1392), 144 if w == d.panel else 96)
    d.dock.command("attach")
    left, top, right, bottom = d.rects[d.panel]
    assert right - left == 522 and bottom - top == 474
    assert d.pinned
    sys.modules["config"].USER_PLUGIN_SERVER_PORT = 0
    d.dock.update()
    assert not d.pinned and not d.dock.window


def test_open_action_uses_existing_grant_and_layout_cannot_target_arbitrary_windows(desktop):
    host, _ = desktop
    host.ctx.permissions.get.return_value.status = "denied"
    assert asyncio.run(YuiJccCompanion.tactics_window(host, "open")).is_err()
    panel_window.os.startfile.assert_not_called()
    assert asyncio.run(YuiJccCompanion.tactics_window(host, "resize", handle=123)).is_err()
    host.panel_dock.command.assert_not_called()
    host.panel_dock.command.return_value = {"layout": "strip", "follow": True}
    result = asyncio.run(YuiJccCompanion.tactics_window(host, "strip"))
    assert result.unwrap() == host.panel_dock.command.return_value
    host.panel_dock.command.assert_called_once_with("strip")
