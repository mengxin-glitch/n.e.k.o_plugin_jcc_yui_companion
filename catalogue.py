"""Fetch, validate, and cache versioned data published by the game catalogue."""

from __future__ import annotations

import asyncio
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from html import unescape
from itertools import count
from typing import Any

from .live_dialogue import cancel_background_tasks
from .prompts import CATALOGUE_GUIDE

WEBSITE = "https://jcc.qq.com/"
SITE_CONFIG = WEBSITE + "data-js/basicConfig.js"
DATA_ROOT = "https://game.gtimg.cn/images/lol/act/jkzlk/js"
VERSIONS = DATA_ROOT + "/config/versiondataconfig.js"
LINEUP_ROOT = "https://game.gtimg.cn/images/lol/act/jkzlkauto/json/lineupJson/"
REFRESH_SECONDS = 30 * 60
RETRY_SECONDS = 60
MANUAL_REFRESH_SECONDS = 30
MAX_DOWNLOAD = 4 * 1024 * 1024
CHINA_TIME = timezone(timedelta(hours=8))
DATA_TABLES = ("herourl", "raceurl", "joburl", "equipurl", "hexurl", "traiturl", "missionurl")


class SourceUnavailable(Exception):
    pass


class RejectRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url: str) -> str:
    opener = urllib.request.build_opener(RejectRedirects())
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; YuiJccCompanion)"})
    try:
        with opener.open(request, timeout=4) as response:
            data = response.read(MAX_DOWNLOAD + 1)
    except urllib.error.HTTPError:
        raise
    except (OSError, http.client.HTTPException):
        # A truncated chunked body raises IncompleteRead, which is not an OSError.
        with opener.open(request, timeout=5) as response:
            data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise SourceUnavailable("官网资料超出读取限制")
    return data.decode("utf-8-sig")


def clean(value: Any) -> str:
    text = unescape(str(value)) if isinstance(value, (str, int, float)) else ""
    text = re.sub(r"<\/?[a-zA-Z][^>]*>", " ", text)
    return " ".join(text.split())


@dataclass(frozen=True)
class Season:
    name: str
    mode: str
    season_id: str
    version: str
    begins: str
    urls: dict[str, str]


@dataclass(frozen=True)
class CacheEntry:
    payload: Any
    expires: float
    checked_at: str
    # A successful download can change effects while the published patch stays the same.
    revision: int


def valid_table_url(resource: str, url: str, mode: str, version: str, season_id: str) -> bool:
    if resource == "lineup":
        return bool(re.fullmatch(re.escape(LINEUP_ROOT) + r"m\d+/\d+/\d+/lineup_detail_total\.json", url))
    return resource in DATA_TABLES and bool(re.fullmatch(
        rf"{re.escape(DATA_ROOT)}/{mode}/{re.escape(version)}-{season_id}/[a-zA-Z0-9_]+\.js", url,
    ))


def read_season(config: str, versions: Any) -> Season:
    default = re.search(
        r"""(?m)^\s*(?:var|let|const)\s+id\s*=\s*(['"])((?:Mode)?(\d+)_?S(\d+))\1""",
        config,
        re.IGNORECASE,
    )
    if not default or not isinstance(versions, list):
        raise SourceUnavailable("官网默认赛季暂时无法识别")
    _, season_key, mode, season_number = default.groups()
    season_id = f"S{season_number}"
    current = [
        row
        for row in versions
        if isinstance(row, dict)
        and str(row.get("mode")) == mode
        and row.get("season") == season_id
        and row.get("lang") == "CN"
        and str(row.get("is_newest_version")) == "1"
    ]
    if len(current) != 1:
        raise SourceUnavailable("官网暂未提供可确认的国服版本")

    row = current[0]
    version = str(row.get("version", ""))
    name = clean(row.get("name"))
    if not name or not re.fullmatch(r"\d+(?:\.\d+){1,4}[a-zA-Z]?", version):
        raise SourceUnavailable("官网版本号暂时无法识别")
    urls = {}
    for field in DATA_TABLES:
        path = row.get(field)
        if isinstance(path, str) and valid_table_url(field, DATA_ROOT + path, mode, version, season_id):
            urls[field] = DATA_ROOT + path

    lineup = re.search(
        r"""(?m)^\s*['"]?""" + re.escape(season_key) + r"""['"]?\s*:\s*`([^`]+)`""",
        config,
    )
    channel = re.search(r"""(?m)^\s*(?:var|let|const)\s+channel\s*=\s*['"](\d+)['"]""", config)
    if lineup and channel:
        url = lineup[1].replace("${channel}", channel[1])
        if valid_table_url("lineup", url, mode, version, season_id):
            urls["lineup"] = url
    return Season(name, mode, season_id, version, clean(row.get("version_start_time")), urls)


def checked_rows(text: str, season: Season, resource: str) -> dict:
    return validate_table(json.loads(text), season, resource)


def validate_table(payload: object, season: Season, resource: str) -> dict:
    if not isinstance(payload, dict):
        raise SourceUnavailable("官网资料格式暂时无法识别")
    if resource == "lineup":
        listings = payload.get("lineup_list")
        if not isinstance(listings, list):
            raise SourceUnavailable("官网阵容攻略暂时无法读取")
        return {
            str(row["id"]): row for row in listings
            if isinstance(row, dict)
            and re.fullmatch(r"\d+", str(row.get("id", "")))
            and str(row.get("mode")) == season.mode
            and row.get("simulator_season") == season.season_id
            and row.get("simulator_edition") == season.version
        }
    if (
        str(payload.get("setId")) != season.mode
        or payload.get("season") != season.season_id
        or payload.get("version") != season.version
        or not isinstance(payload.get("data"), dict)
    ):
        raise SourceUnavailable("官网资料的版本与当前索引不一致")
    rows = {key: value for key, value in payload["data"].items() if isinstance(value, dict)}
    if not rows and resource in ("herourl", "raceurl", "joburl", "equipurl", "hexurl"):
        raise SourceUnavailable("官网的核心图鉴为空")
    return rows


class OfficialCatalogue:
    def __init__(self):
        self._downloads: dict[str, asyncio.Task] = {}
        self._generation = 0
        self._closed = False
        self._cache: dict[str, CacheEntry] = {}
        self._manual_refresh_after = 0.0
        self._retry_after: dict[str, float] = {}
        self._revisions = count(1)
        self.library = None
        self.pack = None
        self._check_restored_index = False

    async def open_pack(self, logger):
        from .reference_pack import load_pack

        try:
            self.pack = await asyncio.to_thread(load_pack)
        except Exception as error:
            logger.info(f"安装包图鉴读取失败，继续使用本地和官网资料（{type(error).__name__}）")

    def pack_compatible(self) -> bool:
        index = self._cache.get("season")
        return bool(self.pack and not self._closed and (not index or self.pack.matches(index.payload)))

    def lookup_pack(self, resources):
        """Keep a pinned edition available for browsing, never for live match decisions."""
        pack = self.pack
        index = self._cache.get("season")
        if not self.pack_compatible():
            return None
        if not index:
            return pack.reference(resources)
        season = index.payload
        for key in resources:
            if season.urls.get(key) != pack.season.urls.get(key):
                return None
        if any(self._table_key(season, key) not in self._cache for key in resources):
            return pack.reference(resources)
        return None

    async def open_library(self, store, logger) -> None:
        """Restore the host's private catalogue before the first panel or tool query."""
        from .catalogue_store import CatalogueStore

        self.library = CatalogueStore(store, logger)
        restored = await self.library.read()
        if restored and not self._cache and not self._closed:
            self._cache = {key: replace(entry, revision=next(self._revisions)) for key, entry in restored.items()}
            self._check_restored_index = True

    async def recheck_restored_index(self):
        if self._check_restored_index:
            self._check_restored_index = False
            # A quick restart must not force live lookups to wait for the site.
            # Keep the previous freshness deadline until a new index is confirmed.
            await self._get("season", self._load_season, force=True)

    async def save_library(self):
        if self.library and not self._closed:
            await self.library.save(self._cache.copy())

    def missing_tables_due(self) -> bool:
        """Retry incomplete first downloads even before the player launches the game."""
        season = self.cached_season()
        if not season or not self.library:
            return False
        now = time.monotonic()
        for resource in season.urls:
            key = self._table_key(season, resource)
            entry = self._cache.get(key)
            if (not entry or now >= entry.expires) and key not in self._downloads and now >= self._retry_after.get(key, 0):
                return True
        return False

    def cached_season(self) -> Season | None:
        entry = self._cache.get("season")
        return entry.payload if entry and time.monotonic() < entry.expires else None

    def cached_rows(self, resource: str) -> dict:
        """A local reader must never wait on a catalogue fetch or mix two patches."""
        season = self.cached_season()
        if season is None or resource not in season.urls:
            return {}
        entry = self._cache.get(self._table_key(season, resource))
        return entry.payload if entry and time.monotonic() < entry.expires else {}

    def answer_version(self) -> tuple:
        """Invalidate deferred chat answers as soon as a table expires or is replaced."""
        now = time.monotonic()
        return tuple((entry.revision, now >= entry.expires) for entry in self._cache.values())

    def resource_status(self, resource: str) -> dict:
        season_entry = self._cache.get("season")
        if season_entry is None:
            return {"status": "unavailable" if "season" in self._retry_after else "checking"}
        season = season_entry.payload
        if resource not in season.urls:
            return {"status": "unavailable", "version": season.version}
        key = self._table_key(season, resource)
        entry = self._cache.get(key)
        if entry is None:
            return {"status": "unavailable" if key in self._retry_after else "checking", "version": season.version}
        stale = time.monotonic() >= min(season_entry.expires, entry.expires)
        return {
            "status": "stale" if stale else "current",
            "version": season.version,
            "checked_at": entry.checked_at,
            "revision": entry.revision,
        }

    def season_status(self) -> dict | None:
        entry = self._cache.get("season")
        if not entry:
            return self.pack.status() if self.pack else None
        season = entry.payload
        now = time.monotonic()
        issues = []
        for resource in season.urls:
            key = self._table_key(season, resource)
            cached = self._cache.get(key)
            if cached and now >= min(entry.expires, cached.expires):
                issues.append({"resource": resource, "status": "stale", "checked_at": cached.checked_at})
            elif cached is None and (key in self._retry_after or self.library):
                issues.append({"resource": resource, "status": "unavailable"})
        status = {
            "season": season.name,
            "version": season.version,
            "checked_at": entry.checked_at,
            "stale": now >= entry.expires,
            "issues": issues,
        }
        if self.library:
            status["local"] = self.library.status(season)
        if self.pack_compatible():
            status["pack"] = {"tables": len(self.pack.tables), "images": len(self.pack.images)}
        return status

    def expire_all(self) -> bool:
        """Make the next lookup download fresh data, keeping the old entries as a fallback.

        Returns False while a manual refresh would come too soon after the last one.
        """
        now = time.monotonic()
        if now < self._manual_refresh_after:
            return False
        self._manual_refresh_after = now + MANUAL_REFRESH_SECONDS
        self._cache = {key: replace(entry, expires=now) for key, entry in self._cache.items()}
        self._retry_after.clear()
        return True

    @staticmethod
    def _table_key(season: Season, resource: str) -> str:
        return f"{season.mode}:{season.season_id}:{season.version}:{resource}:{season.urls[resource]}"

    async def _load_season(self) -> Season:
        config, versions = await asyncio.gather(
            asyncio.to_thread(download, SITE_CONFIG),
            asyncio.to_thread(download, VERSIONS),
        )
        return read_season(config, json.loads(versions))

    async def _load_rows(self, season: Season, resource: str, url: str) -> dict:
        def read_rows():
            return checked_rows(download(url), season, resource)

        return await asyncio.to_thread(read_rows)

    async def close(self) -> None:
        self._closed = True
        tasks = list(self._downloads.values())
        self._downloads.clear()
        await cancel_background_tasks(tasks)

    async def _get(self, key: str, loader, *args, force=False) -> tuple[CacheEntry, bool]:
        if self._closed:
            raise SourceUnavailable("图鉴查询已结束")
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached and now < cached.expires and not force:
            return cached, False
        if now < self._retry_after.get(key, 0):
            if cached:
                return cached, True
            raise SourceUnavailable("官网资料暂未取得")
        task = self._downloads.get(key)
        if task and task.get_loop() is not asyncio.get_running_loop():
            # A separate host timer may own the request. Never await its event loop.
            if cached:
                return cached, True
            raise SourceUnavailable("图鉴正在另一个任务中刷新")
        if task is None:
            task = asyncio.create_task(self._fetch(key, cached, self._generation, loader, *args))
            self._downloads[key] = task

            def finished(done: asyncio.Task) -> None:
                if self._downloads.get(key) is done:
                    del self._downloads[key]
                if not done.cancelled():
                    done.exception()

            task.add_done_callback(finished)
        # A voice timeout must not abort a shared download needed by the panel
        # or a follow-up. Only catalogue data, never a player action, continues.
        return await asyncio.shield(task)

    async def _fetch(self, key: str, cached: CacheEntry | None, generation: int, loader, *args) -> tuple[CacheEntry, bool]:
        try:
            async with asyncio.timeout(10):
                payload = await loader(*args)
        except (OSError, ValueError, http.client.HTTPException, SourceUnavailable) as error:
            if generation == self._generation and not self._closed:
                self._retry_after[key] = time.monotonic() + RETRY_SECONDS
                if cached:
                    return cached, True
            raise SourceUnavailable("官网资料暂未取得") from error
        if generation != self._generation or self._closed:
            raise SourceUnavailable("图鉴版本已变化")
        entry = CacheEntry(
            payload=payload,
            expires=time.monotonic() + REFRESH_SECONDS,
            checked_at=datetime.now(CHINA_TIME).isoformat(timespec="minutes"),
            revision=next(self._revisions),
        )
        if key == "season":
            self._check_restored_index = False
            if cached and (cached.payload.version, cached.payload.season_id, cached.payload.mode) != (
                payload.version, payload.season_id, payload.mode,
            ):
                self._forget_tables()
        self._cache[key] = entry
        self._retry_after.pop(key, None)
        return entry, False

    def _forget_tables(self) -> None:
        # Table keys carry the version, so tables from an earlier patch can never be served again.
        self._generation += 1
        for key in [key for key in self._cache if key != "season"]:
            del self._cache[key]
        for key in [key for key in self._retry_after if key != "season"]:
            del self._retry_after[key]

    async def tables(self, resources: Iterable[str], *, include_revisions: bool = False) -> tuple[Season | None, dict, dict]:
        """Get the requested tables for a single confirmed season version."""
        try:
            entry, stale = await self._get("season", self._load_season)
        except SourceUnavailable:
            return None, {}, {"status": "unavailable", "message": "暂时查不到金铲铲官网资料，请稍后再试。"}
        season = entry.payload
        result = {
            "status": "ok",
            "season": season.name,
            "version": season.version,
            "version_start": season.begins,
            "source_url": VERSIONS,
            "version_checked_at": entry.checked_at,
            "stale": stale,
            "answer_guide": CATALOGUE_GUIDE,
        }
        resources = tuple(dict.fromkeys(resource for resource in resources if resource in season.urls))
        if stale:
            # Avoid a second round of timeouts for every table when the index is offline.
            data, revisions = {}, {}
            for resource in resources:
                cached = self._cache.get(self._table_key(season, resource))
                if cached:
                    data[resource] = cached.payload
                    revisions[resource] = cached.revision
            if include_revisions:
                result["table_revisions"] = revisions
            return season, data, result
        responses = await asyncio.gather(
            *(
                self._get(
                    self._table_key(season, resource),
                    self._load_rows, season, resource, season.urls[resource],
                )
                for resource in resources
            ),
            return_exceptions=True,
        )
        data = {}
        revisions: dict[str, int] = {}
        if self._cache.get("season") is not entry:
            return None, {}, {"status": "unavailable", "message": "图鉴正在切换版本，请稍后再问。"}
        for resource, response in zip(resources, responses):
            if isinstance(response, BaseException):
                if isinstance(response, SourceUnavailable):
                    continue
                raise response
            table, reused_old_data = response
            data[resource] = table.payload
            result["stale"] |= reused_old_data
            revisions[resource] = table.revision
        if include_revisions:
            result["table_revisions"] = revisions
        return season, data, result
