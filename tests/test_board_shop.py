"""Verify that a locally observed shop is usable for one short-lived decision."""

import asyncio
import time
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image, ImageDraw
from plugin.plugins.jcc_yui_companion.board_ocr import Label, parse_board
from plugin.plugins.jcc_yui_companion.board_shop import checked_offers, local_offers, shop_upgrades
from plugin.plugins.jcc_yui_companion.catalogue_entries import normalize
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import BoardReading, LocalBoardReader
from plugin.plugins.jcc_yui_companion.match_state import MatchContext
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

HEROES = {
    str(i): {"name": name, "price": 4, "heroType": 0, "showHeroTag": 1}
    for i, name in enumerate(("金克丝", "安妮", "扎克", "阿卡丽(K/DA)", "阿卡丽(真实伤害)"), 101)
}
ROUND = Label("3-2", .99, 600, 12, 650, 35)
OWN = {"view": "own_board", "evidence": "我方标识"}
FINGERPRINT = bytes(336)


def box(name, left, score=.99):
    return Label(name, score, left, 670, left + len(name) * 17, 690)


@pytest.mark.parametrize("labels, expected", [
    ([box("金克丝", 220), box("安妮", 222), box("扎克", 440)], ["扎克"]),
    ([box("金克丝", 220), box("金克丝", 222), box("金克丝", 440)], ["金克丝", "金克丝"]),
    ([box("金", 220), box("克丝", 240), box("扎克", 440)], ["金克丝", "扎克"]),
    ([box("金", 220), box("克丝", 310), box("扎克", 440)], ["扎克"]),
    ([box("金克丝4", 220), box("安妮2金", 440)], ["金克丝", "安妮"]),
    ([box("金克丝4", 220, .93), box("安妮2星", 440), box("扎克", 660)], ["扎克"]),
    ([box("阿卡丽(K/DA)", 220), box("阿卡丽(真实伤害)", 440)], ["阿卡丽(K/DA)", "阿卡丽(真实伤害)"]),
    ([box("未知名", 220), box("安妮", 440, .87)], []),
    ([box("金克丝", 180 + i * 150) for i in range(6)], []),
])
def test_shop_requires_unambiguous_season_names(labels, expected):
    with Image.new("RGB", (1280, 720)) as image:
        result = parse_board(image, [ROUND, *labels], HEROES, {})
        assert result.get("shop", []) == expected
        assert "shop_prices" not in result


@pytest.mark.parametrize("result, expected", [
    ([("4", .99), ("4", .99), ("2", .99), ("2", .99)], [4, 2]),
    ([("4", .99), ("4", .91), ("2", .99), ("3", .99)], None),
    ([("1", .99), ("7", .99), ("0", .99), ("0", .99)], [None, 0]),
    ([("21", .99), ("21", .99), ("2", .99), ("2", .99)], [None, 2]),
    ([("1", .99), ("1", .99)], None),
    (RuntimeError("engine failure"), None),
])
def test_prices_need_a_coin_and_two_consistent_digit_reads(result, expected):
    recognize = Mock(return_value=(result, 0))
    if isinstance(result, Exception):
        recognize.side_effect = result
    labels = [ROUND, box("金克丝", 205), box("安妮", 405)]
    with Image.new("RGB", (1280, 720), "#233346") as image:
        draw = ImageDraw.Draw(image)
        for x in (340, 540):
            draw.rectangle((x + 11, 673, x + 19, 686), fill="#ffedcd")
        assert "shop_prices" not in parse_board(image, labels, HEROES, {}, recognize_prices=recognize)
        recognize.assert_not_called()
        for x in (340, 540):
            draw.ellipse((x - 6, 674, x + 6, 686), fill="#eec258")
        values = parse_board(image, labels, HEROES, {}, recognize_prices=recognize)
        assert "gold" not in values and values["shop"] == ["金克丝", "安妮"]
        assert values.get("shop_prices") == expected
        assert len(recognize.call_args.args[0]) == 4


def test_unknown_or_conflicting_prices_do_not_create_a_confirmed_upgrade():
    values = {"shop": ["金克丝", "金克丝"], "shop_prices": [4, 3]}
    assert checked_offers(values, ({"name": "金克丝"},)) == ({"name": "金克丝"},)
    assert checked_offers(values, ({"name": "金克丝", "cost": 1},)) == ()
    assert checked_offers(values, ({"name": "扎克", "cost": 4},)) == ()
    assert checked_offers(values, ({"name": "金克丝", "cost": 3},) * 2) == ({"name": "金克丝", "cost": 3},)
    assert local_offers({**values, "shop_prices": [3]}) == ({"name": "金克丝"},) * 2
    facts = {"gold": 40, "pairs": ["金克丝"], "shop": [{"name": "金克丝"}]}
    assert not shop_upgrades(facts, {**values, "gold": 40}, HEROES, normalize)


def test_duplicate_shop_cards_keep_both_prices_for_a_three_star_purchase():
    values = {"shop": ["金克丝", "金克丝"], "shop_prices": [4, 3], "gold": 26}
    cards = checked_offers(values, ({"name": "金克丝"},) * 2)
    assert cards == ({"name": "金克丝", "cost": 4}, {"name": "金克丝", "cost": 3})
    assert checked_offers(values, cards[::-1]) == cards
    assert checked_offers(values, ({"name": "金克丝"}, cards[0])) == cards
    partial = {"shop": ["金克丝"] * 3, "shop_prices": [4, 3, 2]}
    assert checked_offers(partial, ({"name": "金克丝"}, cards[0])) == (cards[0], {"name": "金克丝"})
    facts = {"gold": 26, "health": 6, "shop": cards,
             "chase": {"champion": "金克丝", "own": 7, "target_stars": 3, "match_gold_floor": 20}}
    offer, = shop_upgrades(facts, values, HEROES, normalize)
    assert (offer["stars"], offer["count"], offer["cost"], offer["remaining"], offer["floor"]) == (3, 2, 7, 19, 20)
    assert not shop_upgrades({**facts, "gold": 33}, values, HEROES, normalize)
    assert not shop_upgrades({**facts, "health": 0}, values, HEROES, normalize)
    assert not shop_upgrades(facts, {**values, "shop_prices": [4, None]}, HEROES, normalize)


def test_two_forms_keep_separate_prices_and_use_only_the_matching_pair():
    values = {"shop": ["阿卡丽(真实伤害)", "阿卡丽(K/DA)"], "shop_prices": [1, 4], "gold": 40}
    member = {"name": "阿卡丽", "form": "K/DA", "stars": 1}
    facts = {"gold": 40, "board": [member], "bench": [member], "shop": local_offers(values)}
    offer, = shop_upgrades(facts, values, HEROES, normalize)
    assert (offer["form"], offer["cost"]) == ("K/DA", 4)


def test_ambiguous_form_never_upgrades_from_unidentified_pairs_of_one_star_units():
    values = {"shop": ["阿卡丽", "安妮"], "shop_prices": [4, 2], "gold": 40}
    member = {"name": "阿卡丽", "stars": 1}
    facts = {"gold": 40, "board": [member], "bench": [member], "shop": local_offers(values)}
    assert not shop_upgrades(facts, values, HEROES, normalize)


@pytest.mark.parametrize("source, kept", [("player", True), ("screen", False)])
def test_new_own_board_and_time_only_clear_screen_offers_early(source, kept):
    match = MatchContext()
    match.update({"shop": ({"name": "安妮"},)}, source, 100)
    assert ("shop" in match.view(107)[0]) == kept
    assert not match.discard_screen_inventory(99, {})
    assert match.discard_screen_inventory(101, {}) != kept
    assert ("shop" in match.view(101)[0]) == kept
    assert "shop" not in match.view(121)[0]


@pytest.mark.parametrize("gold, priority", [(40, "buy_upgrade"), (32, "hold_shop_offer"), (2, "hold_shop_offer")])
def test_panel_chat_and_coach_agree_until_shop_changes(gold, priority, monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    # The board and shop data below are mocked, so allow the test to enter watch mode on Linux.
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    refs = ReferenceQueries(session)
    reader = session.local_board = LocalBoardReader(session, refs.catalogue)
    coach = MatchCoach(session, refs, host.logger)
    panel = TacticsPanel(session, refs)
    refs.catalogue.cached_rows = Mock(return_value=HEROES)
    refs.catalogue.lookup = AsyncMock(return_value={})
    register_tools(host, session, refs, coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    now = time.monotonic() - .25
    session.start_watching(now)
    session.match_board_pid = 123
    session.screen_observation = ScreenObservation("one", now, fingerprint=FINGERPRINT)
    values = {"round": "3-2", "gold": gold, "shop": ["金克丝", "安妮", "金克丝"], "shop_prices": [4, 2, 3]}
    reader.reading = BoardReading(values, now, FINGERPRINT, reader._context(), "")
    assert not panel.state()["shop_upgrades"]
    response = asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="one", screen_context=OWN,
        snapshot={"pairs": ["金克丝"], "health": 65},
    ))
    assert response["rules"]["priority"] == priority
    if priority == "buy_upgrade":
        assert response["rules"]["spend_gold"] == 3
    state = panel.state()
    assert state["shop_upgrades"] == [{
        "name": "金克丝", "form": "", "stars": 2, "count": 1, "cost": 3, "remaining": gold - 3, "floor": 30,
    }]
    assert state["shop_until_ms"] > time.time() * 1000
    chat = asyncio.run(tools["jcc_companion"](action="status"))
    assert chat["shop_upgrades"] == state["shop_upgrades"]
    assert "shop_prices" in chat["answer_guide"]
    assert "shop" not in reader.view(now + 6.1)
    assert not reader.shop_options(now + 6.1, response["facts"])
    assert reader.view(now + 6.1)["gold"] == gold
    if session.pending_tip:
        session.expire_tip(now + 6.1)
        assert not session.pending_tip
    session.screen_observation = ScreenObservation("two", time.monotonic(), fingerprint=FINGERPRINT)
    assert "shop" not in panel.state()["local_board"]
    assert not panel.state()["shop_upgrades"]
    after = asyncio.run(tools["jcc_coach"](
        source="screen", focus="position", observation_id="two", screen_context=OWN, snapshot={"round": "3-2"},
    ))
    assert "shop" not in after["facts"]
    assert not asyncio.run(tools["jcc_companion"](action="status")).get("shop_upgrades")
