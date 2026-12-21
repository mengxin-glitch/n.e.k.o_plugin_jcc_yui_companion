import asyncio
import time
from dataclasses import replace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import tool_registration
from plugin.plugins.jcc_yui_companion.catalogue import OfficialCatalogue, Season, SourceUnavailable
from plugin.plugins.jcc_yui_companion.chat_results import chat_result
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.live_dialogue import MAX_FINISHED, MAX_PENDING, LiveDialogue
from plugin.plugins.jcc_yui_companion.prompts import COACH_GUIDE
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries

SEASON = Season("测试", "19", "S20", "19.19.2", "", {"equipurl": "https://example.invalid/equip"})


def test_cancelled_voice_lookup_shares_a_single_download_with_many_waiters():
    async def check():
        catalogue = OfficialCatalogue()
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed(*args):
            entered.set()
            await release.wait()
            return {"1": {"name": "测试装备"}}

        catalogue._load_season = AsyncMock(return_value=SEASON)
        catalogue._load_rows = AsyncMock(side_effect=delayed)
        first = asyncio.create_task(catalogue.tables(("equipurl",)))
        await asyncio.wait_for(entered.wait(), 1)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        others = [asyncio.create_task(catalogue.tables(("equipurl",))) for _ in range(60)]
        await asyncio.sleep(0)
        release.set()
        results = await asyncio.gather(*others)
        assert all(data["equipurl"]["1"]["name"] == "测试装备" for _, data, _ in results)
        catalogue._load_rows.assert_awaited_once()
        catalogue._load_season.assert_awaited_once()
        assert not catalogue._downloads

    asyncio.run(check())


def test_late_download_cannot_publish_a_previous_season():
    async def check():
        catalogue = OfficialCatalogue()
        entered, release = asyncio.Event(), asyncio.Event()
        new = replace(SEASON, version="20.1")
        catalogue._load_season = AsyncMock(side_effect=[SEASON, new])

        async def delayed(season, *args):
            if season is SEASON:
                entered.set()
                await release.wait()
            return {"version": season.version}

        catalogue._load_rows = delayed
        old = asyncio.create_task(catalogue.tables(("equipurl",)))
        await asyncio.wait_for(entered.wait(), 1)
        assert catalogue.expire_all()
        assert (await catalogue.tables(("equipurl",)))[1]["equipurl"]["version"] == new.version
        release.set()
        season, rows, result = await old
        assert season is None and not rows and result["status"] == "unavailable"
        assert catalogue._table_key(SEASON, "equipurl") not in catalogue._cache
        assert catalogue.cached_season() == new

    asyncio.run(check())


def test_shutdown_retires_shared_downloads_even_when_no_waiter_remains():
    async def check():
        catalogue = OfficialCatalogue()
        started = asyncio.Event()

        async def never():
            started.set()
            await asyncio.Event().wait()

        task = asyncio.create_task(catalogue._get("test", never))
        await asyncio.wait_for(started.wait(), 1)
        download = catalogue._downloads["test"]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert not download.cancelled()
        await catalogue.close()
        assert download.cancelled() and not catalogue._downloads
        with pytest.raises(SourceUnavailable):
            await catalogue._get("test", never)

    asyncio.run(check())


def test_slow_advisor_cannot_replace_more_recent_equipment_followup(monkeypatch):
    monkeypatch.setattr(tool_registration, "READ_ONLY_BUDGET_SECONDS", 0.03)
    host = Mock()
    session = CompanionSession(host)
    refs = ReferenceQueries(session)
    release = asyncio.Event()

    async def matchup(*args, **kwargs):
        await release.wait()
        return {"status": "ok", "next": "对面需要反甲。", "threat_summary": "物理伤害。"}

    refs.advice = AsyncMock(side_effect=matchup)
    refs.equipment_reference = AsyncMock(return_value=(
        {"actions": [{"item": "羊刀", "champion": "金克丝"}]},
        {"priority": "equipment_pick", "next": "羊刀给金克丝。", "reason": "需要攻速。"},
    ))
    tool_registration.register_tools(host, session, refs, MatchCoach(session, refs, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}

    async def check():
        request = {"topic": "matchup", "opponent": [{"name": "射手"}]}
        assert (await tools["jcc_advisor"](**request))["status"] == "still_working"
        await tools["jcc_coach"](focus="equipment", equipment={"champion": "金克丝"})
        release.set()
        await asyncio.gather(*session.live._pending.values())
        assert session.follow_up("why", time.monotonic())["next"] == "需要攻速。"
        assert (await tools["jcc_advisor"](**request))["status"] == "ok"
        assert session.follow_up("why", time.monotonic())["next"] == "物理伤害。"
        refs.advice.assert_awaited_once()

    asyncio.run(check())


@pytest.mark.parametrize("second_question, expected", [(True, "凯尔"), (False, "金克丝")])
def test_equipment_followup_tracks_latest_analysis_across_status_checks(second_question, expected):
    host = Mock()
    session = CompanionSession(host)
    refs = ReferenceQueries(session)
    entered, release = asyncio.Event(), asyncio.Event()

    async def lookup(facts, request, *, include_revisions=False):
        champion = request["champion"]
        if champion == "金克丝":
            entered.set()
            await release.wait()
        return ({"actions": [{"item": "羊刀", "champion": champion}]},
                {"priority": "equipment_pick", "next": f"羊刀给{champion}。"})

    refs.equipment_reference = lookup
    tool_registration.register_tools(host, session, refs, MatchCoach(session, refs, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}

    async def check():
        ask = tools["jcc_coach"]
        first = asyncio.create_task(ask(focus="equipment", equipment={"champion": "金克丝"}))
        await asyncio.wait_for(entered.wait(), 1)
        if second_question:
            await ask(focus="equipment", equipment={"champion": "凯尔"})
        await tools["jcc_companion"](action="status")
        release.set()
        await first
        answer = await tools["jcc_companion"](action="follow_up", follow_up="recipient")
        assert answer["next"] == f"羊刀给{expected}。"
        request, _ = session.match.equipment_request({"follow_up": "champion"}, time.monotonic())
        assert request["champion"] == expected

    asyncio.run(check())


@pytest.mark.parametrize("tool, request_args", [
    ("jcc_knowledge", {"category": "equipment", "names": ["腰带"]}),
    ("jcc_pool", {"champion": "金克丝"}),
    ("jcc_advisor", {"topic": "library", "category": "equipment"}),
])
def test_refresh_invalidates_deferred_answer_before_next_download(monkeypatch, tool, request_args):
    monkeypatch.setattr(tool_registration, "READ_ONLY_BUDGET_SECONDS", 0.05)
    host = Mock()
    session = CompanionSession(host)
    refs = ReferenceQueries(session)
    refs.catalogue._load_season = AsyncMock(return_value=SEASON)
    release = asyncio.Event()

    async def lookup(**kwargs):
        await release.wait()
        await refs.catalogue.tables(())
        return {"status": "ok", "revision": refs.catalogue._load_season.await_count}

    refs.knowledge = refs.pool = refs.advise = lookup
    tool_registration.register_tools(host, session, refs, MatchCoach(session, refs, host.logger))
    handler = next(call.kwargs["handler"] for call in host.register_llm_tool.call_args_list if call.kwargs["name"] == tool)

    async def check():
        assert (await handler(**request_args))["status"] == "still_working"
        release.set()
        await asyncio.gather(*session.live._pending.values())
        assert session.live._finished and refs.catalogue.expire_all()
        assert (await handler(**request_args))["revision"] == 2

    asyncio.run(check())


def test_burst_limits_background_work_and_allows_fast_control_calls():
    async def check():
        live = LiveDialogue()
        release = asyncio.Event()

        async def load(name):
            await release.wait()
            return {"status": "ok", "name": name}

        lookup = live.wrap("jcc_knowledge", load, budget=0.01, parameters={"properties": {"name": {}}})
        results = await asyncio.gather(*(lookup(name=str(index)) for index in range(80)))
        assert len(live._pending) == MAX_PENDING
        assert sum(row["status"] == "still_working" for row in results) == MAX_PENDING
        assert (await lookup(name="0"))["status"] == "still_working"
        control = live.wrap("jcc_companion", AsyncMock(return_value={"status": "ok"}))
        assert (await control())["status"] == "ok"
        for i in range(4):
            release.set()
            await asyncio.gather(*live._pending.values())
            assert len(live._finished) <= MAX_FINISHED
            release.clear()
            await asyncio.gather(*(lookup(name=f"{i}-{j}") for j in range(MAX_PENDING)))
        await live.close()
        assert not live._pending and not live._finished

    asyncio.run(check())


def test_chat_keeps_conflicts_budget_and_named_items_without_mutating_the_panel():
    record = {
        "answer_guide": COACH_GUIDE, "chat_names": {"鬼索的狂暴之刃": "羊刀", "无尽之刃": "无尽"},
        "number_conflicts": {"gold": {"player": 30, "screen": 33}},
        "rules": {"priority": "confirm_number", "question": "还有多少金币？", "stop_gold": 30},
        "official_lineups": {"answer_guide": "duplicate", "options": [{
            "name": "射手", "fit": {"ready_items": ["鬼索的狂暴之刃"]}, "board": [{"hero": "甲"}],
        }]},
        "official_synergies": {"traits": [{"name": "羁绊", "count": 1, "possible_count": 2, "next_effect": "示例"}]},
    }
    compact = chat_result(record, focus="lineup")
    assert compact["rules"] == record["rules"] and compact["number_conflicts"] == record["number_conflicts"]
    assert compact["chat_names"] == {"鬼索的狂暴之刃": "羊刀"}
    assert "board" not in compact["official_lineups"]["options"][0]
    assert record["official_lineups"]["options"][0]["board"] == [{"hero": "甲"}]
    assert compact["official_synergies"]["traits"] == [{"name": "羁绊", "count": 1, "possible_count": 2}]
    assert chat_result(record, focus="synergy")["official_synergies"]["traits"][0]["next_effect"] == "示例"
