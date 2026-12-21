import asyncio
import re
import threading
import time
from inspect import signature
from string import Formatter
from unittest.mock import AsyncMock, Mock

from plugin.plugins.jcc_yui_companion import game_process, prompts, tool_copy, tool_registration
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.personas import PERSONAS
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools
from plugin.sdk.plugin import NekoPluginBase


def test_slow_installation_check_is_shared_without_blocking_chat(monkeypatch):
    gate = threading.Event()
    calls = []

    def probe(path):
        calls.append(path)
        gate.wait(timeout=2)
        return {"status": "board_available"}

    monkeypatch.setattr(game_process, "PROBE_WAIT_SECONDS", 0.02)
    monkeypatch.setattr(game_process, "jcc_installation_status", probe)
    session = CompanionSession(Mock())

    async def check():
        try:
            first, second = await asyncio.gather(*(session.companion(action="status") for _ in range(2)))
            assert first["game_installation"] == second["game_installation"] == {"status": "checking"}
        finally:
            gate.set()
        await session._installation._pending
        assert (await session.companion(action="status"))["game_installation"] == {"status": "board_available"}
        assert calls == [""]

    asyncio.run(check())


def test_chat_status_returns_only_installation_state_and_never_blocks_the_session(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    handlers = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    main_thread = threading.get_ident()
    probes = []

    def probe(path):
        probes.append((path, threading.get_ident(), session.lock.locked()))
        return {"status": "board_available", "launcher_path": "private-launcher", "board_path": "private-board"}

    monkeypatch.setattr(game_process, "jcc_installation_status", probe)

    async def check():
        status = handlers["jcc_companion"]
        first, second = await asyncio.gather(status(action="status"), status(action="status"))
        for result in (first, second):
            assert result["game_installation"] == {"status": "board_available"}
            assert "private-" not in str(result)
        assert len(probes) == 1
        assert probes[0][1] != main_thread and not probes[0][2]
        session.game_executable = r"e:\games\new.exe"
        await status(action="status")
        assert len(probes) == 2 and probes[1][0] == session.game_executable

    asyncio.run(check())


def test_registered_tools_match_their_descriptions_and_handler_parameters():
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    coach = MatchCoach(session, references, host.logger)
    register_tools(host, session, references, coach)
    tools = {call.kwargs["name"]: call.kwargs for call in host.register_llm_tool.call_args_list}
    descriptions = {
        "jcc_companion": tool_copy.COMPANION_TOOL_DESCRIPTION,
        "jcc_knowledge": tool_copy.KNOWLEDGE_TOOL_DESCRIPTION,
        "jcc_coach": tool_copy.COACH_TOOL_DESCRIPTION,
        "jcc_pool": tool_copy.POOL_TOOL_DESCRIPTION,
        "jcc_augment_pool": tool_copy.AUGMENT_POOL_TOOL_DESCRIPTION,
        "jcc_advisor": tool_copy.ADVISOR_TOOL_DESCRIPTION,
        "jcc_videos": tool_copy.VIDEOS_TOOL_DESCRIPTION,
    }
    assert set(tools) == set(descriptions)
    for name, tool in tools.items():
        if hasattr(NekoPluginBase, "register_llm_tool"):
            signature(NekoPluginBase.register_llm_tool).bind(host, **tool)
        assert tool["description"] == descriptions[name]
        schema = tool["parameters"]
        handler_parameters = signature(tool["handler"]).parameters
        assert set(schema["properties"]) <= handler_parameters.keys()
        assert set(schema.get("required", ())) == {
            key for key in schema["properties"] if handler_parameters[key].default is handler_parameters[key].empty
        }

    companion = tools["jcc_companion"]["parameters"]["properties"]
    actions = re.findall(r"([a-z_]+)=", companion["action"]["description"])
    assert set(actions) == set(companion["action"]["enum"])
    assert set(companion["persona"]["enum"]) == set(PERSONAS)
    coach_schema = tools["jcc_coach"]["parameters"]["properties"]
    copy = tool_copy.COACH_TOOL_DESCRIPTION + prompts.OBSERVATION_GUIDE
    for parent, key in re.findall(r"(snapshot|equipment)\.([a-z_]+)", copy):
        assert key in coach_schema[parent]["properties"], f"{parent}.{key}"
    assert set(re.findall(r"source=([a-z_]+)", copy)) <= set(coach_schema["source"]["enum"])

    model_copy = " ".join(
        text for module in (prompts, tool_copy) for name, text in vars(module).items()
        if name.isupper() and isinstance(text, str)
    )
    assert {"jcc_coach", "jcc_augment_pool"} <= set(re.findall(r"jcc_[a-z_]+", model_copy)) <= tools.keys()
    assert {field for _, field, _, _ in Formatter().parse(prompts.PERSONA_REPLY_GUIDE) if field} == {"label", "guidance"}
    assert PERSONAS["reroll"].guidance in session.reply_guide(persona=PERSONAS["reroll"])


def test_coaching_replies_receive_chat_style_and_verified_equipment_names():
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    season = Season("棱彩音乐盛典", "19", "S20", "19.19.1", "", {})
    references.catalogue.cached_season = Mock(return_value=season)
    coach = MatchCoach(session, references, host.logger)

    async def check():
        result = await coach.coach()
        assert result["chat_names"]["鬼索的狂暴之刃"] == "羊刀"
        assert "自然、简洁的国服玩家口语" in result["answer_guide"]
        assert "提到对应装备时优先使用" in result["answer_guide"]

    asyncio.run(check())


def test_first_equipment_reply_uses_spoken_names_after_loading_a_season_and_preserves_the_records():
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    coach = MatchCoach(session, references, host.logger)
    season = Season("测试赛季", "19", "S20", "19.19.2", "", {})
    references.catalogue.cached_season = Mock(return_value=None)
    official = {"actions": [{"item": "鬼索的狂暴之刃"}]}
    advice = {"priority": "equipment_reference", "next": "先给鬼索的狂暴之刃，再给无尽之刃。"}

    async def lookup(facts, request, *, include_revisions=False):
        references.catalogue.cached_season.return_value = season
        return official, advice

    references.equipment_reference = lookup
    result = asyncio.run(coach.coach(
        source="example", focus="equipment", equipment={"champion": "金克丝"},
    ))
    assert result["rules"]["next"] == "先给羊刀，再给无尽。"
    assert result["official_equipment"]["actions"][0]["item"] == "鬼索的狂暴之刃"
    assert advice["next"] == "先给鬼索的狂暴之刃，再给无尽之刃。"


def test_chat_advisor_uses_verified_nicknames_only_in_the_next_move():
    session = CompanionSession(Mock())
    references = ReferenceQueries(session)
    references.catalogue.cached_season = Mock(return_value=Season("测试赛季", "19", "S20", "19.19.2", "", {}))
    response = {"status": "ok", "next": "给朔极之矛。", "items": ["朔极之矛"]}
    references.advice = AsyncMock(return_value=response)
    result = asyncio.run(references.advise(topic="loadout", use_match=False))
    assert result["next"] == "给青龙刀。" and result["items"] == ["朔极之矛"]
    assert response["next"] == "给朔极之矛。"


def test_voice_tools_declare_star_levels_as_integer_ranges():
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["parameters"]["properties"]
             for call in host.register_llm_tool.call_args_list}
    chase = tools["jcc_coach"]["snapshot"]["properties"]["chase"]["properties"]

    for properties in (tools["jcc_pool"], chase):
        target = properties["target_stars"]
        assert target["type"] == "integer"
        assert (target["minimum"], target["maximum"]) == (2, 3)
        assert "enum" not in target

        for group in ("own", "opponents"):
            stars = properties[group]["properties"]["stars"]["items"]
            assert stars == {"type": "integer", "minimum": 1, "maximum": 3}


def test_advisor_cache_never_answers_across_a_new_match_or_the_confirmation_gate(monkeypatch):
    monkeypatch.setattr(tool_registration, "READ_ONLY_BUDGET_SECONDS", 0.01)
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    release = asyncio.Event()
    calls = []

    async def advise(*, topic, **_):
        with session.lock:
            if session.match_needs_confirmation:
                return {"status": "match_confirmation"}
            observed = (session.match_generation, session.match_revision)
        calls.append(observed)
        await release.wait()
        return {"status": "ok", "observed": observed, "answer_guide": "guide"}

    references.advise = advise
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    handler = next(
        call.kwargs["handler"] for call in host.register_llm_tool.call_args_list
        if call.kwargs["name"] == "jcc_advisor"
    )

    async def check():
        first = await handler(topic="craft")
        assert first["status"] == "still_working"
        # One match, one set of facts: the repeated slow question joins the running lookup.
        assert await handler(topic="craft") == first
        assert len(calls) == 1

        with session.lock:
            session.reset_match()
        assert (await handler(topic="craft"))["status"] == "still_working"
        # The new match opens its own lookup and never joins the previous match's one.
        assert len(calls) == 2 and calls[0] != calls[1]

        release.set()
        for _ in range(3):
            await asyncio.sleep(0)
        # The finished older answer stays bound to the match that asked it.
        assert (await handler(topic="craft"))["observed"] == calls[1]

        with session.lock:
            session.require_match_confirmation()
        # A pending new match must reach the advisor instead of a cached answer.
        assert (await handler(topic="craft"))["status"] == "match_confirmation"
        assert len(calls) == 2

    asyncio.run(check())


def test_spoken_video_request_uses_selected_lineup_or_current_unique_units_only(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    panel = TacticsPanel(session, references)
    search = AsyncMock(return_value={"status": "ok", "videos": []})
    monkeypatch.setattr(tool_registration.BilibiliSearch, "search", search)
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    video = next(c.kwargs["handler"] for c in host.register_llm_tool.call_args_list if c.kwargs["name"] == "jcc_videos")

    async def check():
        assert (await video())["status"] == "query_required"
        search.assert_not_awaited()
        session.match.update({"targets": ("金克丝",), "board": tuple(
            {"name": name} for name in ("布隆", "金克丝", "安妮", "梅尔")
        )}, "player", time.monotonic())
        assert (await video())["status"] == "ok"
        search.assert_awaited_once_with("金克丝 布隆 安妮")
        panel.target = session.match_id, {"name": "测试阵容", "lineup_id": "7"}
        await video(query="   ")
        search.assert_awaited_with("测试阵容")
        session.require_match_confirmation()
        assert (await video())["status"] == "match_confirmation"
        assert search.await_count == 2
        await video(query="  扎克   教学 ")
        search.assert_awaited_with("扎克 教学")
        session.reset_match()
        assert (await video())["status"] == "query_required"
        assert search.await_count == 3

    asyncio.run(check())


def test_delayed_video_for_an_old_lineup_is_never_reused_for_a_new_question(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    started, release = asyncio.Event(), asyncio.Event()

    async def search(self, query):
        if query == "安妮":
            started.set()
            await release.wait()
        return {"status": "ok", "keyword": query}

    monkeypatch.setattr(tool_registration.BilibiliSearch, "search", search)
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    video = next(c.kwargs["handler"] for c in host.register_llm_tool.call_args_list if c.kwargs["name"] == "jcc_videos")

    async def check():
        session.match.update({"targets": ("安妮",)}, "player", time.monotonic())
        first = asyncio.create_task(video())
        await asyncio.wait_for(started.wait(), 1)
        session.match.update({"targets": ("布隆",)}, "player", time.monotonic())
        assert (await video())["keyword"] == "布隆"
        release.set()
        assert (await first)["status"] == "expired"

    asyncio.run(check())


def test_first_voice_query_returns_the_catalogue_it_just_loaded():
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    season = Season("测试赛季", "19", "S20", "19.19.1", "", {"equipurl": "https://example.invalid/equip"})
    references.catalogue._load_season = AsyncMock(return_value=season)
    references.catalogue._load_rows = AsyncMock(return_value={"10": {"name": "腰带", "type": "基础装备"}})
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    handler = next(
        call.kwargs["handler"] for call in host.register_llm_tool.call_args_list
        if call.kwargs["name"] == "jcc_advisor"
    )
    result = asyncio.run(handler(topic="library", category="equipment"))
    assert result["status"] == "ok"
    assert result["entries"][0]["name"] == "腰带"
    references.catalogue._load_rows.assert_awaited_once()


def test_deferred_voice_advice_uses_the_loaded_revision_until_the_catalogue_changes(monkeypatch):
    # Allow several Windows event-loop ticks for the fast, refreshed lookup.
    monkeypatch.setattr(tool_registration, "READ_ONLY_BUDGET_SECONDS", 0.1)
    host = Mock()
    session = CompanionSession(host)
    references = ReferenceQueries(session)
    catalogue = references.catalogue
    season = Season("测试赛季", "19", "S20", "19.19.1", "", {"equipurl": "https://example.invalid/equip"})
    catalogue._load_season = AsyncMock(return_value=season)
    release = asyncio.Event()
    item = "腰带"

    async def load(*args):
        await release.wait()
        return {"10": {"name": item, "type": "基础装备"}}

    catalogue._load_rows = load
    references.advise = AsyncMock(wraps=references.advise)
    register_tools(host, session, references, MatchCoach(session, references, host.logger))
    handler = next(
        call.kwargs["handler"] for call in host.register_llm_tool.call_args_list
        if call.kwargs["name"] == "jcc_advisor"
    )

    async def check():
        nonlocal item
        for refresh in (False, True):
            release.clear()
            assert catalogue.expire_all()
            assert (await handler(topic="library", category="equipment"))["status"] == "still_working"
            release.set()
            await asyncio.gather(*session.live._pending.values())
            if refresh:
                item = "锁子甲"
                assert catalogue.expire_all()
                await catalogue.tables(("equipurl",))
            result = await handler(topic="library", category="equipment")
            assert result["entries"][0]["name"] == item
        assert references.advise.await_count == 3

    monkeypatch.setattr("plugin.plugins.jcc_yui_companion.catalogue.MANUAL_REFRESH_SECONDS", 0)
    asyncio.run(check())


def test_advisor_discards_answer_if_the_player_changes_matches_during_lookup():
    session = CompanionSession(Mock())
    references = ReferenceQueries(session)

    async def load(*args, **kwargs):
        session.reset_match()
        return {"status": "ok", "next": "旧局建议"}

    references.advice = load
    result = asyncio.run(references.advise(topic="matchup"))
    assert result["status"] == "expired"
    assert "旧局建议" not in str(result)
