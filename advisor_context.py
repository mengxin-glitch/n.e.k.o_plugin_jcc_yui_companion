"""Shared season, champion and equipment facts used by the tactics rules."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .augments import existing_skill_crit, resolve_option
from .catalogue_entries import NameKey, champion_traits, matching_forms, name_key_for
from .equipment_rules import BASIC, Champion, Item, champion_profile, find_item, gear_items, loadouts, suggestion
from .knowledge import Season, reference_records
from .pool import catalogue_roster
from .season_rules import rules_for

SCORE_BASIS = "按官网图鉴效果、同版本官网阵容攻略和已确认的局面估算，不是对局胜率统计。"


def rating(score: int | float) -> int:
    """Map a rule score (roughly -15..+20) onto 0-100."""
    return max(0, min(100, round(50 + 5 * score)))


def grade(value: int) -> str:
    if value >= 80:
        return "很合适"
    if value >= 60:
        return "合适"
    if value >= 40:
        return "一般"
    return "不太合适"


@dataclass(frozen=True)
class Context:
    season: Season
    data: dict
    name_key: NameKey
    items: dict[str, Item]
    names: dict[str, list[Item]]
    roster: dict
    forms: dict
    guides: dict
    mana_items: frozenset[str]

    def item(self, name: str) -> Item | None:
        return find_item(name, self.names, self.name_key)

    def score(self, champion: Champion, item: Item, worn: list[str], inventory: Counter, components: Counter,
              utility: set[str], crit: str) -> tuple[int, dict]:
        return suggestion(
            champion, item, self.names, worn, inventory, components, utility, crit,
            name_key=self.name_key, mana_items=self.mana_items,
        )

    def profile(self, member: dict, location: str) -> Champion | None:
        matches = matching_forms(member["name"], member.get("form", ""), self.roster, self.forms, self.name_key)
        if len(matches) != 1:
            return None
        hero_id, form = next(iter(matches.items()))
        return champion_profile(
            hero_id, self.roster[hero_id], form, location, member, self.guides.get(hero_id, []), "",
            name_key=self.name_key,
        )

    def profiles(self, facts: dict, locations: tuple[str, ...] = ("board", "bench")) -> tuple[list[Champion], list[str]]:
        champions, unmatched = [], []
        for location in locations:
            for member in facts.get(location, ()):
                if champion := self.profile(member, location):
                    champions.append(champion)
                else:
                    unmatched.append(member["name"])
        return champions, unmatched


def build_context(season: Season, data: dict) -> Context:
    name_key = name_key_for(season)
    items, names = gear_items(data.get("equipurl", {}), name_key)
    roster = catalogue_roster(data.get("herourl", {}))
    return Context(
        season, data, name_key, items, names, roster,
        champion_traits(roster, data.get("raceurl", {}) | data.get("joburl", {})),
        loadouts(data.get("lineup", {}), items), rules_for(season).mana_items,
    )


def inventory_of(ctx: Context, facts: dict) -> tuple[Counter, Counter]:
    inventory = Counter(item.name for name in facts.get("items", ()) if (item := ctx.item(name)))
    components = Counter(
        item.name for name in facts.get("components", ()) if (item := ctx.item(name)) and item.kind == BASIC
    )
    return inventory, components


def board_utility(ctx: Context, champions: list[Champion], skip: Champion | None = None) -> set[str]:
    return {
        flag for champion in champions if champion.location == "board" and champion is not skip
        for name in champion.worn if (item := ctx.item(name)) for flag in item.utility
    }


def crit_source(ctx: Context, facts: dict) -> str:
    picks = facts.get("augment_picks", ())
    if not picks or "hexurl" not in ctx.data:
        return ""
    records = reference_records("augment", ctx.data, ctx.season, None)
    return existing_skill_crit([resolve_option({"name": name}, records, False) for name in picks], [], {})


def health_pressure(facts: dict) -> bool:
    health = facts.get("health")
    stage = int(facts["round"].split("-", 1)[0]) if re.fullmatch(r"\d-\d", str(facts.get("round", ""))) else 0
    return health is not None and (health <= 30 or (stage >= 4 and health <= 40))
