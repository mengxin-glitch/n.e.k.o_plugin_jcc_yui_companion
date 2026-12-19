"""Run at most one local OCR pass, scoped to the current authorized board."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from .board_equipment import SCREEN_INVENTORY_TTL, possible_recipes, verified_inventory
from .board_guides import GUIDE_FIELDS
from .board_icons import ICON_KEY, icon_set_id, icon_sources, load_icons, read_signatures, signature_record
from .board_ocr import BoardOCR
from .board_shop import checked_offers, shop_upgrades
from .capture import CaptureUnavailable, Frame, capture_game
from .catalogue_entries import NameKey
from .live_dialogue import cancel_background_tasks
from .reference_pack import ReferencePack
from .screen_context import SCREEN_OBSERVATION_SECONDS
from .screen_gear import GearReading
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


def _match_hud(values: dict) -> bool:
    return bool(values.get("round")) and any(key in values for key in ("gold", "shop", "item_bar"))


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
    if view == "own_board" and len(values.get("shop", [])) >= 2:
        merged["shop"] = checked_offers(values, merged.get("shop"))
    return merged


class LocalBoardReader:
    def __init__(self, session, catalogue):
        self.session = session
        self.catalogue = catalogue
        self.ocr = BoardOCR()
        self.reading: BoardReading | None = None
        self._preview: BoardReading | None = None
        self.gear_reading: GearReading | None = None
        self.task = None
        self._pending_request: tuple[tuple, Frame, float] | None = None
        self.next_scan = 0.0
        self.icon_version = None
        self._sources = {}
        self._saved_icons = None
        self._icons_saving_failed = False
        self.next_icon_retry = 0.0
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
        self._preview = None
        self.gear_reading = None
        self._pending_request = None
        self.next_scan = 0.0
        self.status = "waiting"

    def confirm_lobby(self, observed_at: float, now: float) -> bool:
        """A model response can arrive after the next board scan."""
        if not self._active(self._context(), now) or not 0 <= now - observed_at <= READING_TTL:
            return True
        reading = self.reading
        if reading and reading.context == self._context() and reading.observed_at >= observed_at:
            if _match_hud(reading.values) or reading.values.get("reference") or "augment_cards" in reading.values:
                return False
            if reading.observed_at > observed_at:
                return True
        self.reading = BoardReading({"lobby": True}, observed_at, b"", self._context(), "")
        self.next_scan = observed_at + SCAN_INTERVAL
        self.session.next_watch = min(self.session.next_watch, self.next_scan)
        return True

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

    def view(self, now: float, *, for_chat: bool = False, for_panel: bool = False) -> dict | None:
        """Caller holds the session lock. Do not return pixels or unrestricted OCR text."""
        if not self._active(self._context(), now):
            return None
        observation = self.session.screen_observation
        if (observation and observation.local_read_blocked
                and now - observation.observed_at <= SCREEN_OBSERVATION_SECONDS):
            return {"status": "waiting"}
        reading = self.reading
        if not reading or reading.context != self._context() or not 0 <= now - reading.observed_at <= READING_TTL:
            if self.status == "reading" and self.task and not self.task.done():
                return {"status": "reading"}
            return {"status": "unavailable" if self.status == "unavailable" else "waiting"}
        stale_inventory = (
            now - reading.observed_at > SCREEN_INVENTORY_TTL
            or (self.session.pending_look and now < self.session.pending_look.expires_at)
            or (observation and observation.observed_at > reading.observed_at)
        )
        if for_chat and stale_inventory:
            return {"status": "waiting"}
        if reading.values.get("lobby"):
            return {"status": "lobby"}
        season = self.catalogue.cached_season()
        if reading.season != (icon_set_id(season) if season else ""):
            return {"status": "waiting"}
        if reading.values.get("reference"):
            if stale_inventory:
                return {"status": "waiting"}
            guide = {key: reading.values[key] for key in GUIDE_FIELDS if key in reading.values}
            if options := guide.get("guide_options"):
                facts, provenance = self.session.match.view(now)
                known = {self.session.match.name_key(unit["name"]) for area in ("board", "bench")
                         if provenance.get(area, {}).get("source") == "player" for unit in facts.get(area, ())}
                if known:
                    guide["guide_options"] = [
                        {**option, "matching_units": list(dict.fromkeys(
                            unit["name"] for unit in option["members"] if self.session.match.name_key(unit["name"]) in known
                        ))} for option in options
                    ]
            return {"status": "reference", "age": int(now - reading.observed_at), **guide}
        if self.session.match.is_earlier_round(reading.values.get("round")):
            return {"status": "waiting"}
        if "augment_cards" in reading.values:
            if stale_inventory or self.status == "reading" or not self.catalogue.cached_rows("hexurl"):
                return {"status": "waiting"}
            return {"status": "augments", "age": int(now - reading.observed_at), **reading.values}
        result = {"status": "read", "age": max(0, int(now - reading.observed_at)), **reading.values}
        if self.session.match.shop_changed_since(reading.observed_at):
            for field in ("gold", "shop", "shop_prices"):
                result.pop(field, None)
        foreign = observation and observation.screen and observation.screen["view"] != "own_board"
        if stale_inventory or foreign:
            result.pop("worn_groups", None)
            result.pop("shop", None)
            result.pop("shop_prices", None)
        if (for_panel and stale_inventory) or foreign or self.session.match.equipment_changed_since(reading.observed_at):
            for key in ("item_bar", "equipment", "worn_groups"):
                result.pop(key, None)
        return result

    def augment_frame(self, observation, now: float) -> dict | None:
        reading = self.reading
        if (not reading or reading.observed_at != observation.observed_at or len(reading.fingerprint) != 336
                or reading.fingerprint != observation.fingerprint):
            return None
        state = self.view(now, for_chat=True)
        return state if state and state["status"] == "augments" else None

    def reference_frame(self, observation, now: float) -> dict | None:
        reading = self.reading
        if (not reading or not reading.values.get("reference") or reading.context != self._context()
                or not self._active(reading.context, now) or reading.observed_at != observation.observed_at
                or len(reading.fingerprint) != 336 or reading.fingerprint != observation.fingerprint):
            return None
        state = self.view(now, for_chat=True)
        return state if state and state["status"] == "reference" else {"status": "reference"}

    def non_match_frame(self, observed_at: float) -> bool:
        reading = self.reading
        return bool(
            reading and reading.context == self._context()
            and (reading.values.get("lobby") or reading.values.get("reference"))
            and 0 <= observed_at - reading.observed_at < SCAN_INTERVAL
        )

    def recent_candidates(self, now: float) -> dict:
        """A rejected observation may only quote independent HUD candidates, never match facts."""
        state = self.view(now)
        if (not state or state["status"] != "read" or not self.reading
                or now - self.reading.observed_at > SCREEN_INVENTORY_TTL):
            return {}
        values = {key: state[key] for key in ("round", "gold", "item_bar") if key in state}
        return {"age": state["age"], **values} if values else {}

    def _own_values(self, now: float) -> dict:
        """Only combine same-round readings with a perspective confirmed on this capture."""
        observation = self.session.screen_observation
        current_round = self.session.match.current_round
        if (not observation or not observation.screen or observation.screen["view"] != "own_board"
                or observation.match_round != current_round):
            return {}
        values = self.matching(observation.fingerprint, now)
        if not values or (current_round and self.reading.values.get("round") not in (None, current_round)):
            return {}
        return values

    def chat_recipes(self, now: float) -> list[dict]:
        if self.session.match.inventory_disputed:
            return []
        slots = self._own_values(now).get("item_bar")
        return possible_recipes(slots, self.catalogue.cached_rows("equipurl")) if slots else []

    def shop_options(self, now: float, facts: dict, plan: dict | None = None, values: dict | None = None) -> list[dict]:
        if not facts.get("shop") or self.session.match.number_conflicts():
            return []
        observation = self.session.screen_observation
        reading = self.reading
        if (not reading or not observation or not observation.screen or observation.screen["view"] != "own_board"
                or observation.match_round != self.session.match.current_round
                or reading.observed_at != observation.observed_at or len(reading.fingerprint) != 336
                or reading.fingerprint != observation.fingerprint):
            return []
        values = values or self.view(now, for_chat=True)
        if (not values or not values.get("shop_prices")
                or values.get("round") not in (None, self.session.match.current_round)):
            return []
        if plan is None:
            return shop_upgrades(facts, values, self.catalogue.cached_rows("herourl"), self.session.match.name_key)
        # The old status field quotes each upgrade separately, never a second purchase order.
        if (plan["gold"] is None or values.get("gold") != plan["gold"]
                or checked_offers(values, facts["shop"]) != tuple(facts["shop"])):
            return []
        return [
            {**{key: row[key] for key in ("name", "form", "stars", "count", "cost")},
             "remaining": plan["gold"] - row["cost"], "floor": plan["floor"]}
            for row in (*plan["buys"], *plan["deferred"]) if row.get("stars", 0) >= 2 and "cost" in row
        ]

    def pending_values(self, observation, now: float) -> dict:
        """An in-flight read can answer the same question, never establish inventory."""
        preview = self._preview
        if (not preview or not self._active(preview.context, now) or self._pending_request
                or observation is not self.session.screen_observation or observation.local_read_blocked
                or preview.observed_at != observation.observed_at or preview.fingerprint != observation.fingerprint
                or not 0 <= now - preview.observed_at <= MATCH_TTL):
            return {}
        season = self.catalogue.cached_season()
        return preview.values if preview.season == (icon_set_id(season) if season else "") else {}

    def pending_item_bar(self, observation, now: float) -> list[str]:
        return self.pending_values(observation, now).get("item_bar", [])

    def verify_inventory(self, snapshot: dict, values: dict, observation, now: float, name_key: NameKey) -> bool:
        """Retain only corroborated screen reports. The player input path is independent."""
        if "items" not in snapshot and "components" not in snapshot:
            return True
        slots = values.get("item_bar")
        if not slots or not 0 <= now - observation.observed_at <= MATCH_TTL:
            return False
        if snapshot.get("round") and values.get("round") not in (None, snapshot["round"]):
            return False
        return verified_inventory(snapshot, slots, self.catalogue.cached_rows("equipurl"), name_key)

    def matching(self, fingerprint: bytes, now: float) -> dict:
        reading = self.reading
        if not reading or len(fingerprint) != 336 or len(reading.fingerprint) != 336:
            return {}
        # The observation and its OCR job share one capture timestamp. Identical
        # thumbnails on separate frames can hide a purchase or a change of player.
        observation = self.session.screen_observation
        if observation is not None and reading.observed_at != observation.observed_at:
            return {}
        state = self.view(now, for_chat=True)
        if not state or state["status"] != "read":
            return {}
        delta = [abs(a - b) for a, b in zip(reading.fingerprint, fingerprint)]
        if max(delta) > 8 or sum(delta) > len(delta) * 2:
            return {}
        if now - reading.observed_at > MATCH_TTL:
            # A slow scan can still veto an inventory guess on this exact image.
            # Never extend the lifetime of gold, health, shop or round readings.
            if observation is not None and reading.fingerprint == fingerprint:
                return {key: state[key] for key in ("item_bar", "worn_groups") if key in state}
            return {}
        if reading.fingerprint != fingerprint:
            state.pop("worn_groups", None)
        return {key: state[key] for key in reading.values if key in state}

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
        if (observation and observation.local_read_blocked
                and now - observation.observed_at <= SCREEN_OBSERVATION_SECONDS
                and (frame is None or captured_at == observation.observed_at)):
            return
        if captured_at is not None:
            if not 0 <= now - captured_at <= READING_TTL:
                return
            # A delayed shared frame must not evict a more recent scan, even during a player question.
            if observation and captured_at < observation.observed_at:
                return
            if self.reading and self.reading.context == context and captured_at < self.reading.observed_at:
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

    async def finish_timer_scan(self):
        # The host closes each timer's loop, while commands run on a separate loop.
        task = self.task
        if task and task.get_loop() is asyncio.get_running_loop() and not task.done():
            await asyncio.shield(task)

    async def restore_icons(self):
        library = self.catalogue.library
        if not library:
            return
        try:
            async with asyncio.timeout(1):
                record = (await library.store.get(ICON_KEY)).unwrap()
            self._saved_icons = record
        except Exception as error:
            self.session.host.logger.debug(f"装备特征读取失败，将重新核对（{type(error).__name__}）")
        season = self.catalogue.cached_season()
        if season:
            self._sources = icon_sources(self.catalogue.cached_rows("equipurl"))
            self.icon_version = icon_set_id(season)
            self.icons = read_signatures(self._saved_icons, season, self._sources)
            self._include_pack_icons(season)

    def _include_pack_icons(self, season):
        pack = self.catalogue.pack
        if pack and pack.matches(season):
            for name, (url, data) in pack.icons.items():
                if self._sources.get(name) == url:
                    self.icons.setdefault(name, data)

    def icon_status(self):
        season = self.catalogue.cached_season()
        if not season or self.icon_version != icon_set_id(season):
            return None
        sources = icon_sources(self.catalogue.cached_rows("equipurl"))
        ready = sum(name in self.icons and self._sources.get(name) == url for name, url in sources.items())
        return {"ready": ready, "total": len(sources), "failed": self._icons_saving_failed}

    async def refresh_icons(self, *, preload=False):
        """Fetch public references independently of window capture and chat."""
        with self.session.lock:
            now = time.monotonic()
            season = self.catalogue.cached_season()
            if self.closed or not season or not (preload or self._active(self._context(), now)):
                return
            version = icon_set_id(season)
            equipment = self.catalogue.cached_rows("equipurl")
            if not equipment:
                return
            sources = icon_sources(equipment)
            if self.icon_version == version and self._sources == sources and now < self.next_icon_retry:
                return
            self.icons = {name: data for name, data in self.icons.items()
                          if self.icon_version == version and name in sources and self._sources.get(name) == sources[name]}
            self._sources = sources
            self.icon_version = version
            if self._saved_icons:
                restored = read_signatures(self._saved_icons, season, sources)
                self.icons = {**restored, **self.icons}
                self._saved_icons = None
            self._include_pack_icons(season)
            self.next_icon_retry = now + 60
            missing = {k: row for k, row in equipment.items()
                       if isinstance(row.get("name"), str) and row["name"] in sources and row["name"] not in self.icons}
            if not missing and not self._icons_saving_failed:
                self.next_icon_retry = float("inf")
                return

        def active_locked():
            current = self.catalogue.cached_season()
            return (not self.closed and (preload or self._active(self._context(), time.monotonic()))
                    and self._sources is sources and current is not None and icon_set_id(current) == version
                    and self.catalogue.cached_rows("equipurl") is equipment)

        def active():
            with self.session.lock:
                return active_locked()

        try:
            icons = await load_icons(missing, active) if missing else {}
        except Exception as error:
            self.session.host.logger.debug(f"金铲铲图标比对暂缓（{type(error).__name__}）")
            return
        with self.session.lock:
            if not active_locked():
                if self._sources is sources:
                    self.next_icon_retry = 0.0
                return
            self.icons = {**self.icons, **icons}
            if sources.keys() <= self.icons.keys():
                self.next_icon_retry = float("inf")
            library = self.catalogue.library
            if not library or not (icons or self._icons_saving_failed):
                return
            record = {"season": version, "items": {
                name: signature_record(sources[name], data) for name, data in self.icons.items()
            }}
        try:
            (await library.store.set(ICON_KEY, record)).unwrap()
            self._icons_saving_failed = False
        except Exception as error:
            self._icons_saving_failed = True
            self.next_icon_retry = time.monotonic() + 60
            self.session.host.logger.debug(f"装备特征保存失败，将重试（{type(error).__name__}）")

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
            version = icon_set_id(season) if season else ""
            heroes = self.catalogue.cached_rows("herourl")
            equipment = self.catalogue.cached_rows("equipurl")
            icons = self.icons if (season and self.icon_version == icon_set_id(season)
                                   and self._sources == icon_sources(equipment)) else {}

            def preview(field, candidates):
                if foreground_board(path, pid) != frame.window:
                    return
                with session.lock:
                    if self._active(context, time.monotonic()) and not self._pending_request:
                        values = dict(self._preview.values) if self._preview else {}
                        values[field] = candidates
                        self._preview = BoardReading(values, observed_at, frame.fingerprint, context, version)

            options = {}
            if requested and icons:
                options["on_slots"] = lambda slots: preview("item_bar", slots)
            pack = self.catalogue.pack
            if isinstance(pack, ReferencePack) and season and pack.matches(season) and pack.signatures:
                options["atlas"] = pack.signatures
                if pack.augment_tiles:
                    options["augments"] = self.catalogue.cached_rows("hexurl")
                    options["augment_tiles"] = pack.augment_tiles
                if requested:
                    options["on_groups"] = lambda groups: preview("worn_groups", groups)
            values = await asyncio.to_thread(self.ocr.read, frame.jpeg, heroes, equipment, icons, **options)
            if foreground_board(path, pid) != frame.window:
                values = {}
            with session.lock:
                if not self._active(context, time.monotonic()) or self._pending_request is not None:
                    return
                if self.reading is not previous_reading and self.reading and self.reading.values.get("lobby"):
                    if (observed_at < self.reading.observed_at
                            or (observed_at == self.reading.observed_at and not _match_hud(values))):
                        return
                    observation = session.screen_observation
                    if (observation and observation.observed_at == observed_at and observation.screen
                            and observation.screen["view"] == "lobby" and _match_hud(values)):
                        observation.screen = None
                if session.match.retire_screen_panel(observed_at):
                    session.match_revision += 1
                    session.retire_tips()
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
                if self._preview and self._preview.context == context:
                    self._preview = None
                if context == self._context() and self.status == "reading":
                    self.status = "waiting"

    async def close(self):
        self.closed = True
        self.clear()
        await cancel_background_tasks((self.task,))
        self.icons = {}
        self.ocr.engine = None
