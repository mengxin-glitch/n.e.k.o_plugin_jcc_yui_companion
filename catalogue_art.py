"""Resolve search illustrations to verified local files of the same edition."""

from __future__ import annotations

from .catalogue import clean
from .catalogue_entries import AUGMENT_RARITY
from .reference_pack import ReferencePack


def illustrated_entries(entries: list[dict], result: dict, catalogue) -> list[dict]:
    pack = catalogue.pack
    if (not entries or not isinstance(pack, ReferencePack) or not catalogue.pack_compatible()
            or pack.season.version != result.get("version") or pack.season.name != result.get("season")):
        return entries
    resources = {pack.season.urls[key]: key for key in ("herourl", "equipurl", "joburl", "raceurl", "hexurl")}
    illustrated = []
    for entry in entries:
        card = entry.copy()
        illustrated.append(card)
        key = resources.get(entry.get("source_url"))
        if not key:
            continue
        rows = pack.tables[key] if result.get("bundled") else catalogue.cached_rows(key)
        matches = [row for row in rows.values() if clean(row.get("name")) == entry.get("name")]
        if key == "herourl":
            matches = [row for row in matches if str(row.get("showHeroTag")) == "1"
                       and str(row.get("heroType")) == "0" and clean(row.get("skillName")) == entry.get("ability")]
        if key == "hexurl":
            matches = [row for row in matches if AUGMENT_RARITY.get(str(row.get("level"))) == entry.get("rarity")]
        fields = {"icon" if key == "hexurl" else "picture": "image_url"}
        if key == "herourl":
            fields["skillIcon"] = "ability_url"
        for field, target in fields.items():
            urls = {pack.images.get(row.get(field)) for row in matches}
            if len(urls) == 1 and None not in urls:
                card[target] = urls.pop()
    return illustrated
