import asyncio
import re
from inspect import signature
from string import Formatter
from unittest.mock import Mock

from plugin.plugins.jcc_yui_companion import prompts, tool_copy, tool_registration
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.personas import PERSONAS
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools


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
    }
    assert set(tools) == set(descriptions)
    for name, tool in tools.items():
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
