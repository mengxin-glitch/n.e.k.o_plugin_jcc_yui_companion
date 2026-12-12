"""Watch mode tells the player when it times out instead of stopping silently."""

import asyncio
import logging
from types import SimpleNamespace

from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.observation import WATCH_EXPIRED_NOTICE, BoardObservation


def _host(pushed):
    def push_message(**message):
        pushed.append(message)
        return {"submitted": True}

    return SimpleNamespace(plugin_id="jcc_yui_companion", logger=logging.getLogger("jcc-test"), push_message=push_message)


def test_expired_watch_is_reported_in_status_until_watch_restarts():
    session = CompanionSession(_host([]))
    session.mode = "watching"
    session.watch_until = 0.0
    session.record_events(
        [{
            "type": "match_loss",
            "priority": "critical",
            "coalesce_key": "jcc-event-match-result",
            "summary": "血量归零，本局已经结束。",
            "source": "screen",
        }],
        0.0,
        narrate=True,
    )
    assert session.event_narration.view()["pending_count"] == 1
    status = asyncio.run(session.companion(action="status"))
    assert status["mode"] == "quiet"
    assert status["watch_expired"] is True
    assert status["event_narration"]["pending_count"] == 0
    with session.lock:
        session.set_mode("watching")
    assert session.watch_expired is False
    assert session.watch_expired_notice is False


def test_quiet_mode_chosen_by_the_player_is_not_reported_as_expired():
    session = CompanionSession(_host([]))
    with session.lock:
        session.start_quiet(new_match=True)
    status = asyncio.run(session.companion(action="status"))
    assert status["watch_expired"] is False


def test_expired_watch_sends_one_chat_notice():
    pushed = []
    host = _host(pushed)
    session = CompanionSession(host)
    # Skip window checks so the test does not depend on the desktop.
    session.path_error = True
    session.mode = "watching"
    session.watch_until = 0.0
    observation = BoardObservation(host, session)
    asyncio.run(observation.observe_board())
    asyncio.run(observation.observe_board())
    notices = [message for message in pushed if message.get("coalesce_key") == "jcc-watch-expired"]
    assert len(notices) == 1
    assert notices[0]["parts"][0]["text"] == WATCH_EXPIRED_NOTICE
    assert session.mode == "quiet"


def test_expired_watch_retries_notice_after_a_failed_push():
    pushed = []
    attempts = 0

    def push_message(**message):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return {"submitted": False}
        pushed.append(message)
        return {"submitted": True}

    host = SimpleNamespace(
        plugin_id="jcc_yui_companion",
        logger=logging.getLogger("jcc-test"),
        push_message=push_message,
    )
    session = CompanionSession(host)
    session.path_error = True
    session.mode = "watching"
    session.watch_until = 0.0
    observation = BoardObservation(host, session)

    asyncio.run(observation.observe_board())
    assert session.watch_expired_notice is True
    asyncio.run(observation.observe_board())

    notices = [message for message in pushed if message.get("coalesce_key") == "jcc-watch-expired"]
    assert attempts == 2
    assert len(notices) == 1
    assert session.watch_expired_notice is False
