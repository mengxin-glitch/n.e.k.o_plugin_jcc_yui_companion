from plugin.plugins.jcc_yui_companion.augments import existing_skill_crit, rate_option, resolve_option, selection_rules
from plugin.plugins.jcc_yui_companion.catalogue_entries import Record
from plugin.plugins.jcc_yui_companion.personas import PERSONAS

SOURCE = "https://example.invalid/augments"


def test_official_augment_text_identifies_delayed_income_and_team_crit():
    # S20 19.19.2, https://game.gtimg.cn/images/lol/act/jkzlk/js/19/19.19.2-S20/hex.js (1002, 2128).
    calculated_loss = {"name": "存心失利", "effect": "在输掉你的战斗环节之后，获得2金币和一次免费的商店刷新。"}
    jeweled_lotus = {"name": "珠光莲花 I", "effect": "己方获得15%暴击几率和【技能暴击】。"}
    _, comparison = rate_option(calculated_loss, {"round": "4-2", "health": 16}, [], "")
    assert comparison["tags"] == ["经济"]
    assert comparison["notes"] == ["这项有收益需要等后续回合兑现。"]
    assert existing_skill_crit([jeweled_lotus], [], {}) == "珠光莲花 I"


def test_augment_requires_effect_or_rarity_for_same_name_variants():
    entries = [
        Record("augment", "盲盒 II", SOURCE, {"rarity": "金色", "effect": "获得1件装备。"}),
        Record("augment", "盲盒 II", SOURCE, {"rarity": "金色", "effect": "获得2件装备。"}),
    ]
    assert len(resolve_option({"name": "盲盒 II"}, entries, False)["variants"]) == 2
    confirmed = resolve_option({"name": "盲盒 II", "effect": "获得2件装备。"}, entries, False)
    assert confirmed["effect"] == "获得2件装备。"
    assert confirmed["effect_source"] == "金铲铲官网"
    stale = resolve_option({"name": "盲盒 II", "effect": "获得2件装备。"}, entries, True)
    assert stale["effect_source"] == "上次查询"


def test_augment_compares_known_options_without_recommending_the_unverified_one():
    entries = [
        {"name": "未知强化"},
        {"name": "应急护盾", "effect": "你的弈子获得护盾和护甲。"},
        {"name": "耐心学习", "effect": "几个回合后获得金币。"},
    ]
    rules = selection_rules({"entries": entries}, {"round": "4-2", "health": 16})
    assert rules["priority"] == "augment_pick"
    assert rules["option"] == "应急护盾"
    assert rules["partial_panel"] and rules["unresolved_options"] == ["未知强化"]
    assert rules["option_index"] == 2


def test_augment_reroll_persona_breaks_ties_only_when_panel_and_context_support_it():
    entries = [
        {"name": "即时刷新", "effect": "获得3次免费刷新。"},
        {"name": "即时金币", "effect": "获得4金币。"},
        {"name": "即时经验", "effect": "获得4经验值。"},
    ]
    facts = {"round": "3-2", "health": 75}
    original = selection_rules({"entries": entries}, facts)
    assert original["priority"] == "compare_augments"
    assert "option_index" not in original
    reroll = PERSONAS["reroll"]
    assert selection_rules({"entries": entries}, facts, persona=reroll)["option"] == "即时刷新"
    assert selection_rules({"entries": entries, "stale": True}, facts, persona=reroll)["priority"] == "compare_augments"
    pressured = selection_rules({"entries": entries}, {**facts, "health": 15}, persona=reroll)
    assert pressured["priority"] == "compare_augments"
