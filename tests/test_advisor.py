import asyncio
import time
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion.advisor import (
    TOPIC_FACTS,
    TOPICS,
    advice_facts,
    advise,
    clean_request,
    topic_facts,
)
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.equipment import analyze as plan_equipment
from plugin.plugins.jcc_yui_companion.equipment_rules import BASIC, NORMAL
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactical_dialogue import analysis_decision
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel

# 19.19.1 rules list 蓝霸符 as a mana item, which the loadout check relies on.
SEASON = Season("测试赛季", "19", "S20", "19.19.1", "", {
    key: f"https://example.invalid/{key}"
    for key in ("herourl", "equipurl", "raceurl", "joburl", "hexurl", "traiturl", "lineup")
})


def hero(name, price, species, attack_range, max_mana, skill):
    return {
        "name": name, "price": price, "heroType": 0, "showHeroTag": 1, "species": species,
        "attackRange": attack_range, "maxMP": max_mana, "skillName": name + "技能", "skillDesc": skill,
    }


DATA = {
    "herourl": {
        "101": hero("坦克甲", 1, "1", "1", "50", "获得300点护盾，并对附近敌人造成魔法伤害。"),
        "102": hero("射手乙", 2, "1", "4", "0", "被动：每第三次攻击造成（【物理加成】）物理伤害。"),
        "103": hero("法师丙", 3, "2", "4", "40", "造成（【法术加成】）魔法伤害。"),
        "104": hero("治疗丁", 2, "2", "4", "60", "治疗友军，回复200点生命值，并造成（【物理加成】）物理伤害。"),
        "201": {"name": "坦克甲", "initHP": "1080", "maxMP": "50", "skillDesc": "获得500点护盾。"},
    },
    "raceurl": {
        "1": {"name": "测试羁绊", "numList": "2|3", "desc2": "(2)效果二(3)效果三"},
        "2": {"name": "另一羁绊", "numList": "2|4", "desc2": "(2)乙二(4)乙四"},
    },
    "joburl": {},
    "equipurl": {
        "10": {"name": "腰带", "type": BASIC, "basicDesc": "生命上限"},
        "11": {"name": "锁子甲", "type": BASIC, "basicDesc": "护甲"},
        "12": {"name": "斗篷", "type": BASIC, "basicDesc": "魔法抗性"},
        "13": {"name": "女神之泪", "type": BASIC, "basicDesc": "法力回复"},
        "20": {"name": "坚盾甲", "type": NORMAL, "basicDesc": "护甲、生命上限", "synthesis1": 10, "synthesis2": 11},
        "21": {"name": "魔抗衣", "type": NORMAL, "basicDesc": "魔法抗性、生命上限", "synthesis1": 10, "synthesis2": 12},
        "22": {"name": "蓝霸符", "type": NORMAL, "basicDesc": "法力回复", "synthesis1": 13, "synthesis2": 13},
        "23": {"name": "重伤刀", "type": NORMAL, "basicDesc": "物理加成", "desc": "攻击使目标受到重伤效果。",
               "synthesis1": 11, "synthesis2": 13},
        "30": {"name": "测试纹章", "type": "纹章装备", "fetterID": "1", "synthesis1": 12, "synthesis2": 13},
    },
    "hexurl": {
        "1": {"name": "小金库", "level": 1, "desc": "立即获得10金币。"},
        "2": {"name": "经验书", "level": 1, "desc": "立即获得8点经验。"},
        "3": {"name": "铁壁", "level": 2, "desc": "你的弈子们获得20护甲和魔法抗性。"},
        "4": {"name": "暴击术", "level": 2, "desc": "你的弈子们获得【技能暴击】和10%暴击几率。"},
    },
    "lineup": {
        "5001": {"detail": {"line_name": "测试阵容", "hero_location": [
            {"hero_id": "102", "equipment_id": "23", "is_carry_hero": True},
        ]}},
    },
}


def run(facts, **request):
    return advise(SEASON, DATA, facts, clean_request(request))


def test_craft_lists_options_and_spends_a_shared_component_once():
    facts = {
        "round": "3-2", "health": 70, "components": ["腰带", "锁子甲", "斗篷"],
        "board": [
            {"name": "坦克甲", "equipment": [], "equipment_complete": True},
            {"name": "射手乙", "equipment": [], "equipment_complete": True},
        ],
    }
    result = run(facts, topic="craft")

    assert {entry["item"] for entry in result["craftable"]} == {"坚盾甲", "魔抗衣"}
    assert len(result["plan"]) == 1
    assert result["plan"][0]["champion"] == "坦克甲"
    assert "前排装" in result["plan"][0]["timing"]
    assert len(result["leftover_components"]) == 1
    assert set(result["contested_components"]["腰带"]) == {"坚盾甲", "魔抗衣"}
    assert {"item": "重伤刀", "have": ["锁子甲"], "missing": "女神之泪"} in result["one_away"]


def test_craft_asks_for_components_first():
    assert run({"board": [{"name": "坦克甲"}]}, topic="craft")["status"] == "needs_components"


@pytest.mark.parametrize(("holder", "worn", "loose", "item"), [
    ("坦克甲", "腰带", "锁子甲", "坚盾甲"),
    ("法师丙", "女神之泪", "女神之泪", "蓝霸符"),
])
def test_craft_uses_the_holders_component_like_the_equipment_coach(holder, worn, loose, item):
    facts = {
        "board": [{"name": holder, "equipment": [worn], "equipment_complete": True}],
        "components": [loose],
    }
    direct, _ = plan_equipment(SEASON, DATA, facts, {"champion": holder})
    result = run(facts, topic="craft")
    assert direct["actions"][0]["item"] == item
    assert len(result["plan"]) == 1
    step = result["plan"][0]
    assert step["champion"] == holder and step["item"] == item
    assert step["equipped_component"] == worn and step["components_used"] == [loose]
    assert not result["leftover_components"]
    assert item not in {row["item"] for row in result["one_away"]}
    assert "已有" in result["next"] and holder in result["next"]


@pytest.mark.parametrize("spare_belt", [False, True])
def test_craft_spends_each_worn_component_once_and_keeps_loose_copies(spare_belt):
    facts = {
        "board": [{"name": "坦克甲", "equipment": ["腰带"], "equipment_complete": True}],
        "components": ["锁子甲", "斗篷"] + (["腰带"] if spare_belt else []),
    }
    result = run(facts, topic="craft")
    assert {row["item"] for row in result["craftable"]} == {"坚盾甲", "魔抗衣"}
    assert len(result["plan"]) == (2 if spare_belt else 1)
    assert sum(row.get("equipped_component") == "腰带" for row in result["plan"]) == 1
    used = [part for step in result["plan"] for part in step["components_used"]]
    assert sorted(used + result["leftover_components"]) == sorted(facts["components"])
    assert facts["board"][0]["equipment"] == ["腰带"]


def test_craft_never_lends_a_worn_component_to_a_better_holder():
    result = run({
        "board": [
            {"name": "射手乙", "equipment": ["腰带"], "equipment_complete": True},
            {"name": "坦克甲", "equipment": [], "equipment_complete": True},
        ],
        "components": ["锁子甲"],
    }, topic="craft")
    assert result["craftable"][0]["champion"] == "射手乙"
    assert not result["plan"] and result["leftover_components"] == ["锁子甲"]


def test_craft_does_not_assume_multiple_free_slots_on_an_incomplete_board():
    facts = {"board": [{"name": "坦克甲"}], "components": ["腰带", "锁子甲", "腰带", "斗篷"]}
    result = run(facts, topic="craft")
    assert len(result["plan"]) == 1 and len(result["leftover_components"]) == 2
    assert "空装备格" in result["next"]
    without_board = run({"components": facts["components"]}, topic="craft")
    assert len(without_board["craftable"]) == 2 and not without_board["plan"]


@pytest.mark.parametrize("full", [False, True])
def test_craft_preview_is_preserved_in_both_panel_and_chat(full):
    session, references, panel = make_panel()
    references.catalogue.tables = AsyncMock(return_value=(SEASON, DATA, {"status": "ok"}))
    worn = ("腰带", "坚盾甲", "魔抗衣") if full else ("腰带",)
    session.match.update({
        "board": ({"name": "坦克甲", "equipment": worn, "equipment_complete": full},),
        "components": ("锁子甲", "斗篷"),
    }, "player", time.monotonic())

    async def check():
        assert (await panel.analyze({"topic": "craft"}))["status"] == "ok"
        for answer in (panel.state()["analysis"]["craft"], await references.advise(topic="craft")):
            assert len(answer["plan"]) == 1 and answer["plan"][0]["preview_required"]
            assert "预览" in answer["next"] and "坦克甲" in answer["next"]
            assert len(answer["leftover_components"]) == 1
            alternative = analysis_decision("craft", answer).alternative
            assert "预览" in alternative and "已有腰带" in alternative and "空格" not in alternative

    asyncio.run(check())


def test_loadout_scores_a_misfit_and_points_to_a_better_holder():
    facts = {"board": [
        {"name": "射手乙", "equipment": ["蓝霸符"], "equipment_complete": True},
        {"name": "坦克甲", "equipment": [], "equipment_complete": True},
    ]}
    result = run(facts, topic="loadout")

    row = result["champions"][0]
    assert row["champion"] == "射手乙"
    assert row["items"][0]["fit"] < 40
    assert row["fit_grade"] == "不太合适"
    assert result["swaps"][0]["to"] == "坦克甲"
    assert "不是对局胜率" in result["basis"]


def test_item_strength_combines_guide_use_and_champion_fit():
    result = run({}, topic="strength", kind="equipment", champion="射手乙")

    best = result["entries"][0]
    assert best["item"] == "重伤刀"
    assert (best["popularity"], best["carry_uses"]) == (100, 1)
    blue = next(entry for entry in result["entries"] if entry["item"] == "蓝霸符")
    assert blue["fit"] < best["fit"]


def test_augment_pairing_flags_an_economy_heavy_start():
    facts = {"augment_picks": ("小金库", "经验书")}
    result = run(facts, topic="augments", names=["铁壁", "暴击术"])

    assert "经济" in result["notes"][0]
    assert result["candidates"][0]["pairs_well"]
    assert {pick["name"] for pick in result["picked"]} == {"小金库", "经验书"}


def test_matchup_reads_damage_type_sustain_and_contested_units():
    facts = {
        "components": ["腰带", "锁子甲"],
        "board": [
            {"name": "射手乙", "equipment": [], "equipment_complete": True},
            {"name": "坦克甲", "equipment": [], "equipment_complete": True},
        ],
    }
    opponent = [{"name": "射手乙", "stars": 2, "equipment": ["重伤刀"]}, {"name": "治疗丁"}]
    result = run(facts, topic="matchup", opponent=opponent)

    armor = result["counter_items"][0]
    assert armor["need"] == "armor"
    assert armor["items"][0] == {
        "item": "坚盾甲", "ready": False, "craftable_now": True, "recipe": ["腰带", "锁子甲"],
        "champion": "坦克甲", "fit": armor["items"][0]["fit"],
    }
    assert any(entry["need"] == "重伤" for entry in result["counter_items"])
    assert result["contested"] == ["射手乙"]
    assert result["threats"][0]["champion"] == "射手乙"


def test_matchup_does_not_recommend_antiheal_for_shields_alone():
    result = run({}, topic="matchup", opponent=[{"name": "坦克甲"}])

    assert not any(entry["need"] == "重伤" for entry in result["counter_items"])


def test_matchup_reports_contested_units_even_without_counter_needs():
    data = {
        "herourl": {"101": hero("白板戊", 1, "1", "4", "0", "没有额外效果。")},
        "raceurl": {"1": {"name": "测试羁绊", "numList": "2|3", "desc2": "(2)效果二(3)效果三"}},
        "joburl": {},
        "equipurl": {},
        "lineup": {},
        "hexurl": {},
    }
    result = advise(
        SEASON, data,
        {"board": [{"name": "白板戊"}]},
        clean_request({"topic": "matchup", "opponent": [{"name": "白板戊"}]}),
    )

    # No damage type, no frontline stack and no sustain: there is nothing to counter.
    assert result["counter_items"] == []
    # The shared champion is still worth telling the player about.
    assert result["contested"] == ["白板戊"]


def test_matchup_needs_the_opponent_board():
    assert run({}, topic="matchup")["status"] == "needs_opponent"


def test_emblem_opens_the_next_tier_on_a_unit_without_the_trait():
    facts = {
        "components": ["斗篷", "女神之泪"],
        "board": [{"name": "坦克甲"}, {"name": "射手乙"}, {"name": "法师丙"}],
    }
    result = run(facts, topic="emblems")

    option = result["options"][0]
    assert (option["emblem"], option["trait"], option["to_tier"]) == ("测试纹章", "测试羁绊", 3)
    assert option["craftable_now"] is True
    assert [holder["champion"] for holder in option["holders"]] == ["法师丙"]


def test_emblem_requires_a_holder_who_can_add_a_new_trait_member():
    for worn in ({"equipment": ["测试纹章"]}, {"emblems": ["测试纹章"]}, {"emblems": ["测试"]}):
        board = [{"name": "坦克甲"}, {"name": "法师丙", **worn}]
        facts = {"board": board, "items": ["测试纹章"]}
        blocked = run(facts, topic="emblems")
        assert blocked["options"] == []
        assert "法师丙戴" not in blocked["next"]
        available = run({**facts, "board": [*board, {"name": "治疗丁"}]}, topic="emblems")
        assert [holder["champion"] for holder in available["options"][0]["holders"]] == ["治疗丁"]


def test_two_emblems_require_two_distinct_holders_and_enough_inventory():
    data = {**DATA, "raceurl": {**DATA["raceurl"], "1": {"name": "测试羁绊", "numList": "3"}}}
    facts = {"board": [{"name": "坦克甲"}, {"name": "法师丙"}, {"name": "法师丙"}], "items": ["测试纹章"]}
    request = {"topic": "emblems"}
    assert advise(SEASON, data, facts, request)["options"] == []

    facts["board"][-1] = {"name": "治疗丁"}
    partial = advise(SEASON, data, facts, request)["options"][0]
    assert partial["emblems_needed"] == 2
    assert not partial["ready"] and not partial["craftable_now"]
    facts["components"] = ["斗篷", "女神之泪"]
    sufficient = advise(SEASON, data, facts, request)
    assert sufficient["options"][0]["craftable_now"]
    assert "法师丙" in sufficient["next"] and "治疗丁" in sufficient["next"]
    facts["items"] = []
    assert not advise(SEASON, data, facts, request)["options"][0]["craftable_now"]


def test_library_lists_a_category_without_long_effects():
    heroes = run({}, topic="library", category="hero", cost=2)
    assert [entry["name"] for entry in heroes["entries"]] == ["射手乙", "治疗丁"]
    items = run({}, topic="library", category="equipment")
    assert items["entries"][0]["kind"] == BASIC
    assert items["total"] == len(DATA["equipurl"])


DATA["herourl"]["101"]["initHP"] = "600"
NEEDS_FACTS = {
    "components": ["锁子甲"],
    "board": [{"name": "坦克甲"}, {"name": "射手乙"}, {"name": "法师丙"}],
}


def test_needs_name_missing_frontline_items_carry_items_and_near_traits():
    result = run(NEEDS_FACTS, topic="needs")

    kinds = [need["need"] for need in result["needs"]]
    assert kinds[:2] == ["前排装", "主C装备"]
    assert "羁绊" in kinds
    assert result["main_carry"] == "射手乙"
    assert "女神之泪" in result["wanted_components"]


def test_carousel_separates_an_immediate_craft_from_a_new_trait_member():
    slots = [{"champion": "法师丙", "item": "女神之泪"}, {"champion": "治疗丁", "item": "锁子甲"}]
    result = run(NEEDS_FACTS, topic="carousel", carousel=slots)

    new_member, duplicate = result["slots"]
    assert new_member["champion"] == "治疗丁"
    assert "能把另一羁绊开到下一档" in new_member["reasons"]
    assert duplicate["champion"] == "法师丙"
    assert "拿到就能合重伤刀" in duplicate["reasons"]
    assert not any("下一档" in reason for reason in duplicate["reasons"])
    assert run(NEEDS_FACTS, topic="carousel")["wanted_components"]


def test_carousel_only_counts_new_fielded_names_towards_a_trait():
    facts = {"board": [{"name": "坦克甲", "stars": 2}], "bench": [{"name": "射手乙"}]}
    slots = [{"champion": "坦克甲"}, {"champion": "射手乙"}]
    result = run(facts, topic="carousel", carousel=slots)
    incoming, duplicate = result["slots"]
    assert incoming["champion"] == "射手乙"
    assert any("测试羁绊" in reason for reason in incoming["reasons"])
    assert all("测试羁绊" not in reason for reason in duplicate["reasons"])
    assert run({"board": facts["board"]}, topic="carousel", carousel=slots)["slots"][0]["champion"] == "射手乙"


def test_star_stats_read_each_published_star_row():
    result = run({}, topic="stars", champion="坦克甲")

    assert [(level["stars"], level["health"]) for level in result["levels"]] == [(1, "600"), (2, "1080")]
    assert run({}, topic="stars")["status"] == "clarify"


def make_panel():
    session = CompanionSession(Mock())
    references = ReferenceQueries(session)
    return session, references, TacticsPanel(session, references)


def test_panel_keeps_library_but_drops_match_advice_after_a_new_match():
    session, references, panel = make_panel()
    references.advice = AsyncMock(side_effect=lambda facts, request, include_revisions=False: {
        "status": "ok", "topic": request["topic"], "answer_guide": "不给面板", "table_revisions": {},
    })

    async def check():
        assert (await panel.analyze({"topic": "library", "category": "hero"}))["status"] == "ok"
        assert (await panel.analyze({"topic": "craft"}))["status"] == "ok"
        analysis = panel.state()["analysis"]
        assert set(analysis) == {"library", "craft"}
        assert "answer_guide" not in analysis["craft"]
        assert analysis["library"]["request"] == {"category": "hero"}
        with session.lock:
            session.reset_match()
        assert set(panel.state()["analysis"]) == {"library"}
        assert (await panel.analyze({"topic": "nope"}))["status"] == "invalid_topic"

    asyncio.run(check())


def test_panel_discards_analysis_when_match_facts_change_during_lookup():
    session, references, panel = make_panel()
    started = asyncio.Event()
    release = asyncio.Event()

    async def advice(facts, request, *, include_revisions=False):
        started.set()
        await release.wait()
        return {"status": "ok", "topic": request["topic"], "table_revisions": {}}

    references.advice = advice

    async def check():
        task = asyncio.create_task(panel.analyze({"topic": "craft"}))
        await started.wait()
        with session.lock:
            session.match.update({"components": ("锁子甲",)}, "player", time.monotonic())
        release.set()
        assert await task == {"status": "updated"}
        assert "craft" not in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_hides_analysis_when_catalogue_table_revision_changes(monkeypatch):
    _, references, panel = make_panel()
    revision = {"value": 4}
    monkeypatch.setattr(
        references.catalogue, "resource_status",
        lambda _resource: {"status": "current", "revision": revision["value"]},
    )
    references.advice = AsyncMock(return_value={
        "status": "ok", "topic": "library", "table_revisions": {"herourl": 4},
    })

    async def check():
        assert (await panel.analyze({"topic": "library", "category": "hero"}))["status"] == "ok"
        assert "library" in panel.state()["analysis"]
        revision["value"] = 5
        assert "library" not in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_hides_match_analysis_when_facts_change_without_a_revision_bump():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "craft", "table_revisions": {}})

    async def check():
        assert (await panel.analyze({"topic": "craft"}))["status"] == "ok"
        assert "craft" in panel.state()["analysis"]
        session.match.update({"components": ("锁子甲",)}, "player", time.monotonic())
        assert "craft" not in panel.state()["analysis"]

    asyncio.run(check())


def test_advice_fingerprint_only_tracks_the_facts_the_topics_read():
    facts = {
        "gold": 30, "level": 7, "win_streak": 3, "loss_streak": 0,
        "pairs": ["坦克甲", "射手乙"], "carry_items": ["羊刀"],
        "round": "3-2", "health": 60, "board": [{"name": "坦克甲"}], "components": ["锁子甲"],
    }
    fingerprint = advice_facts(facts)

    assert "gold" not in fingerprint and "level" not in fingerprint
    assert "win_streak" not in fingerprint and "loss_streak" not in fingerprint
    # Pairs and carry items feed the shop and equipment reference, not these advice topics.
    assert "pairs" not in fingerprint and "carry_items" not in fingerprint
    assert {"round", "health", "board", "components"} <= set(fingerprint)
    assert advice_facts({**facts, "health": 40}) != fingerprint
    assert advice_facts({**facts, "augment_picks": ["小金库"]}) != fingerprint
    assert advice_facts({**facts, "gold": 55, "win_streak": 4, "pairs": []}) == fingerprint


def test_panel_keeps_a_finished_analysis_when_only_gold_or_streak_changes():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "craft", "table_revisions": {}})

    async def check():
        session.match.update({"components": ("锁子甲",), "gold": 30}, "player", time.monotonic())
        assert (await panel.analyze({"topic": "craft"}))["status"] == "ok"
        assert "craft" in panel.state()["analysis"]

        # Each recorded snapshot bumps the match revision; a gold-only change must not void the result.
        with session.lock:
            session.match.update({"gold": 44, "win_streak": 2}, "player", time.monotonic())
            session.match_revision += 1
        assert "craft" in panel.state()["analysis"]

        # A fact the advice really reads still invalidates it.
        with session.lock:
            session.match.update({"components": ("锁子甲", "斗篷")}, "player", time.monotonic())
            session.match_revision += 1
        assert "craft" not in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_keeps_a_finished_analysis_when_only_gold_changes_during_the_lookup():
    session, references, panel = make_panel()
    started, release = asyncio.Event(), asyncio.Event()

    async def advice(facts, request, *, include_revisions=False):
        started.set()
        await release.wait()
        return {"status": "ok", "topic": request["topic"], "table_revisions": {}}

    references.advice = advice

    async def check():
        session.match.update({"components": ("锁子甲",), "gold": 30}, "player", time.monotonic())
        task = asyncio.create_task(panel.analyze({"topic": "craft"}))
        await started.wait()
        with session.lock:
            session.match.update({"gold": 51}, "player", time.monotonic())
            session.match_revision += 1
        release.set()
        assert await task == {"status": "ok", "topic": "craft"}
        assert "craft" in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_keeps_analysis_when_only_bought_pairs_change():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "craft", "table_revisions": {}})

    async def check():
        session.match.update({"components": ("锁子甲",), "pairs": ("坦克甲",)}, "player", time.monotonic())
        assert (await panel.analyze({"topic": "craft"}))["status"] == "ok"
        assert "craft" in panel.state()["analysis"]

        # Buying or selling a card updates the pairs list; the craft advice does not read it.
        with session.lock:
            session.match.update({"pairs": ("射手乙",)}, "player", time.monotonic())
            session.match_revision += 1
        assert session.match.view(time.monotonic())[0]["pairs"] == ["射手乙"]
        assert "craft" in panel.state()["analysis"]

        # A recorded augment pick does feed the advice, so the result must go.
        with session.lock:
            session.match.update({"augment_picks": ("小金库",)}, "player", time.monotonic())
            session.match_revision += 1
        assert session.match.view(time.monotonic())[0]["augment_picks"] == ["小金库"]
        assert "craft" not in panel.state()["analysis"]

    asyncio.run(check())


def test_each_topic_declares_only_the_facts_its_own_code_reads():
    # Every advice topic must declare its own exact set, so a new topic cannot silently fall back.
    assert set(TOPIC_FACTS) == set(TOPICS)
    assert topic_facts({"topic": "bogus"}) == ()
    assert topic_facts({"topic": "stars"}) == ()
    assert topic_facts({"topic": "library"}) == ()
    # A fixed item ranking only weighs the recorded picks; a board report must not void it.
    assert topic_facts({"topic": "strength"}) == ("augment_picks",)
    assert topic_facts({"topic": "strength", "kind": "augment"}) == (
        "board", "augment_picks", "trait_targets", "round", "health", "last_loss_damage", "augment_need",
    )
    # The worn-equipment rating never reads the spare item pool.
    assert topic_facts({"topic": "loadout"}) == ("board", "bench", "augment_picks")
    assert topic_facts({"topic": "craft"}) == (
        "board", "bench", "items", "components", "augment_picks", "round", "health",
    )
    assert topic_facts({"topic": "matchup"}) == (
        "board", "bench", "items", "components", "augment_picks", "targets",
    )
    # Emblems and needs read the confirmed board and its trait analysis, never the bench or slot facts.
    assert topic_facts({"topic": "emblems"}) == ("board", "items", "components", "trait_targets")
    assert topic_facts({"topic": "needs"}) == ("board", "components", "round", "health", "trait_targets")
    assert topic_facts({"topic": "carousel"}) == (
        "board", "bench", "items", "components", "augment_picks", "targets", "trait_targets", "round", "health",
    )
    assert topic_facts({"topic": "augments"}) == (
        "board", "bench", "units", "items", "components", "targets", "augment_picks", "trait_targets",
    )


def test_panel_keeps_board_only_analyses_when_bench_and_slot_facts_change():
    session, references, panel = make_panel()
    references.advice = AsyncMock(side_effect=lambda facts, request, *, include_revisions=False: {
        "status": "ok", "topic": request["topic"], "table_revisions": {},
    })
    topics = {"emblems", "needs", "carousel", "augments"}

    async def check():
        session.match.update({"board": ({"name": "坦克甲"},), "trait_targets": ("测试羁绊",)}, "player", time.monotonic())
        for topic in sorted(topics):
            assert (await panel.analyze({"topic": topic}))["status"] == "ok"
        assert topics <= set(panel.state()["analysis"])

        # Synergy options weigh the bench and the slot facts; the advisor never shows them.
        session.match.update(
            {"open_slots": 2, "level_up_cost": 40, "board_complete": True}, "player", time.monotonic(),
        )
        facts = session.match.view(time.monotonic())[0]
        assert facts["open_slots"] == 2 and facts["level_up_cost"] == 40
        assert facts["board_complete"] is True
        assert topics <= set(panel.state()["analysis"])

        # The bench does change the carried-over lineup and carousel advice, but not emblems or needs.
        session.match.update({"bench": ({"name": "射手乙"},)}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["bench"] == [{"name": "射手乙"}]
        assert "emblems" in panel.state()["analysis"] and "needs" in panel.state()["analysis"]
        assert not ({"carousel", "augments"} & set(panel.state()["analysis"]))

        # A target trait does feed emblems and needs.
        session.match.update({"trait_targets": ("测试羁绊", "另一羁绊")}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["trait_targets"] == ["测试羁绊", "另一羁绊"]
        assert not ({"emblems", "needs"} & set(panel.state()["analysis"]))

    asyncio.run(check())


def test_panel_drops_health_dependent_analyses_but_keeps_the_emblems():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "table_revisions": {}})

    async def check():
        for request in ({"topic": "emblems"}, {"topic": "needs"}, {"topic": "strength", "kind": "augment"}):
            session.match.update({"board": ({"name": "坦克甲"},), "trait_targets": ("测试羁绊",)}, "player", time.monotonic())
            session.match.update({"round": "3-2", "health": 70}, "player", time.monotonic())
            assert (await panel.analyze(request))["status"] == "ok"
        assert {"emblems", "needs", "strength"} <= set(panel.state()["analysis"])

        session.match.update({"health": 35}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["health"] == 35
        analysis = panel.state()["analysis"]
        assert "emblems" in analysis
        assert not ({"needs", "strength"} & set(analysis))

    asyncio.run(check())


def test_panel_keeps_a_fixed_item_ranking_when_only_board_facts_change():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "strength", "table_revisions": {}})

    async def check():
        session.match.update({"augment_picks": ("小金库",)}, "player", time.monotonic())
        assert (await panel.analyze({"topic": "strength", "kind": "equipment"}))["status"] == "ok"
        assert "strength" in panel.state()["analysis"]

        # A reported board does not feed the fixed item ranking.
        session.match.update({"board": ({"name": "坦克甲"},)}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["board"] == [{"name": "坦克甲"}]
        assert "strength" in panel.state()["analysis"]

        # The picks that can carry skill crit do change the ranking.
        session.match.update({"augment_picks": ("暴击术",)}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["augment_picks"] == ["小金库", "暴击术"]
        assert "strength" not in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_drops_an_augment_ranking_when_the_round_or_health_changes():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "strength", "table_revisions": {}})

    async def check():
        session.match.update({"round": "3-2", "health": 70}, "player", time.monotonic())
        assert (await panel.analyze({"topic": "strength", "kind": "augment"}))["status"] == "ok"
        assert "strength" in panel.state()["analysis"]

        session.match.update({"health": 35}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["health"] == 35
        assert "strength" not in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_keeps_a_star_table_across_match_changes_and_confirmation():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "stars", "table_revisions": {}})

    async def check():
        assert (await panel.analyze({"topic": "stars", "champion": "坦克甲"}))["status"] == "ok"
        session.match.update({"board": ({"name": "坦克甲"},), "components": ("锁子甲",)}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["board"] == [{"name": "坦克甲"}]
        assert "stars" in panel.state()["analysis"]
        with session.lock:
            session.require_match_confirmation()
        # A pure reference table does not depend on which match is open.
        assert "stars" in panel.state()["analysis"]

    asyncio.run(check())


def test_panel_keeps_a_worn_equipment_rating_when_only_the_spare_item_pool_changes():
    session, references, panel = make_panel()
    references.advice = AsyncMock(return_value={"status": "ok", "topic": "loadout", "table_revisions": {}})

    async def check():
        session.match.update({"board": ({"name": "坦克甲"},), "items": ("羊刀",)}, "player", time.monotonic())
        assert (await panel.analyze({"topic": "loadout"}))["status"] == "ok"
        assert "loadout" in panel.state()["analysis"]

        # A spare item in the bag does not change what is worn on the board.
        session.match.update({"items": ("羊刀", "无尽")}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["items"] == ["羊刀", "无尽"]
        assert "loadout" in panel.state()["analysis"]

        # The board itself does.
        session.match.update({"board": ({"name": "射手乙"},)}, "player", time.monotonic())
        assert session.match.view(time.monotonic())[0]["board"] == [{"name": "射手乙"}]
        assert "loadout" not in panel.state()["analysis"]

    asyncio.run(check())


def test_chat_tool_reports_missing_tables_and_adds_the_answer_guide():
    session, references, _ = make_panel()
    references.catalogue.tables = AsyncMock(return_value=(SEASON, {"herourl": DATA["herourl"]}, {
        "status": "ok", "version": "19.19.1", "answer_guide": "x",
    }))

    async def check():
        result = await references.advise(topic="craft")
        assert result["status"] == "unavailable"
        assert result["topic"] == "craft"
        assert "不是胜率统计" in result["answer_guide"]
        assert (await references.advise(topic="bogus"))["status"] == "invalid_topic"

    asyncio.run(check())
