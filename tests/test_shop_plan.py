"""One live budget for target units, follow-ups and the dedicated panel."""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import coach as coach_module
from plugin.plugins.jcc_yui_companion import companion as companion_module
from plugin.plugins.jcc_yui_companion import local_board, observation
from plugin.plugins.jcc_yui_companion import tactics as tactics_module
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import BoardReading, LocalBoardReader
from plugin.plugins.jcc_yui_companion.match_state import MatchContext
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.shop_advice import shop_rules
from plugin.plugins.jcc_yui_companion.shop_plan import lineup_holdings, purchase_plan
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

HEROES = {
    str(i): {"name": name, "price": 4, "heroType": 0, "showHeroTag": 1}
    for i, name in enumerate(("金克丝", "安妮", "扎克", "布隆", "阿卡丽(K/DA)", "阿卡丽(真实伤害)"), 101)
}
LINEUP = {"lineup_id": "1", "name": "测试阵容", "units": ["金克丝", "安妮", "布隆", "K/DA 阿卡丽"],
          "carries": [{"hero": "金克丝", "items": []}]}
FACTS = {"round": "4-1", "gold": 35, "health": 65, "pairs": ["金克丝", "安妮"],
         "shop": [{"name": "安妮", "cost": 3}, {"name": "金克丝", "cost": 4}]}


def test_buying_one_pair_leaves_only_one_gold_above_the_shared_reserve():
    plan = purchase_plan(FACTS, LINEUP, HEROES)
    pick, = plan["buys"]
    assert (pick["name"], pick["remaining"]) == ("金克丝", 31)
    other, = plan["deferred"]
    assert (other["name"], other["short"], other["reason"]) == ("安妮", 2, "budget")
    assert "还差 2 金" in shop_rules(plan)["reason"]
    richer = purchase_plan({**FACTS, "gold": 37}, LINEUP, HEROES)
    assert [pick["remaining"] for pick in richer["buys"]] == [33, 30]
    assert (richer["spend"], richer["remaining"]) == (7, 30)


@pytest.mark.parametrize("gold", [0, 3, 7, 19, 20, 25, 30, 34, 39, 99])
def test_no_card_or_gold_can_be_spent_twice(gold):
    facts = {**FACTS, "gold": gold, "reserve_gold": 20,
             "chase": {"champion": "金克丝", "own": 8, "target_stars": 3},
             "shop": [*FACTS["shop"], {"name": "金克丝", "cost": 1}, {"name": "布隆", "cost": 0}]}
    plan = purchase_plan(facts, LINEUP, HEROES)
    buys = plan["buys"]
    assert len(buys) == len({pick["name"] for pick in buys})
    assert plan["remaining"] == gold - sum(row["cost"] for row in buys) >= min(gold, 20)
    assert any(pick["cost"] == 0 for pick in buys)
    if gold >= 21:
        assert buys[0]["stars"] == 3 and buys[0]["prices"] == [1]
        assert "1 金" in shop_rules(plan)["next"]


def test_only_buy_verified_prices_and_identical_forms():
    facts = {"gold": 50, "health": 60, "board": [{"name": "阿卡丽(K/DA)", "stars": 1}],
             "bench": [{"name": "阿卡丽", "form": "K/DA", "stars": 1}],
             "shop": [{"name": "阿卡丽", "cost": 1}, {"name": "阿卡丽(真实伤害)", "cost": 1},
                      {"name": "阿卡丽(K/DA)", "cost": 4}, {"name": "安妮"}, {"name": "召唤物", "cost": 1}]}
    plan = purchase_plan(facts, LINEUP, HEROES)
    pick, = plan["buys"]
    assert pick["form"] == "K/DA" and pick["cost"] == 4
    assert {row["reason"] for row in plan["deferred"]} == {"form", "price", "unverified", "other"}
    assert plan["remaining"] == 46
    summary = lineup_holdings(LINEUP, facts)
    assert summary["board"] == summary["bench"] == ["K/DA 阿卡丽"]
    assert summary["gaps"] == [{"name": "K/DA 阿卡丽", "stars": 2, "count": 1}]
    assert not lineup_holdings(LINEUP, {"guide_units": facts["board"]})["has_records"]


@pytest.mark.parametrize("owned, target, count", [([1], 2, 2), ([2, 2], 3, 3), ([2, 2, 1], 3, 2), ([2, 2, 1, 1], 3, 1)])
def test_read_stars_and_leave_room_for_multiple_purchases(owned, target, count):
    facts = {"gold": 48, "board": [{"name": "安妮", "stars": owned[0]}],
             "bench": [{"name": "安妮", "stars": star} for star in owned[1:]],
             "shop": [{"name": "安妮", "cost": price} for price in (4, 1, 2)]}
    plan = purchase_plan(facts, LINEUP, HEROES)
    pick, = plan["buys"]
    assert (pick["stars"], pick["count"]) == (target, count)
    assert pick["prices"] == [1, 2, 4][:count]
    assert plan["check_slots"] == count - 1
    assert lineup_holdings(LINEUP, facts)["gaps"][0]["count"] == count
    full = purchase_plan({**facts, "bench_slots": 0, "open_slots": 3}, LINEUP, HEROES)
    assert bool(full["buys"]) == (count == 1)
    if count > 1:
        assert full["deferred"][0]["reason"] == "space"


def test_unknowns_pressure_zero_balance_and_target_have_separate_meanings():
    cards = [{"name": "布隆", "cost": 2}, {"name": "金克丝", "cost": 3}]
    facts = {"shop": cards, "gold": 35, "health": 52, "bench_slots": 1}
    plan = purchase_plan(facts, LINEUP, HEROES)
    assert plan["buys"][0]["name"] == "金克丝" and plan["deferred"][0]["reason"] == "space"
    assert "还没拿到" in shop_rules(plan)["next"]
    assert not purchase_plan(facts, None, HEROES)["buys"]
    assert not purchase_plan({**facts, "health": 8}, LINEUP, HEROES)["buys"]
    assert not purchase_plan({**FACTS, "health": 8, "gold": 7, "reserve_gold": 7}, LINEUP, HEROES)["buys"]
    assert purchase_plan({**FACTS, "health": 8, "gold": 7}, LINEUP, HEROES)["remaining"] == 0
    assert purchase_plan({**FACTS, "health": 0}, LINEUP, HEROES) is None
    assert "多少金" in shop_rules(purchase_plan({"shop": cards}, LINEUP, HEROES))["question"]
    assert "每张多少" in shop_rules(purchase_plan({"gold": 50, "shop": [{"name": "安妮"}]}, LINEUP, HEROES))["question"]


def setup():
    host = Mock()
    host.push_message.return_value = {"submitted": True}
    session = CompanionSession(host)
    # These planner tests simulate an active game while the capture backend is mocked.
    session._capture_problem = lambda: ""
    refs = ReferenceQueries(session)
    refs.catalogue.cached_rows = Mock(return_value=HEROES)
    refs.catalogue.lookup = AsyncMock(return_value={})
    session.local_board = LocalBoardReader(session, refs.catalogue)
    panel = TacticsPanel(session, refs)
    panel.lineups = {"mode": "browse", "entries": [LINEUP, {"lineup_id": "2", "name": "另一套", "units": ["扎克"]}]}
    assert panel.pick_lineup("1")["status"] == "ok"
    register_tools(host, session, refs, MatchCoach(session, refs, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    return session, panel, tools


def test_deferred_cost_is_measured_after_every_selected_purchase():
    facts = {**FACTS, "shop": [*FACTS["shop"], {"name": "布隆", "cost": 1}]}
    plan = purchase_plan(facts, LINEUP, HEROES)
    assert plan["remaining"] == 30
    assert plan["deferred"][0]["short"] == 3
    assert "还差 3 金" in shop_rules(plan)["reason"]


def test_player_shop_entry_points_follow_up_retarget_and_refresh():
    session, panel, tools = setup()

    async def check():
        ask = tools["jcc_coach"]
        answer = await ask(focus="shop", snapshot=FACTS)
        plan = answer["shop_plan"]
        state = panel.state()
        displayed = state["shop_plan"]
        assert displayed.pop("until_ms") > time.time() * 1000
        assert plan == displayed == (await tools["jcc_companion"](action="status"))["shop_plan"]
        follow = await tools["jcc_companion"](action="follow_up", follow_up="why")
        assert "还差 2 金" in follow["next"]
        assert "布隆" in (await ask(focus="target"))["rules"]["next"]
        token = state["explain_tokens"]["shop"]
        assert panel.explain("shop", token)["status"] == "submitted"
        assert "31 金" in session.host.push_message.call_args.kwargs["parts"][0]["text"]
        assert panel.pick_lineup("2")["status"] == "ok"
        assert panel.explain("shop", token)["status"] == "updated"
        assert session.follow_up("why", time.monotonic())["status"] == "clarify"
        assert (await ask(focus="shop"))["shop_plan"]["remaining"] == 32
        assert "target_progress" not in await ask(source="example", focus="shop", snapshot=FACTS)
        await ask(focus="shop", snapshot={"shop_changed": True})
        assert "shop_plan" not in panel.state()
        assert not panel.state()["advice"]
        assert session.match.review.entries(topic="shop")[0]["advice"]
        assert "gold" not in session.match.view(time.monotonic())[0]
        assert (await ask(focus="shop"))["rules"]["priority"] == "clarify"
        assert "shop_plan" not in await tools["jcc_companion"](action="status")

    asyncio.run(check())


def test_shop_feedback_retires_voice_tip_and_keeps_panel_and_chat_in_sync():
    session, panel, tools = setup()

    async def check():
        one = {"name": "金克丝", "stars": 1}
        answer = await tools["jcc_coach"](focus="shop", snapshot={**FACTS, "board": [one], "bench": [one]})
        token = panel.state()["shop_token"]
        assert token == answer["shop_token"]
        assert panel.record_shop_feedback(token, "bought")["status"] == "ok"
        state = panel.state()
        assert state["shop_feedback"]["status"] == "bought"
        assert all(gap["name"] != "金克丝" for gap in state["target_progress"]["gaps"])
        assert "shop_plan" not in state and "gold" not in state["facts"]
        assert panel.record_shop_feedback(token, "bought")["status"] == "updated"
        assert "shop" not in state["explain_tokens"]
        assert not session.last_decision
        chat = await tools["jcc_companion"](action="status")
        assert chat["shop_feedback"] == state["shop_feedback"]
        assert (await tools["jcc_coach"](focus="shop"))["rules"]["priority"] == "shop_feedback"
        assert panel.record_shop_feedback(state["shop_feedback"]["token"], "balance", 29)["status"] == "ok"
        assert panel.state()["facts"]["gold"] == 29

    asyncio.run(check())


def test_partial_purchase_uses_exact_price_and_can_be_corrected_after_the_next_reading():
    _, panel, tools = setup()

    async def check():
        ask = tools["jcc_coach"]
        jinx, annie = {"name": "金克丝", "stars": 1}, {"name": "安妮", "stars": 1}
        facts = {**FACTS, "gold": 40, "board": [jinx, annie], "bench": [jinx, annie],
                 "shop": [*FACTS["shop"], {"name": "金克丝", "cost": 2}]}
        await ask(focus="shop", snapshot=facts)
        active = panel.state()
        assert active["shop_plan"]["buys"][0]["buy_slots"] == [2]
        for invalid in ([2, 2], [3], [True], []):
            assert panel.record_shop_feedback(active["shop_token"], "bought", slots=invalid)["status"] == "invalid"
        assert panel.record_shop_feedback(active["shop_token"], "bought", slots=[2])["status"] == "ok"
        state = panel.state()
        report = state["shop_feedback"]
        assert report["selected"] == [2] and report["picks"][0]["prices"] == [2]
        assert [pick["name"] for pick in report["picks"]] == ["金克丝"]
        assert state["target_progress"]["gaps"] == [{"name": "安妮", "stars": 2, "count": 1}]
        history = await tools["jcc_companion"](action="review", review_topic="shop", round="4-1")
        assert history["key_rounds"][0]["shop_feedback"]["picks"] == report["picks"]
        assert panel.record_shop_feedback(report["token"], "bought", slots=[0, 2])["status"] == "ok"
        state = panel.state()
        assert not state["target_progress"]["gaps"]
        assert panel.record_shop_feedback(state["shop_feedback"]["token"], "bought", slots=[2])["status"] == "ok"
        await ask(focus="shop", snapshot={**FACTS, "round": "4-2", "gold": 41})
        new = panel.state()
        receipt = new["shop_feedback"]["token"]
        assert panel.record_shop_feedback(receipt, "balance", 18)["status"] == "invalid"
        assert panel.record_shop_feedback(receipt, "bought", slots=[0, 2])["status"] == "ok"
        amended = panel.state()
        assert [pick["name"] for pick in amended["shop_feedback"]["picks"]] == ["安妮", "金克丝"]
        assert amended["facts"]["gold"] == 41
        assert amended["shop_plan"]["buys"] == new["shop_plan"]["buys"]
        assert amended["shop_plan"]["deferred"] == new["shop_plan"]["deferred"]

    asyncio.run(check())


def test_shop_inputs_recalculate_the_same_row_without_recording_a_purchase():
    _, panel, tools = setup()

    async def check():
        ask = tools["jcc_coach"]
        facts = {key: value for key, value in FACTS.items() if key != "gold"}
        await ask(focus="shop", snapshot=facts)
        first = panel.state()
        assert first["shop_inputs"] == {} and first["shop_plan"]["gold"] is None
        token = first["shop_token"]
        assert panel.record_shop_feedback(token, "inputs", 35, bench_slots=13)["status"] == "invalid"
        assert panel.record_shop_feedback(token, "inputs", 35, reserve_gold=35, bench_slots=0)["status"] == "ok"
        state = panel.state()
        assert state["shop_inputs"] == {"gold": 35, "reserve_gold": 35, "bench_slots": 0}
        assert not state["shop_plan"]["buys"] and "shop_feedback" not in state
        assert panel.record_shop_feedback(token, "inputs", 38)["status"] == "updated"
        assert panel.record_shop_feedback(state["shop_token"], "inputs", reserve_gold=30)["status"] == "ok"
        state = panel.state()
        assert state["shop_plan"]["buys"][0]["name"] == "金克丝"
        assert (await ask(focus="shop"))["shop_plan"]["remaining"] == 31

    asyncio.run(check())


def test_shop_feedback_changes_only_the_next_round_and_allows_corrections():
    session, panel, tools = setup()

    async def check():
        await tools["jcc_coach"](focus="shop", snapshot=FACTS)
        token = panel.state()["shop_token"]
        assert panel.record_shop_feedback(token, "bought")["status"] == "ok"
        next_row = {**FACTS, "round": "4-2", "gold": 39, "pairs": ["金克丝"]}
        await tools["jcc_coach"](focus="shop", snapshot=next_row)
        state = panel.state()
        assert len(state["shop_plan"]["buys"]) == 2
        report = state["shop_feedback"]["token"]
        assert panel.record_shop_feedback(report, "still_losing")["status"] == "ok"
        assert panel.record_shop_feedback(report, "stabilized")["status"] == "updated"
        assert panel.record_shop_feedback(state["shop_token"], "bought")["status"] == "updated"
        state = panel.state()
        assert [row["name"] for row in state["shop_plan"]["buys"]] == ["金克丝"]
        assert state["shop_plan"]["deferred"][0]["reason"] == "pressure"
        assert (await tools["jcc_coach"](focus="shop"))["shop_plan"]["remaining"] == 35
        assert panel.record_shop_feedback(state["shop_feedback"]["token"], "stabilized")["status"] == "ok"
        assert len(panel.state()["shop_plan"]["buys"]) == 2
        await tools["jcc_coach"](focus="shop", snapshot={**next_row, "round": "4-3"})
        assert "shop_feedback" not in panel.state()

    asyncio.run(check())


def test_late_previous_shop_frame_and_feedback_cannot_replace_the_next_round():
    session, panel, tools = setup()

    async def check():
        ask = tools["jcc_coach"]
        jinx = {"name": "金克丝", "stars": 1}
        first_round = {**FACTS, "board": [jinx], "bench": [jinx]}
        await ask(focus="shop", snapshot=first_round)
        first = panel.state()
        old_shop_at = session.match.shop_window()[0]
        assert panel.record_shop_feedback(first["shop_token"], "bought")["status"] == "ok"
        old_feedback_token = panel.state()["shop_feedback"]["token"]

        # A screenshot captured before the purchase arrives after the player report.
        assert not session.match.update(first_round, "screen", old_shop_at)
        after_late_same_round = panel.state()
        assert after_late_same_round["facts"]["round"] == "4-1"
        assert "gold" not in after_late_same_round["facts"]
        assert "shop_plan" not in after_late_same_round

        next_round = {
            **FACTS, "round": "4-2", "gold": 38, "health": 56, "pairs": ["布隆"],
            "board": [{"name": "金克丝", "stars": 2}, {"name": "布隆", "stars": 1}],
            "bench": [{"name": "布隆", "stars": 1}],
            "shop": [{"name": "布隆", "cost": 3}, {"name": "梅尔", "cost": 5}],
        }
        await ask(focus="shop", snapshot=next_round)
        current = panel.state()
        assert current["facts"]["round"] == "4-2"
        assert current["facts"]["gold"] == 38
        assert current["shop_feedback"]["round"] == "4-1"
        assert current["shop_feedback"]["outcome"] == ""
        next_plan = current["shop_plan"]

        # The same stale 4-1 frame arrives after the newer 4-2 state has been accepted.
        assert not session.match.update(first_round, "screen", old_shop_at)
        assert panel.state()["facts"]["round"] == "4-2"
        assert panel.state()["facts"]["gold"] == 38
        assert panel.record_shop_feedback(old_feedback_token, "still_losing")["status"] == "updated"
        after_stale_feedback = panel.state()
        assert after_stale_feedback["shop_feedback"]["outcome"] == ""
        assert after_stale_feedback["shop_plan"]["buys"] == next_plan["buys"]

    asyncio.run(check())


def test_corrected_purchase_retires_shop_narration_even_during_message_preparation(monkeypatch):
    session, panel, tools = setup()
    board = observation.BoardObservation(session.host, session)
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    monkeypatch.setattr(board, "_capture", AsyncMock())
    session.start_watching(time.monotonic())

    async def read(round_, gold, health, pairs, shop):
        session.screen_observation = ScreenObservation(round_, time.monotonic())
        return await tools["jcc_coach"](
            source="screen", focus="auto", observation_id=round_,
            screen_context={"view": "own_board", "evidence": "我方标识"},
            snapshot={"round": round_, "health": health, "gold": gold, "pairs": pairs, "shop": shop},
        )

    prepare = board._narration_text
    prepared = []

    def correct_while_preparing(decision):
        text = prepare(decision)
        prepared.append(text)
        if len(prepared) == 1:
            token = panel.state()["shop_token"]
            assert panel.record_shop_feedback(token, "bought", slots=[0])["status"] == "ok"
            receipt = panel.state()["shop_feedback"]["token"]
            assert panel.record_shop_feedback(receipt, "bought", slots=[1])["status"] == "ok"
        return text

    monkeypatch.setattr(board, "_narration_text", correct_while_preparing)

    async def check():
        await read("4-1", 40, 65, FACTS["pairs"], FACTS["shop"])
        await board.observe_board()
        assert prepared and "金克丝" in prepared[0]
        assert panel.state()["shop_feedback"]["selected"] == [1]
        assert "gold" not in panel.state()["facts"]
        session.host.push_message.assert_not_called()
        assert not session.pending_tip
        assert not panel.state()["event_narration"]["pending_count"]

        await read("4-2", 38, 63, ["布隆"], [{"name": "布隆", "cost": 3}])
        turn = session.live.latest_analysis
        late = await tools["jcc_coach"](
            source="screen", focus="auto", observation_id="4-1",
            screen_context={"view": "own_board", "evidence": "旧画面"},
            snapshot={**FACTS, "gold": 40},
        )
        assert late["status"] == "expired" and session.live.latest_analysis == turn
        current = panel.state()
        assert current["shop_plan"]["remaining"] == 35 and current["shop_source"] == "screen"
        await board.observe_board()
        session.host.push_message.assert_called_once()
        message = session.host.push_message.call_args.kwargs["parts"][0]["text"]
        assert "布隆" in message and "金克丝" not in message and "安妮" not in message
        await tools["jcc_coach"](source="player", focus="shop")
        assert session.live.player_recently_spoke(time.monotonic())
        session.reset_match()
        fresh = panel.state()
        assert "shop_feedback" not in fresh and "shop_plan" not in fresh
        assert not fresh["event_narration"]["pending_count"]
        assert panel.record_shop_feedback(current["shop_feedback"]["token"], "skipped")["status"] == "updated"

    asyncio.run(check())


def test_skipped_row_stays_quiet_until_refresh_and_an_old_edit_cannot_buy_the_new_row():
    session, panel, tools = setup()
    ask = tools["jcc_coach"]
    asyncio.run(ask(focus="shop", snapshot=FACTS))
    assert panel.record_shop_feedback(panel.state()["shop_token"], "skipped")["status"] == "ok"
    assert panel.state()["facts"]["gold"] == 35
    assert "shop_plan" not in asyncio.run(ask(focus="auto", snapshot=FACTS))
    assert "shop_plan" not in panel.state()
    asyncio.run(ask(focus="shop", snapshot={**FACTS, "shop_changed": True}))
    state = panel.state()
    assert state["shop_plan"]["remaining"] == 31
    assert panel.record_shop_feedback(state["shop_feedback"]["token"], "bought")["status"] == "ok"
    assert panel.state()["shop_plan"]["remaining"] == 31
    session.reset_match()
    assert "shop_feedback" not in panel.state()


@pytest.mark.parametrize("change", ["opponent", "combat", "new_reading", "expired", "round", "conflict"])
def test_new_evidence_retires_screen_plan_and_explanation(change, monkeypatch):
    session, panel, tools = setup()
    now = time.monotonic() - .15
    session.start_watching(now)
    session.match_board_pid = 123
    reader = session.local_board
    fingerprint = bytes(336)
    session.screen_observation = ScreenObservation("own", now, fingerprint=fingerprint, requested=True)
    values = {"gold": 35, "round": "4-1", "shop": ["安妮", "金克丝"], "shop_prices": [3, 4]}
    reader.reading = BoardReading(values, now, fingerprint, reader._context(), "")
    answer = asyncio.run(tools["jcc_coach"](
        source="screen", focus="shop", observation_id="own", screen_context={"view": "own_board", "evidence": "我方标识"},
        snapshot={"health": 65, "pairs": FACTS["pairs"]},
    ))
    assert answer["shop_plan"]["remaining"] == 31
    state = panel.state()
    token = state["explain_tokens"]["shop"]
    if change == "expired":
        def monotonic():
            return now + 6.5

        clock = SimpleNamespace(monotonic=monotonic)
        monkeypatch.setattr(companion_module, "time", clock)
        monkeypatch.setattr(coach_module, "time", clock)
        monkeypatch.setattr(tactics_module, "time", clock)
        monkeypatch.setattr(session.live, "clock", monotonic)
    elif change == "round":
        session.match.update({"round": "4-2"}, "player", now + .01)
    elif change == "conflict":
        session.match.update({"gold": 31}, "player", now + .01)
        session.match.update({"gold": 35}, "screen", now + .02)
    elif change == "new_reading":
        reader.reading = BoardReading(values, now + .01, fingerprint, reader._context(), "")
    else:
        session.screen_observation.screen = {"view": "opponent_board" if change == "opponent" else "own_combat"}
    changed = panel.state()
    assert "shop_plan" not in changed
    if change == "conflict":
        assert "gold" not in changed["shop_inputs"]
    else:
        assert "shop_inputs" not in changed
    assert panel.record_shop_feedback(state["shop_token"], "bought")["status"] == "updated"
    assert "shop_plan" not in asyncio.run(tools["jcc_companion"](action="status"))
    assert "shop_plan" not in asyncio.run(tools["jcc_coach"](focus="shop"))
    assert panel.explain("shop", token)["status"] == "updated"
    assert session.follow_up("why", time.monotonic())["status"] == "clarify"
    session.host.push_message.assert_not_called()
    if change == "conflict":
        assert panel.record_shop_feedback(changed["shop_token"], "inputs", 31)["status"] == "ok"
        assert panel.state()["shop_plan"]["gold"] == 31


@pytest.mark.parametrize("old_gold, local_gold", [(True, None), (False, 19)])
def test_mismatched_screen_money_is_not_a_fresh_budget(old_gold, local_gold):
    session, panel, tools = setup()
    now = time.monotonic() - .2
    session.start_watching(now)
    session.match_board_pid = 123
    reader = session.local_board
    fingerprint = bytes(336)
    session.screen_observation = ScreenObservation("own", now, fingerprint=fingerprint, requested=True)
    values = {"shop": ["安妮", "金克丝"], "shop_prices": [3, 4]}
    if old_gold:
        session.match.update({"gold": 38}, "screen", now - 10)
    else:
        values["gold"] = local_gold
    reader.reading = BoardReading(values, now, fingerprint, reader._context(), "")
    answer = asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="own", screen_context={"view": "own_board", "evidence": "我方标识"},
        snapshot={"health": 65, "pairs": FACTS["pairs"], **({} if old_gold else {"gold": 38})},
    ))
    assert answer["rules"]["priority"] == "clarify"
    assert not panel.state()["shop_plan"]["buys"]
    assert not session.pending_tip


def test_unclear_local_scan_retires_screen_shop_before_narration(monkeypatch):
    session, panel, tools = setup()
    reader = session.local_board
    window = Window(1, 123)
    frame = Frame(b"transition", bytes(336), window)
    monkeypatch.setattr(local_board, "foreground_board", lambda *_: window)
    reader.ocr.read = Mock(return_value={})
    now = time.monotonic() - .2
    session.start_watching(now)
    session.match_board_pid = window.process_id
    session.screen_observation = ScreenObservation("own", now, fingerprint=frame.fingerprint)

    async def check():
        await tools["jcc_coach"](
            source="screen", focus="auto", observation_id="own",
            screen_context={"view": "own_board", "evidence": "我方标识"}, snapshot=FACTS,
        )
        token = panel.state()["shop_token"]
        assert session.pending_tip
        await reader.schedule(frame, captured_at=now + .1)
        assert not session.pending_tip
        assert not any(event["type"] == "tactical_tip" for event in session.recent_events)
        paused = panel.state()
        assert paused["local_board"]["status"] == "unclear" and "shop_plan" not in paused
        assert "shop_plan" not in await tools["jcc_companion"](action="status")
        assert panel.record_shop_feedback(token, "bought")["status"] == "updated"
        assert reader.schedule(frame, captured_at=now, requested=True) is None
        assert "shop_plan" not in await tools["jcc_coach"](focus="shop")
        await tools["jcc_coach"](source="player", focus="shop", snapshot=FACTS)
        await reader.schedule(frame, captured_at=time.monotonic(), requested=True)
        assert panel.state()["shop_plan"]["remaining"] == 31
        await reader.close()

    asyncio.run(check())


def test_replacing_target_removes_queued_shop_voice_and_stale_catalogue_is_reference_only():
    session, panel, tools = setup()
    now = time.monotonic()
    session.start_watching(now)
    session.screen_observation = ScreenObservation("own", now)
    answer = asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="own", screen_context={"view": "own_board", "evidence": "我方标识"},
        snapshot=FACTS,
    ))
    assert answer["rules"]["champion"] == "金克丝" and session.pending_tip
    panel.clear_target()
    assert not session.pending_tip
    panel.lineups["stale"] = True
    assert panel.pick_lineup("1")["status"] == "ok"
    assert "target_progress" not in panel.state()
    assert panel.state()["shop_plan"]["buys"][0]["name"] == "安妮"


def test_chase_receipt_prevents_a_stale_pair_from_being_bought_again():
    unit = {"name": "金克丝", "stars": 1}
    facts = {**FACTS, "board": [unit], "bench": [unit], "shop": [{"name": "金克丝", "cost": 2}],
             "chase": {"champion": "金克丝", "own": 3, "target_stars": 3}}
    assert not purchase_plan(facts, LINEUP, HEROES)["buys"]


def test_changed_shop_with_no_new_gold_drops_old_money_and_bench_space():
    match = MatchContext()
    match.update({**FACTS, "bench_slots": 1, "reserve_gold": 30}, "player", 101)
    match.update({"shop_changed": True, "shop": FACTS["shop"]}, "player", 102)
    facts, _ = match.view(102)
    assert "gold" not in facts and "bench_slots" not in facts and facts["reserve_gold"] == 30
    assert not purchase_plan(facts, LINEUP, HEROES)["buys"]
    match.update({"round": "4-2"}, "player", 103)
    assert "reserve_gold" not in match.view(103)[0]
