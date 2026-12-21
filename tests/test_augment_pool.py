import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion.augment_pool import report, reports_from_observations
from plugin.plugins.jcc_yui_companion.augments import clean_options, clean_rarity
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.catalogue_entries import Record
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.match_input import clean_round, clean_snapshot

VERIFIED = Season("棱彩音乐盛典", "19", "S20", "19.19.1", "", {})
SOURCE = "https://example.invalid/augments"
RECORDS = [
    Record("augment", name, SOURCE, {"rarity": tier, "effect": effect})
    for name, tier, effect in [
        ("金蛋", "棱彩", "等待数回合后孵化。"),
        ("存心失利", "金色", "获得金币。"),
        ("高级贷款+", "银色", "下一次强化变为棱彩。"),
        ("珠光莲花 I", "银色", "提供技能暴击。"),
    ]
]


def ask(season=VERIFIED, round_="4-2", **kwargs):
    options = dict(queries=(), panel=[], offer_rarity=None, encounter="", previous_augment="",
                   previous_picks=[], list_all=False)
    return report(season, RECORDS, round_, **(options | kwargs))


def test_augment_pool_uses_schedule_only_for_a_verified_version():
    assert ask(round_="4-1")["status"] == "no_offer"
    assert ask(round_="4-1", offer_rarity="棱彩")["status"] == "conflicting_offer"
    current = replace(VERIFIED, version="19.19.2")
    assert ask(current, round_="4-1")["status"] == "no_offer"
    opening = ask(current, round_="2-1", encounter="黄金前奏")
    assert opening["offer_rarity"] == "金色"
    assert opening["encounter_source_url"].endswith("/19.19.2-S20/galaxy.js")
    assert ask(current, encounter="黄金终章", previous_picks=["高级贷款+"])["status"] == "conditional"
    unknown = ask(replace(VERIFIED, version="19.19.3"), round_="4-1", encounter="黄金前奏")
    assert unknown["status"] == "unknown"
    assert "scheduled_offer_rounds" not in unknown


def test_encounter_uses_the_previous_offer_and_respects_a_tier_modifier():
    query = ({"name": "金蛋"}, {"name": "存心失利"})
    unknown = ask(encounter="黄金终章", queries=query)
    assert unknown["status"] == "conditional" and unknown["previous_augment_round"] == "3-2"
    modified = ask(encounter="黄金终章", previous_picks=["高级贷款+"], queries=query)
    assert modified["status"] == "conditional"
    assert modified["matches"][0]["entries"][0]["availability"] == "excluded_if_tier"
    confirmed = ask(encounter="黄金终章", previous_picks=["存心失利"], queries=query)
    assert [entry["entries"][0]["availability"] for entry in confirmed["matches"]] == ["excluded", "unknown"]


def test_panel_overrides_encounter_and_observed_variant_is_available_with_or_without_catalogue():
    query = ({"name": "金蛋"},)
    seen = [{"name": "金蛋", "rarity": "棱彩", "source": "player", "panel_state": "seen_in_round"}]
    actual = ask(encounter="黄金终章", panel=[{"name": "金蛋"}], observations=seen, queries=query)
    assert actual["status"] == "observed" and actual["offer_rarity"] == "棱彩"
    assert actual["matches"][0]["entries"][0]["availability"] == "observed"
    cached = reports_from_observations(query + ({"name": "珠光莲花 I"},), seen, "4-2")
    assert cached["status"] == "partial"
    assert cached["matches"][0]["observed_options"] == seen
    assert cached["matches"][1]["observed_options"] == []


def test_historical_panel_tier_conflicts_with_a_different_requested_tier():
    query = ({"name": "珠光莲花 I"},)
    seen = [{"name": "珠光莲花 I", "panel_state": "seen_in_round"}]
    conflict = ask(round_="2-1", queries=query, observations=seen, offer_rarity="棱彩")
    assert conflict["status"] == "conflicting_offer" and "offer_rarity" not in conflict
    assert ask(round_="2-1", queries=query, observations=seen, offer_rarity="银色")["status"] == "observed"


def test_historical_panel_tier_conflict_without_catalogue():
    session = CompanionSession(Mock())
    references = Mock()
    references.catalogue.cached_season.return_value = None
    references.catalogue.tables = AsyncMock(return_value=(None, {}, {}))
    coach = MatchCoach(session, references, Mock())

    async def check():
        await session.companion(action="start")
        await coach.coach(focus="augment_observation", snapshot={
            "round": "2-1", "augment_options": [{"name": "珠光莲花 I", "rarity": "银色"}],
        })
        saved = await coach.coach(focus="augment_observation", snapshot={"round": "3-2", "augment_offer_rarity": "金色"})
        assert "3-2 是金色面板" in saved["rules"]["next"]
        await coach.coach(snapshot={"round": "4-2"})
        query = [{"name": "珠光莲花 I"}]
        for round_ in ("2-1", "3-2"):
            conflict = await coach.augment_pool(round=round_, augments=query, offer_rarity="棱彩")
            assert conflict["status"] == "conflicting_offer" and round_ in conflict["question"]
        confirmed = await coach.augment_pool(round="2-1", augments=query, offer_rarity="银色")
        assert confirmed["status"] == "observed"
        separate = await coach.augment_pool(round="2-1", augments=query, offer_rarity="棱彩", use_match=False)
        assert separate["status"] == "unavailable"

    asyncio.run(check())


@pytest.mark.parametrize(("spoken", "expected"), [
    ("三杠二", "3-2"), ("４－２", "4-2"), ("两 杠 1", "2-1"), ("一二杠一", None), ("4-2 或 4-3", None),
    ("4-8", None), ("四杠九", None), ("9-99", None), ("4-7", "4-7"),
    ("99-2", None), ("１０－１", None), ("九杠七", "9-7"),
])
def test_round_accepts_spoken_digits_without_guessing_an_ambiguous_round(spoken, expected):
    assert clean_round(spoken) == expected


@pytest.mark.parametrize(("given", "tier"), [
    ("银", "银色"), (" Silver ", "银色"), ("金", "金色"), ("ＧＯＬＤ", "金色"),
    ("彩色", "棱彩"), ("prismatic", "棱彩"),
])
def test_query_and_snapshot_use_the_same_tier(given, tier):
    option = {"name": "强化", "rarity": given}
    assert clean_options([option])[0]["rarity"] == tier
    snapshot = clean_snapshot({"augment_offer_rarity": given, "augment_options": [option]})
    assert snapshot["augment_offer_rarity"] == snapshot["augment_options"][0]["rarity"] == tier


def test_spoken_offer_aliases_preserve_match_conflict_and_unknown_tier_checks():
    session = CompanionSession(Mock())
    references = Mock()
    references.catalogue.cached_season.return_value = None
    references.catalogue.tables = AsyncMock(return_value=(None, {}, {}))
    coach = MatchCoach(session, references, Mock())

    async def check():
        await session.companion(action="start")
        await coach.coach(focus="augment_observation", snapshot={
            "round": "三杠二", "augment_offer_rarity": "金",
            "augment_options": [{"name": "存心失利", "rarity": "gold"}],
        })
        query = [{"name": "存心失利", "rarity": "黄金"}]
        match = await coach.augment_pool(round="3-2", augments=query, offer_rarity=" GOLD ")
        assert match["status"] == "observed"
        conflict = await coach.augment_pool(round="三杠二", offer_rarity="彩色")
        assert conflict["status"] == "conflicting_offer"
        for invalid in ("金蛋", "黄金终章", "金或银", 2, {"name": "金色"}):
            assert clean_rarity(invalid) is None
            assert (await coach.augment_pool(offer_rarity=invalid))["status"] == "invalid_rarity"
        assert references.catalogue.tables.await_count == 1

    asyncio.run(check())
