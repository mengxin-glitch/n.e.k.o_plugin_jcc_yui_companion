"""Read a pinned package snapshot independently of the live catalogue and its expiry clock."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .board_augments import augment_tile
from .board_icons import MAX_ICON_BYTES, icon_set_id, icon_sources, read_signatures
from .board_portraits import tile_signature
from .catalogue import DATA_TABLES, VERSIONS, Season, validate_table
from .catalogue_store import MAX_BYTES, read_index
from .lineups import official_asset

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class ReferencePack:
    season: Season
    checked: str
    tables: dict[str, dict]
    images: dict[str, str]
    icons: dict
    signatures: dict[str, bytes] = field(default_factory=dict)
    augment_tiles: dict[str, bytes] = field(default_factory=dict)

    def matches(self, season: Season) -> bool:
        return icon_set_id(self.season) == icon_set_id(season)

    def live_augment_tiles(self, season: Season, rows: dict) -> dict[str, bytes]:
        """Only reuse unchanged artwork in the same mode and season. Effects always come from live rows."""
        if (season.mode, season.season_id) != (self.season.mode, self.season.season_id):
            return {}
        old = self.tables.get("hexurl", {})
        if self.matches(season):
            return self.augment_tiles
        excluded = {row.get("icon") for key, row in rows.items()
                    if key not in old or any(row.get(f) != old[key].get(f) for f in ("icon", "name", "level"))}
        return {row["icon"]: self.augment_tiles[row["icon"]] for row in rows.values()
                if row.get("icon") in self.augment_tiles and row["icon"] not in excluded}

    def status(self):
        return {
            "season": self.season.name, "version": self.season.version, "checked_at": self.checked,
            "stale": True, "bundled": True, "issues": [], "tables": len(self.tables), "images": len(self.images),
        }

    def reference(self, resources):
        result = {
            "status": "ok", "season": self.season.name, "version": self.season.version,
            "version_start": self.season.begins, "version_checked_at": self.checked, "source_url": VERSIONS,
            "stale": True, "bundled": True,
            "answer_guide": f"这是安装包内的 {self.season.version} 版图鉴。说明版本，仅供查阅，当前对局请等官网核对。",
        }
        return self.season, {key: self.tables[key] for key in resources if key in self.tables}, result


def _images(root: Path, files: dict, recognition_urls: set, augment_urls: set):
    approved, signatures, augments = {}, {}, {}
    for url, metadata in files.items():
        if not official_asset(url) or not isinstance(metadata, dict):
            continue
        name = metadata.get("file")
        if not isinstance(name, str) or not re.fullmatch(r"[a-f0-9]{20}\.(?:jpg|png|webp)", name):
            continue
        path = root / "static" / "atlas" / name
        try:
            if path.stat().st_size > MAX_ICON_BYTES:
                continue
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
        except OSError:
            continue
        if digest == metadata.get("sha256") and name.startswith(digest[:20]):
            approved[url] = f"/plugin/jcc_yui_companion/ui/atlas/{name}"
            if url in recognition_urls and (tile := tile_signature(data)):
                signatures[url] = tile
            if url in augment_urls and (tile := augment_tile(data)):
                augments[url] = tile
    return approved, signatures, augments


def load_pack(root: Path = ROOT) -> ReferencePack | None:
    path = root / "resources/season.json"
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Reference pack too large")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != path.with_suffix(".sha256").read_text(encoding="ascii").strip():
        raise ValueError("Incomplete reference pack")
    raw = json.loads(data)
    season = read_index(raw["season"])
    if raw["format"] != 1 or set(season.urls) != {*DATA_TABLES, "lineup"}:
        raise ValueError("Incompatible catalogue")
    stamp = datetime.fromisoformat(raw["checked"])
    if stamp.tzinfo is None:
        raise ValueError("Invalid pack timestamp")
    tables = {}
    for key in season.urls:
        rows = raw["tables"][key]
        if key == "lineup":
            payload = {"lineup_list": list(rows.values())}
        else:
            payload = {"setId": season.mode, "season": season.season_id, "version": season.version, "data": rows}
        tables[key] = validate_table(payload, season, key)
    sources = icon_sources(tables["equipurl"])
    signatures = read_signatures(raw.get("icons"), season, sources)
    icons = {name: (sources[name], data) for name, data in signatures.items()}
    recognition_urls = {row.get("picture") for key in ("herourl", "equipurl") for row in tables[key].values()
                        if str(row.get("type")) != "-1"}
    augment_urls = {row.get("icon") for row in tables["hexurl"].values()}
    images, tiles, augments = _images(root, raw["files"], recognition_urls, augment_urls)
    return ReferencePack(season, raw["checked"], tables, images, icons, tiles, augments)
