import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, coach, tactics
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.event_narration import NarrationSettings
from plugin.plugins.jcc_yui_companion.personas import PERSONAS
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactical_cues import tactical_cue, tactical_decision
from plugin.plugins.jcc_yui_companion.tactical_dialogue import analysis_decision
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools
from plugin.sdk.plugin import SdkError


def setup():
    host = Mock()
    host.config.set = AsyncMock()
    host.push_message.return_value = {"submitted": True}
    session = CompanionSession(host)
    session.mode = "quiet"
    refs = ReferenceQueries(session)
    panel = TacticsPanel(session, refs)
    coach = MatchCoach(session, refs, host.logger)
    register_tools(host, session, refs, coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    return session, refs, panel, tools


def gear():
    return {
        "actions": [{"item": "羊刀", "champion": "金克丝", "availability": "craft", "location": "board"}],
        "comparisons": [
            {"item": "羊刀", "champion": "金克丝", "recommended": True},
            {"item": "不适配", "champion": "金克丝", "recommended": False},
            {"item": "无尽", "champion": "金克丝", "recommended": True, "availability": "reference"},
        ],
    }, {"priority": "equipment_pick", "next": "先合羊刀给金克丝。", "reason": "她能持续叠攻速。"}


def test_manual_explanation_binds_the_current_result_and_followups_to_the_same_match():
    session, refs, panel, tools = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    plugin = SimpleNamespace(tactics=panel)

    async def check():
        await panel.load_equipment({})
        token = panel.state()["explain_tokens"]["equipment"]
        assert not session.host.push_message.called
        assert (await YuiJccCompanion.tactics_explain(plugin, "equipment", "wrong")).is_err()
        assert not session.host.push_message.called
        assert (await YuiJccCompanion.tactics_explain(plugin, "equipment", token)).unwrap()["status"] == "submitted"
        assert panel.explain("equipment", token)["status"] == "duplicate"
        session.host.push_message.assert_called_once()
        notice = session.host.push_message.call_args.kwargs
        assert notice["target_lanlan"] == "YUI" and notice["ai_behavior"] == "respond"
        assert "羊刀" in notice["parts"][0]["text"] and "攻速" in notice["parts"][0]["text"]
        assert panel.state()["explanation"] == {"token": token, "status": "submitted"}
        for intent, expected in (("recipient", "金克丝"), ("why", "攻速"), ("alternative", "无尽"),
                                 ("recipient", "无尽"), ("repeat", "无尽"), ("alternative", "羊刀")):
            answer = await tools["jcc_companion"](action="follow_up", follow_up=intent)
            assert expected in answer["next"]
        await panel.load_equipment({})
        assert panel.explain("equipment", token)["status"] == "updated"
        await session.companion(action="new_match")
        assert not panel.state()["explain_tokens"] and not panel.state()["explanation"]
        assert (await tools["jcc_companion"](action="follow_up", follow_up="why"))["status"] == "clarify"

    asyncio.run(check())


def test_auto_explanation_is_opt_in_coalesced_and_never_triggered_by_a_refresh():
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())

    async def check():
        assert not session.auto_explain
        await session.set_auto_explain(True)
        session.host.config.set.assert_awaited_once_with("companion.auto_explain", True, timeout=3.0)
        session.host.config.set.side_effect = SdkError("save failed")
        assert (await session.set_auto_explain(False)).is_err and session.auto_explain
        await panel.load_equipment({}, refresh=True)
        panel.state()
        assert not session.host.push_message.called
        await panel.load_equipment({})
        await panel.load_equipment({})
        session.host.push_message.assert_called_once()
        session.reset_match()
        session.event_narration.configure(NarrationSettings(preview=True))
        await panel.load_equipment({})
        session.event_narration.configure(NarrationSettings(muted_events=frozenset({"tactical_tip"})))
        await panel.load_equipment({})
        session.host.push_message.assert_called_once()

    asyncio.run(check())


@pytest.fixture
def clock(monkeypatch):
    clock = SimpleNamespace(now=time.monotonic())
    monkeypatch.setattr(tactics, "time", SimpleNamespace(monotonic=lambda: clock.now))
    return clock


@pytest.mark.parametrize("boundary", ["new_match", "exit_resume", "same_match"])
def test_automatic_explanation_cooldown_is_scoped_to_the_current_board(clock, boundary):
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())

    async def check():
        await session.set_auto_explain(True)
        await panel.load_equipment({})
        session.host.push_message.assert_called_once()
        clock.now += 1
        if boundary == "new_match":
            await session.companion(action="new_match")
        elif boundary == "exit_resume":
            session.pause_for_game_exit()
            await session.companion(action="resume_match")
        await panel.load_equipment({})
        await panel.load_equipment({})
        assert session.host.push_message.call_count == (1 if boundary == "same_match" else 2)
        assert "攻速" in session.follow_up("why", clock.now)["next"]

    asyncio.run(check())


def test_same_explanation_survives_a_repeat_query_but_rejects_the_old_button(clock):
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())

    async def check():
        await session.set_auto_explain(True)
        await panel.load_equipment({})
        first = panel.state()["explain_tokens"]["equipment"]
        clock.now += 10
        await panel.load_equipment({})
        session.host.push_message.assert_called_once()
        assert panel.explain("equipment", first)["status"] == "updated"
        assert "攻速" in session.follow_up("why", clock.now)["next"]
        assert "无尽" in session.follow_up("alternative", clock.now)["next"]
        await panel.load_equipment({}, refresh=True)
        assert "无尽" in session.follow_up("recipient", clock.now)["next"]
        changed, rules = gear()
        rules["reason"] = "新版本效果有变。"
        refs.equipment_reference.return_value = changed, rules
        await panel.load_equipment({}, refresh=True)
        assert session.follow_up("repeat", clock.now)["status"] == "clarify"
        session.host.push_message.assert_called_once()

    asyncio.run(check())


def test_unrelated_fact_refresh_does_not_repeat_the_same_spoken_move(clock):
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())

    async def check():
        await session.set_auto_explain(True)
        await panel.load_equipment({})
        clock.now += 10
        session.match.update({"gold": 35}, "player", clock.now)
        session.match_revision += 1
        await panel.load_equipment({})
        session.host.push_message.assert_called_once()
        assert "攻速" in session.follow_up("why", clock.now)["next"]
        clock.now += 36
        await panel.load_equipment({})
        assert session.host.push_message.call_count == 2

    asyncio.run(check())


@pytest.mark.parametrize("origin", ["chat", "panel", "narration"])
def test_equipment_followup_survives_gold_and_same_board_updates_through_chat_tools(origin):
    session, refs, panel, tools = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    coach, companion = tools["jcc_coach"], tools["jcc_companion"]
    board = {"round": "3-2", "board": [{"name": "金克丝"}], "components": ["弓", "大棒"]}
    view = {"view": "own_board", "evidence": "本人棋盘标记"}

    async def check():
        if origin == "narration":
            session.mode = "watching"
            session.watch_until = time.monotonic() + 180
            session.screen_observation = ScreenObservation("first", time.monotonic())
            answer = await coach(source="screen", observation_id="first", screen_context=view,
                                 snapshot={**board, "health": 65, "gold": 40})
            session.settle_tip(tuple(answer["events"]), time.monotonic())
        elif origin == "panel":
            await coach(focus="position", snapshot=board)
            await panel.load_equipment({})
            token = panel.state()["explain_tokens"]["equipment"]
            assert panel.explain("equipment", token)["status"] == "submitted"
        else:
            await coach(focus="equipment", snapshot=board, equipment={"options": ["羊刀"]})
        assert (await companion(action="follow_up", follow_up="why"))["status"] == "ok"
        deadline = session.last_decision.expires_at
        revision = session.match_revision
        await coach(focus="tempo", snapshot={"gold": 36})
        assert session.match_revision > revision
        assert "攻速" in (await companion(action="follow_up", follow_up="why"))["next"]
        assert "无尽" in (await companion(action="follow_up", follow_up="alternative"))["next"]
        session.screen_observation = ScreenObservation("again", time.monotonic(), requested=True)
        answer = await coach(focus="position", source="screen", observation_id="again",
                             screen_context=view, snapshot=board)
        assert answer["status"] == "ok"
        assert "无尽" in (await companion(action="follow_up", follow_up="recipient"))["next"]
        assert session.last_decision.expires_at == deadline
        if origin == "panel":
            assert panel.explain("equipment", token)["status"] == "updated"
        refs.equipment_reference.assert_awaited_once()

    asyncio.run(check())


@pytest.mark.parametrize("change", [
    {"round": "3-3"}, {"board": [{"name": "凯尔"}]}, {"components": []},
    {"equipment_changed": True}, {"equipment_updates": [{"name": "金克丝", "equipment": ["羊刀"]}]},
    {"augment_picks": ["测试强化"]}, {"targets": ["凯尔"]}, {"health": 0},
])
def test_changed_equipment_evidence_cannot_revive_after_another_update(change):
    session, refs, _, tools = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    coach, companion = tools["jcc_coach"], tools["jcc_companion"]
    board = {"board": [{"name": "金克丝"}], "components": ["弓", "大棒"]}

    async def check():
        await coach(focus="equipment", snapshot={**board, "round": "3-2"})
        assert session.last_decision
        await coach(focus="position", snapshot=change)
        await coach(focus="position", snapshot={**board, "gold": 37})
        assert (await companion(action="follow_up", follow_up="why"))["status"] == "clarify"

    asyncio.run(check())


def test_expired_board_cannot_support_an_equipment_followup_even_before_the_dialogue_timeout():
    session, refs, _, tools = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    asyncio.run(tools["jcc_coach"](focus="equipment", snapshot={"board": [{"name": "金克丝"}]}))
    assert session.follow_up("why", time.monotonic() + 56)["status"] == "clarify"


def test_equipment_lookup_does_not_bind_a_result_to_an_already_expired_board(clock, monkeypatch):
    session, refs, _, tools = setup()
    session.match.update({"board": ({"name": "金克丝"},)}, "player", clock.now - 54)
    monkeypatch.setattr(coach, "time", SimpleNamespace(monotonic=lambda: clock.now))

    async def delayed(*args, **kwargs):
        clock.now += 2
        return gear()

    refs.equipment_reference = delayed
    answer = asyncio.run(tools["jcc_coach"](focus="equipment"))
    assert answer["status"] == "expired"
    assert not session.last_decision and "official_equipment" not in answer


@pytest.mark.parametrize("stage", ["waiting", "submitted"])
def test_automatic_equipment_tip_uses_the_board_from_analysis_when_a_bench_fact_expires(stage):
    session, refs, _, tools = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    refs.synergy_reference = AsyncMock(return_value={})
    now = time.monotonic()
    session.mode = "watching"
    session.watch_until = now + 180
    session.match.update({"bench": ({"name": "凯尔"},)}, "player", now - 50)
    session.screen_observation = ScreenObservation("own", now)
    answer = asyncio.run(tools["jcc_coach"](
        source="screen", observation_id="own", screen_context={"view": "own_board", "evidence": "本人棋盘标记"},
        snapshot={"health": 65, "gold": 38, "components": ["弓", "大棒"], "board": [{"name": "金克丝"}]},
    ))
    assert session.pending_tip and session.pending_tip.decision.topic == "equipment"
    if stage == "waiting":
        session.expire_tip(now + 7)
        assert not session.pending_tip and not session.event_narration.view()["pending_count"]
    else:
        session.settle_tip(tuple(answer["events"]), now + 7)
        assert session.follow_up("why", now + 8)["status"] == "clarify"


def test_followup_expires_on_replaced_sources_even_if_the_recalculated_advice_matches(clock):
    session, refs, panel, _ = setup()
    data, rules = gear()
    data["table_revisions"] = {"herourl": 1}
    refs.equipment_reference = AsyncMock(return_value=(data, rules))
    refs.catalogue.resource_status = Mock(return_value={"status": "current", "revision": 1})

    async def check():
        await session.set_auto_explain(True)
        await panel.load_equipment({})
        assert "攻速" in session.follow_up("why", clock.now)["next"]
        data["table_revisions"]["herourl"] = 2
        refs.catalogue.resource_status.return_value["revision"] = 2
        await panel.refresh_equipment()
        assert "equipment" in panel.state()["explain_tokens"]
        assert session.follow_up("why", clock.now)["status"] == "clarify"
        session.host.push_message.assert_called_once()

    asyncio.run(check())


def test_failed_explanation_only_releases_its_own_automatic_reservation(clock):
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    session.host.push_message.side_effect = [{"submitted": False}, {"submitted": True}, {"submitted": False}]

    async def check():
        await session.set_auto_explain(True)
        await panel.load_equipment({})
        assert panel.state()["explanation"]["status"] == "failed"
        await panel.load_equipment({})
        assert panel.state()["explanation"]["status"] == "submitted"
        clock.now += 10
        token = panel.state()["explain_tokens"]["equipment"]
        assert panel.explain("equipment", token)["status"] == "failed"
        await panel.load_equipment({})
        assert session.host.push_message.call_count == 3
        assert "攻速" in session.follow_up("why", clock.now)["next"]

    asyncio.run(check())


def test_delivery_failure_retries_and_reentrant_reset_does_not_resurrect_a_result():
    session, refs, panel, _ = setup()
    refs.equipment_reference = AsyncMock(return_value=gear())
    asyncio.run(panel.load_equipment({}))
    token = panel.state()["explain_tokens"]["equipment"]
    session.host.push_message.return_value = {"submitted": False}
    assert panel.explain("equipment", token)["status"] == "failed"
    assert not session.last_decision

    def reset(**_):
        assert session.lock.acquire(blocking=False)
        try:
            session.reset_match()
        finally:
            session.lock.release()
        return {"submitted": True}

    session.host.push_message.side_effect = reset
    assert panel.explain("equipment", token)["status"] == "updated"
    assert not panel.state()["explanation"] and not session.last_decision
    assert session.voice.view({}, time.monotonic())["activity"] == "idle"


def test_lineup_and_augment_explanations_use_visible_choices_and_reject_stale_data():
    session, refs, panel, tools = setup()
    session.match.update({"board": ({"name": "金克丝"},)}, "player", time.monotonic())
    refs.catalogue.lookup = AsyncMock(return_value={"options": [
        {"name": "射手", "lineup_id": "a", "units": ["金克丝", "娑娜"],
         "carries": [{"hero": "金克丝", "items": ["羊刀"]}]},
        {"name": "法师", "lineup_id": "b", "units": ["娑娜"]},
    ]})
    refs.advice = AsyncMock(return_value={
        "topic": "augments", "status": "ok", "next": "选铁壁。",
        "candidates": [{"name": "铁壁", "pairing": 1, "pairs_well": ["能补前排"]},
                       {"name": "小金库", "pairing": 0}], "table_revisions": {"hexurl": 1},
    })
    refs.catalogue.resource_status = Mock(return_value={"revision": 1, "status": "current"})

    async def check():
        await panel.load_lineups("fit")
        key = "lineup.a"
        assert panel.explain(key, panel.state()["explain_tokens"][key])["status"] == "submitted"
        await panel.load_lineups("fit")
        assert "娑娜" in session.follow_up("why", time.monotonic())["next"]
        assert "法师" in session.follow_up("alternative", time.monotonic())["next"]
        await panel.analyze({"topic": "augments", "names": ["铁壁", "小金库"]})
        token = panel.state()["explain_tokens"]["augments"]
        assert panel.explain("augments", token)["status"] == "submitted"
        await panel.analyze({"topic": "augments", "names": ["铁壁", "小金库"]})
        assert panel.explain("augments", token)["status"] == "updated"
        assert "前排" in (await tools["jcc_companion"](action="follow_up", follow_up="why"))["next"]
        refs.catalogue.resource_status.return_value["revision"] = 2
        assert panel.explain("augments", token)["status"] == "updated"
        assert session.follow_up("why", time.monotonic())["status"] == "clarify"

    asyncio.run(check())


def test_scout_isolated_from_player_facts_expiry_explicit_override_and_late_results():
    session, refs, panel, tools = setup()
    session.match.update({"round": "3-2", "board": ({"name": "娑娜"},)}, "player", time.monotonic())
    session.screen_observation = ScreenObservation("view", time.monotonic(), requested=True)
    report = {"status": "ok", "topic": "matchup", "opponent_units": ["金克丝"], "next": "后续留意反甲。",
              "threat_summary": "金克丝带了羊刀。", "table_revisions": {}}
    refs.advice = AsyncMock(return_value=report)
    args = {"source": "screen", "observation_id": "view", "focus": "position",
            "screen_context": {"view": "opponent_board", "evidence": "玩家点开对手棋盘",
                               "opponent_units": [{"name": "金克丝", "equipment": ["羊刀"]}]},
            "snapshot": {"board": [{"name": "金克丝"}], "gold": 99, "round": "2-1"}}

    async def check():
        result = await tools["jcc_coach"](**args)
        assert result["matchup"]["opponent_units"] == ["金克丝"]
        assert result["facts"] == {"round": "3-2", "board": [{"name": "娑娜"}]}
        assert "scout" in panel.state()["explain_tokens"]
        await tools["jcc_coach"](**args)
        assert refs.advice.await_count == 1
        await tools["jcc_advisor"](topic="matchup")
        assert refs.advice.await_args.args[1]["opponent"][0]["name"] == "金克丝"
        await tools["jcc_advisor"](topic="matchup", opponent=[{"name": "凯尔"}])
        assert refs.advice.await_args.args[1]["opponent"] == [{"name": "凯尔"}]
        await tools["jcc_advisor"](topic="matchup", use_match=False)
        assert "opponent" not in refs.advice.await_args.args[1]
        session.screen_observation.observed_at -= 56
        assert "scout" not in panel.state()["analysis"]
        session.screen_observation = ScreenObservation("view", time.monotonic(), requested=True)

        async def switch(*args, **kwargs):
            session.screen_observation = ScreenObservation("other", time.monotonic(), requested=True)
            return report

        refs.advice.side_effect = switch
        assert (await tools["jcc_coach"](**args))["status"] == "expired"
        assert "scout" not in panel.state()["analysis"]

    asyncio.run(check())


@pytest.mark.parametrize("kind", ["example", "player", "requested", "watching"])
def test_only_confirmed_automatic_board_gets_equipment_tip(kind):
    session, refs, _, tools = setup()
    session.mode = "watching"
    session.watch_until = time.monotonic() + 100
    session.screen_observation = ScreenObservation("own", time.monotonic(), requested=kind == "requested")
    refs.equipment_reference = AsyncMock(return_value=gear())
    source = kind if kind in ("example", "player") else "screen"
    result = asyncio.run(tools["jcc_coach"](
        source=source, focus="auto", observation_id="own",
        screen_context={"view": "own_board", "evidence": "本人棋盘标记"},
        snapshot={"round": "3-2", "health": 60, "gold": 40, "components": ["弓", "大棒"],
                  "board": [{"name": "金克丝"}]},
    ))
    tips = [row for row in result["events"] if row["type"] == "tactical_tip"]
    assert bool(tips) == (kind == "watching")
    if tips:
        assert "羊刀" in tips[0]["summary"]
        assert session.event_narration.view()["pending_count"] == 1
        asyncio.run(tools["jcc_coach"](source="player", snapshot={"components": []}))
        assert session.event_narration.view()["pending_count"] == 0


def test_queued_craft_tip_expires_when_its_hero_data_changes():
    session, refs, _, tools = setup()
    session.mode = "watching"
    session.watch_until = time.monotonic() + 100
    session.screen_observation = ScreenObservation("own", time.monotonic())
    data, rules = gear()
    data["table_revisions"] = {"herourl": 1}
    refs.equipment_reference = AsyncMock(return_value=(data, rules))
    refs.catalogue.resource_status = Mock(return_value={"status": "current", "revision": 1})
    asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="own",
        screen_context={"view": "own_board", "evidence": "本人棋盘标记"},
        snapshot={"round": "3-2", "health": 60, "gold": 40, "components": ["弓", "大棒"],
                  "board": [{"name": "金克丝"}]},
    ))
    assert session.pending_tip and session.event_narration.view()["pending_count"] == 1
    refs.catalogue.resource_status.return_value["revision"] = 2
    session.expire_tip(time.monotonic())
    assert session.pending_tip is None and session.event_narration.view()["pending_count"] == 0


def test_personas_choose_between_viable_moves_and_pressure_wins_over_preferences():
    facts = {"health": 60, "gold": 45, "round": "3-2"}
    result = {"rules": {"priority": "buy_upgrade", "spend_gold": 2, "next": "买对子升星。"},
              "automatic_equipment": gear(), "chat_names": {}}
    assert "买对子" in tactical_decision(facts, {}, result, PERSONAS["reroll"])[0].action
    assert "羊刀" in tactical_decision(facts, {}, result, PERSONAS["strategist"])[0].action
    for persona in PERSONAS.values():
        cue = tactical_cue(*tactical_decision({**facts, "health": 7}, {}, result, persona))
        assert "买对子" in cue["summary"] and cue["priority"] == "critical"
        assert not tactical_decision({**facts, "health": 0}, {}, result, persona)


def test_unknowns_bad_alternatives_and_expired_memory_prompt_for_clarification():
    session, _, _, _ = setup()
    data, rules = gear()
    data["comparisons"] = data["comparisons"][:2]
    decision = analysis_decision("equipment", data, rules)
    session.remember_decision(decision, 10)
    assert session.follow_up("alternative", 15)["status"] == "clarify"
    assert session.follow_up("why", 100)["status"] == "clarify"
    assert not analysis_decision("equipment", {**data, "stale": True}, rules)
    assert not analysis_decision("equipment", {"status": "unavailable"}, rules)


@pytest.mark.parametrize("gold, health, affordable", [(40, 65, True), (32, 65, False), (5, 6, True)])
def test_observed_shop_tip_uses_the_real_budget_and_expires_with_the_shop(gold, health, affordable):
    session, refs, _, tools = setup()
    now = time.monotonic()
    session.mode = "watching"
    session.watch_until = now + 180
    session.screen_observation = ScreenObservation("own", now)
    refs.catalogue.lookup = AsyncMock(return_value={})
    answer = asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="own",
        screen_context={"view": "own_board", "evidence": "本人棋盘标记"},
        snapshot={"round": "4-1", "gold": gold, "health": health, "pairs": ["金克丝"],
                  "shop": [{"name": "金克丝", "cost": 4}]},
    ))
    assert bool(session.pending_tip) == affordable
    if affordable:
        assert "共花 4 金" in session.pending_tip.decision.action
        assert not session.last_decision
        session.expire_tip(now + 21)
        assert not session.pending_tip and not session.event_narration.view()["pending_count"]
    else:
        assert answer["rules"]["priority"] == "hold_shop_offer"


def test_critical_health_respects_a_player_floor_and_prioritizes_survival():
    session, _, _, tools = setup()
    now = time.monotonic()
    session.mode = "watching"
    session.watch_until = now + 180
    session.screen_observation = ScreenObservation("own", now)
    session.match.update({"round": "4-1", "chase": {"champion": "金克丝", "gold_floor": 5}}, "player", now - 1)
    result = asyncio.run(tools["jcc_coach"](
        source="screen", focus="auto", observation_id="own",
        screen_context={"view": "own_board", "evidence": "本人棋盘标记"},
        snapshot={"round": "4-1", "health": 6, "gold": 6, "pairs": ["金克丝"], "shop": [{"name": "金克丝", "cost": 4}]},
    ))
    assert result["rules"]["priority"] == "hold_shop_offer"
    assert "先买" not in session.pending_tip.decision.action
    assert "锁住" in session.pending_tip.decision.action


def test_automatic_scout_replies_once_and_only_a_submitted_tip_is_remembered():
    session, refs, _, tools = setup()
    now = time.monotonic()
    session.mode = "watching"
    session.watch_until = now + 180
    session.screen_observation = ScreenObservation("scout", now)
    refs.advice = AsyncMock(return_value={
        "status": "ok", "next": "后续留意反甲。", "threat_summary": "对面射手带了羊刀。",
        "counter_items": [{"items": [{"item": "反甲", "champion": "前排甲"}]}],
    })
    request = {"source": "screen", "observation_id": "scout", "focus": "position",
               "screen_context": {"view": "opponent_board", "evidence": "玩家在侦察",
                                  "opponent_units": [{"name": "射手"}]}}

    async def check():
        answer = await tools["jcc_coach"](**request)
        assert answer["events"][0]["type"] == "tactical_tip"
        assert "event_response" in answer and not session.last_decision
        assert not (await tools["jcc_coach"](**request))["events"]
        session.settle_tip(tuple(answer["events"]), now + 12)
        assert "反甲" in session.follow_up("repeat", now + 12)["next"]
        session.screen_observation = ScreenObservation("new", now + 13)
        assert session.follow_up("repeat", now + 14)["status"] == "clarify"

    asyncio.run(check())
