"""Save one consistent public catalogue in the host's per-plugin SQLite store."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from dataclasses import asdict
from datetime import datetime
from threading import Lock

from .catalogue import (
    MAX_DOWNLOAD,
    REFRESH_SECONDS,
    CacheEntry,
    OfficialCatalogue,
    Season,
    SourceUnavailable,
    valid_table_url,
    validate_table,
)

STORE_KEY = "jcc.public-catalogue.v1"
MAX_BYTES = 8 * MAX_DOWNLOAD + 128 * 1024
MAX_AGE = 7 * 86400


def _entry(payload, checked: str, now: float, clock: float) -> CacheEntry:
    timestamp = datetime.fromisoformat(checked)
    if timestamp.tzinfo is None:
        raise ValueError("Missing time zone")
    age = now - timestamp.timestamp()
    if not 0 <= age <= MAX_AGE:
        raise ValueError("Invalid catalogue age")
    return CacheEntry(payload, clock + REFRESH_SECONDS - age, checked, 0)


def _read_index(raw: dict) -> Season:
    season = Season(**raw)
    if (not isinstance(season.name, str) or not season.name or not isinstance(season.begins, str)
            or not re.fullmatch(r"\d+", season.mode) or not re.fullmatch(r"S\d+", season.season_id)
            or not re.fullmatch(r"\d+(?:\.\d+){1,4}[a-zA-Z]?", season.version)
            or not isinstance(season.urls, dict) or not season.urls):
        raise ValueError("Invalid season")
    for key, url in season.urls.items():
        if not valid_table_url(key, url, season.mode, season.version, season.season_id):
            raise ValueError("Invalid catalogue origin")
    return season


def _decode(record: dict) -> dict[str, CacheEntry]:
    data = record["json"]
    if not isinstance(data, str) or len(data) > MAX_BYTES:
        raise ValueError("Invalid snapshot size")
    encoded = data.encode("utf-8")
    if len(encoded) > MAX_BYTES or hashlib.sha256(encoded).hexdigest() != record["sha256"]:
        raise ValueError("Incomplete snapshot")
    document = json.loads(data)
    season = _read_index(document["season"])
    now, clock = time.time(), time.monotonic()
    cache = {"season": _entry(season, document["checked"], now, clock)}
    for resource in season.urls:
        stored = document["tables"].get(resource)
        if not stored:
            continue
        key = OfficialCatalogue._table_key(season, resource)
        try:
            if stored["key"] != key:
                continue
            rows = validate_table(stored["table"], season, resource)
            cache[key] = _entry(rows, stored["checked"], now, clock)
        except (KeyError, TypeError, ValueError, SourceUnavailable, OverflowError):
            continue
    return cache


def _encode(index: CacheEntry, tables: dict[str, CacheEntry]) -> dict:
    season = index.payload
    document = {"season": asdict(season), "checked": index.checked_at, "tables": {}}
    for resource, entry in tables.items():
        if resource == "lineup":
            table = {"lineup_list": list(entry.payload.values())}
        else:
            table = {"setId": season.mode, "season": season.season_id, "version": season.version, "data": entry.payload}
        document["tables"][resource] = {
            "key": OfficialCatalogue._table_key(season, resource), "checked": entry.checked_at, "table": table,
        }
    data = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    encoded = data.encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("Snapshot too large")
    return {"json": data, "sha256": hashlib.sha256(encoded).hexdigest()}


class CatalogueStore:
    def __init__(self, store, logger):
        self.store = store
        self.logger = logger
        self.failed = False
        self._saved_season = None
        self._saved_count = 0
        self._stamp = None
        self._guard = Lock()
        self._writing = False
        self._pending = None

    async def read(self) -> dict[str, CacheEntry]:
        try:
            async with asyncio.timeout(2):
                record = (await self.store.get(STORE_KEY)).unwrap()
                if record is None:
                    return {}
                cache = await asyncio.to_thread(_decode, record)
            self._saved_season = cache["season"].payload
            self._saved_count = len(cache) - 1
            return cache
        except Exception as error:
            self.failed = True
            self.logger.info(f"金铲铲本地图鉴读取失败，将重新获取（{type(error).__name__}）")
            return {}

    def status(self, season: Season) -> dict:
        return {
            "saved": self._saved_count if self._saved_season == season else 0,
            "total": len(season.urls),
            "failed": self.failed,
        }

    async def save(self, cache: dict[str, CacheEntry]) -> None:
        index = cache.get("season")
        if not index:
            return
        season = index.payload
        tables = {
            resource: entry for resource in season.urls
            if (entry := cache.get(OfficialCatalogue._table_key(season, resource))) is not None
        }
        stamp = (index.revision, *(entry.revision for entry in tables.values()))
        # Timers and panel actions can run on different event loops. Only the
        # last pending snapshot is needed, and it must be written after the first.
        with self._guard:
            if self._writing:
                self._pending = index, tables, stamp
                return
            if self._stamp == stamp:
                return
            self._writing = True
        try:
            while True:
                if self._stamp != stamp:
                    record = await asyncio.to_thread(_encode, index, tables)
                    (await self.store.set(STORE_KEY, record)).unwrap()
                    self._stamp = stamp
                    self._saved_season = index.payload
                    self._saved_count = len(tables)
                    self.failed = False
                with self._guard:
                    if not self._pending:
                        self._writing = False
                        return
                    index, tables, stamp = self._pending
                    self._pending = None
        except asyncio.CancelledError:
            self._reset_writer()
            raise
        except Exception as error:
            self._reset_writer()
            self.failed = True
            self.logger.info(f"金铲铲本地图鉴保存失败，本轮沿用内存资料（{type(error).__name__}）")

    def _reset_writer(self):
        with self._guard:
            self._writing = False
            self._pending = None
