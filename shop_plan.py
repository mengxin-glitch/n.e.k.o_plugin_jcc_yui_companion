"""Plan one purchase sequence against the same shop, gold balance and bench."""

from __future__ import annotations

from collections import defaultdict

from .catalogue_entries import NameKey, canonical_name, champion_name_and_form, normalize, reported_champion
from .pool import catalogue_roster
from .shop import clean_shop, completing_offers, price_offers, shop_floor, unique_shop_prices
from .turn_advice import pace_advice


def _key(member: dict, name_key: NameKey) -> tuple[str, str]:
    identity = reported_champion(member["name"], member.get("form", ""))
    if not identity:
        return "", ""
    name, form = identity
    return name_key(name), normalize(form)


def _label_key(identity: tuple[str, str]) -> str:
    name, form = identity
    return form + name


def lineup_holdings(lineup: dict, facts: dict, name_key: NameKey = canonical_name) -> dict:
    """Keep unseen guides separate from the player's actual units and reports."""
    locations = defaultdict(set)
    by_label = defaultdict(list)
    for area in ("board", "bench"):
        for member in facts.get(area, ()):
            name, form = _key(member, name_key)
            by_label[form + name].append(member.get("stars"))
            locations[name].add(area)
            if form:
                locations[form + name].add(area)
    for label in (*facts.get("units", ()), *facts.get("pairs", ())):
        locations[_label_key(_key({"name": label}, name_key))].add("reported")
    chase = facts.get("chase", {})
    if chase.get("own") and chase.get("champion"):
        locations[name_key(chase["champion"])].add("reported")
    summary = {"name": lineup.get("name", ""), "board": [], "bench": [], "reported": [], "pending": []}
    summary["has_records"] = bool(locations)
    summary["gaps"] = []
    for label in lineup.get("units", ()):
        seen = locations.get(name_key(label), set())
        if not seen:
            summary["pending"].append(label)
        elif seen == {"reported"}:
            summary["reported"].append(label)
        else:
            for area in ("board", "bench"):
                if area in seen:
                    summary[area].append(label)
    pairs = set(map(name_key, facts.get("pairs", ())))
    for label in lineup.get("units", ()):
        key = name_key(label)
        stars = by_label[key]
        if key == name_key(chase.get("champion", "")) and chase.get("own") is not None and chase.get("target_stars"):
            target = chase["target_stars"]
            gap = 3 ** (target - 1) - chase["own"]
        elif key in pairs and all(star in (None, 1) for star in stars):
            target, gap = 2, 1
        elif stars and all(star in (1, 2) for star in stars):
            target = 3 if 2 in stars else 2
            gap = 3 ** (target - 1) - sum(3 ** (star - 1) for star in stars)
        else:
            continue
        if gap > 0:
            summary["gaps"].append({"name": label, "stars": target, "count": gap})
    return summary


def _candidates(facts: dict, target: dict, heroes: dict, name_key: NameKey, pending: list[str]) -> list[dict]:
    cards = defaultdict(list)
    for index, card in enumerate(clean_shop(facts["shop"])):
        cards[_key(card, name_key)].append((index, card))
    roster = catalogue_roster(heroes)
    forms = defaultdict(list)
    for row in roster.values():
        name, form = champion_name_and_form(row["name"])
        forms[name_key(name)].append(normalize(form))
    prices = unique_shop_prices(roster, {name for name, _ in cards}, name_key)
    upgrades = defaultdict(list)
    for offer in price_offers(completing_offers(facts, name_key=name_key), prices, name_key=name_key):
        upgrades[_key(offer, name_key)].append(offer)
    board = {_key(unit, name_key) for unit in facts.get("board", ())}
    members = defaultdict(list)
    for area in ("board", "bench"):
        for unit in facts.get(area, ()):
            members[_key(unit, name_key)].append(unit.get("stars"))
    missing = set(map(name_key, pending))
    lineup = set(map(name_key, target.get("units", ())))
    carries = {_label_key((name_key(unit["hero"]), normalize(unit.get("form", ""))))
               for unit in target.get("carries", ()) if unit.get("hero")}
    carries.update(map(name_key, facts.get("targets", ())))
    rows = []
    chase = facts.get("chase", {})
    for identity, group in cards.items():
        name, form = identity
        label = _label_key(identity)
        card = group[0][1]
        row = {"name": card["name"], "form": card.get("form", ""), "available": len(group),
               "slots": [[index, offer.get("cost")] for index, offer in group],
               "on_board": identity in board, "carry": label in carries, "target": label in lineup}
        rows.append(row)
        if roster and name not in forms:
            row["reason"] = "unverified"
            continue
        if (not form and (len(forms[name]) > 1 or any(other == name and variant for other, variant in members))
                or form and forms[name] and form not in forms[name] and all(forms[name])):
            row["reason"] = "form"
            continue
        # A pair and a tracked three-star chase can both describe the very same cards.
        # Reserve the group once, preferring the highest fully priced completion.
        options = upgrades[identity]
        held = members[identity]
        if name == name_key(chase.get("champion", "")) and not form and chase.get("own") is not None:
            total = chase["own"]
            if total >= 9 or (chase.get("target_stars") == 2 and total >= 3):
                row["reason"] = "held"
                continue
            # After a purchase the separately recorded board can lag behind a new total.
            options = [option for option in options if option["stars"] == 3 or total % 3 + option["need"] == 3]
            if total != 1:
                held = []
        if options:
            best = max(options, key=lambda o: (bool(o["confirmed_prices"]), o["stars"]))
            row.update(count=best["need"], stars=best["stars"])
        elif held == [1] and len(group) >= 2 and (form or name in prices):
            row.update(count=2, stars=2)
        elif label in missing:
            row.update(count=1, stars=1)
        else:
            row["reason"] = "held" if held or label in lineup else "other"
            continue
        priced_slots = sorted((price, slot) for slot, price in row["slots"] if price is not None)
        if len(priced_slots) < row["count"]:
            row["reason"] = "price"
            continue
        cheapest = priced_slots[:row["count"]]
        row["buy_slots"] = [slot for _, slot in cheapest]
        row["prices"] = [price for price, _ in cheapest]
        row["cost"] = sum(row["prices"])
    return rows


def purchase_plan(facts: dict, target: dict | None, heroes: dict, name_key: NameKey = canonical_name,
                  *, progress: dict | None = None, stabilize: bool = False) -> dict | None:
    if not facts.get("shop") or facts.get("health") == 0:
        return None
    if target and progress is None:
        progress = lineup_holdings(target, facts, name_key)
    rows = _candidates(facts, target or {}, heroes, name_key, progress["pending"] if progress else [])
    pace = pace_advice(facts, "auto")
    upgrades = [row for row in rows if row.get("stars", 0) >= 2 and "cost" in row]
    floor = shop_floor(facts, pace, upgrades)
    balance = facts.get("gold")
    slots = facts.get("bench_slots")
    buys, deferred = [], []
    spaces = 0

    def rank(row):
        return (row.get("stars", 0) < 2, not row["on_board"], -row.get("stars", 0), not row["carry"],
                not row["target"], row.get("cost", 0))

    for row in sorted(rows, key=rank):
        if "reason" in row:
            deferred.append(row)
            continue
        # Count only the slots needed before an immediate merge. Never assume it frees a bench slot.
        required = row["count"] - int(row["stars"] > 1)
        if balance is None:
            row["reason"] = "gold"
        elif row["stars"] == 1 and (stabilize or pace["priority"] == "survive"):
            row["reason"] = "pressure"
        elif row["cost"] > max(0, balance - floor):
            row["reason"] = "budget"
        elif slots is not None and spaces + required > slots:
            row["reason"] = "space"
        else:
            spaces += required
            balance -= row["cost"]
            buys.append({**row, "remaining": balance})
            continue
        deferred.append(row)
    for row in deferred:
        if row["reason"] == "budget":
            row["short"] = floor + row["cost"] - balance
    return {
        "buys": buys, "deferred": deferred, "gold": facts.get("gold"), "floor": floor,
        "spend": sum(row["cost"] for row in buys), "remaining": balance,
        "check_slots": spaces if slots is None else 0,
    }
