import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.catalogue_entries import name_key_for
from plugin.plugins.jcc_yui_companion.knowledge import OfficialKnowledge
from plugin.plugins.jcc_yui_companion.lineups import (
    OFFICIAL_ASSET_ROOT,
    coach_lineups,
    fit_lineups,
    lineup_records,
    official_asset,
)
from plugin.plugins.jcc_yui_companion.turn_advice import turn_advice


def test_guide_images_stay_inside_the_official_asset_directory():
    valid = OFFICIAL_ASSET_ROOT + "heroes/abc.png?v=1"
    assert official_asset(valid) == valid
    for path in ("../other", "%2e%2e/other", "sub/%2e%2e%2fother", "%252e%252e/other", "..\\other"):
        assert official_asset(OFFICIAL_ASSET_ROOT + path) == ""


def champion(name, species="-1"):
    return {"name": name, "species": species, "price": 4, "heroType": 0, "showHeroTag": 1}


def guide(name, hero_id, item_ids):
    return {"detail": {
        "line_name": name,
        "hero_location": [{"hero_id": hero_id, "equipment_id": item_ids, "is_carry_hero": True}],
    }}


def test_guide_keeps_summon_position_but_only_counts_a_buyable_stance_once():
    season = Season("测试", "19", "S20", "1", "", {"lineup": "test"})
    heroes = {"101": champion("娑娜"), "102": {**champion("娑娜"), "showHeroTag": "0"},
              "103": {**champion("地狱偶像"), "showHeroTag": "0", "heroType": "1"}}
    rows = {"7": {"detail": {"line_name": "站位", "hero_location": [
        {"hero_id": "102", "location": "4,3", "is_carry_hero": True},
        {"hero_id": "103", "location": "1,1"},
    ]}}}
    record, = lineup_records(rows, heroes, {}, season)
    assert record.facts["units"] == ["娑娜"]
    assert record.roster == {"101": "娑娜"} and set(record.carry_loadouts) == {"101"}
    assert {row["hero"] for row in record.facts["board"]} == {"地狱偶像", "娑娜"}


def test_coach_names_the_matched_route_and_retains_panel_images_outside_chat():
    guide_data = {
        "name": "【离子火花-金克丝】7离子火花2主唱", "lineup_id": "4996",
        "board": [{"hero": "金克丝", "row": 3, "col": 0, "portrait_url": "image", "item_icons": ["icon"]}],
        "fit": {
            "carry": "金克丝", "carry_in_hand": True, "equipped_items": ["鬼索的狂暴之刃"],
            "ready_items": ["无尽之刃"], "craftable_items": [{"recipe": ["弓", "拳套"], "item": "最后的轻语"}],
            "unconfirmed_items": ["蓝霸符"],
        },
    }
    original = {"status": "ok", "options": [guide_data]}
    result = coach_lineups(original)
    assert result["options"][0]["board"] == [{"hero": "金克丝", "row": 3, "col": 0}]
    assert original["options"][0]["board"][0]["portrait_url"] == "image"
    references = {"official_lineups": result, "chat_names": {
        "鬼索的狂暴之刃": "羊刀", "无尽之刃": "无尽", "最后的轻语": "轻语",
    }}
    advice = turn_advice({"health": 52}, "lineup", references, [], False)
    assert advice["lineup_id"] == "4996"
    assert all(part in advice["next"] for part in ("离子火花", "已经穿了羊刀", "手里的无尽", "能合轻语"))
    assert "蓝霸符" not in advice["next"]
    assert turn_advice({"health": 12}, "lineup", references, [], False)["priority"] == "survive"


def test_unconfirmed_carry_does_not_receive_unconditional_instructions():
    guide_data = {"name": "真实伤害", "fit": {"carry": "阿卡丽", "carry_form": "真实伤害", "carry_in_hand": False}}
    references = {"official_lineups": {"status": "ok", "stale": True, "options": [guide_data]}}
    advice = turn_advice({}, "lineup", references, [], False)
    assert "上次" in advice["next"] and "真实伤害 阿卡丽" in advice["question"]
    assert "已经" not in advice["next"]


def test_lineup_prefers_owned_carry_limits_results_and_spends_components_once():
    season = Season("棱彩音乐盛典", "19", "S20", "19.19.1", "", {"lineup": "https://example.invalid/lineups"})
    heroes = {"101": champion("莫德凯撒"), "102": champion("金克丝"), "103": champion("凯尔")}
    gear = {
        "1": {"name": "无用大棒"},
        "2": {"name": "反曲之弓"},
        "3": {"name": "拳套"},
        "4": {"name": "鬼索的狂暴之刃", "synthesis1": 1, "synthesis2": 2},
        "5": {"name": "珠光护手", "synthesis1": 1, "synthesis2": 3},
    }
    guides = {
        hero_id: {"detail": json.dumps({"line_name": name, "hero_location": [{
            "hero_id": hero_id, "equipment_id": "4,5", "is_carry_hero": True,
        }]})}
        for hero_id, name in (("102", "攻略甲"), ("103", "攻略乙"), ("101", "攻略丙"))
    }
    guides["invalid"] = {"detail": "invalid JSON"}
    records = lineup_records(guides, heroes, gear, season)

    assert len(records) == 3
    fits = fit_lineups(records, gear, {
        "units": ["铁男"], "components": ["大棒", "弓", "拳套"],
    }, heroes=heroes, affiliations={}, name_key=name_key_for(season))
    assert len(fits) == 2
    best = fits[0]["fit"]
    assert best["carry"] == "莫德凯撒" and best["carry_in_hand"] is True
    assert [item["item"] for item in best["craftable_items"]] == ["鬼索的狂暴之刃"]
    assert best["unconfirmed_items"] == ["珠光护手"]


def test_lineup_prefers_the_carry_wearing_the_item_without_merging_duplicate_units():
    season = Season("测试赛季", "19", "S20", "19.19.1", "", {"lineup": "https://example.invalid/lineups"})
    data = {
        "herourl": {"101": champion("凯尔"), "102": champion("金克丝")},
        "equipurl": {"1": {"name": "鬼索的狂暴之刃"}, "2": {"name": "无尽之刃"}},
        "lineup": {"1": guide("凯尔攻略", "101", "1, 2"), "2": guide("金克丝攻略", "102", "1, 2")},
    }
    catalogue = OfficialKnowledge()
    catalogue.tables = AsyncMock(return_value=(season, data, {"status": "ok"}))

    async def check():
        response = await catalogue.lookup("lineup", [], board={
            "board": [{"name": "凯尔"}, {"name": "金克丝", "equipment": ["羊刀"]}],
            "bench": [{"name": "金克丝", "equipment": ["无尽"]}],
            "items": ["羊刀"],
        })
        best, alternative = response["options"]
        assert best["name"] == "金克丝攻略"
        assert best["fit"]["equipped_items"] == ["鬼索的狂暴之刃"]
        assert best["fit"]["ready_items"] == []
        assert best["fit"]["unconfirmed_items"] == ["无尽之刃"]
        assert alternative["fit"]["equipped_items"] == []
        assert alternative["fit"]["ready_items"] == ["鬼索的狂暴之刃"]

    asyncio.run(check())


@pytest.mark.parametrize("names", [
    ("阿卡丽", "阿卡丽"),
    ("阿卡丽(K/DA)", "阿卡丽（真实伤害）"),
])
def test_lineup_counts_only_a_confirmed_form_and_uses_separately_reported_carry_items(names):
    season = Season("测试赛季", "19", "S20", "19.19.1", "", {"lineup": "https://example.invalid/lineups"})
    data = {
        "herourl": {"101": champion(names[0], "1"), "102": champion(names[1], "2|3")},
        "raceurl": {"1": {"name": "K/DA"}, "2": {"name": "真实伤害"}, "3": {"name": "说唱女王"}},
        "equipurl": {"1": {"name": "无尽之刃"}},
        "lineup": {"1": guide("真实伤害攻略", "102", "1"), "2": guide("K/DA 攻略", "101", "1")},
    }
    catalogue = OfficialKnowledge()
    catalogue.tables = AsyncMock(return_value=(season, data, {"status": "ok"}))

    async def check():
        unknown = await catalogue.lookup("lineup", [], board={
            "board": [{"name": "阿卡丽", "equipment": ["无尽"]}],
        })
        assert unknown["status"] == "not_found"

        confirmed = await catalogue.lookup("lineup", [], board={
            "board": [{"name": "阿卡丽", "form": "K/DA"}],
            "targets": ["K/DA 阿卡丽"], "carry_items": ["无尽"],
        })
        matched, = confirmed["options"]
        assert matched["name"] == "K/DA 攻略"
        assert matched["units"] == ["K/DA 阿卡丽"]
        assert matched["carries"][0]["form"] == matched["fit"]["carry_form"] == "K/DA"
        assert matched["fit"]["matching_units"] == ["K/DA 阿卡丽"]
        assert matched["fit"]["equipped_items"] == ["无尽之刃"]
        assert "raceurl" in catalogue.tables.await_args.args[0]
        suffix_call = await catalogue.lookup("lineup", [], board={"units": ["阿卡丽(K/DA)"]})
        assert len(suffix_call["options"]) == 1
        assert suffix_call["options"][0]["fit"]["matching_units"] == ["K/DA 阿卡丽"]

    asyncio.run(check())
