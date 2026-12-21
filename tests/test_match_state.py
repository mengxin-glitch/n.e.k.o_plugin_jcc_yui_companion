import asyncio
from unittest.mock import Mock

from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.match_state import MatchContext
from plugin.plugins.jcc_yui_companion.synergies import member_emblems


def test_panel_reads_do_not_erase_match_state_and_spoken_numbers_last_until_the_next_round():
    match = MatchContext()
    assert match.update({"round": "3-2", "health": 42, "gold": 37, "level": 6}, "player", 1)
    assert match.update({"board": ({"name": "金克丝"},)}, "screen", 2)
    assert match.view(62)[0] == {"round": "3-2", "health": 42, "gold": 37, "level": 6}
    assert match.view(90)[0] == {}
    assert match.current_round == "3-2"
    assert match.view(62)[0]["health"] == 42
    assert match.update({"round": "3-3"}, "player", 63)
    assert match.view(63)[0] == {"round": "3-3"}
    match.prune(180)
    assert match.current_round is None


def test_misheard_round_cannot_change_gold_or_erase_current_shop():
    session = CompanionSession(Mock())
    references = Mock()
    references.catalogue.cached_season.return_value = None
    coach = MatchCoach(session, references, Mock())

    async def check():
        first = await coach.coach(focus="position", snapshot={"round": "4-2", "gold": 42, "shop": ["甲"]})
        wrong = await coach.coach(snapshot={"round": "四杠九", "gold": 0, "shop_changed": True})
        assert wrong["status"] == "clarify"
        assert (await coach.coach(focus="position"))["facts"] == first["facts"]

    asyncio.run(check())


def test_partial_equipment_update_keeps_emblems_until_explicit_removal_or_full_inventory():
    for original in ({"emblems": ["乐队纹章"]}, {"equipment": ["乐队纹章"]}):
        match = MatchContext()
        assert match.update({"board": ({"name": "甲", "equipment_complete": True, **original},)}, "player", 1)
        match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False)
        member = match.view(2)[0]["board"][0]
        assert member["equipment"] == ["羊刀"] and "equipment_complete" not in member
        assert member_emblems(member) == {"乐队": "乐队纹章"}
        match.update_equipment(({"name": "甲", "emblems": []},), carry_reported=False)
        assert not member_emblems(match.view(3)[0]["board"][0])
        match.update_equipment(({"name": "甲", "emblems": ["乐队纹章"]},), carry_reported=False)
        match.update_equipment(({"name": "甲", "equipment": [], "equipment_complete": True},), carry_reported=False)
        assert match.view(4)[0]["board"] == [{"name": "甲", "equipment": [], "equipment_complete": True}]


def test_older_round_requires_confirmation_and_correction_preserves_completed_rounds():
    match = MatchContext()
    assert match.update({"round": "3-2", "augment_picks": ("高级贷款",), "augment_pick_round": "3-2"}, "player", 10)
    assert match.update({
        "round": "4-3", "gold": 32, "augment_options": ({"name": "耐心学习"},),
        "augment_picks": ("存心失利",), "augment_pick_round": "4-3",
    }, "player", 20)
    before = match.view(20)

    assert not match.update({"round": "4-2", "health": 28}, "player", 21)
    assert not match.update({"round": "4-2", "round_corrected": True}, "screen", 22)
    assert match.view(20) == before

    assert match.update({"round": "4-2", "round_corrected": True, "health": 28}, "player", 23)
    facts, _ = match.view(23)
    assert facts == {"round": "4-2", "health": 28, "augment_picks": ["高级贷款"]}
    assert match.review.entries("3-2")[0]["selected_augments"] == ["高级贷款"]
    assert not match.review.entries("4-3")
    assert not match.augment_observations("4-3", "4-2")


def test_coach_round_correction_and_new_match_through_chat_entries():
    session = CompanionSession(Mock())
    references = Mock()
    references.catalogue.cached_season.return_value = None
    coach = MatchCoach(session, references, Mock())

    async def check():
        await session.companion(action="start")
        await coach.coach(snapshot={"round": "3-2", "augment_picks": ["存心失利"], "augment_pick_round": "3-2"})
        await coach.coach(snapshot={"round": "4-3", "gold": 32})
        question = await coach.coach(snapshot={"round": "4-2"})
        assert question["status"] == "round_confirmation"
        assert question["rules"]["priority"] == "clarify"
        assert (await coach.coach(snapshot={"gold": 25}))["status"] == "match_confirmation"

        updated = await coach.coach(snapshot={"round": "4-2", "round_corrected": True})
        assert updated["facts"]["round"] == "4-2"
        assert not session.match_needs_confirmation
        review = await session.companion(action="review", round="3-2")
        assert review["key_rounds"][0]["selected_augments"] == ["存心失利"]

        await session.companion(action="new_match")
        assert (await coach.coach(snapshot={"round": "2-1"}))["facts"] == {"round": "2-1"}
        assert (await session.companion(action="review", round="3-2"))["status"] == "no_review"

    asyncio.run(check())


def test_purchase_receipt_deduplicates_and_requires_recount_on_round_change():
    match = MatchContext()
    assert match.update({
        "round": "4-2", "gold": 32, "shop": ({"name": "金克丝", "cost": 4},), "pairs": ("金克丝",),
        "chase": {"champion": "金克丝", "target_stars": 3, "own": 5, "match_gold_floor": 30},
    }, "player", 1)
    old_reference = match.view(1)[0]["chase"]["own_reference"]
    purchase = {"round": "4-2", "chase": {"purchase": {"basis": old_reference, "copies": 1}}}
    assert match.record_chase_purchase(purchase, "player", 2) == "recorded"
    facts, _ = match.view(2)
    assert facts["chase"]["own"] == 6
    assert facts["pairs"] == []
    assert "gold" not in facts and "shop" not in facts
    assert match.record_chase_purchase(purchase, "player", 3) == "already_recorded"
    assert match.view(3)[0]["chase"]["own"] == 6

    new_reference = facts["chase"]["own_reference"]
    purchase = {"round": "4-3", "chase": {"purchase": {"basis": new_reference, "copies": 1}}}
    assert match.record_chase_purchase(purchase, "player", 4) == "new_round"
    facts, _ = match.view(4)
    assert facts["round"] == "4-3"
    assert facts["chase"] == {"champion": "金克丝", "target_stars": 3, "match_gold_floor": 30}
    assert match.record_chase_purchase(purchase, "player", 5) == "recount"


def test_shop_expires_before_player_numbers_and_recent_numbers_survive_conflicting_screen():
    match = MatchContext()
    assert match.update({"round": "3-2", "gold": 26, "shop": ({"name": "金克丝"},)}, "player", 100)
    assert not match.update({"gold": 30}, "screen", 99)
    assert match.update({"gold": 25}, "screen", 110)
    assert match.view(122)[0] == {"round": "3-2", "gold": 26}
    assert match.number_conflicts() == {"gold": 25}
    assert match.update({"gold": 25}, "screen", 136)
    facts, observations = match.view(136)
    assert facts["gold"] == 25
    assert observations["gold"]["source"] == "screen"
    assert not match.number_conflicts()


def test_correcting_a_round_with_a_purchase_waits_for_a_new_holdings_total():
    match = MatchContext()
    assert match.update({"round": "4-3", "chase": {"champion": "金克丝", "own": 5}}, "player", 1)
    old_reference = match.view(1)[0]["chase"]["own_reference"]
    corrected = {"round": "4-2", "round_corrected": True,
                 "chase": {"purchase": {"basis": old_reference, "copies": 1}}}
    assert match.record_chase_purchase(corrected, "player", 2) == "new_round"
    facts, _ = match.view(2)
    assert facts["round"] == "4-2" and facts["chase"] == {"champion": "金克丝"}
    assert match.record_chase_purchase(corrected, "player", 3) == "recount"


def test_augment_correction_replaces_only_the_named_pick_and_is_idempotent():
    match = MatchContext()
    assert match.update({"round": "2-1", "augment_picks": ("珠光莲花 I",), "augment_pick_round": "2-1"}, "player", 1)
    assert match.update({"round": "3-2", "augment_picks": ("高级贷款",), "augment_pick_round": "3-2"}, "player", 2)
    assert not match.correct_augment("3-2", "不同选项", "存心失利", 3)
    assert match.correct_augment("3-2", "高级贷款", "存心失利", 4)
    assert match.correct_augment("3-2", "高级贷款", "存心失利", 5)
    assert match.review.entries("3-2")[0]["selected_augments"] == ["存心失利"]
    assert match.review.entries("2-1")[0]["selected_augments"] == ["珠光莲花 I"]
    assert match.view(5)[0]["augment_picks"] == ["珠光莲花 I", "存心失利"]


def test_future_augment_pick_needs_clarification_before_recording_or_clearing_the_panel():
    session = CompanionSession(Mock())
    references = Mock()
    references.catalogue.cached_season.return_value = None
    coach = MatchCoach(session, references, Mock())

    async def check():
        await session.companion(action="start")
        panel = [{"name": "珠光莲花 I"}]
        await coach.coach(focus="augment_observation", snapshot={"round": "2-1", "augment_options": panel})
        revision = session.match_revision
        future = {"augment_pick_round": "4-2", "augment_picks": ["金蛋"], "augment_options": []}
        question = await coach.coach(snapshot=future)
        assert question["status"] == "clarify" and question["rules"]["priority"] == "clarify"
        assert "4-2" in question["rules"]["question"]
        assert session.match_revision == revision
        assert not session.match.review.entries("4-2")
        current = await coach.coach(focus="augment_observation")
        assert current["facts"] == {"round": "2-1", "augment_options": panel}

        advanced = await coach.coach(snapshot={**future, "round": "4-2"})
        assert advanced["facts"]["augment_picks"] == ["金蛋"]
        assert session.match.review.entries("4-2")[0]["selected_augments"] == ["金蛋"]
        backfill = await coach.coach(snapshot={"augment_pick_round": "2-1", "augment_picks": ["珠光莲花 I"]})
        assert backfill["facts"]["augment_picks"] == ["金蛋", "珠光莲花 I"]
        assert session.match.review.entries("2-1")[0]["selected_augments"] == ["珠光莲花 I"]

    asyncio.run(check())


def test_spoken_corrections_keep_their_own_clocks_and_expire_without_the_old_roster():
    match = MatchContext()
    match.update({"round": "3-2", "board_complete": True, "board": (
        {"name": "安妮", "stars": 3}, {"name": "金克丝", "stars": 1, "equipment": ["大棒"]},
    )}, "screen", 100)
    match.update_stars(({"name": "金克丝", "stars": 2},), 150)
    match.update_equipment(({"name": "金克丝", "equipment": ["羊刀"]},), carry_reported=False, now=154)
    assert match.view(154)[0]["board"][1] == {"name": "金克丝", "stars": 2, "equipment": ["羊刀"]}
    match.prune(156)
    facts, provenance = match.view(156)
    assert facts == {"round": "3-2", "board": [{"name": "金克丝", "stars": 2, "equipment": ["羊刀"]}]}
    assert provenance["board"] == {"source": "player", "age_seconds": 6,
                                   "player_updates": [{"index": 0, "ages": {"stars": 6, "equipment": 2}}]}
    assert match.view(206)[0] == {"board": [{"name": "金克丝", "equipment": ["羊刀"]}]}
    assert match.view(210)[0] == {}


def test_reordered_screen_cannot_revert_player_fields_or_freeze_other_champions():
    match = MatchContext()
    match.update({"board": ({"name": "甲", "stars": 1}, {"name": "乙", "stars": 1})}, "screen", 100)
    match.update_stars(({"name": "甲", "stars": 2},), 154)
    match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=154)
    assert not match.update({"board": ({"name": "甲"},)}, "screen", 153)
    match.update({"board": ({"name": "乙", "stars": 3}, {"name": "甲", "stars": 1, "equipment": ["大棒"]})}, "screen", 155)
    assert match.view(163)[0]["board"] == [{"name": "乙", "stars": 3}, {"name": "甲", "stars": 2, "equipment": ["羊刀"]}]
    match.update({"board": ({"name": "乙", "stars": 3},)}, "screen", 165)
    assert match.view(165)[0]["board"][1] == {"name": "甲", "stars": 2, "equipment": ["羊刀"]}
    match.update({"board": ({"name": "甲", "stars": 3},)}, "screen", 190)
    assert match.view(190)[0]["board"] == [{"name": "甲", "stars": 3}]


def test_next_round_only_keeps_recent_report_for_one_reobserved_holder():
    for units, expected in (
        (({"name": "甲", "stars": 2},), ["羊刀"]),
        (({"name": "甲", "equipment": ["青龙刀"]},), ["青龙刀"]),
        (({"name": "甲"}, {"name": "甲"}), None),
        (({"name": "乙"},), None),
    ):
        match = MatchContext()
        match.update({"round": "4-1", "board": ({"name": "甲", "stars": 1},)}, "screen", 10)
        match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=11)
        match.update({"round": "4-2", "board": units}, "screen", 12)
        current = match.view(12)[0]["board"]
        assert current[0].get("equipment") == expected
        assert current[0].get("stars") == units[0].get("stars")
        assert len(current) == len(units)
        assert not match.update({"round": "4-1", "board": ({"name": "甲"},)}, "screen", 10)


def test_same_name_or_changed_location_never_inherits_an_unrelated_correction():
    for replacement in (
        {"board": ({"name": "甲"}, {"name": "甲"})},
        {"board": ({"name": "乙"},), "bench": ({"name": "甲"},)},
        {"board": ({"name": "乙"},), "board_complete": True},
        {"board": ({"name": "甲", "form": "另一形态"},)},
    ):
        match = MatchContext()
        match.update({"round": "3-2", "board": ({"name": "甲"},)}, "screen", 1)
        match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=2)
        match.update(replacement, "screen", 3)
        facts = match.view(3)[0]
        assert facts["board"] == list(replacement["board"]) and "羊刀" not in str(facts)


def test_unclear_transfer_invalidates_equipment_but_keeps_explicit_star_update():
    match = MatchContext()
    match.update({"round": "3-2", "bench": ({"name": "甲"},)}, "screen", 100)
    match.update_stars(({"name": "甲", "stars": 2},), 150)
    match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=151)
    match.update({"equipment_changed": True}, "player", 152)
    assert match.view(160)[0]["bench"] == [{"name": "甲", "stars": 2}]
    match.update({"round": "3-3"}, "screen", 161)
    assert match.view(161)[0] == {"round": "3-3"}


def test_equipment_from_a_screen_expires_before_unit_identity_and_spoken_corrections():
    match = MatchContext()
    match.update({"board": ({"name": "甲", "stars": 2, "equipment": ["羊刀"]}, {"name": "乙"})}, "screen", 1)
    match.update_equipment(({"name": "乙", "equipment": ["青龙刀"]},), carry_reported=False, now=2)
    assert match.view(7)[0]["board"][0]["equipment"] == ["羊刀"]
    assert match.view(7.1)[0]["board"] == [{"name": "甲", "stars": 2}, {"name": "乙", "equipment": ["青龙刀"]}]
    assert match.discard_screen_inventory(3, {})
    assert match.view(3)[0]["board"] == match.view(7.1)[0]["board"]


def test_partial_screen_only_retains_an_unseen_unit_while_its_correction_is_active():
    match = MatchContext()
    match.update({"board": ({"name": "甲"},)}, "screen", 100)
    match.update_stars(({"name": "甲", "stars": 2},), 110)
    match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=115)
    match.update({"board": ({"name": "乙"},)}, "screen", 140)
    match.prune(166)
    assert match.view(166)[0]["board"] == [{"name": "乙"}, {"name": "甲", "equipment": ["羊刀"]}]
    assert match.view(171)[0]["board"] == [{"name": "乙"}]


def test_seen_again_or_moved_is_independent_of_a_partial_screen_correction():
    match = MatchContext()
    match.update({"board": ({"name": "甲"},)}, "screen", 100)
    match.update_equipment(({"name": "甲", "equipment": ["羊刀"]},), carry_reported=False, now=105)
    match.update({"board": ({"name": "乙"},)}, "screen", 110)
    match.update({"board": ({"name": "甲"}, {"name": "乙"})}, "screen", 130)
    assert match.view(161)[0]["board"] == [{"name": "甲"}, {"name": "乙"}]
