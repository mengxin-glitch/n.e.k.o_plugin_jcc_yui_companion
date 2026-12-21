"""Catalogue browsing and shared advice for the tactics panel and the chat tool.

Every function here reads one season's official tables plus the facts the player has
confirmed. Scores are estimates built from the official effect text, the same-version
official lineup guides and the reported board. They are not win-rate statistics.
"""

from __future__ import annotations

import re
from collections import Counter

from .advisor_context import (
    SCORE_BASIS,
    Context,
    board_utility,
    build_context,
    crit_source,
    health_pressure,
    inventory_of,
    rating,
)
from .advisor_equipment import craft, item_strength, loadout
from .advisor_input import (
    MATCH_FACT_TOPICS,
    TOOL_PARAMETERS,
    TOPIC_FACTS,
    TOPICS,
    advice_facts,
    clean_request,
    required_tables,
    tables_for,
    topic_facts,
)
from .augments import EFFECT_TAGS, TEAM_SKILL_CRIT, rate_option, resolve_option
from .catalogue_entries import champion_name_and_form, equipment_recipe, matching_forms
from .equipment_rules import BASIC, FRONTLINE, NORMAL, Champion, champion_profile, occupied_slots
from .knowledge import Season, clean, hero_records, normalize, reference_records
from .lineups import LineupRecord, fit_lineups, lineup_detail, lineup_records
from .synergies import TABLES as SYNERGY_TABLES
from .synergies import analyze as analyze_synergies
from .synergies import hero_trait_ids

# Keep the entry points used by chat, the panel and existing integrations.
__all__ = [
    "MATCH_FACT_TOPICS", "STAR_FIELDS", "TOOL_PARAMETERS", "TOPIC_FACTS", "TOPICS", "advice_facts",
    "advise", "clean_request", "required_tables", "tables_for", "topic_facts",
]

LIBRARY_LIMIT = 240
HEALING = re.compile(r"【治疗】|治疗[^。]{0,16}生命值|回复[^。]{0,12}生命值|全能吸血")


def library(season: Season, data: dict, request: dict) -> dict:
    """List every entry of one category for the panel library, without long effect text."""
    category = request.get("category", "equipment")
    entries: list[dict] = []
    if category == "hero":
        for record in hero_records(data["herourl"], data["raceurl"] | data["joburl"], season, 1):
            cost = record.facts.get("cost")
            if request.get("cost") and str(cost) != str(request["cost"]):
                continue
            entries.append({
                "name": record.name, "cost": cost, "traits": record.facts["traits"],
                "ability": record.facts["ability"], "reference_url": record.facts["reference_url"],
            })
        entries.sort(key=lambda entry: (int(entry["cost"]) if str(entry["cost"]).isdecimal() else 99, entry["name"]))
    elif category == "equipment":
        rows = data["equipurl"]
        for row in rows.values():
            if not (name := clean(row.get("name"))):
                continue
            entries.append({
                "name": name, "kind": clean(row.get("type")), "stats": clean(row.get("basicDesc"))[:80],
                "recipe": equipment_recipe(row, rows),
            })
        order = {BASIC: 0, NORMAL: 1}
        entries.sort(key=lambda entry: (order.get(entry["kind"], 2), entry["kind"], entry["name"]))
    else:
        for record in reference_records(category, data, season, None):
            entry = {"name": record.name}
            if category == "trait":
                entry |= {"thresholds": record.facts["thresholds"], "summary": record.facts["summary"][:120]}
            else:
                entry |= {"rarity": record.facts.get("rarity"), "effect": record.facts["effect"][:120]}
            entries.append(entry)
        if category == "augment":
            order = {"银色": 0, "金色": 1, "棱彩": 2}
            entries.sort(key=lambda entry: (order.get(entry["rarity"], 3), entry["name"]))
        else:
            entries.sort(key=lambda entry: entry["name"])
    return {
        "status": "ok" if entries else "not_found",
        "category": category,
        "total": len(entries),
        "entries": entries[:LIBRARY_LIMIT],
        "truncated": len(entries) > LIBRARY_LIMIT,
    }


def augment_mentions(data: dict, records: list) -> Counter:
    """Count how many official lineup guides name each augment in their augment notes."""
    texts = [
        normalize(clean(lineup_detail(row).get("hex_info")))
        for row in data.get("lineup", {}).values()
    ]
    texts = [text for text in texts if text]
    counts = Counter()
    for record in records:
        key = normalize(record.name)
        if len(key) >= 2:
            counts[record.name] = sum(key in text for text in texts)
    return counts


def augment_strength(ctx: Context, facts: dict, request: dict, active_traits: list[str]) -> dict:
    records = list(reference_records("augment", ctx.data, ctx.season, None))
    mentions = augment_mentions(ctx.data, records)
    top = max(mentions.values(), default=0)
    skill_crit = crit_source(ctx, facts)
    if request.get("names"):
        resolved = [resolve_option({"name": name}, records, False) for name in request["names"]]
    else:
        ranked = sorted(records, key=lambda record: mentions[record.name], reverse=True)[:20]
        resolved = [record.result() for record in ranked if mentions[record.name]]
    entries, unresolved = [], []
    for entry in resolved:
        if not entry.get("effect"):
            unresolved.append({"name": entry["name"], "variants": [row["name"] for row in entry.get("variants", ())]})
            continue
        fit_score, comparison = rate_option(entry, facts, active_traits, skill_crit) if facts.get("round") else (0, {})
        popularity = round(100 * mentions[entry["name"]] / top) if top else None
        fit = max(0, min(100, 50 + 6 * fit_score)) if facts.get("round") else None
        parts = [value for value in (popularity, fit) if value is not None]
        entries.append({
            "name": entry["name"], "rarity": entry.get("rarity"), "effect": entry["effect"][:200],
            "popularity": popularity, "guide_mentions": mentions[entry["name"]],
            "fit": fit, "tags": comparison.get("tags", []), "notes": comparison.get("notes", [])[:2],
            "score": round(sum(parts) / len(parts)) if parts else None,
        })
    entries.sort(key=lambda entry: entry["score"] if entry["score"] is not None else -1, reverse=True)
    result = {
        "status": "ok" if entries else "not_found", "kind": "augment", "entries": entries,
        "basis": SCORE_BASIS, "lineup_guides_counted": bool(top),
    }
    if unresolved:
        result["unresolved"] = unresolved
    if not facts.get("round"):
        result["note"] = "还不知道本局回合和血量，适配分没算进去。"
    return result


# ---------------------------------------------------------------- augment pairing


def augment_tags(effect: str) -> set[str]:
    return {tag for tag, pattern in EFFECT_TAGS.items() if re.search(pattern, effect)}


def augment_pairing(ctx: Context, facts: dict, request: dict, synergies: dict | None) -> dict:
    records = list(reference_records("augment", ctx.data, ctx.season, None))
    picks = [resolve_option({"name": name}, records, False) for name in facts.get("augment_picks", ())]
    candidates = [resolve_option({"name": name}, records, False) for name in request.get("names", ())]
    if not picks and not candidates:
        return {"status": "clarify", "question": "你已经选了哪些强化，或者这轮在比较哪几个？"}
    active = [
        trait["name"] for trait in (synergies or {}).get("traits", ())
        if trait.get("active_tier") and trait["thresholds"] != [1]
    ]
    wanted = {normalize(name).removesuffix("羁绊") for name in [*active, *facts.get("trait_targets", ())]}
    season_traits = {
        normalize(clean(row.get("name"))) for table in ("raceurl", "joburl") for row in ctx.data.get(table, {}).values()
    } - {""}
    picked_tags = Counter(tag for pick in picks if pick.get("effect") for tag in augment_tags(pick["effect"]))
    team_crit = next((pick["name"] for pick in picks if TEAM_SKILL_CRIT.search(pick.get("effect", ""))), "")
    notes = []
    economy = picked_tags["经济"] + picked_tags["升人口"]
    combat = picked_tags["前排"] + picked_tags["输出"]
    if economy >= 2 and not combat:
        notes.append("已选的强化偏经济和人口，下一个优先补即时战力。")
    if combat >= 2 and not economy and picked_tags["装备"] == 0:
        notes.append("已选的强化都偏战斗，可以考虑拿装备或经济类补资源。")
    pairs = []
    for candidate in candidates:
        if not candidate.get("effect"):
            pairs.append({"name": candidate["name"], "status": "unresolved",
                          "variants": [row["name"] for row in candidate.get("variants", ())][:4]})
            continue
        effect = candidate["effect"]
        tags = augment_tags(effect)
        mentioned = {normalize(name).removesuffix("纹章") for name in re.findall(r"【([^】]+)】", effect)}
        good, bad = [], []
        off_board = sorted((mentioned & season_traits) - wanted)
        if mentioned & wanted:
            good.append("效果点名的羁绊正是你这局在走的")
        elif off_board:
            bad.append(f"点名的{off_board[0]}目前没开，需要额外凑人")
        if team_crit and TEAM_SKILL_CRIT.search(effect):
            bad.append(f"和已选的{team_crit}都给技能暴击，收益重叠")
        for tag in sorted(tags):
            if tag in ("前排", "输出") and economy >= 2 and not combat:
                good.append(f"补上目前缺的{tag}")
            if tag in ("经济", "升人口") and economy >= 2:
                bad.append("经济类已经拿得不少了")
        pairs.append({
            "name": candidate["name"], "rarity": candidate.get("rarity"), "tags": sorted(tags),
            "pairs_well": good, "conflicts": bad, "pairing": len(good) - len(bad),
        })
    pairs.sort(key=lambda entry: entry.get("pairing", -99), reverse=True)

    from_guides = []
    board = {key: facts[key] for key in ("board", "bench", "units", "items", "components", "targets") if facts.get(key)}
    if board.get("board") and "lineup" in ctx.data and "herourl" in ctx.data:
        lineups = [
            record for record in lineup_records(
                ctx.data["lineup"], ctx.data["herourl"], ctx.data["equipurl"], ctx.season,
                affiliations=ctx.data.get("raceurl", {}) | ctx.data.get("joburl", {}),
            ) if isinstance(record, LineupRecord)
        ]
        for option in fit_lineups(
            lineups, ctx.data["equipurl"], board, heroes=ctx.data["herourl"],
            affiliations=ctx.data.get("raceurl", {}) | ctx.data.get("joburl", {}), name_key=ctx.name_key,
        ):
            if option.get("augments"):
                from_guides.append({"lineup": option["name"], "augments": option["augments"],
                                    "source_url": option.get("reference_url")})
    result = {
        "status": "ok",
        "picked": [{"name": pick["name"], "tags": sorted(augment_tags(pick.get("effect", "")))} for pick in picks],
        "candidates": pairs,
        "notes": notes,
        "lineup_augments": from_guides,
    }
    if pairs and pairs[0].get("pairing", 0) > 0:
        result["next"] = f"从搭配看，{pairs[0]['name']}和已选强化更合得来。"
    elif notes:
        result["next"] = notes[0]
    return result


# ---------------------------------------------------------------- matchup


def counter_needs(ctx: Context, enemy: list[Champion], own_damage: str) -> list[tuple[str, str]]:
    carries = [champion for champion in enemy if champion.role != FRONTLINE] or enemy
    damage = Counter(champion.damage for champion in carries if champion.damage)
    needs = []
    if damage["physical"] > damage["magic"]:
        needs.append(("armor", "对面主要打物理伤害"))
    elif damage["magic"] > damage["physical"]:
        needs.append(("resist", "对面主要打魔法伤害"))
    elif damage:
        needs.append(("armor", "对面物理和魔法伤害都有"))
        needs.append(("resist", "对面物理和魔法伤害都有"))
    healing = [
        champion.name for champion in enemy if HEALING.search(clean(ctx.roster[champion.hero_id].get("skillDesc")))
    ]
    if healing:
        needs.append(("重伤", f"{'、'.join(healing[:3])}的技能有治疗或回复"))
    frontline = sum(champion.role == FRONTLINE for champion in enemy)
    if frontline >= 3 and own_damage in ("magic", "physical"):
        shred = "魔抗击碎" if own_damage == "magic" else "护甲击碎"
        needs.append((shred, f"对面有 {frontline} 个前排"))
    return needs


def matchup(ctx: Context, facts: dict, request: dict, enemy_synergies: dict | None) -> dict:
    opponent = request.get("opponent", [])
    if not opponent:
        return {"status": "needs_opponent", "question": "对面场上有哪些弈子？侦察时看到的报给我就行。"}
    enemy, unmatched = [], []
    for member in opponent:
        if champion := ctx.profile(member, "opponent"):
            enemy.append(champion)
        else:
            unmatched.append(member["name"])
    if not enemy:
        return {"status": "clarify", "question": "对面的弈子没有对上官网图鉴，能报一下全名吗？"}
    mine, _ = ctx.profiles(facts)
    own_damage = Counter(champion.damage for champion in mine if champion.role != FRONTLINE and champion.damage)
    own_main = own_damage.most_common(1)[0][0] if own_damage else ""
    needs = counter_needs(ctx, enemy, own_main)
    inventory, components = inventory_of(ctx, facts)
    crit = crit_source(ctx, facts)
    utility = board_utility(ctx, mine)
    suggestions = []
    for need, reason in needs:
        if need in ("armor", "resist"):
            matches = [item for item in ctx.items.values() if item.kind == NORMAL and item.supported and need in item.tags]
        else:
            matches = [item for item in ctx.items.values() if item.kind == NORMAL and item.supported and need in item.utility]
        ranked = []
        for item in matches:
            ready = inventory[item.name] > 0
            craftable = bool(item.recipe) and not (Counter(item.recipe) - components)
            holder, holder_score = None, None
            for champion in mine:
                if champion.location != "board":
                    continue
                score, option = ctx.score(champion, item, list(champion.worn), inventory, components, utility, crit)
                if option["wearable"] and (holder_score is None or score > holder_score):
                    holder, holder_score = champion, score
            ranked.append(((ready or craftable, holder_score if holder_score is not None else -99), {
                "item": item.name, "ready": ready, "craftable_now": craftable, "recipe": item.recipe,
                "champion": holder.name if holder else None,
                "fit": rating(holder_score) if holder_score is not None else None,
            }))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        suggestions.append({"need": need, "reason": reason, "items": [entry for _, entry in ranked[:3]]})

    mine_keys = {
        ctx.name_key(champion_name_and_form(ctx.roster[champion.hero_id]["name"])[0]) for champion in mine
    } | {ctx.name_key(name) for name in facts.get("targets", ())}
    contested = sorted({champion.name for champion in enemy if ctx.name_key(champion.name) in mine_keys})
    threats = sorted(
        enemy, key=lambda champion: (len(champion.worn), champion.stars or 0, champion.role != FRONTLINE), reverse=True,
    )[:3]
    traits = [
        {"name": trait["name"], "count": trait["count"], "active_tier": trait["active_tier"]}
        for trait in (enemy_synergies or {}).get("traits", ()) if trait.get("active_tier")
    ][:8]
    result = {
        "status": "ok",
        "opponent_units": [champion.name for champion in enemy],
        "threats": [
            {"champion": champion.name, "stars": champion.stars, "role": champion.role, "equipment": champion.worn,
             "damage": {"physical": "物理", "magic": "魔法"}.get(champion.damage, "")}
            for champion in threats
        ],
        "active_traits": traits,
        "counter_items": suggestions,
        "contested": contested,
    }
    if contested:
        result["contested_note"] = f"对面也在用{'、'.join(contested)}，追这几张时牌库会更紧。"
    if unmatched:
        result["unmatched_opponents"] = unmatched
    visible_carries = [unit for unit in threats if unit.role != FRONTLINE and (unit.worn or (unit.stars or 0) >= 2)]
    if visible_carries:
        carry = visible_carries[0]
        evidence = [f"{carry.stars} 星"] if carry.stars else []
        if carry.worn:
            evidence.append("带了" + "、".join(carry.worn[:3]))
        result["likely_carry"] = carry.name
        result["threat_summary"] = f"看到{carry.name}{'，'.join(evidence)}，可能是对面的主力。"
    else:
        result["threat_summary"] = "暂时看不准对面谁是主力，先确认星级和装备。"
    if group := next((group for group in suggestions if group["items"]), None):
        first = group["items"]
        pick = first[0]
        holder = f"，有空格可给{pick['champion']}" if pick["champion"] else ""
        availability = "手上有" if pick["ready"] else "现在能合" if pick["craftable_now"] else "后续可以留意"
        result["next"] = f"按已看到的牌，{group['reason']}，{availability}{pick['item']}{holder}。"
    return result


# ---------------------------------------------------------------- trait emblems


def emblems(ctx: Context, facts: dict, synergies: dict) -> dict:
    """Suggest emblems that open the next trait tier and who could wear them."""
    if not facts.get("board"):
        return {"status": "needs_board", "question": "先报一下场上的弈子，我才能算补哪个纹章最划算。"}
    definitions = ctx.data["raceurl"] | ctx.data["joburl"]
    trait_ids = {clean(row.get("name")): key for key, row in definitions.items() if clean(row.get("name"))}
    emblem_items = {
        str(row.get("fetterID")): (key, clean(row.get("name")))
        for key, row in ctx.data["equipurl"].items()
        if clean(row.get("name")).endswith("纹章") and str(row.get("fetterID")) in definitions
    }
    inventory, components = inventory_of(ctx, facts)
    mine, _ = ctx.profiles(facts, ("board",))
    targets = {normalize(name).removesuffix("羁绊") for name in facts.get("trait_targets", ())}
    options = []
    for trait in synergies.get("traits", ()):
        missing = trait.get("missing")
        if not missing or missing > 2 or trait["thresholds"] == [1] or trait["count"] != trait["possible_count"]:
            continue
        trait_id = trait_ids.get(trait["name"])
        if trait_id not in emblem_items:
            continue
        item_key, emblem = emblem_items[trait_id]
        row = ctx.data["equipurl"][item_key]
        recipe = equipment_recipe(row, ctx.data["equipurl"])
        emblem_key = ctx.name_key(emblem).removesuffix("纹章")
        by_stars = trait["count_basis"] == "星级总和"
        holders = {}
        for champion in mine:
            if trait_id in hero_trait_ids(ctx.roster[champion.hero_id], definitions):
                continue
            if any(ctx.name_key(name).removesuffix("纹章") == emblem_key for name in champion.worn):
                continue
            used = occupied_slots(champion.worn, ctx.names, ctx.name_key)
            if used >= 3:
                continue
            # Multiple copies of the same champion can only contribute once to a trait.
            gain = (champion.stars or 1) if by_stars else 1
            if champion.name in holders and holders[champion.name]["gain"] >= gain:
                continue
            holders[champion.name] = {
                "champion": champion.name, "role": champion.role,
                "free_slots": 3 - used if champion.complete else None, "gain": gain,
            }
        single = [holder for holder in holders.values() if holder["gain"] >= missing]
        needed = 1 if single else missing
        if len(holders) < needed:
            continue
        candidates = single or list(holders.values())
        # Emblems on the frontline keep the carry's slots for damage items.
        candidates.sort(key=lambda holder: (holder["role"] != FRONTLINE, -(holder["free_slots"] or 0)))
        to_craft = max(0, needed - inventory[emblem])
        options.append({
            "trait": trait["name"], "emblem": emblem, "from_tier": trait["active_tier"], "to_tier": trait["next_tier"],
            "emblems_needed": needed, "next_effect": trait.get("next_effect"),
            "recipe": recipe, "ready": to_craft == 0,
            "craftable_now": bool(to_craft and recipe) and Counter(recipe * to_craft) <= components,
            "holders": candidates[:4], "is_target": normalize(trait["name"]) in targets,
        })
    options.sort(key=lambda option: (
        option["is_target"], option["ready"] or option["craftable_now"], -option["emblems_needed"],
    ), reverse=True)
    result = {"status": "ok" if options else "not_found", "options": options[:6]}
    if options:
        first = options[0]
        wearers = first["holders"][:first["emblems_needed"]]
        names = "、".join(holder["champion"] for holder in wearers)
        how = "手里就有" if first["ready"] else "现在就能合齐" if first["craftable_now"] else "还要凑齐纹章"
        check = "先确认装备格，" if any(holder["free_slots"] is None for holder in wearers) else ""
        result["next"] = (
            f"{check}给{names}各戴一枚{first['emblem']}能把{first['trait']}开到 {first['to_tier']}（{how}）。"
        )
    else:
        result["next"] = "按已确认的弈子和装备格，目前找不到用一两枚纹章升档的方案。"
    return result


# ---------------------------------------------------------------- star levels

STAR_FIELDS = {
    "initHP": "health", "initMP": "starting_mana", "maxMP": "max_mana",
    # Shown when the official table carries them; names follow the catalogue's own fields.
    "attack": "attack_damage", "attackSpeed": "attack_speed", "armor": "armor", "spellBlock": "magic_resist",
    "attackRange": "attack_range", "crit": "crit_chance",
}


def star_stats(ctx: Context, request: dict) -> dict:
    """Read each star level's row for one champion straight from the official table."""
    if not request.get("champion"):
        return {"status": "clarify", "question": "想查哪名弈子的星级数值？"}
    matches = matching_forms(request["champion"], "", ctx.roster, ctx.forms, ctx.name_key)
    if len(matches) != 1:
        if matches:
            labels = "、".join(label for label in matches.values() if label) or "几种形态"
            return {"status": "clarify", "question": f"{request['champion']}有{labels}，查哪一个？"}
        return {"status": "not_found", "question": f"官网图鉴里没找到「{request['champion']}」，能说一下全名吗？"}
    hero_id = next(iter(matches))
    rows = ctx.data["herourl"]
    levels = []
    for stars in range(1, 5):
        row = rows.get(f"{stars}{hero_id[1:]}")
        if not row:
            continue
        level = {"stars": stars}
        for field, label in STAR_FIELDS.items():
            value = clean(row.get(field))
            if value:
                level[label] = value
        if effect := clean(row.get("skillDesc")):
            level["ability_effect"] = effect[:550]
        levels.append(level)
    name, _ = champion_name_and_form(ctx.roster[hero_id]["name"])
    return {
        "status": "ok" if levels else "not_found",
        "champion": name,
        "ability": clean(ctx.roster[hero_id].get("skillName")),
        "levels": levels,
        "note": "官网图鉴没有列出的星级不显示，数值以游戏内面板为准。",
    }


# ---------------------------------------------------------------- lineup needs and carousel


def lineup_needs(ctx: Context, facts: dict, synergies: dict) -> dict:
    """Say what the confirmed board lacks: frontline, carry items, near trait tiers, sustain cuts."""
    mine, unmatched = ctx.profiles(facts, ("board",))
    if not mine:
        return {"status": "needs_board", "question": "先报一下场上的弈子，我再看阵容缺什么。"}
    _, components = inventory_of(ctx, facts)
    needs, wanted = [], Counter()
    frontline = [champion for champion in mine if champion.role == FRONTLINE]
    carries = [champion for champion in mine if champion.role != FRONTLINE]
    if len(mine) >= 4 and len(frontline) < 2:
        needs.append({"need": "前排", "detail": f"场上只有 {len(frontline)} 个前排，容易被先打穿。"})
    if frontline and not any(
        (item := ctx.item(name)) and item.tags & {"armor", "resist", "health"}
        for champion in frontline for name in champion.worn
    ):
        needs.append({"need": "前排装", "detail": "前排还没有护甲、魔抗或生命装。"})
        wanted.update({"锁子甲": 1, "负极斗篷": 1, "巨人腰带": 1})
    main = max(
        carries, key=lambda champion: (len(champion.worn), bool(champion.guides), champion.stars or 0), default=None,
    )
    if main:
        guide = max(main.guides, key=lambda guide: len(guide["items"]), default=None)
        have = {ctx.name_key(name) for name in main.worn}
        missing = [name for name in (guide["items"] if guide else []) if ctx.name_key(name) not in have][:3]
        if missing:
            needs.append({"need": "主C装备", "detail": f"{main.name}还差攻略常见的{'、'.join(missing)}。",
                          "champion": main.name, "items": missing})
            for name in missing:
                if (item := ctx.item(name)) and item.recipe:
                    wanted.update(Counter(item.recipe) - components)
    elif len(mine) >= 4:
        needs.append({"need": "输出", "detail": "场上没有明确的后排或近战输出。"})
    for trait in synergies.get("traits", ()):
        if trait.get("missing") == 1 and trait["thresholds"] != [1]:
            needs.append({"need": "羁绊", "detail": f"{trait['name']}再来 1 个就到 {trait['next_tier']}。",
                          "trait": trait["name"], "candidates": [row["name"] for row in trait.get("other_members", [])][:4]})
    utility = board_utility(ctx, mine)
    if "重伤" not in utility and len(mine) >= 6:
        needs.append({"need": "重伤", "detail": "场上还没有重伤装，碰到回血阵容会吃亏。"})
    if health_pressure(facts):
        needs.insert(0, {"need": "稳血", "detail": "血量紧张，先补即时战力。"})
    # Keep only components the season table really has.
    wanted = Counter({
        item.name: count for name, count in wanted.items() if count > 0
        and (item := ctx.item(name)) and item.kind == BASIC
    })
    result = {
        "status": "ok", "needs": needs[:8],
        "wanted_components": [name for name, _ in wanted.most_common(4)],
        "main_carry": main.name if main else None,
        "frontline_count": len(frontline),
    }
    if unmatched:
        result["unmatched_champions"] = unmatched
    result["next"] = needs[0]["detail"] if needs else "阵容结构完整，按主C装备和升星节奏走。"
    return result


def carousel(ctx: Context, facts: dict, request: dict, synergies: dict) -> dict:
    """Rank carousel slots by what the lineup needs; without slots, say which components to look for."""
    needs = lineup_needs(ctx, facts, synergies)
    if needs["status"] != "ok":
        return needs
    wanted = needs["wanted_components"]
    need_names = {need["need"] for need in needs["needs"]}
    mine, _ = ctx.profiles(facts)
    owned = {ctx.name_key(champion.name) for champion in mine}
    fielded = {ctx.name_key(champion.name) for champion in mine if champion.location == "board"}
    singles = Counter(ctx.name_key(champion.name) for champion in mine if champion.stars == 1)
    targets = {ctx.name_key(name) for name in facts.get("targets", ())}
    near_traits = {need["trait"] for need in needs["needs"] if need["need"] == "羁绊"}
    definitions = ctx.data["raceurl"] | ctx.data["joburl"]
    inventory, components = inventory_of(ctx, facts)
    crit = crit_source(ctx, facts)
    utility = board_utility(ctx, mine)
    slots = request.get("carousel", [])
    if not slots:
        result = {"status": "ok", "wanted_components": wanted, "needs": needs["needs"]}
        result["next"] = (
            f"选秀优先找带{'或'.join(wanted[:2])}的格子。" if wanted
            else "没有特别缺的散件，优先拿能升星或补羁绊的弈子。"
        )
        return result
    ranked = []
    for slot in slots:
        score, reasons = 0, []
        item = ctx.item(slot["item"]) if slot.get("item") else None
        if item and item.kind == BASIC:
            if item.name in wanted:
                score += 4 - wanted.index(item.name)
                reasons.append(f"{item.name}是现在最缺的散件之一")
            completes = [
                other.name for other in ctx.items.values()
                if other.kind == NORMAL and item.name in other.recipe
                and not (Counter(other.recipe) - (components + Counter({item.name: 1})))
            ]
            if completes:
                score += 2
                reasons.append(f"拿到就能合{completes[0]}")
        elif item:
            best = max((
                ctx.score(champion, item, list(champion.worn), inventory + Counter({item.name: 1}), components,
                          utility, crit)[0]
                for champion in mine
            ), default=None)
            if best is not None and best >= 3:
                score += 3 + best // 4
                reasons.append(f"{item.name}现成就能给场上弈子用")
        if name := slot.get("champion"):
            key = ctx.name_key(name)
            if singles[key] >= 2:
                score += 3
                reasons.append("已有两张一星，能凑两星")
            elif key in owned:
                score += 1
                reasons.append("已有同名弈子，可留作升星材料")
            if key in targets:
                score += 3
                reasons.append("是你在追的目标")
            matches = matching_forms(name, "", ctx.roster, ctx.forms, ctx.name_key)
            if len(matches) == 1:
                hero_id = next(iter(matches))
                trait_names = {
                    clean(definitions[trait]["name"]) for trait in hero_trait_ids(ctx.roster[hero_id], definitions)
                }
                base_name, _ = champion_name_and_form(ctx.roster[hero_id]["name"])
                if ctx.name_key(base_name) not in fielded and trait_names & near_traits:
                    score += 2
                    reasons.append(f"能把{sorted(trait_names & near_traits)[0]}开到下一档")
                if "前排" in need_names and is_frontline(ctx, hero_id):
                    score += 2
                    reasons.append("补前排")
        ranked.append((score, {**slot, "score": score, "reasons": reasons}))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    entries = [entry for _, entry in ranked]
    result = {"status": "ok", "slots": entries, "wanted_components": wanted, "needs": needs["needs"][:4]}
    best = entries[0]
    label = " + ".join(value for value in (best.get("champion"), best.get("item")) if value)
    result["next"] = f"优先抢{label}" + (f"，{best['reasons'][0]}。" if best["reasons"] else "。")
    return result


def is_frontline(ctx: Context, hero_id: str) -> bool:
    profile = champion_profile(hero_id, ctx.roster[hero_id], "", "reference", {}, ctx.guides.get(hero_id, []), "",
                               name_key=ctx.name_key)
    return profile.role == FRONTLINE


# ---------------------------------------------------------------- dispatcher


def advise(season: Season, data: dict, facts: dict, request: dict) -> dict:
    topic = request["topic"]
    if topic == "library":
        return library(season, data, request)
    ctx = build_context(season, data)
    synergy_ready = all(table in data for table in SYNERGY_TABLES)
    if topic == "craft":
        return craft(ctx, facts)
    if topic == "loadout":
        return loadout(ctx, facts)
    if topic == "strength":
        if request.get("kind") == "augment":
            if "hexurl" not in data:
                return {"status": "unavailable", "message": "暂时读不到本赛季的强化图鉴。"}
            synergies = analyze_synergies(season, data, facts) if synergy_ready and facts.get("board") else {}
            active = [
                trait["name"] for trait in synergies.get("traits", ())
                if trait.get("active_tier") and trait["thresholds"] != [1]
            ]
            return augment_strength(ctx, facts, request, active)
        return item_strength(ctx, facts, request)
    if topic == "augments":
        synergies = analyze_synergies(season, data, facts) if synergy_ready and facts.get("board") else None
        return augment_pairing(ctx, facts, request, synergies)
    if topic == "matchup":
        enemy = analyze_synergies(season, data, {"board": request.get("opponent", [])}) if synergy_ready else None
        return matchup(ctx, facts, request, enemy)
    if topic == "stars":
        return star_stats(ctx, request)
    if topic in ("needs", "carousel"):
        synergies = analyze_synergies(season, data, facts) if facts.get("board") else {}
        if topic == "needs":
            return lineup_needs(ctx, facts, synergies)
        return carousel(ctx, facts, request, synergies)
    if topic == "emblems":
        return emblems(ctx, facts, analyze_synergies(season, data, facts))
    return {"status": "invalid_topic"}
