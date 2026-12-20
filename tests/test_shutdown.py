import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries


def plugin_for_shutdown():
    session = CompanionSession(Mock())
    session.mode = "quiet"
    session.game_chat.close = Mock()
    return SimpleNamespace(
        session=session, references=ReferenceQueries(session), game_input=SimpleNamespace(stop=AsyncMock()),
        _warmup=None, _preview_task=None, panel_dock=Mock(),
    )


def test_worker_loop_closed_before_teardown_still_restores_input_and_clears_queries():
    plugin = plugin_for_shutdown()

    async def load():
        plugin._preview_task = asyncio.create_task(asyncio.sleep(0))
        plugin._warmup = asyncio.create_task(asyncio.Event().wait())
        plugin.session.live._pending["background"] = asyncio.create_task(asyncio.Event().wait())
        await plugin._preview_task

    asyncio.run(load())
    assert plugin._preview_task.get_loop().is_closed()
    assert plugin._warmup.cancelled()
    assert asyncio.run(YuiJccCompanion.shutdown(plugin)).unwrap() == {"status": "stopped"}
    plugin.game_input.stop.assert_awaited_once()
    plugin.panel_dock.stop.assert_called_once_with()
    plugin.session.game_chat.close.assert_called_once_with("YUI")
    assert not plugin.session.live._pending and plugin.session.mode == "idle"
    assert plugin._preview_task is None and plugin._warmup is None


def test_local_background_work_is_cancelled_before_shutdown_returns():
    plugin = plugin_for_shutdown()

    async def check():
        task = plugin._preview_task = asyncio.create_task(asyncio.Event().wait())
        await asyncio.sleep(0)
        await YuiJccCompanion.shutdown(plugin)
        assert task.cancelled()
        plugin.game_input.stop.assert_awaited_once()

    asyncio.run(check())


def test_failed_chat_cleanup_still_stops_desktop_monitor():
    plugin = plugin_for_shutdown()
    plugin.session.game_chat.close.side_effect = RuntimeError("host offline")
    with pytest.raises(RuntimeError, match="host offline"):
        asyncio.run(YuiJccCompanion.shutdown(plugin))
    plugin.game_input.stop.assert_awaited_once()
    assert plugin.session.mode == "idle" and not plugin.session.input_enabled
