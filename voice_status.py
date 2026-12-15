"""Read the current role's voice connection and optional, short-lived host signals."""

from __future__ import annotations

import asyncio
import http.client
import json
import time
from collections import deque
from urllib.parse import quote

from .host_ports import main_port

CONVERSATION_PERMISSION = "plugin_sdk.main_agent.conversations:read"
EVENTS = ("input.submitted", "reply.started", "reply.closed", "playback.started", "playback.stopped")
ACTIVE_PHASES = ("heard", "responding", "awaiting_audio", "playing")
MAX_PLAYBACKS = 32  # Host conversation service limit per reply.


def read_connection(role: str) -> dict:
    if not role or len(role) > 100 or role in (".", "..") or any(char in role for char in "/\\"):
        return {}
    port = main_port()
    if port is None:
        return {}
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=0.65)
    try:
        client.request("GET", f"/api/characters/catgirl/{quote(role, safe='')}/voice_mode_status")
        response = client.getresponse()
        if response.status != 200:
            return {}
        body = response.read(4097)
        if len(body) > 4096:
            return {}
        data = json.loads(body)
        return data if isinstance(data, dict) and port == main_port() else {}
    except (http.client.HTTPException, OSError, ValueError):
        return {}
    finally:
        client.close()


def connection_state(data: dict) -> str:
    if data.get("is_current") is False:
        return "other_role"
    if data.get("is_current") is not True:
        return "unknown"
    if data.get("is_voice_starting") is True:
        return "connecting"
    if data.get("is_voice_mode") is True and data.get("is_active") is True:
        return "connected"
    if data.get("is_voice_mode") is False:
        return "off"
    return "unknown"


class VoiceStatus:
    def __init__(self, host):
        self.host = host
        self._watcher = None
        self._watcher_ready = False
        self._role = ""
        self._port: int | None = None
        self._lock = asyncio.Lock()
        self._connection = "unknown"
        self._receipt_mode = "unknown"
        self._listening = False
        self._next_read = 0.0
        self._retry_watch = 0.0
        self._last_panel = float("-inf")
        self._closed = False
        self._inputs: deque[str] = deque(maxlen=12)
        self._retired: deque[str] = deque(maxlen=12)
        self._playbacks: dict[tuple[str, str | None], str] = {}
        self._reply = ""
        self.clear()

    def clear(self):
        if self._reply and self._reply not in self._retired:
            self._retired.append(self._reply)
        self._reply = ""
        self._reply_input = None
        self._input = ""
        self._playbacks.clear()
        self._activity = "idle"
        self._until = 0.0

    def _granted(self) -> bool:
        try:
            return self.host.ctx.permissions.get(CONVERSATION_PERMISSION).status == "granted"
        except (AttributeError, ValueError, RuntimeError):
            return False

    def submitted(self, now: float):
        if self._activity not in ACTIVE_PHASES or self._until <= now:
            self._activity, self._until = "waiting", now + 20

    def busy(self, now: float) -> bool:
        """Yield automatic commentary to confirmed speech, input and playback."""
        if not self._watcher or now - self._last_panel > 20 or not self._granted():
            return False
        return now < self._until and self._activity in ACTIVE_PHASES

    async def allow_automatic_reply(self, role: str, *, fresh: bool = False) -> bool:
        """Probe connection state only. A timer must never open a conversation subscription."""
        if self._closed:
            return False
        port = main_port()
        if port is None:
            return False
        now = time.monotonic()
        if not fresh and self._role == role and self._port == port and now < self._next_read:
            connection = self._connection
        else:
            try:
                async with asyncio.timeout(1):
                    connection = connection_state(await asyncio.to_thread(read_connection, role))
            except (TimeoutError, OSError, ValueError, ImportError):
                return False
        if self._closed or port != main_port():
            return False
        if connection == "off":
            return True
        now = time.monotonic()
        return (
            connection == "connected" and self._receipt_mode == "connected"
            and self._role == role and self._port == port and self._watcher_ready
            and now - self._last_panel <= 20 and self._granted() and not self.busy(now)
        )

    def receive(self, kind: str, event, now: float):
        if self._closed or not self._granted() or now - self._last_panel > 20:
            return
        if kind == "input.submitted":
            submission = event.submission
            if submission.character != self._role or submission.id in self._inputs:
                return
            self._inputs.append(submission.id)
            if submission.id == self._reply_input:
                self._input = submission.id
                return
            self.clear()
            self._input = submission.id
            self._activity = "heard" if submission.input_source in ("audio", "voice", "speech", "microphone") else "waiting"
            self._until = now + 12
        elif kind.startswith("reply."):
            self._receive_reply(kind, event.reply, now)
        elif self._reply and event.reply_id == self._reply:
            self._playback("playing" if kind == "playback.started" else "stopped", event, now)

    def _receive_reply(self, kind: str, reply, now: float):
        if reply.character != self._role or reply.id in self._retired:
            return
        if kind == "reply.started":
            if reply.id == self._reply:
                return
            if (self._input and reply.input_id and reply.input_id != self._input
                    and (reply.input_id in self._inputs or now < self._until)):
                return
            if self._reply:
                self._retired.append(self._reply)
            self._reply = reply.id
            self._reply_input = reply.input_id
            self._playbacks.clear()
            self._activity, self._until = "responding", now + 35
        elif kind == "reply.closed":
            if reply.id == self._reply and self._reply_input and reply.input_id and reply.input_id != self._reply_input:
                return
            self._retired.append(reply.id)
            failed = getattr(reply, "close_reason", None) in ("interrupted", "discarded", "failed")
            if reply.id != self._reply:
                # A missing start is only attributable to the current question by an explicit input ID.
                if failed and not self._reply and self._input and reply.input_id == self._input:
                    self.clear()
                return
            if failed:
                self.clear()
                return
        # A playback event can precede the reply event and only appear in its SDK snapshot.
        for audio in getattr(reply, "playbacks", ()):
            if audio.reply_id == self._reply:
                self._playback(audio.state, audio, now)
        if kind == "reply.closed" and self._activity == "responding":
            if reply.audio_expected is True and not self._playbacks:
                self._activity, self._until = "awaiting_audio", now + 12
            else:
                self._activity, self._until = "idle", now

    def _playback(self, state: str, event, now: float):
        identity = (event.presentation_id or event.turn_id or "", getattr(event, "presenter_id", None))
        previous = self._playbacks.get(identity)
        if previous in (state, "stopped") or (previous is None and len(self._playbacks) >= MAX_PLAYBACKS):
            return
        if state == "playing" and now < self._until:
            self._playbacks[identity] = state
            self._activity, self._until = "playing", now + 60
        elif state == "stopped":
            self._playbacks[identity] = state
            if self._activity in ("playing", "awaiting_audio") and "playing" not in self._playbacks.values():
                self._activity, self._until = "idle", now

    async def _stop(self):
        self._watcher_ready = False
        watcher, self._watcher = self._watcher, None
        self.clear()
        self._inputs.clear()
        self._retired.clear()
        if watcher is not None:
            try:
                async with asyncio.timeout(2):
                    await watcher.stop()
            except Exception as error:
                self.host.logger.debug(f"语音状态订阅已关闭（{type(error).__name__}）")

    async def close(self):
        self._closed = True
        async with self._lock:
            await self._stop()

    async def expire(self):
        if self._watcher and (time.monotonic() - self._last_panel > 20 or not self._granted()):
            async with self._lock:
                if time.monotonic() - self._last_panel > 20 or not self._granted():
                    await self._stop()

    async def _update_connection(self, data: dict):
        self._connection = connection_state(data)
        self._listening = self._connection == "connected" and data.get("is_listening") is True
        # A failed status poll cannot establish that the previous session ended.
        if self._connection == "unknown":
            return
        mode = self._connection
        if mode == "off":
            mode = "inactive" if data.get("is_active") is False else "text"
        previous = self._receipt_mode
        self._receipt_mode = mode
        if previous == mode:
            return
        self._retry_watch = 0
        # Keep early input from this handshake. A different session can reuse reply IDs.
        if self._watcher and (previous, mode) != ("connecting", "connected"):
            await self._stop()

    async def refresh(self, role: str):
        async with self._lock:
            if self._closed:
                return
            now = self._last_panel = time.monotonic()
            port = main_port()
            if self._role != role or self._port != port:
                await self._stop()
                self._role, self._port = role, port
                self._connection = self._receipt_mode = "unknown"
                self._listening = False
                self._next_read = self._retry_watch = 0
            if port is None:
                return
            if now >= self._next_read:
                self._next_read = now + 1.5
                try:
                    async with asyncio.timeout(1):
                        data = await asyncio.to_thread(read_connection, role)
                except (TimeoutError, OSError, ValueError, ImportError):
                    data = {}
                if port != main_port():
                    await self._stop()
                    self._connection, self._listening = "unknown", False
                    self._next_read = 0
                    return
                await self._update_connection(data)
            if not self._granted() or self._receipt_mode in ("other_role", "inactive"):
                if self._watcher:
                    await self._stop()
                return
            if self._watcher or now < self._retry_watch:
                return
            try:
                watcher = self.host.bus.conversations_v2.watch(character=role, view_limit=1)
                self._watcher = watcher
                for kind in EVENTS:
                    def callback(event, kind=kind):
                        if self._watcher is watcher:
                            self.receive(kind, event, time.monotonic())
                    watcher.subscribe(on=kind)(callback)
                async with asyncio.timeout(1.5):
                    await watcher.start()
                self._watcher_ready = True
            except asyncio.CancelledError:
                await self._stop()
                raise
            except Exception as error:
                self._retry_watch = time.monotonic() + 60
                self.host.logger.debug(f"宿主语音回执暂不可用（{type(error).__name__}）")
                await self._stop()

    def view(self, live: dict, now: float) -> dict:
        activity = self._activity if now < self._until else "idle"
        if activity != "playing" and (live.get("in_progress") or live.get("background_queries")):
            activity = "analyzing"
        elif activity == "idle" and self._listening:
            activity = "listening"
        return {"connection": self._connection, "activity": activity, "receipts": self._watcher_ready}
