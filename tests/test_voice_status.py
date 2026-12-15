import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import voice_status
from plugin.plugins.jcc_yui_companion.voice_status import VoiceStatus, connection_state, read_connection


@pytest.mark.parametrize("data, expected", [
    ({}, "unknown"),
    ({"is_current": False, "is_active": True}, "other_role"),
    ({"is_current": True, "is_voice_starting": True}, "connecting"),
    ({"is_current": True, "is_voice_mode": True, "is_active": True}, "connected"),
    ({"is_current": True, "is_voice_mode": False, "is_active": True}, "off"),
    ({"is_current": True, "is_voice_mode": True, "is_active": False}, "unknown"),
    ({"is_current": "true", "is_voice_mode": True}, "unknown"),
])
def test_connection_requires_explicit_host_flags(data, expected):
    assert connection_state(data) == expected


def test_connection_only_reads_a_local_role_status_and_rejects_redirects(monkeypatch):
    client = Mock()
    response = client.getresponse.return_value
    response.status = 302
    connect = Mock(return_value=client)
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert read_connection("../other") == {}
    connect.assert_not_called()
    assert read_connection("角色 ?") == {}
    assert connect.call_args.args[0] == "127.0.0.1"
    client.request.assert_called_once_with("GET", "/api/characters/catgirl/%E8%A7%92%E8%89%B2%20%3F/voice_mode_status")
    client.close.assert_called_once()
    response.read.assert_not_called()


@pytest.mark.parametrize("port", [0, 65536, "48911/other", "http://example.invalid:48911", True])
def test_invalid_host_port_cannot_read_another_instances_voice_status(monkeypatch, port):
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=port))
    connect = Mock()
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert read_connection("YUI") == {}
    connect.assert_not_called()


@pytest.mark.parametrize("configured, expected", [(49211, 49211), (None, 48911)])
def test_older_host_uses_its_configured_main_port_or_default(monkeypatch, configured, expected):
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=configured) if configured else None)
    monkeypatch.delitem(sys.modules, "config.network", raising=False)
    connect = Mock()
    connect.return_value.getresponse.return_value.status = 503
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert read_connection("YUI") == {}
    connect.assert_called_once_with("127.0.0.1", expected, timeout=0.65)


def test_voice_status_rejects_an_oversized_but_valid_json_response(monkeypatch):
    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = 200
    response.read.side_effect = lambda limit: b'{"is_current":true}'.ljust(4097)[:limit]
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert read_connection("YUI") == {}
    connect.return_value.close.assert_called_once()


def test_voice_status_drops_response_when_host_changes_during_read(monkeypatch):
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=48911))
    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = 200

    def change_port(_limit):
        sys.modules["config"].MAIN_SERVER_PORT = 49311
        return b'{"is_current":true,"is_voice_mode":true,"is_active":true}'

    response.read.side_effect = change_port
    monkeypatch.setattr(voice_status.http.client, "HTTPConnection", connect)
    assert read_connection("YUI") == {}
    connect.return_value.close.assert_called_once()


def setup(monkeypatch, granted=True):
    host = Mock()
    permissions = host.ctx.permissions.get.return_value
    permissions.status = "granted" if granted else "undecided"
    clock = SimpleNamespace(now=100.0)
    callbacks = {}
    watcher = host.bus.conversations_v2.watch.return_value
    watcher.subscribe.side_effect = lambda on: lambda callback: callbacks.update({on: callback})
    watcher.start = AsyncMock()
    watcher.stop = AsyncMock()
    monkeypatch.setattr(voice_status, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(voice_status, "read_connection", Mock(return_value={
        "is_current": True, "is_active": True, "is_voice_mode": True,
    }))
    return VoiceStatus(host), watcher, clock, callbacks


def test_main_port_switch_with_same_role_refreshes_immediately_and_retires_old_playback(monkeypatch):
    status, first_watcher, clock, callbacks = setup(monkeypatch)
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=48911))

    async def check():
        await status.refresh("YUI")
        previous = callbacks.copy()
        reply = SimpleNamespace(character="YUI", id="r", input_id="one", audio_expected=True)
        audio = SimpleNamespace(reply_id="r", presentation_id="p", turn_id="one")
        previous["reply.started"](SimpleNamespace(reply=reply))
        previous["playback.started"](audio)
        assert status.busy(clock.now)
        next_watcher = Mock(start=AsyncMock(), stop=AsyncMock())
        next_watcher.subscribe.side_effect = first_watcher.subscribe.side_effect
        status.host.bus.conversations_v2.watch.return_value = next_watcher
        sys.modules["config"].MAIN_SERVER_PORT = 49311
        clock.now += 0.1
        await status.refresh("YUI")
        assert voice_status.read_connection.call_count == 2
        first_watcher.stop.assert_awaited_once()
        next_watcher.start.assert_awaited_once()
        assert not status.busy(clock.now)
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        previous["playback.stopped"](audio)
        assert status.view({}, clock.now)["activity"] == "responding"
        await status.close()

    asyncio.run(check())


def test_switch_while_polling_rejects_old_status_then_retries_on_the_next_refresh(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch)
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=48911))

    def switch(_role):
        sys.modules["config"].MAIN_SERVER_PORT = 49311
        return {"is_current": True, "is_active": True, "is_voice_mode": True, "is_listening": True}

    async def check():
        voice_status.read_connection.side_effect = switch
        await status.refresh("YUI")
        assert status.view({}, clock.now) == {"connection": "unknown", "activity": "idle", "receipts": False}
        watcher.start.assert_not_awaited()
        voice_status.read_connection.side_effect = None
        await status.refresh("YUI")
        assert status.view({}, clock.now) == {"connection": "connected", "activity": "idle", "receipts": True}
        watcher.start.assert_awaited_once()
        await status.close()

    asyncio.run(check())


def test_missing_permission_does_not_open_a_watcher_or_invent_microphone_activity(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch, granted=False)

    async def check():
        await status.refresh("YUI")
        assert status.view({}, clock.now) == {"connection": "connected", "activity": "idle", "receipts": False}
        status.submitted(clock.now)
        assert status.view({}, clock.now)["activity"] == "waiting"
        assert status.view({"in_progress": 1}, clock.now)["activity"] == "analyzing"
        assert status.view({}, clock.now + 21)["activity"] == "idle"
        watcher.start.assert_not_called()
        await status.close()

    asyncio.run(check())


def test_only_a_current_authorized_receipt_can_clear_voice_for_automatic_commentary(monkeypatch):
    status, watcher, clock, callbacks = setup(monkeypatch)

    async def check():
        assert not await status.allow_automatic_reply("YUI")
        watcher.start.assert_not_called()
        await status.refresh("YUI")
        assert await status.allow_automatic_reply("YUI")
        callbacks["input.submitted"](SimpleNamespace(
            submission=SimpleNamespace(character="YUI", id="q", input_source="audio")
        ))
        assert not await status.allow_automatic_reply("YUI")
        clock.now += 21
        assert not await status.allow_automatic_reply("YUI")
        await status.expire()
        watcher.stop.assert_awaited_once()
        await status.refresh("YUI")
        status.host.ctx.permissions.get.return_value.status = "denied"
        assert not await status.allow_automatic_reply("YUI")

    asyncio.run(check())


def test_role_and_reply_correlation_and_no_transcript_retention(monkeypatch):
    status, watcher, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        watcher.start.assert_awaited_once()
        assert set(callbacks) == set(voice_status.EVENTS)
        submission = SimpleNamespace(character="YUI", id="one", input_source="voice", text="private test phrase")
        callbacks["input.submitted"](SimpleNamespace(submission=submission))
        assert status.view({}, clock.now)["activity"] == "heard"
        assert status.busy(clock.now)
        assert "private test phrase" not in repr(vars(status))
        reply = SimpleNamespace(character="YUI", id="answer", input_id="one", audio_expected=True)
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "responding"
        playback = SimpleNamespace(reply_id="unrelated", presentation_id="A", turn_id="turn")
        callbacks["playback.started"](playback)
        assert status.view({}, clock.now)["activity"] == "responding"
        callbacks["reply.closed"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "awaiting_audio"
        playback.reply_id = "answer"
        callbacks["playback.started"](playback)
        assert status.view({}, clock.now)["activity"] == "playing"
        assert status.busy(clock.now) and not status.busy(clock.now + 61)
        assert status.view({"background_queries": 1}, clock.now)["activity"] == "playing"
        callbacks["playback.stopped"](playback)
        assert not status.busy(clock.now)
        callbacks["playback.started"](playback)
        assert status.view({}, clock.now)["activity"] == "idle"
        await status.close()
        watcher.stop.assert_awaited_once()
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "idle"

    asyncio.run(check())


@pytest.mark.parametrize("change", ["revoke", "timeout", "role"])
def test_voice_subscription_retires_when_context_changes(monkeypatch, change):
    status, watcher, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        old = callbacks["reply.started"]
        if change == "revoke":
            status.host.ctx.permissions.get.return_value.status = "denied"
        elif change == "role":
            await status.refresh("Other")
        else:
            clock.now += 22
        await status.expire()
        watcher.stop.assert_awaited_once()
        old(SimpleNamespace(reply=SimpleNamespace(character="YUI", id="old", input_id=None)))
        assert status.view({}, clock.now)["activity"] == "idle"
        await status.close()

    asyncio.run(check())


def test_voice_cannot_approve_a_turn_before_the_subscription_is_ready(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch)

    async def check():
        starting, finish = asyncio.Event(), asyncio.Event()

        async def start():
            starting.set()
            await finish.wait()

        watcher.start.side_effect = start
        refresh = asyncio.create_task(status.refresh("YUI"))
        try:
            await asyncio.wait_for(starting.wait(), timeout=1)
            assert not await status.allow_automatic_reply("YUI")
            assert not status.view({}, clock.now)["receipts"]
        finally:
            finish.set()
            await refresh
        assert await status.allow_automatic_reply("YUI")
        await status.close()

    asyncio.run(check())


def test_unavailable_watcher_is_optional_and_uses_backoff(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch)
    watcher.start.side_effect = RuntimeError("unsupported")

    async def check():
        await status.refresh("YUI")
        await status.refresh("YUI")
        watcher.start.assert_awaited_once()
        watcher.stop.assert_awaited_once()
        assert not status.view({}, clock.now)["receipts"]
        assert status.view({}, clock.now)["connection"] == "connected"

    asyncio.run(check())


@pytest.mark.parametrize("reason", ["interrupted", "discarded", "failed"])
@pytest.mark.parametrize("playing", [False, True])
def test_interrupted_reply_releases_the_floor_and_ignores_late_audio(monkeypatch, reason, playing):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        reply = SimpleNamespace(character="YUI", id="first", input_id="question", audio_expected=True)
        audio = SimpleNamespace(reply_id=reply.id, presentation_id="first-audio", turn_id="turn")
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        if playing:
            callbacks["playback.started"](audio)
        assert status.busy(clock.now)
        reply.close_reason = reason
        callbacks["reply.closed"](SimpleNamespace(reply=reply))
        callbacks["playback.started"](audio)
        assert not status.busy(clock.now)
        assert status.view({}, clock.now)["activity"] == "idle"
        followup = SimpleNamespace(character="YUI", id="second", input_id="next", audio_expected=True)
        callbacks["reply.started"](SimpleNamespace(reply=followup))
        callbacks["playback.stopped"](audio)
        callbacks["reply.closed"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "responding"
        await status.close()

    asyncio.run(check())


def test_reopening_panel_after_subscription_expiry_restores_receipts_immediately(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        clock.now += 21
        await status.expire()
        await status.refresh("YUI")
        assert status.view({}, clock.now)["receipts"]
        assert watcher.start.await_count == 2
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("transition", ["disconnected", "restarting", "text"])
def test_same_role_session_change_retires_unfinished_playback(monkeypatch, transition):
    status, old_watcher, clock, callbacks = setup(monkeypatch)
    reply = SimpleNamespace(character="YUI", id="reply", input_id="one", audio_expected=True)
    audio = SimpleNamespace(reply_id=reply.id, presentation_id="audio", turn_id="turn")

    async def check():
        await status.refresh("YUI")
        old_callbacks = callbacks.copy()
        old_callbacks["reply.started"](SimpleNamespace(reply=reply))
        old_callbacks["playback.started"](audio)
        assert status.busy(clock.now)

        # Each SDK watch() returns a new subscription even when the role is the same.
        new_watcher = Mock(start=AsyncMock(), stop=AsyncMock())
        new_watcher.subscribe.side_effect = old_watcher.subscribe.side_effect
        status.host.bus.conversations_v2.watch.return_value = new_watcher
        voice_status.read_connection.return_value = {
            "is_current": True, "is_active": transition == "text",
            "is_voice_mode": transition == "restarting", "is_voice_starting": transition == "restarting",
        }
        clock.now += 2
        await status.refresh("YUI")
        assert not status.busy(clock.now)
        assert status.view({}, clock.now)["activity"] == "idle"
        old_watcher.stop.assert_awaited_once()
        await status.refresh("YUI")
        if transition == "disconnected":
            assert not status.view({}, clock.now)["receipts"]
            new_watcher.start.assert_not_awaited()
        if transition != "text":
            voice_status.read_connection.return_value = {
                "is_current": True, "is_active": True, "is_voice_mode": True,
            }
            clock.now += 2
            await status.refresh("YUI")
        new_watcher.start.assert_awaited_once()
        assert status.view({}, clock.now)["receipts"]

        # A reconnect can reuse reply and playback IDs. Only the new watcher may close them.
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        callbacks["playback.started"](audio)
        old_callbacks["playback.stopped"](audio)
        assert status.view({}, clock.now)["activity"] == "playing"
        callbacks["playback.stopped"](audio)
        assert not status.busy(clock.now)
        await status.close()

    asyncio.run(check())


def test_transient_status_failure_preserves_live_receipts(monkeypatch):
    status, watcher, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        reply = SimpleNamespace(character="YUI", id="current", input_id=None, audio_expected=True)
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        for data in ({}, {"is_current": True, "is_active": True, "is_voice_mode": True}):
            clock.now += 2
            voice_status.read_connection.return_value = data
            await status.refresh("YUI")
            assert status.busy(clock.now)
            assert status.view({}, clock.now)["activity"] == "responding"
        watcher.start.assert_awaited_once()
        watcher.stop.assert_not_awaited()
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("failed_start", [False, True])
def test_connected_session_keeps_early_input_or_retries_failed_subscription(monkeypatch, failed_start):
    status, watcher, clock, callbacks = setup(monkeypatch)
    if failed_start:
        watcher.start.side_effect = [RuntimeError("starting"), None]

    async def check():
        voice_status.read_connection.return_value = {"is_current": True, "is_voice_starting": True}
        await status.refresh("YUI")
        if not failed_start:
            submission = SimpleNamespace(character="YUI", id="first", input_source="voice")
            callbacks["input.submitted"](SimpleNamespace(submission=submission))
        voice_status.read_connection.return_value = {"is_current": True, "is_active": True, "is_voice_mode": True}
        clock.now += 2
        await status.refresh("YUI")
        await status.refresh("YUI")
        state = status.view({}, clock.now)
        assert state["receipts"] and state["connection"] == "connected"
        assert state["activity"] == ("idle" if failed_start else "heard")
        assert watcher.start.await_count == (2 if failed_start else 1)
        await status.close()

    asyncio.run(check())


def test_cancelled_subscription_start_can_be_retried(monkeypatch):
    status, watcher, clock, _ = setup(monkeypatch)
    watcher.start.side_effect = [asyncio.CancelledError(), None]

    async def check():
        with pytest.raises(asyncio.CancelledError):
            await status.refresh("YUI")
        assert not status.view({}, clock.now)["receipts"]
        watcher.stop.assert_awaited_once()
        await status.refresh("YUI")
        assert watcher.start.await_count == 2
        assert status.view({}, clock.now)["receipts"]
        await status.close()

    asyncio.run(check())


def test_late_start_from_interrupted_turn_cannot_cover_a_new_reply(monkeypatch):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        first = SimpleNamespace(character="YUI", id="old", input_id=None, audio_expected=True)
        second = SimpleNamespace(character="YUI", id="new", input_id=None, audio_expected=True)
        callbacks["reply.started"](SimpleNamespace(reply=first))
        closed = SimpleNamespace(**vars(first), close_reason="interrupted")
        callbacks["reply.closed"](SimpleNamespace(reply=closed))
        callbacks["reply.started"](SimpleNamespace(reply=second))
        callbacks["reply.started"](SimpleNamespace(reply=first))
        callbacks["playback.started"](SimpleNamespace(reply_id="new", presentation_id="new", turn_id="turn"))
        callbacks["reply.started"](SimpleNamespace(reply=second))
        assert status.view({}, clock.now)["activity"] == "playing"
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("late", ["old_input", "current_input", "old_reply", "old_failure", "old_stop"])
def test_interrupting_with_a_second_question_keeps_its_playback_until_its_own_stop(monkeypatch, late):
    status, _, clock, callbacks = setup(monkeypatch)
    first = SimpleNamespace(submission=SimpleNamespace(character="YUI", id="one", input_source="voice"))
    second = SimpleNamespace(submission=SimpleNamespace(character="YUI", id="two", input_source="voice"))
    old_reply = SimpleNamespace(reply=SimpleNamespace(character="YUI", id="a", input_id=None, audio_expected=True))
    new_reply = SimpleNamespace(reply=SimpleNamespace(character="YUI", id="b", input_id="two", audio_expected=True))
    old_audio = SimpleNamespace(reply_id="a", presentation_id="x", turn_id="one")
    new_audio = SimpleNamespace(reply_id="b", presentation_id="y", turn_id="two")

    async def check():
        await status.refresh("YUI")
        callbacks["input.submitted"](first)
        callbacks["reply.started"](old_reply)
        callbacks["playback.started"](old_audio)
        callbacks["input.submitted"](second)
        callbacks["reply.started"](new_reply)
        callbacks["playback.started"](new_audio)
        if late == "old_input":
            callbacks["input.submitted"](first)
        elif late == "current_input":
            callbacks["input.submitted"](second)
        elif late == "old_reply":
            callbacks["reply.started"](old_reply)
        elif late == "old_failure":
            old_reply.reply.close_reason = "failed"
            callbacks["reply.closed"](old_reply)
        else:
            callbacks["playback.stopped"](old_audio)
        assert status.view({}, clock.now)["activity"] == "playing"
        assert status.busy(clock.now)
        callbacks["playback.stopped"](new_audio)
        assert not status.busy(clock.now)
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("source", ["callback", "snapshot"])
def test_stop_without_start_does_not_reopen_an_audio_wait_on_reply_close(monkeypatch, source):
    status, _, clock, callbacks = setup(monkeypatch)
    reply = SimpleNamespace(character="YUI", id="r", input_id="i", audio_expected=True, close_reason="completed")
    audio = SimpleNamespace(reply_id="r", turn_id="i", presentation_id="p", state="stopped")

    async def check():
        await status.refresh("YUI")
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        if source == "callback":
            callbacks["playback.stopped"](audio)
        else:
            reply.playbacks = (audio,)
        callbacks["reply.closed"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "idle"
        callbacks["playback.started"](audio)
        assert not status.busy(clock.now)
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("reason", ["failed", "interrupted", "discarded"])
def test_missing_reply_start_releases_only_the_matching_voice_input(monkeypatch, reason):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        submission = SimpleNamespace(character="YUI", id="two", input_source="voice")
        callbacks["input.submitted"](SimpleNamespace(submission=submission))
        for input_id in (None, "one", "two"):
            reply = SimpleNamespace(character="YUI", id=f"r-{input_id}", input_id=input_id,
                                    audio_expected=True, close_reason=reason)
            callbacks["reply.closed"](SimpleNamespace(reply=reply))
            assert status.busy(clock.now) == (input_id != "two")
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "idle"
        await status.close()

    asyncio.run(check())


@pytest.mark.parametrize("phase", ["heard", "awaiting_audio"])
def test_plugin_submission_cannot_overwrite_confirmed_speech_or_extend_its_timeout(monkeypatch, phase):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        submission = SimpleNamespace(character="YUI", id="one", input_source="voice")
        callbacks["input.submitted"](SimpleNamespace(submission=submission))
        if phase == "awaiting_audio":
            reply = SimpleNamespace(character="YUI", id="r", input_id="one", audio_expected=True)
            callbacks["reply.started"](SimpleNamespace(reply=reply))
            callbacks["reply.closed"](SimpleNamespace(reply=reply))
        clock.now += 3
        status.submitted(clock.now)
        assert status.view({}, clock.now)["activity"] == phase
        assert status.busy(clock.now)
        assert status.view({}, clock.now + 10)["activity"] == "idle"
        await status.close()

    asyncio.run(check())


def test_reply_for_a_superseded_question_cannot_claim_the_floor_after_the_listening_timeout(monkeypatch):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        for input_id in ("old", "next"):
            submission = SimpleNamespace(character="YUI", id=input_id, input_source="voice")
            callbacks["input.submitted"](SimpleNamespace(submission=submission))
        clock.now += 13
        old = SimpleNamespace(character="YUI", id="late", input_id="old")
        callbacks["reply.started"](SimpleNamespace(reply=old))
        assert not status.busy(clock.now)
        current = SimpleNamespace(character="YUI", id="current", input_id="next")
        callbacks["reply.started"](SimpleNamespace(reply=current))
        assert status.view({}, clock.now)["activity"] == "responding"
        await status.close()

    asyncio.run(check())


def test_playback_snapshot_cannot_extend_the_same_playback_after_a_missing_stop(monkeypatch):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        audio = SimpleNamespace(reply_id="r", presentation_id="p", turn_id="one", state="playing")
        reply = SimpleNamespace(character="YUI", id="r", input_id=None, audio_expected=True, playbacks=(audio,))
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now)["activity"] == "playing"
        clock.now += 10
        callbacks["playback.started"](audio)
        callbacks["reply.closed"](SimpleNamespace(reply=reply))
        assert status.view({}, clock.now + 51)["activity"] == "idle"
        await status.close()

    asyncio.run(check())


def test_one_presenter_stopping_does_not_end_another_presenters_audio(monkeypatch):
    status, _, clock, callbacks = setup(monkeypatch)

    async def check():
        await status.refresh("YUI")
        reply = SimpleNamespace(character="YUI", id="r", input_id=None, audio_expected=True)
        callbacks["reply.started"](SimpleNamespace(reply=reply))
        desktop, chat = [
            SimpleNamespace(reply_id="r", presentation_id="p", turn_id="t", presenter_id=name)
            for name in ("desktop", "chat")
        ]
        callbacks["playback.started"](desktop)
        callbacks["playback.started"](chat)
        callbacks["playback.stopped"](chat)
        assert status.view({}, clock.now)["activity"] == "playing"
        callbacks["playback.stopped"](desktop)
        assert not status.busy(clock.now)
        await status.close()

    asyncio.run(check())
