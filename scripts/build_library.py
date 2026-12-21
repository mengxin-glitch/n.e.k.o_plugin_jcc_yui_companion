"""Build a versioned, read-only reference pack from the same public sources as the plugin."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from jcc_yui_companion.board_icons import MAX_ICON_BYTES, icon_set_id, icon_signature, icon_sources, signature_record
from jcc_yui_companion.catalogue import (
    CHINA_TIME,
    DATA_TABLES,
    SITE_CONFIG,
    VERSIONS,
    RejectRedirects,
    checked_rows,
    download,
    read_season,
)
from jcc_yui_companion.lineups import lineup_detail, official_asset
from PIL import Image


def public_lineup(row: dict) -> dict:
    """Keep game facts and public attribution, excluding account and submission metadata."""
    detail = lineup_detail(row)
    author = row.get("lineupauthor_data") or {}
    return {
        **{key: row[key] for key in ("id", "mode", "simulator_season", "simulator_edition", "rel_time") if key in row},
        "lineupauthor_data": {"name": author.get("name", "")},
        "detail": {key: detail[key] for key in (
            "line_name", "hero_location", "early_info", "d_time", "location_info", "hex_info",
        ) if key in detail},
    }


def guide_assets(rows: dict) -> tuple[dict, dict]:
    """Keep alternative forms and summons available for matching guide portraits."""
    heroes = {key: row for key, row in rows["herourl"].items()
              if row.get("name") and str(row.get("heroType")) == "0"}
    items = {key: item for key, item in rows["equipurl"].items() if item.get("name")}
    for entry in rows["lineup"].values():
        for unit in entry["detail"].get("hero_location", ()):
            hero_id = str(unit.get("hero_id", "")).strip()
            if hero_id in rows["herourl"]:
                heroes[hero_id] = rows["herourl"][hero_id]
    return heroes, items


def fetch_image(url: str, cache: Path) -> tuple[str, bytes]:
    if not re.fullmatch(r"https://game\.gtimg\.cn/images/lol/act/jkzlk/[\w/-]+\.(png|jpg|webp)", url):
        raise ValueError("Unexpected reference image source")
    cached = cache / hashlib.sha256(url.encode()).hexdigest()
    for attempt in range(4):
        try:
            if attempt == 0 and cached.is_file():
                data = cached.read_bytes()
            else:
                with urllib.request.build_opener(RejectRedirects()).open(url, timeout=5) as response:
                    data = response.read(MAX_ICON_BYTES + 1)
            if len(data) > MAX_ICON_BYTES:
                raise ValueError("Oversized reference image")
            with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
                if min(image.size) < 24 or max(image.size) > 512:
                    raise ValueError("Unexpected image dimensions")
                suffix = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[image.format]
                image.verify()
            cached.write_bytes(data)
            return suffix, data
        except (OSError, ValueError, SyntaxError):
            if attempt == 3:
                raise
            time.sleep(.3 * (attempt + 1))


def build(destination: Path, cache: Path):
    if (destination / "resources/season.json").exists() or (destination / "static/atlas").exists():
        raise FileExistsError("Choose a fresh staging folder for the reference pack")
    season = read_season(download(SITE_CONFIG), json.loads(download(VERSIONS)))
    if set(season.urls) != {*DATA_TABLES, "lineup"}:
        raise ValueError("Incomplete official index")
    cache = cache / icon_set_id(season).replace(":", "_")
    cache.mkdir(parents=True, exist_ok=True)

    def table(key):
        for attempt in range(3):
            try:
                return checked_rows(download(season.urls[key]), season, key)
            except OSError:
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = dict(zip(season.urls, pool.map(table, season.urls)))
    if not rows["lineup"]:
        raise ValueError("No matching lineup guides")
    rows["lineup"] = {key: public_lineup(row) for key, row in rows["lineup"].items()}
    heroes, items = guide_assets(rows)
    artwork = [row.get("picture") for row in [*heroes.values(), *items.values()]]
    artwork.extend(row.get("skillIcon") for row in heroes.values() if str(row.get("showHeroTag")) == "1")
    artwork.extend(row.get("picture") for key in ("raceurl", "joburl") for row in rows[key].values())
    artwork.extend(row.get("icon") for row in rows["hexurl"].values())
    urls = sorted({url for value in artwork if (url := official_asset(value))})
    print("Verified tables", season.version, {k: len(v) for k, v in rows.items()}, flush=True)
    print("Fetching catalogue artwork", len(urls), flush=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        images = dict(zip(urls, pool.map(lambda url: fetch_image(url, cache), urls)))
    signatures = {
        name: signature_record(url, icon_signature(images[url][1]))
        for name, url in icon_sources(rows["equipurl"]).items()
    }
    atlas = destination / "static/atlas"
    atlas.mkdir(parents=True)
    files = {}
    for url, (suffix, data) in images.items():
        digest = hashlib.sha256(data).hexdigest()
        filename = f"{digest[:20]}.{suffix}"
        (atlas / filename).write_bytes(data)
        files[url] = {"file": filename, "sha256": digest}
    document = {
        "format": 1, "season": asdict(season), "checked": datetime.now(CHINA_TIME).isoformat(timespec="minutes"),
        "tables": rows, "files": files, "icons": {"season": icon_set_id(season), "items": signatures},
    }
    data = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    resources = destination / "resources"
    resources.mkdir(parents=True, exist_ok=True)
    (resources / "season.json").write_bytes(data)
    (resources / "season.sha256").write_text(hashlib.sha256(data).hexdigest(), encoding="ascii")
    print("Pack ready", len(files), "artwork URLs", len({entry["file"] for entry in files.values()}), "files", len(signatures), "signatures", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    arguments = parser.parse_args()
    build(arguments.destination.resolve(), arguments.cache.resolve())
