"""Resolve the local ports selected by the current N.E.K.O. launcher."""

from __future__ import annotations

from urllib.parse import urlsplit


def _port(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError("Invalid N.E.K.O. server port")
    return value


def main_port() -> int | None:
    # The launcher updates the public config facade when it negotiates new ports.
    try:
        from config import MAIN_SERVER_PORT

        return _port(MAIN_SERVER_PORT)
    except ImportError:
        # A non-default panel port is evidence that 48911 may belong to another host.
        try:
            if panel_port() != 48916:
                return None
        except ImportError:
            pass
        except (OSError, ValueError):
            return None
        return 48911
    except (OSError, ValueError):
        return None


def panel_port() -> int:
    try:
        from config.network import resolve_user_plugin_base
    except ImportError:
        from config import USER_PLUGIN_SERVER_PORT

        return _port(USER_PLUGIN_SERVER_PORT)
    origin = urlsplit(resolve_user_plugin_base())
    if origin.scheme != "http" or origin.hostname != "127.0.0.1":
        raise ValueError("Invalid plugin server origin")
    return _port(origin.port)
