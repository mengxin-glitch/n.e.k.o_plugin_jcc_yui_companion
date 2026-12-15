"""Run at most one local OCR pass, scoped to the current authorized board."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from .board_icons import load_icons
from .board_ocr import BoardOCR
from .capture import CaptureUnavailable, Frame, capture_game
from .live_dialogue import cancel_background_tasks
from .shared_screen import foreground_board

SCAN_INTERVAL = 6.0
READING_TTL = 12.0
MATCH_TTL = 3.0


@dataclass(frozen=True)
class BoardReading:
    values: dict
    observed_at: float
    fingerprint: bytes
    context: tuple
    season: str


def supplement(snapshot: dict, values: dict, view: str) -> dict:
    """Keep explicit facts and inventory ownership with the existing coach."""
    if view not in ("own_board", "own_combat"):
        return snapshot
    if snapshot.get("round") and values.get("round") not in (None, snapshot["round"]):
        return snapshot
    merged = snapshot.copy()
    for key in ("round", "gold", "health"):
        if key in values:
            merged.setdefault(key, values[key])
    if view == "own_board" and "shop" not in merged and len(values.get("shop", [])) >= 2:
        merged["shop"] = tuple({"name": name} for name in values["shop"])
    return merged


class LocalBoardReader:
    def __init__(self, session, catalogue):
        self.session = session
        self.catalogue = catalogue
        self.ocr = BoardOCR()
        self.reading: BoardReading | None = None
        self.task = None
        self._pending_request: tuple[tuple, Frame, float] | None = None
        self.icon_task = None
        self.next_scan = 0.0
        self.icon_version = None
        self.icons = {}
        self.status = "waiting"
        self.test_status = ""
        self.revision = 0
        self.closed = False

    def _context(self):
        session = self.session
        return (session.role, session.match_generation, session.watch_revision, self.revision, session.match_board_pid,
                session.game_executable)

    def _active(self, context, now):
        session = self.session
        return (not self.closed and context == self._context() and session.vision_acknowledged
                and session.mode == "watching" and now < session.watch_until and not session.path_error
                and not session.match_needs_confirmation and not session.match_outcome and not session.waiting_for_board)

    def clear(self):
        self.revision += 1
        self.reading = None
        self._pending_request = None
        self.next_scan = 0.0
        self.status = "waiting"

    def confirm_lobby(self, observed_at: float, now: float) -> None:
        """A model response can arrive after the next board scan."""
        if not self._active(self._context(), now) or not 0 <= now - observed_at <= READING_TTL:
            return
        if self.reading and self.reading.observed_at > observed_at:
            return
        self.reading = BoardReading({"lobby": True}, observed_at, b"", self._context(), "")
        self.next_scan = observed_at + SCAN_INTERVAL
        self.session.next_watch = min(self.session.next_watch, self.next_scan)

    async def self_test(self) -> str:
        if self.closed or (self.task and not self.task.done()):
            return "busy"
        self.test_status = "checking"
        self.task = asyncio.create_task(self._worker())
        await asyncio.shield(self.task)
        return self.test_status

    async def _test_engine(self):
        try:
            passed = await asyncio.to_thread(self.ocr.self_test)
            self.test_status = "ready" if passed else "failed"
        except Exception as error:
            self.test_status = "failed"
            self.session.host.logger.warning(f"金铲铲本地识别自检失败（{type(error).__name__}）")

    def view(self, now: float) -> dict | None:
        """Caller holds the session lock. Do not return pixels or unrestricted OCR text."""
        if not self._active(self._context(), now):
            return None
        observation = self.session.screen_observation
        if observation and observation.local_read_blocked:
            return {"status": "waiting"}
        reading = self.reading
        if not reading or reading.context != self._context() or not 0 <= now - reading.observed_at <= READING_TTL:
            if self.status == "reading" and self.task and not self.task.done():
                return {"status": "reading"}
            return {"status": "unavailable" if self.status == "unavailable" else "waiting"}
        if reading.values.get("lobby"):
            return {"status": "lobby"}
        season = self.catalogue.cached_season()
        if reading.season != (season.version if season else ""):
            return {"status": "waiting"}
        if self.session.match.current_round and reading.values.get("round") not in (None, self.session.match.current_round):
            return {"status": "waiting"}
        return {"status": "read", "age": max(0, int(now - reading.observed_at)), **reading.values}

    def lobby_frame(self, observed_at: float) -> bool:
        reading = self.reading
        return bool(
            reading and reading.context == self._context() and reading.values.get("lobby")
            and 0 <= observed_at - reading.observed_at < SCAN_INTERVAL
        )

    def matching(self, fingerprint: bytes, now: float) -> dict:
        reading = self.reading
        if not reading or len(fingerprint) != 336 or len(reading.fingerprint) != 336:
            return {}
        # The observation and its OCR job share one capture timestamp. Identical
        # thumbnails on separate frames can hide a purchase or a change of player.
        observation = self.session.screen_observation
        if observation is not None and reading.observed_at != observation.observed_at:
            return {}
        state = self.view(now)
        if not state or state["status"] != "read":
            return {}
        # A 24x14 comparison alone cannot establish that a small number did not change.
        if now - reading.observed_at > MATCH_TTL:
            return {}
        delta = [abs(a - b) for a, b in zip(reading.fingerprint, fingerprint)]
        if max(delta) > 8 or sum(delta) > len(delta) * 2:
            return {}
        return reading.values

    def schedule(self, frame: Frame | None = None, *, captured_at: float | None = None, requested: bool = False):
        """Keep one OCR worker and at most the latest explicitly requested frame."""
        context, now = self._context(), time.monotonic()
        # The player's own question holds the floor. It should suppress automatic
        # captures, not OCR of the verified frame that just answered that question.
        requested = requested and frame is not None
        if (not self._active(context, now) or self.session.pending_look
                or (not requested and self.session.conversation_busy(now))):
            return
        observation = self.session.screen_observation
        if observation and observation.local_read_blocked and (frame is None or captured_at == observation.observed_at):
            return
        if captured_at is not None and not 0 <= now - captured_at <= READING_TTL:
            return
        if (not requested and now < self.next_scan) or (frame is None and self.session.match_board_pid is None):
            return
        if self.task and not self.task.done():
            if requested:
                observed_at = now if captured_at is None else captured_at
                if self._pending_request and self._pending_request[0] == context and observed_at <= self._pending_request[2]:
                    return
                self._pending_request = (context, frame, observed_at)
                self.reading = None
                return self.task
            return
        self.next_scan = now + SCAN_INTERVAL
        self.task = asyncio.create_task(self._worker(context, frame, captured_at, requested))
        return self.task

    async def _worker(self, context=None, frame=None, captured_at=None, requested=False):
        if context is None:
            await self._test_engine()
        else:
            await self._run(context, frame, captured_at, requested)
        while self._pending_request is not None:
            with self.session.lock:
                pending, self._pending_request = self._pending_request, None
                if pending is None or self.session.pending_look:
                    return
                context, frame, captured_at = pending
                now = time.monotonic()
                if not self._active(context, now) or not 0 <= now - captured_at <= READING_TTL:
                    return
                self.next_scan = now + SCAN_INTERVAL
            await self._run(context, frame, captured_at, requested=True)

    async def _refresh_icons(self, version, equipment):
        def active():
            with self.session.lock:
                return self._active(self._context(), time.monotonic()) and version == self.icon_version

        try:
            icons = await load_icons(equipment, active)
        except Exception as error:
            self.session.host.logger.debug(f"金铲铲图标比对暂缓（{type(error).__name__}）")
            return
        if active():
            self.icons = icons
        elif not self.icons:
            self.icon_version = None

    async def _run(self, context, frame, captured_at=None, requested=False):
        session = self.session
        try:
            path, pid = session.game_executable, session.match_board_pid
            with session.lock:
                now = time.monotonic()
                if not self._active(context, now) or (not requested and session.conversation_busy(now)):
                    return
                previous_reading = self.reading
            observed_at = now if captured_at is None else captured_at
            if not 0 <= now - observed_at <= READING_TTL:
                return
            if frame is None:
                frame = await asyncio.to_thread(capture_game, path)
            if not frame or pid not in (None, frame.window.process_id) or foreground_board(path, pid) != frame.window:
                with session.lock:
                    if context == self._context():
                        self.reading = None
                return
            with session.lock:
                if not self._active(context, time.monotonic()) or self._pending_request is not None:
                    return
                self.status = "reading"
            season = self.catalogue.cached_season()
            version = season.version if season else ""
            heroes = self.catalogue.cached_rows("herourl")
            equipment = self.catalogue.cached_rows("equipurl")
            if self.icon_version != version and equipment and (not self.icon_task or self.icon_task.done()):
                self.icons = {}
                self.icon_version = version
                self.icon_task = asyncio.create_task(self._refresh_icons(version, equipment))
            icons = self.icons if self.icon_version == version else {}
            values = await asyncio.to_thread(self.ocr.read, frame.jpeg, heroes, equipment, icons)
            if foreground_board(path, pid) != frame.window:
                values = {}
            with session.lock:
                if not self._active(context, time.monotonic()) or self._pending_request is not None:
                    return
                if (self.reading is not previous_reading and self.reading and self.reading.values.get("lobby")
                        and observed_at <= self.reading.observed_at):
                    return
                self.status = "read" if values else "waiting"
                self.reading = BoardReading(values, observed_at, frame.fingerprint, context, version) if values else None
        except CaptureUnavailable:
            with session.lock:
                if context == self._context():
                    self.reading = None
        except Exception as error:
            with session.lock:
                if self._active(context, time.monotonic()):
                    self.reading = None
                    self.status = "unavailable" if isinstance(error, (ImportError, OSError, RuntimeError)) else "waiting"
                    if self.status == "unavailable":
                        self.next_scan = time.monotonic() + 60
            session.host.logger.debug(f"金铲铲本地读盘暂缓（{type(error).__name__}）")
        finally:
            with session.lock:
                if context == self._context() and self.status == "reading":
                    self.status = "waiting"

    async def close(self):
        self.closed = True
        self.clear()
        await cancel_background_tasks((self.task, self.icon_task))
        self.icons = {}
        self.ocr.engine = None
