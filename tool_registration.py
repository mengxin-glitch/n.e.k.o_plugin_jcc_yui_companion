"""Register the companion's chat tools with N.E.K.O."""

from __future__ import annotations

import time
from functools import wraps
from typing import TYPE_CHECKING

from .advisor import MATCH_FACT_TOPICS, advice_facts, topic_facts
from .advisor import TOOL_PARAMETERS as ADVISOR_PARAMETERS
from .advisor import clean_request as clean_advisor_request
from .augment_pool import TOOL_PARAMETERS as AUGMENT_POOL_PARAMETERS
from .bilibili import BilibiliSearch
from .chat_results import chat_result
from .game_chat import CHAT_GAME_PARAMETER, CHAT_MODE_PARAMETER
from .knowledge import TOOL_PARAMETERS as KNOWLEDGE_PARAMETERS
from .live_dialogue import READ_ONLY_BUDGET_SECONDS, TurnOrigin
from .match_input import TOOL_PARAMETERS as COACH_PARAMETERS
from .personas import PERSONA_PARAMETER
from .pool import TOOL_PARAMETERS as POOL_PARAMETERS
from .reactions import OUTCOME_PARAMETER
from .screen_context import is_current_observation
from .tactical_dialogue import FOLLOW_UPS
from .tool_copy import (
    ADVISOR_TOOL_DESCRIPTION,
    AUGMENT_POOL_TOOL_DESCRIPTION,
    COACH_TOOL_DESCRIPTION,
    COMPANION_ACTION_DESCRIPTION,
    COMPANION_DETAILS_DESCRIPTION,
    COMPANION_REVIEW_TOPIC_DESCRIPTION,
    COMPANION_ROUND_DESCRIPTION,
    COMPANION_TOOL_DESCRIPTION,
    KNOWLEDGE_TOOL_DESCRIPTION,
    POOL_TOOL_DESCRIPTION,
    VIDEOS_TOOL_DESCRIPTION,
)

if TYPE_CHECKING:
    from plugin.sdk.plugin import NekoPluginBase

    from .coach import MatchCoach
    from .companion import CompanionSession
    from .reference_queries import ReferenceQueries

TOOL_NAME = "jcc_companion"
KNOWLEDGE_TOOL = "jcc_knowledge"
COACH_TOOL = "jcc_coach"
POOL_TOOL = "jcc_pool"
AUGMENT_POOL_TOOL = "jcc_augment_pool"
ADVISOR_TOOL = "jcc_advisor"
VIDEOS_TOOL = "jcc_videos"

VIDEOS_PARAMETERS = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "maxLength": 40,
            "description": "要找的阵容、主 C、弈子或实战问题。已经看过棋盘时可省略，沿用当前目标。",
        },
    },
    "additionalProperties": False,
}

TOOL_PARAMETERS = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": [
                "start", "new_match", "resume_match", "look", "watch", "quiet", "review", "finish", "stop", "status",
                "persona", "game_mode", "restore_mouse", "pass_mouse", "auto_mouse", "adjust_position", "finish_position",
                "reaction", "follow_up",
            ],
            "description": COMPANION_ACTION_DESCRIPTION,
        },
        "details": {
            "type": "string",
            "description": COMPANION_DETAILS_DESCRIPTION,
            "maxLength": 240,
        },
        "follow_up": {
            "type": "string", "enum": list(FOLLOW_UPS),
            "description": "追问刚才的建议。why 问理由，alternative 换个选择，recipient 给谁，repeat 再讲一遍。",
        },
        "confirm_vision": {
            "type": "boolean",
            "description": "仅在收到 vision_confirmation、已告知截图去向和范围且玩家随后明确同意时填 true。沿用原来的 look 或 watch。",
        },
        "round": {
            "type": "string",
            "description": COMPANION_ROUND_DESCRIPTION,
        },
        "review_topic": {
            "type": "string",
            "enum": ["augment", "equipment", "shop"],
            "description": COMPANION_REVIEW_TOPIC_DESCRIPTION,
        },
        "persona": PERSONA_PARAMETER,
        "game_mode": CHAT_MODE_PARAMETER,
        "game": CHAT_GAME_PARAMETER,
        "outcome": OUTCOME_PARAMETER,
    },
    "required": ["action"],
    "additionalProperties": False,
}


def register_tools(
    plugin: NekoPluginBase, session: CompanionSession, references: ReferenceQueries, match_coach: MatchCoach,
):
    live = session.live
    video_search = BilibiliSearch()

    @wraps(session.companion)
    async def chat_companion(**arguments):
        # Only the hosted UI can supply panel actions. Ignore extra model or host arguments.
        result = await session.companion(**{
            key: value for key, value in arguments.items() if key in TOOL_PARAMETERS["properties"]
        })
        return chat_result(result)

    def advisor_cache_context(arguments: dict):
        request = clean_advisor_request(arguments)
        if not request["topic"]:
            return None
        uses_match = request["topic"] in MATCH_FACT_TOPICS and arguments.get("use_match") is not False
        with session.lock:
            if uses_match and session.match_needs_confirmation:
                return None
            context = {"persona": session.persona_id}
            if uses_match:
                facts, _ = session.match.view(time.monotonic())
                context["generation"] = session.match_generation
                context["facts"] = advice_facts(facts, topic_facts(request))
                if request["topic"] == "matchup" and arguments.get("opponent") is None:
                    scout = session.current_scout(time.monotonic())
                    context["scout"] = (scout.token, scout.screen["opponent_units"]) if scout else None
            return context

    def reference_version(_arguments: dict):
        return session.persona_id, references.catalogue.answer_version()

    def coach_turn(arguments: dict) -> TurnOrigin:
        # A shared-screen question and a second question about the same frame are player turns.
        token = arguments.get("observation_id")
        if not token or arguments.get("source") not in (None, "screen"):
            return "player"
        with session.lock:
            frame = session.screen_observation
            if not is_current_observation(frame, token, live.clock()):
                return "stale"
            if session.mode == "watching" and not frame.requested and frame.screen is None:
                return "automatic"
            return "player"

    @wraps(match_coach.coach)
    async def coach_reply(**arguments):
        result = await match_coach.coach(**arguments)
        return chat_result(result, focus=arguments.get("focus") or "auto")

    @wraps(references.knowledge)
    async def knowledge_reply(**arguments):
        return chat_result(await references.knowledge(**arguments))

    @wraps(references.advise)
    async def advisor_reply(**arguments):
        return chat_result(await references.advise(**arguments))

    def video_context(arguments: dict) -> tuple:
        # The same spoken request ("this lineup") can refer to different boards between turns.
        query = arguments.get("query")
        if isinstance(query, str) and query.strip():
            return "explicit", " ".join(query.split())[:40]
        with session.lock:
            if session.match_needs_confirmation:
                return session.match_generation, None
            target = session.shop_target() if session.shop_target else None
            if target and target.get("name"):
                return session.match_generation, target["name"][:40]
            facts, _ = session.match.advice_view(time.monotonic())
            names = list(facts.get("targets", ()))
            names.extend(member["name"] for member in facts.get("board", ())
                         if isinstance(member, dict) and member.get("name"))
            return session.match_generation, " ".join(list(dict.fromkeys(names))[:3])[:40]

    async def videos_reply(query: str = "", **_):
        _, query = video_context({"query": query})
        if query is None:
            return {"status": "match_confirmation", "message": "请先确认是新一局还是继续刚才那局，或直接说出想找的阵容。"}
        if not query:
            return {
                "status": "query_required",
                "message": "先让我看一眼当前棋盘，或者说出想找的阵容、主 C 或弈子。",
                "answer_guide": session.reply_guide(live=True),
            }
        result = await video_search.search(query)
        return {
            **result,
            "answer_guide": (
                session.reply_guide(live=True)
                + "先说明视频对应的阵容或问题，再列出少量标题和链接。视频只作参考，不能替代当前局面的判断。"
            ),
        }

    plugin.register_llm_tool(
        name=TOOL_NAME,
        description=COMPANION_TOOL_DESCRIPTION,
        parameters=TOOL_PARAMETERS,
        handler=live.wrap(TOOL_NAME, chat_companion),
        timeout=5,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=KNOWLEDGE_TOOL,
        description=KNOWLEDGE_TOOL_DESCRIPTION,
        parameters=KNOWLEDGE_PARAMETERS,
        handler=live.wrap(
            KNOWLEDGE_TOOL, knowledge_reply, budget=READ_ONLY_BUDGET_SECONDS, parameters=KNOWLEDGE_PARAMETERS,
            cache_version=reference_version,
        ),
        timeout=14,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=COACH_TOOL,
        description=COACH_TOOL_DESCRIPTION,
        parameters=COACH_PARAMETERS,
        handler=live.wrap(COACH_TOOL, coach_reply, classify_turn=coach_turn),
        timeout=14,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=POOL_TOOL,
        description=POOL_TOOL_DESCRIPTION,
        parameters=POOL_PARAMETERS,
        handler=live.wrap(
            POOL_TOOL, references.pool, budget=READ_ONLY_BUDGET_SECONDS, parameters=POOL_PARAMETERS,
            cache_version=reference_version,
        ),
        timeout=14,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=AUGMENT_POOL_TOOL,
        description=AUGMENT_POOL_TOOL_DESCRIPTION,
        parameters=AUGMENT_POOL_PARAMETERS,
        # Reads and may record this match's panel, so it always answers with the current match.
        handler=live.wrap(AUGMENT_POOL_TOOL, match_coach.augment_pool),
        timeout=14,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=ADVISOR_TOOL,
        description=ADVISOR_TOOL_DESCRIPTION,
        parameters=ADVISOR_PARAMETERS,
        # Read-only: it never changes the match, so a slow catalogue can answer with a short holding line.
        handler=live.wrap(
            ADVISOR_TOOL, advisor_reply, budget=READ_ONLY_BUDGET_SECONDS,
            parameters=ADVISOR_PARAMETERS, cache_context=advisor_cache_context, cache_version=reference_version,
            on_answer=references.remember_advice,
        ),
        timeout=14,
        role=session.role,
    )
    plugin.register_llm_tool(
        name=VIDEOS_TOOL,
        description=VIDEOS_TOOL_DESCRIPTION,
        parameters=VIDEOS_PARAMETERS,
        handler=live.wrap(
            VIDEOS_TOOL, videos_reply, budget=READ_ONLY_BUDGET_SECONDS,
            parameters=VIDEOS_PARAMETERS, cache_context=video_context, cache_version=reference_version,
        ),
        timeout=14,
        role=session.role,
    )
