import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, live_dialogue
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools


@pytest.fixture
def slow_coach(monkeypatch):
    monkeypatch.setattr(live_dialogue, "READ_ONLY_BUDGET_SECONDS", 0.08)
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)

    async def slow_tables(*args, **kwargs):
        await asyncio.Event().wait()

    references.catalogue.tables = AsyncMock(side_effect=slow_tables)
    coach = MatchCoach(session, references, host.logger)
    register_tools(host, session, references, coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    return coach, tools


def test_legacy_equipment_timeout_keeps_confirmed_facts(slow_coach):
    coach, _ = slow_coach
    plugin = SimpleNamespace(match_coach=coach, session=coach.session)

    async def check():
        result = await asyncio.wait_for(YuiJccCompanion.jcc_coach(
            plugin, focus="equipment", equipment={"champion": "金克丝"}, snapshot={"round": "4-2"},
        ), timeout=1)
        answer = result.unwrap()
        assert answer["facts"]["round"] == "4-2"
        assert answer["official_equipment"]["status"] == "unavailable"
        assert "超时" in answer["rules"]["next"]
        assert not coach.session.match.review.entries()

    asyncio.run(check())


def test_one_failed_source_preserves_other_lineup_advice(slow_coach):
    coach, tools = slow_coach
    coach.references.synergy_reference = AsyncMock(side_effect=ValueError("malformed trait table"))
    coach.references.catalogue.lookup = AsyncMock(return_value={
        "status": "ok", "options": [{"name": "金克丝攻略", "lineup_id": "100", "fit": {
            "carry": "金克丝", "carry_in_hand": True, "equipped_items": [], "ready_items": [], "craftable_items": [],
        }}],
    })
    result = asyncio.run(tools["jcc_coach"](
        source="example", focus="lineup", snapshot={"board": [{"name": "金克丝"}], "health": 65},
    ))
    assert result["official_synergies"]["status"] == "unavailable"
    assert result["official_lineups"]["options"][0]["name"] == "金克丝攻略"
    assert "超时" not in result["message"]
    assert "malformed" not in str(result)


def test_pool_timeout_keeps_the_local_count_and_records_a_purchase_once(slow_coach):
    coach, tools = slow_coach
    ask = tools["jcc_coach"]

    async def check():
        plan = {"champion": "金克丝", "own": {"copies": 5}, "target_stars": 3}
        initial = await ask(focus="position", snapshot={"round": "4-2", "chase": plan})
        basis = initial["facts"]["chase"]["own_reference"]
        revision = coach.session.match_revision
        purchase = {"chase": {"purchase": {"basis": basis, "copies": 1}}}
        answer = await asyncio.wait_for(ask(focus="chase_count", snapshot=purchase), timeout=1)
        assert answer["purchase_status"] == "recorded" and coach.session.match_revision == revision + 1
        assert answer["official_pool"]["catalogue_unavailable"]
        assert "还差 3 张" in answer["rules"]["next"]
        duplicate = await asyncio.wait_for(ask(snapshot=purchase), timeout=1)
        assert duplicate["purchase_status"] == "already_recorded"
        assert duplicate["facts"]["chase"]["own"] == 6 and coach.session.match_revision == revision + 1

    asyncio.run(check())


def test_augment_timeouts_use_the_reported_effects_and_panel_history(slow_coach):
    _, tools = slow_coach

    async def check():
        options = [{"name": "甲", "effect": "获得金币。"}, {"name": "乙", "effect": "获得攻击力。"}]
        answer = await asyncio.wait_for(tools["jcc_coach"](
            focus="augment", snapshot={"round": "2-1", "augment_options": options},
        ), timeout=1)
        assert answer["official_augments"]["status"] == "unavailable"
        assert all(row["effect_source"] == "对局说明" for row in answer["official_augments"]["entries"])
        assert answer["rules"]["comparison"]
        seen = await asyncio.wait_for(tools["jcc_augment_pool"](augments=["乙"]), timeout=1)
        assert seen["status"] == "observed" and seen["round"] == "2-1"
        missing = await asyncio.wait_for(tools["jcc_augment_pool"](augments=["丙"]), timeout=1)
        assert missing["status"] == "unavailable" and "超时" in missing["message"]

    asyncio.run(check())


def test_cancelled_coach_does_not_report_a_timeout_or_duplicate_the_purchase(slow_coach):
    coach, tools = slow_coach
    started = asyncio.Event()

    async def pending(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    coach.references.catalogue.tables = pending

    async def check():
        ask = tools["jcc_coach"]
        plan = {"champion": "金克丝", "own": {"copies": 5}, "target_stars": 3}
        initial = await ask(focus="position", snapshot={"round": "4-2", "chase": plan})
        basis = initial["facts"]["chase"]["own_reference"]
        purchase = {"chase": {"purchase": {"basis": basis, "copies": 1}}}
        task = asyncio.create_task(ask(focus="chase_count", snapshot=purchase))
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert coach.session.live.view(coach.session.live.clock())["recent"][-1]["status"] == "cancelled"
        retry = await ask(focus="chase_count", snapshot=purchase)
        assert retry["purchase_status"] == "already_recorded"
        assert retry["facts"]["chase"]["own"] == 6

    asyncio.run(check())
