from dataclasses import replace

from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.catalogue_entries import name_key_for
from plugin.plugins.jcc_yui_companion.equipment import analyze as plan_equipment
from plugin.plugins.jcc_yui_companion.equipment_rules import NORMAL, gear_items
from plugin.plugins.jcc_yui_companion.knowledge import reference_records
from plugin.plugins.jcc_yui_companion.season_rules import chat_names_for, rules_for
from plugin.plugins.jcc_yui_companion.synergies import analyze as analyze_traits

SEASON = Season("棱彩音乐盛典", "19", "S20", "19.19.1", "", {
    "equipurl": "https://example.invalid/items", "herourl": "https://example.invalid/heroes",
})


def test_guest_variants_and_multi_slot_logic_are_scoped_to_the_verified_patch():
    data = {
        "herourl": {
            "101": {"name": "娑娜", "species": 1, "heroType": 0, "showHeroTag": 1},
            "102": {"name": "纳什男爵", "species": "3|4", "heroType": 0, "showHeroTag": 1},
            "103": {"name": "测试弈子", "species": 4, "heroType": 0, "showHeroTag": 1},
        },
        "raceurl": {
            "1": {"name": "音乐总监", "prefix": "选择一支要客串的乐队。", "numList": "1"},
            "2": {"name": "K/DA", "prefix": "根据总星级计数", "numList": "2|4"},
            "3": {"name": "一只怪乐团", "prefix": "占用2个弈子栏位。", "numList": "1"},
            "4": {"name": "测试羁绊", "numList": "2"},
        },
        "joburl": {},
    }
    facts = {
        "board": [{"name": "娑娜", "stars": 2, "form": "K/DA"}, {"name": "测试弈子"}],
        "bench": [{"name": "纳什男爵"}], "open_slots": 1, "board_complete": True,
    }
    for version in ("19.19.1", "19.19.2"):
        verified = analyze_traits(replace(SEASON, version=version), data, facts)
        guest = next(trait for trait in verified["traits"] if trait["name"] == "K/DA")
        assert (guest["count"], guest["count_basis"]) == (2, "星级总和")
        assert verified["bench_options"] == []

    unverified = analyze_traits(replace(SEASON, version="19.19.3"), data, facts)
    assert not any(trait["name"] == "K/DA" for trait in unverified["traits"])
    assert unverified["has_uncertainty"] is True
    assert unverified["bench_options"] == []
    assert unverified["notes"] == ["这个版本的特殊羁绊计数还待核对，请以游戏羁绊栏为准。"]


def test_equipment_canonical_names_and_mana_recommendations_follow_version():
    data = {
        "herourl": {"101": {"name": "莫德凯撒", "heroType": 0, "showHeroTag": 1, "price": 3, "maxMP": 40}},
        "equipurl": {"1": {"name": "朔极之矛", "type": NORMAL, "basicDesc": "法力回复"}},
    }
    facts = {
        "board": [{"name": "铁男", "equipment": [], "equipment_complete": True}],
        "items": ["青龙刀"],
    }
    request = {"champion": "铁男", "options": ["青龙刀"]}
    for version in ("19.19.1", "19.19.2"):
        verified, _ = plan_equipment(replace(SEASON, version=version), data, facts, request)
        assert verified["actions"][0]["item"] == "朔极之矛"
        assert "帮助更频繁施法" in verified["actions"][0]["reasons"]
    old_key = name_key_for(SEASON)
    assert old_key("青龙刀") == old_key("朔极之矛")
    with_alias = reference_records("equipment", data, SEASON, None)[0]
    assert with_alias.score("青龙刀") == 3

    unknown = replace(SEASON, version="19.19.3")
    no_alias = reference_records("equipment", data, unknown, None)[0]
    assert no_alias.score("青龙刀") == 0
    reference, rules = plan_equipment(unknown, data, {}, {"champion": "莫德凯撒", "options": ["朔极之矛"]})
    assert reference["comparisons"][0]["item"] == "朔极之矛"
    assert "帮助更频繁施法" not in reference["comparisons"][0]["reasons"]
    assert rules["priority"] == "equipment_reference"


def test_spoken_equipment_names_are_versioned_separately_from_official_names():
    chat_names = chat_names_for(SEASON)
    assert chat_names["鬼索的狂暴之刃"] == "羊刀"
    assert chat_names["朔极之矛"] == "青龙刀"
    assert chat_names_for(replace(SEASON, version="19.19.3")) == {}
    assert reference_records("equipment", {
        "equipurl": {"1": {"name": "鬼索的狂暴之刃", "type": NORMAL}},
    }, SEASON, None)[0].result()["name"] == "鬼索的狂暴之刃"


def test_a_non_attacking_caster_does_not_receive_on_hit_mana_credit():
    data = {
        "herourl": {"17553": {
            "name": "娑娜", "heroType": 0, "showHeroTag": 1, "price": 7, "maxMP": 90,
            "skillDesc": "被动：无法攻击，转而每3秒获得30法力值。主动：造成魔法伤害。",
        }},
        "equipurl": {
            "1": {"name": "朔极之矛", "type": NORMAL, "basicDesc": "+1法力回复", "desc": "每次普攻提供5额外法力值。"},
            "2": {"name": "蓝霸符", "type": NORMAL, "basicDesc": "+6法力回复", "desc": "战斗开始时：获得10法力值。"},
        },
    }
    facts = {"board": [{"name": "娑娜", "equipment": [], "equipment_complete": True}], "items": ["青龙刀", "蓝霸符"]}
    result, _ = plan_equipment(replace(SEASON, version="19.19.2"), data, facts, {
        "champion": "娑娜", "options": ["青龙刀", "蓝霸符"],
    })
    assert [action["item"] for action in result["actions"]] == ["蓝霸符"]
    blue, spear = result["comparisons"]
    assert "帮助更频繁施法" in blue["reasons"]
    assert "无法普攻" in spear["reasons"][0] and "帮助更频繁施法" not in spear["reasons"]


def test_current_catalogue_rules_are_patch_scoped_and_new_patches_require_review():
    current = replace(SEASON, version="19.19.2")
    data = {"equipurl": {
        key: {"name": name, "type": NORMAL}
        for key, name in (
            ("2010", "鬼索的狂暴之刃"),
            ("2037", "最后的轻语"),
            ("2038", "珠光护手"),
            ("2044", "秘法手套"),
        )
    }}
    records = reference_records("equipment", data, current, None)

    records_by_name = {record.name: record for record in records}
    assert records_by_name["鬼索的狂暴之刃"].score("羊刀") == 3
    assert records_by_name["鬼索的狂暴之刃"].score("阳刀") == 3
    assert records_by_name["最后的轻语"].score("轻语") == 3
    assert records_by_name["珠光护手"].score("法爆") == 3
    assert chat_names_for(current)["鬼索的狂暴之刃"] == "羊刀"
    assert chat_names_for(current)["最后的轻语"] == "轻语"
    assert rules_for(current).spoken_names["秘法手套"] == "偷偷"
    assert rules_for(current).offer_rounds == ("2-1", "3-2", "4-2")
    assert set(rules_for(current).pool_counts) == {"14557"}
    assert len(rules_for(current).encounters) == 7
    assert rules_for(current).guest_traits == {"K/DA", "五杀乐队", "真实伤害", "离子火花", "心之钢"}
    assert "高级贷款+" in rules_for(current).next_tier_modifiers
    for other in (replace(current, version="19.19.3"), replace(current, mode="20"), replace(current, season_id="S21")):
        assert rules_for(other) == rules_for(None)


def test_official_equipment_text_preserves_slots_and_wearer_restrictions():
    # S20 19.19.2, https://game.gtimg.cn/images/lol/act/jkzlk/js/19/19.19.2-S20/equip.js.
    items, _ = gear_items({
        "2044": {"name": "秘法手套", "type": NORMAL, "desc": "每一回合：装备2件随机装备。  [需要用掉3个装备格。]"},
        "scroll": {"name": "天祈绘卷", "type": NORMAL, "desc": "只能由【国风】弈子携带。"},
    }, name_key_for(SEASON))
    assert items["2044"].slots == 3
    assert items["2044"].supported
    assert not items["scroll"].supported


def test_two_wearers_with_the_same_emblem_still_count_as_two_units():
    data = {
        "herourl": {
            key: {"name": name, "species": 1, "heroType": 0, "showHeroTag": 1}
            for key, name in (("101", "甲"), ("102", "乙"))
        },
        "raceurl": {"1": {"name": "原有羁绊", "numList": "2"}, "2": {"name": "测试羁绊", "numList": "2"}},
        "joburl": {},
        "equipurl": {"10": {"name": "测试羁绊纹章", "fetterID": 2}},
    }
    result = analyze_traits(SEASON, data, {
        "board": [{"name": name, "emblems": ["测试羁绊纹章"]} for name in ("甲", "乙")],
        "board_complete": True,
    })
    assert {row["name"]: row["count"] for row in result["traits"]} == {"原有羁绊": 2, "测试羁绊": 2}
