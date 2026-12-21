"""Score spare components, worn equipment and individual items for the tactics panel."""

from __future__ import annotations

from collections import Counter

from .advisor_context import (
    SCORE_BASIS,
    Context,
    board_utility,
    crit_source,
    grade,
    health_pressure,
    inventory_of,
    rating,
)
from .equipment_rules import (
    BASIC,
    FRONTLINE,
    NORMAL,
    Champion,
    Item,
    apply_craft,
    equipment_fit,
    occupied_slots,
    worn_component_move,
)
from .knowledge import normalize

LIST_LIMIT = 12


def craft_timing(champion: Champion, item: Item, pressure: bool) -> str:
    in_guides = any(item.name in guide["items"] for guide in champion.guides)
    if pressure:
        return "血量紧张，适合马上合出来稳血"
    if champion.role == FRONTLINE and item.tags & {"armor", "resist", "health"}:
        return "前排装，马上合就能多扛几轮"
    if in_guides and champion.role != FRONTLINE:
        return "是这名弈子的攻略常见装，可以留给最终主 C"
    return "收益一般，可以先留散件看后续"


def craft(ctx: Context, facts: dict) -> dict:
    """List what the reported components can make, who each fits, and an order that spends each piece once."""
    inventory, components = inventory_of(ctx, facts)
    champions, unmatched = ctx.profiles(facts)
    if not components:
        return {"status": "needs_components", "question": "你手里现在有哪些散件？"}
    pressure = health_pressure(facts)
    crit = crit_source(ctx, facts)
    utility = board_utility(ctx, champions)
    recipes = [item for item in ctx.items.values() if item.kind == NORMAL and item.supported and len(item.recipe) == 2]

    def best_holder(item: Item, budget: Counter, worn_now: dict[int, list[str]]) -> tuple[int, Champion, dict] | None:
        if not any(budget[part] for part in item.recipe):
            return None
        best = None
        for index, champion in enumerate(champions):
            if not champion.complete and worn_now[index] != champion.worn:
                continue
            score, option = ctx.score(champion, item, worn_now[index], Counter(), budget, utility, crit)
            if not option["wearable"] or option["availability"] != "craft":
                continue
            order = (score, not option.get("preview_required"), champion.location == "board",
                     -len(option["components_used"]), champion.stars or 0)
            if best is None or order > best[0]:
                best = (order, index, champion, option, score)
        return None if best is None else (best[4], best[2], best[3] | {"_index": best[1]})

    def craft_step(item: Item, score: int, champion: Champion, option: dict) -> dict:
        step = {key: option[key] for key in (
            "item", "champion", "form", "location", "recipe", "components_used", "equipped_component",
            "preview_required", "free_slots", "slots_needed",
        ) if key in option}
        step["fit"] = rating(score)
        timing = craft_timing(champion, item, pressure)
        if option.get("preview_required"):
            timing = "先核对合成预览，确认成装再放下"
        if part := option.get("equipped_component"):
            timing = f"{champion.name}已有{part}，{timing}"
        step["timing"] = timing
        return step

    worn_start = {index: list(champion.worn) for index, champion in enumerate(champions)}
    craftable, one_away, uses = [], [], {}
    for item in recipes:
        need = Counter(item.recipe) - components
        held = [part for part in dict.fromkeys(item.recipe) if components[part]]
        for part in held:
            uses.setdefault(part, []).append(item.name)
        holder = best_holder(item, components, worn_start)
        if not need or holder:
            entry = {"item": item.name, "recipe": item.recipe, "stats": item.stats}
            if holder:
                score, champion, option = holder
                entry.update(craft_step(item, score, champion, option))
                entry.update(fit_grade=grade(entry["fit"]), reasons=option["reasons"][:3])
            craftable.append(entry)
        elif need.total() == 1 and held:
            one_away.append({"item": item.name, "have": held, "missing": next(iter(need))})
    craftable.sort(key=lambda entry: entry.get("fit", -1), reverse=True)

    plan, budget = [], components.copy()
    worn_now = {index: list(worn) for index, worn in worn_start.items()}
    for _ in range(4):
        best = None
        for item in recipes:
            if (holder := best_holder(item, budget, worn_now)) and holder[0] >= 3:
                if best is None or holder[0] > best[0][0]:
                    best = (holder, item)
        if best is None:
            break
        (score, champion, option), item = best
        apply_craft(option, worn_now[option["_index"]], budget, ctx.name_key)
        plan.append(craft_step(item, score, champion, option))
        if option.get("preview_required"):
            break
    left = sorted((+budget).elements())
    contested = {part: names for part, names in uses.items() if len(names) > 1}
    result = {
        "status": "ok",
        "components": sorted(components.elements()),
        "ready_items": sorted(inventory.elements()),
        "craftable": craftable[:LIST_LIMIT],
        "one_away": sorted(one_away, key=lambda entry: entry["item"])[:LIST_LIMIT],
        "plan": plan,
        "leftover_components": left,
        "contested_components": {part: names[:6] for part, names in contested.items()},
        "health_pressure": pressure,
    }
    if not champions:
        result["note"] = "还不知道场上有哪些弈子，合给谁要等你报一下阵容。"
    if unmatched:
        result["unmatched_champions"] = unmatched
    if plan:
        first = plan[0]
        if first.get("equipped_component"):
            result["next"] = worn_component_move(first) + "。"
        else:
            move = f"先用{'和'.join(first['components_used'])}合{first['item']}给{first['champion']}。"
            if first["free_slots"] is None:
                move = f"如果{first['champion']}还有至少{first['slots_needed']}个空装备格，" + move
            result["next"] = move
    elif craftable:
        result["next"] = "手里的散件能合，但没有特别适合当前弈子的，可以先留着。"
    else:
        result["next"] = "手里的散件还凑不出完整的成装。"
    return result


# ---------------------------------------------------------------- current loadout


def loadout(ctx: Context, facts: dict) -> dict:
    """Score each worn item for its holder and point out better holders on the board."""
    champions, unmatched = ctx.profiles(facts)
    crit = crit_source(ctx, facts)
    rows, swaps = [], []
    for champion in champions:
        worn = [(name, item) for name in champion.worn if (item := ctx.item(name))]
        gear = [(name, item) for name, item in worn if item.kind != BASIC and not normalize(item.name).endswith("纹章")]
        if not gear:
            continue
        utility = board_utility(ctx, champions, skip=champion)
        scored = []
        for name, item in gear:
            others = [other for other_name, other in worn if other_name != name]
            score, reasons, guides = equipment_fit(champion, item, others, utility, crit, mana_items=ctx.mana_items)
            value = rating(score)
            scored.append({"item": item.name, "fit": value, "fit_grade": grade(value), "reasons": reasons[:3]})
            if value < 50:
                better = None
                for other in champions:
                    if other is champion or other.location != "board":
                        continue
                    other_score, option = ctx.score(other, item, list(other.worn), Counter({item.name: 1}), Counter(),
                                                    board_utility(ctx, champions, skip=other), crit)
                    if option["wearable"] and other_score > score + 2 and (better is None or other_score > better[0]):
                        better = (other_score, other)
                if better:
                    swaps.append({
                        "item": item.name, "from": champion.name, "to": better[1].name,
                        "fit_now": value, "fit_after": rating(better[0]),
                        "note": "成装一般拆不下来，下回合有同款或用拆卸器时再考虑。",
                    })
        overall = round(sum(entry["fit"] for entry in scored) / len(scored))
        missing = []
        if champion.guides:
            guide = max(champion.guides, key=lambda guide: len(guide["items"]))
            have = {ctx.name_key(name) for name, _ in worn}
            missing = [name for name in guide["items"] if ctx.name_key(name) not in have][:3]
        rows.append({
            "champion": champion.name, "form": champion.form, "role": champion.role, "location": champion.location,
            "fit": overall, "fit_grade": grade(overall), "items": scored,
            "free_slots": 3 - occupied_slots(champion.worn, ctx.names, ctx.name_key) if champion.complete else None,
            "guide_items_missing": missing,
        })
    if not rows:
        return {"status": "needs_equipment", "question": "哪些弈子身上已经有装备了？报一下弈子和装备就能打分。"}
    rows.sort(key=lambda row: row["fit"])
    result = {"status": "ok", "champions": rows, "swaps": swaps[:4], "basis": SCORE_BASIS}
    if unmatched:
        result["unmatched_champions"] = unmatched
    worst = rows[0]
    result["next"] = (
        f"{worst['champion']}的装备适配度只有 {worst['fit']}，后面补装时优先照顾。" if worst["fit"] < 50
        else "现有装备整体搭配合理。"
    )
    return result


# ---------------------------------------------------------------- strength scores


def lineup_item_counts(ctx: Context) -> tuple[Counter, Counter]:
    total, carries = Counter(), Counter()
    for guides in ctx.guides.values():
        for guide in guides:
            total.update(guide["items"])
            if guide["role"] == "carry":
                carries.update(guide["items"])
    return total, carries


def item_strength(ctx: Context, facts: dict, request: dict) -> dict:
    total, carries = lineup_item_counts(ctx)
    top = max(total.values(), default=0)
    champion = None
    if request.get("champion"):
        champion = ctx.profile({"name": request["champion"]}, "reference")
        if champion is None:
            return {"status": "clarify", "question": f"能确认一下「{request['champion']}」的全名和形态吗？"}
    crit = crit_source(ctx, facts)
    if request.get("names"):
        pool = [item for name in request["names"] if (item := ctx.item(name))]
        unmatched = [name for name in request["names"] if not ctx.item(name)]
    else:
        pool = sorted(
            (item for item in ctx.items.values() if item.kind == NORMAL and item.supported),
            key=lambda item: total[item.name], reverse=True,
        )[:20]
        unmatched = []
    entries = []
    for item in pool:
        popularity = round(100 * total[item.name] / top) if top else None
        entry = {
            "item": item.name, "kind": item.kind, "popularity": popularity,
            "guide_uses": total[item.name], "carry_uses": carries[item.name],
        }
        if champion:
            score, reasons, _ = equipment_fit(champion, item, [], set(), crit, mana_items=ctx.mana_items)
            entry |= {"fit": rating(score), "fit_grade": grade(rating(score)), "reasons": reasons[:3]}
        parts = [value for value in (popularity, entry.get("fit")) if value is not None]
        entry["score"] = round(sum(parts) / len(parts)) if parts else None
        entries.append(entry)
    entries.sort(key=lambda entry: entry["score"] if entry["score"] is not None else -1, reverse=True)
    result = {
        "status": "ok" if entries else "not_found", "kind": "equipment", "entries": entries,
        "basis": SCORE_BASIS, "lineup_guides_counted": bool(top),
    }
    if champion:
        result["champion"] = champion.name
    if unmatched:
        result["unmatched"] = unmatched
    if not top:
        result["note"] = "这次没读到官网阵容攻略，强度只按技能适配估算。"
    return result
