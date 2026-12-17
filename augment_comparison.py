"""Share one set of selection rules between spoken comparisons and local panel previews."""

from .augments import existing_skill_crit, resolve_option, selection_rules
from .board_augments import panel_options
from .catalogue_art import illustrated_entries
from .catalogue_entries import name_key_for, normalize
from .knowledge import reference_records
from .synergies import TABLES as SYNERGY_TABLES
from .synergies import analyze as analyze_synergies


def augment_reference(facts: dict, season, data: dict, info: dict) -> dict:
    options = facts.get("augment_options", [])
    board = facts.get("board", ())
    targets = facts.get("targets", ())
    carry_items = facts.get("carry_items", [])
    name_key = name_key_for(season)
    if len(targets) == 1:
        target = name_key(targets[0])
        carriers = [
            member for member in board if target in (
                name_key(member["name"]), normalize(member.get("form", "") + member["name"]),
            )
        ]
        if len(carriers) == 1 and "equipment" in carriers[0]:
            carry_items = carriers[0]["equipment"]
    stale = bool(info.get("stale"))
    records = reference_records("augment", data, season, None) if season and "hexurl" in data else []
    picks = [
        resolve_option({"name": name}, records, stale) for name in facts.get("augment_picks", ())
    ]
    reference = {
        **info,
        "entries": [resolve_option(option, records, stale) for option in options],
        "skill_crit_source": existing_skill_crit(picks, carry_items, data.get("equipurl", {}), name_key=name_key),
    }
    reference.pop("answer_guide", None)
    if season and facts.get("board") and all(table in data for table in SYNERGY_TABLES):
        synergies = analyze_synergies(season, data, facts)
        reference["active_traits"] = [
            trait["name"] for trait in synergies["traits"] if trait.get("active_tier") and trait["thresholds"] != [1]
        ]
    return reference


def compare_panel(reading: dict, catalogue, facts: dict, persona, *, artwork=False) -> dict:
    """A live preview uses only fresh cached tables, without updating match memory."""
    season = catalogue.cached_season()
    data = {key: rows for key in ("hexurl", "equipurl", *SYNERGY_TABLES) if (rows := catalogue.cached_rows(key))}
    if not season or "hexurl" not in data:
        return {}
    if not reading["augment_cards"]:
        return {"cards": [], "rules": {"priority": "clarify", "question": "这轮的图标和名称没核对上，你看到了哪几个选项？"}}
    current = {**facts, "augment_options": panel_options(reading)}
    if reading.get("round"):
        if facts.get("round") and reading["round"] != facts["round"]:
            current = {"augment_options": current["augment_options"], "augment_picks": facts.get("augment_picks", [])}
        current["round"] = reading["round"]
    info = {"status": "ok", "season": season.name, "version": season.version}
    reference = augment_reference(current, season, data, info)
    rules = selection_rules(reference, current, persona=persona)
    entries = reference["entries"]
    if artwork:
        entries = illustrated_entries(entries, info, catalogue)
    cards = []
    for slot, entry in zip(reading["augment_cards"], entries):
        fields = {key: entry[key] for key in ("effect", "image_url") if entry.get(key)}
        cards.append({**slot, **fields})
    return {"cards": cards, "rules": rules}
