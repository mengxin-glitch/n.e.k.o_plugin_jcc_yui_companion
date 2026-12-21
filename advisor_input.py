"""Tactics tool arguments and the per-topic facts and catalogue tables each query needs."""

from __future__ import annotations

from .knowledge import clean, normalize
from .synergies import MEMBER_SCHEMA, clean_members

TOPICS = ("library", "craft", "loadout", "strength", "augments", "matchup", "emblems", "needs", "carousel", "stars")
MATCH_FACT_TOPICS = frozenset(("craft", "loadout", "strength", "augments", "matchup", "emblems", "needs", "carousel"))
LIBRARY_CATEGORIES = ("hero", "trait", "equipment", "augment")
STRENGTH_KINDS = ("equipment", "augment")
OPPONENT_LIMIT = 12
# Each advice topic reads only part of the confirmed match facts. An analysis is therefore keyed on
# the facts its own topic reads: reporting health must not void the opponent analysis, and a spare
# component must not void the worn-equipment rating.
TOPIC_FACTS = {
    "library": (),
    "stars": (),
    # A fixed item ranking only weighs the recorded augment picks that carry skill crit.
    "strength": ("augment_picks",),
    # The worn-equipment rating reads the board and the picks; the spare item pool plays no part.
    "loadout": ("board", "bench", "augment_picks"),
    "craft": ("board", "bench", "items", "components", "augment_picks", "round", "health"),
    "matchup": ("board", "bench", "items", "components", "augment_picks", "targets"),
    # Emblems read the confirmed board and its trait analysis. The bench, the board-complete flag and
    # the slot/level facts only feed synergy options the advisor never shows.
    "emblems": ("board", "items", "components", "trait_targets"),
    "needs": ("board", "components", "round", "health", "trait_targets"),
    "carousel": (
        "board", "bench", "items", "components", "augment_picks", "targets", "trait_targets", "round", "health",
    ),
    # Pairing compares the picks with the active traits and with the official lineup guides.
    "augments": (
        "board", "bench", "units", "items", "components", "targets", "augment_picks", "trait_targets",
    ),
}
# Kind "augment" also weighs the picks against health, the round and the active traits.
AUGMENT_STRENGTH_FACTS = (
    "board", "augment_picks", "trait_targets", "round", "health", "last_loss_damage", "augment_need",
)
# Every fact any topic reads; kept for callers that only need the union.
ADVICE_FACTS = tuple(dict.fromkeys(
    [*AUGMENT_STRENGTH_FACTS, *(key for keys in TOPIC_FACTS.values() for key in keys)]
))


def topic_facts(request: dict) -> tuple[str, ...]:
    """The confirmed match facts this particular request reads."""
    topic = request.get("topic", "")
    if topic == "strength" and request.get("kind") == "augment":
        return AUGMENT_STRENGTH_FACTS
    return TOPIC_FACTS.get(topic, ())


def advice_facts(facts: dict, keys: tuple[str, ...] | None = None) -> dict:
    """Keep only the confirmed facts this analysis reads, so an unrelated change does not void it."""
    keys = ADVICE_FACTS if keys is None else keys
    return {key: facts[key] for key in keys if facts.get(key) not in (None, (), [], "")}


TOPIC_TABLES = {
    "library": {
        "hero": ("herourl", "raceurl", "joburl"),
        "trait": ("raceurl", "joburl", "traiturl"),
        "equipment": ("equipurl",),
        "augment": ("hexurl",),
    },
    "craft": ("herourl", "equipurl", "raceurl", "joburl", "lineup"),
    "loadout": ("herourl", "equipurl", "raceurl", "joburl", "lineup"),
    "strength": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "hexurl"),
    "augments": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "hexurl", "traiturl"),
    "matchup": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "traiturl"),
    "emblems": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "traiturl"),
    "needs": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "traiturl"),
    "carousel": ("herourl", "equipurl", "raceurl", "joburl", "lineup", "traiturl"),
    "stars": ("herourl", "raceurl", "joburl"),
}
REQUIRED_TABLES = {
    "craft": ("herourl", "equipurl"),
    "loadout": ("herourl", "equipurl"),
    "strength": ("equipurl",),
    "augments": ("hexurl",),
    "matchup": ("herourl", "equipurl", "raceurl", "joburl"),
    "emblems": ("herourl", "equipurl", "raceurl", "joburl"),
    "needs": ("herourl", "equipurl", "raceurl", "joburl"),
    "carousel": ("herourl", "equipurl", "raceurl", "joburl"),
    "stars": ("herourl",),
}

OPPONENT_SCHEMA = {
    "type": "array",
    "maxItems": OPPONENT_LIMIT,
    "items": {
        **MEMBER_SCHEMA,
        "properties": {key: MEMBER_SCHEMA["properties"][key] for key in ("name", "stars", "form", "equipment")},
    },
    "description": "matchup 用。已确认属于这名对手的棋子，可带星级和已穿装备。看不清的不要猜。",
}
TOOL_PARAMETERS = {
    "type": "object",
    "properties": {
        "topic": {
            "type": "string",
            "enum": list(TOPICS),
            "description": (
                "library 浏览某类资料的完整清单。craft 按手里散件列出能合什么、合给谁、先合哪件。"
                "loadout 给已穿装备打适配分并指出可换的。strength 给装备或强化打强度分。"
                "augments 看已选强化和候选的搭配。matchup 分析对手阵容并给针对装备。"
                "emblems 看补哪个纹章能开下一档羁绊、该给谁。needs 看阵容当前缺什么。"
                "carousel 按阵容推算选秀该抢哪个弈子和装备。stars 查弈子一到四星的数值，champion 填弈子名。"
            ),
        },
        "category": {
            "type": "string", "enum": list(LIBRARY_CATEGORIES),
            "description": "library 用：hero 弈子、trait 羁绊、equipment 装备、augment 强化。",
        },
        "cost": {"type": "integer", "minimum": 1, "maximum": 10, "description": "library 查弈子时可按费用筛选。"},
        "kind": {
            "type": "string", "enum": list(STRENGTH_KINDS),
            "description": "strength 用：equipment 装备，augment 强化。",
        },
        "names": {
            "type": "array", "items": {"type": "string", "maxLength": 60}, "maxItems": 6,
            "description": "strength 或 augments 要比较的装备或强化名称。augments 填当前三选一的候选。",
        },
        "champion": {
            "type": "string", "maxLength": 36,
            "description": "strength 查装备时按这名弈子的技能算适配分；stars 填要查星级数值的弈子。",
        },
        "opponent": OPPONENT_SCHEMA,
        "carousel": {
            "type": "array", "maxItems": 10,
            "items": {
                "type": "object",
                "properties": {
                    "champion": {"type": "string", "maxLength": 36},
                    "item": {"type": "string", "maxLength": 36},
                },
                "additionalProperties": False,
            },
            "description": "carousel 用。选秀转盘上看清的弈子和它带的装备，每格一项。没看清时省略，只给优先拿什么散件。",
        },
        "use_match": {
            "type": "boolean",
            "description": "默认 true，沿用本局已确认的阵容、装备和散件。独立假设时填 false。",
        },
    },
    "required": ["topic"],
    "additionalProperties": False,
}


def clean_request(raw: object) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    request: dict = {"topic": raw.get("topic") if raw.get("topic") in TOPICS else ""}
    if raw.get("category") in LIBRARY_CATEGORIES:
        request["category"] = raw["category"]
    if type(raw.get("cost")) is int and 1 <= raw["cost"] <= 10:
        request["cost"] = raw["cost"]
    if raw.get("kind") in STRENGTH_KINDS:
        request["kind"] = raw["kind"]
    if isinstance(raw.get("names"), list):
        names = [clean(name)[:60] for name in raw["names"][:6] if isinstance(name, str) and normalize(name)]
        if names:
            request["names"] = list(dict.fromkeys(names))
    if isinstance(raw.get("champion"), str) and normalize(champion := clean(raw["champion"])[:36]):
        request["champion"] = champion
    if isinstance(raw.get("carousel"), list):
        slots = []
        for slot in raw["carousel"][:10]:
            if not isinstance(slot, dict):
                continue
            entry = {key: clean(slot[key])[:36] for key in ("champion", "item")
                     if isinstance(slot.get(key), str) and normalize(slot[key])}
            if entry:
                slots.append(entry)
        if slots:
            request["carousel"] = slots
    if isinstance(raw.get("opponent"), list):
        request["opponent"] = list(clean_members(raw["opponent"], OPPONENT_LIMIT))
    return request


def tables_for(request: dict) -> tuple[str, ...]:
    topic = request["topic"]
    if topic == "library":
        return TOPIC_TABLES["library"][request.get("category", "equipment")]
    return TOPIC_TABLES[topic]


def required_tables(request: dict) -> tuple[str, ...]:
    if request["topic"] == "library":
        return tuple(table for table in tables_for(request) if table != "traiturl")
    return REQUIRED_TABLES[request["topic"]]
