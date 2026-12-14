import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from plugin.plugins.jcc_yui_companion import panel_window, voice_status
from plugin.plugins.jcc_yui_companion.capture import Window

EDGE = r"c:\program files (x86)\microsoft\edge\application\msedge.exe"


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
    api.title.return_value = "金铲铲 · Yui 陪伴 [49321]"
    api.executable.side_effect = [r"C:\other\msedge.exe", EDGE]
    api.window.return_value = Window(5, 1)
    network = SimpleNamespace(resolve_user_plugin_base=lambda: "http://127.0.0.1:49321")
    monkeypatch.setitem(sys.modules, "config.network", network)
    assert panel_window.open_panel(host) == ""
    panel_window.os.startfile.assert_called_once_with(
        EDGE, arguments="--app=http://127.0.0.1:49321/plugin/jcc_yui_companion/ui/", show_cmd=4,
    )
    panel_window.raise_panel.assert_not_called()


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
    api.title.return_value = f"{title} [48916]"
    api.executable.return_value = EDGE.upper()
    assert panel_window.open_panel(host) == ""
    panel_window.raise_panel.assert_called_once_with(5)
    panel_window.os.startfile.assert_not_called()


@pytest.mark.parametrize("other_title", ["金铲铲 · Yui 陪伴", "金铲铲 · Yui 陪伴 [48919]"])
def test_other_or_unidentified_host_window_cannot_satisfy_launch(desktop, other_title):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1)]
    api.title.return_value = other_title
    api.window.return_value = Window(5, 1)
    api.executable.return_value = EDGE
    assert panel_window.MANUAL_OPEN in panel_window.open_panel(host)
    panel_window.raise_panel.assert_not_called()
    panel_window.os.startfile.assert_called_once_with(
        EDGE, arguments="--app=http://127.0.0.1:48916/plugin/jcc_yui_companion/ui/", show_cmd=4,
    )


def test_reuse_finds_the_correct_host_even_if_the_other_panel_is_first(desktop):
    host, api = desktop
    api.visible_windows.return_value = [Window(5, 1), Window(6, 2)]
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48919 if win.handle == 5 else 48916}]"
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
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48916 if win.handle == 5 else 48919}]"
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
    api.title.side_effect = lambda win: f"金铲铲 · Yui 陪伴 [{48916 if win.handle == 5 else 49316}]"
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
