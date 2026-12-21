"""Keep chat tool answers inside a voice turn and record how each turn went.

Real-time voice waits for a tool result before Yui can speak. A query that waits on the
official site for many seconds leaves the player in silence and can collide with the
next sentence. Read-only queries therefore answer within a short budget: if the data is
not ready, the tool says so at once, the lookup keeps running, and the same question a
moment later is answered from the finished result.
"""

from __future__ import annotations

import asyncio
import functools
import json
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Literal

READ_ONLY_BUDGET_SECONDS = 2.0
FINISHED_RESULT_SECONDS = 90.0
MAX_PENDING = 6
MAX_FINISHED = 12
# A player turn this recent means Yui is probably still answering; hold automatic cues.
FLOOR_SECONDS = 10.0
REPLY_GRACE_SECONDS = 3.0
SLOW_SECONDS = READ_ONLY_BUDGET_SECONDS
RECENT_TURNS = 6

STILL_WORKING = {
    "status": "still_working",
    "message": "资料还在查。先用已知的内容简短回答，结果查好后玩家再问一次就能直接给出。",
    "answer_guide": "先简短回答已知部分，告诉玩家几秒后再问一次。不要编造还没查到的数值。",
}
AT_CAPACITY = {
    "status": "unavailable",
    "message": "正在核对多条资料，先按已知局面回答。稍后可以再查这条。",
}


TurnOrigin = Literal["player", "automatic", "stale"]


@dataclass
class Turn:
    tool: str
    started: float
    seconds: float | None = None
    status: str = "running"
    observation_issue: str = ""
    origin: TurnOrigin = "player"


def _request_key(tool: str, arguments: dict, fields: frozenset[str], context: Any = None) -> str:
    # Only the tool's own parameters identify a question; the host may add call metadata.
    question = {key: value for key, value in arguments.items() if key in fields}
    if context is not None:
        question["_cache_context"] = context
    try:
        return tool + json.dumps(question, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return ""


async def cancel_background_tasks(tasks: Iterable[asyncio.Task | None]) -> None:
    """N.E.K.O. can invoke shutdown on a fresh loop after closing the worker loop."""
    current = asyncio.get_running_loop()
    local = []
    for task in tasks:
        if task is None or task is asyncio.current_task():
            continue
        if task.done():
            if not task.cancelled():
                task.exception()
            continue
        owner = task.get_loop()
        if owner is current:
            task.cancel()
            local.append(task)
        elif owner.is_running():
            try:
                owner.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                if not owner.is_closed():
                    raise
    if local:
        await asyncio.gather(*local, return_exceptions=True)


class LiveDialogue:
    def __init__(self, *, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.turns: deque[Turn] = deque(maxlen=RECENT_TURNS)
        self.total = 0
        self.latest_analysis = 0
        self._running = 0
        self.slow = 0
        self.deferred = 0
        self.last_heard: float | None = None
        self._reply_until = float("-inf")
        self._pending: dict[str, asyncio.Task] = {}
        self._finished: dict[str, tuple[float, Any, Any]] = {}

    async def close(self) -> None:
        tasks = list(self._pending.values())
        self._pending.clear()
        self._finished.clear()
        await cancel_background_tasks(tasks)

    def wrap(self, tool: str, handler: Callable[..., Awaitable[Any]], *, budget: float | None = None,
             parameters: dict | None = None, cache_context: Callable[[dict], Any | None] | None = None,
             cache_version: Callable[[dict], Any] | None = None,
             classify_turn: Callable[[dict], TurnOrigin] | None = None,
             on_answer: Callable[[dict, dict], None] | None = None):
        """Record each call; with a budget, answer in time and finish the lookup in the background."""

        fields = frozenset((parameters or {}).get("properties", {}))

        async def call(**arguments):
            turn = self._start(tool, classify_turn(arguments) if classify_turn else "player")
            number = self.total
            status = "ok"
            try:
                if budget is None:
                    result = await handler(**arguments)
                else:
                    result = await self._within_budget(tool, handler, arguments, budget, fields, cache_context, cache_version)
                if isinstance(result, dict) and isinstance(result.get("status"), str):
                    status = result["status"]
                    if result.get("observation_issue") in ("missing_id", "wrong_id", "expired", "no_frame"):
                        turn.observation_issue = result["observation_issue"]
                # A lookup may complete after the player has moved on, or
                # finish in the background with no answer delivered at all.
                if on_answer and number == self.latest_analysis and status == "ok" and isinstance(result, dict):
                    on_answer(arguments, result)
                return result
            except asyncio.CancelledError:
                status = "cancelled"
                raise
            except Exception:
                status = "error"
                raise
            finally:
                self._finish(turn, status)

        # Keep the handler's signature visible to the host and to the tool contract tests.
        return functools.wraps(handler)(call)

    async def _within_budget(self, tool: str, handler, arguments: dict, budget: float, fields: frozenset[str],
                             cache_context: Callable[[dict], Any | None] | None, cache_version: Callable[[dict], Any] | None):
        context = cache_context(arguments) if cache_context else None
        if cache_context and context is None:
            return await handler(**arguments)
        key = _request_key(tool, arguments, fields, context)
        now = self.clock()
        self._finished = {k: v for k, v in self._finished.items() if now - v[0] < FINISHED_RESULT_SECONDS}
        if key and key in self._finished:
            _, answer, version = self._finished.pop(key)
            if cache_version is None or cache_version(arguments) == version:
                return answer
        task = self._pending.get(key) if key else None
        if task is None:
            if len(self._pending) >= MAX_PENDING:
                return dict(AT_CAPACITY)
            task = asyncio.ensure_future(handler(**arguments))
            if key:
                self._pending[key] = task
                task.add_done_callback(
                    lambda done, key=key, arguments=arguments, context=context:
                    self._keep(key, done, arguments, cache_context, context, cache_version)
                )
        done, _ = await asyncio.wait({task}, timeout=budget)
        if task in done:
            if key:
                self._finished.pop(key, None)
            result = task.result()
            if cache_context and cache_context(arguments) != context:
                return {"status": "expired", "message": "这局的信息已经更新，请按最新局面再查一次。"}
            return result
        return dict(STILL_WORKING)

    def _keep(self, key: str, task: asyncio.Task, arguments: dict,
              cache_context: Callable[[dict], Any | None] | None, context: Any,
              cache_version: Callable[[dict], Any] | None) -> None:
        failed = task.cancelled() or task.exception() is not None
        if self._pending.get(key) is not task:
            return
        del self._pending[key]
        if failed:
            return
        answer = task.result()
        if isinstance(answer, dict) and answer.get("status") in ("unavailable", "expired", "error", "still_working"):
            return
        if cache_context and cache_context(arguments) != context:
            return
        # The lookup itself can populate the catalogue. Only reuse a finished answer for that version.
        version = cache_version(arguments) if cache_version else None
        if len(self._finished) >= MAX_FINISHED:
            self._finished.pop(next(iter(self._finished)))
        self._finished[key] = (self.clock(), answer, version)

    def _start(self, tool: str, origin: TurnOrigin) -> Turn:
        now = self.clock()
        # Count automatic reads while running, but reserve the speaking floor only for player turns.
        if origin == "player":
            self.last_heard = now
        self.total += 1
        # A simultaneous status or catalogue lookup must not break a tactical follow-up.
        if origin != "stale" and tool in ("jcc_coach", "jcc_advisor"):
            self.latest_analysis = self.total
        self._running += 1
        turn = Turn(tool, now, origin=origin)
        self.turns.append(turn)
        return turn

    def _finish(self, turn: Turn, status: str) -> None:
        self._running -= 1
        now = self.clock()
        turn.seconds = round(now - turn.started, 1)
        turn.status = status
        if turn.origin == "player" and status not in ("cancelled", "error"):
            self._reply_until = now + REPLY_GRACE_SECONDS
        if turn.seconds >= SLOW_SECONDS or status == "still_working":
            self.slow += 1

    def player_recently_spoke(self, now: float) -> bool:
        return self._running > 0 or now < self._reply_until or (
            self.last_heard is not None and now - self.last_heard < FLOOR_SECONDS
        )

    def note_deferred(self) -> None:
        self.deferred += 1

    def view(self, now: float) -> dict:
        finished = [turn for turn in self.turns if turn.seconds is not None]
        return {
            "turns": self.total,
            "in_progress": self._running,
            "background_queries": len(self._pending),
            "last_tool_call_seconds_ago": round(now - self.turns[-1].started) if self.turns else None,
            "last_reply_seconds": finished[-1].seconds if finished else None,
            "slow_turns": self.slow,
            "deferred_watch_cues": self.deferred,
            "recent": [
                {
                    "tool": turn.tool, "seconds": turn.seconds, "status": turn.status,
                    **({"observation_issue": turn.observation_issue} if turn.observation_issue else {}),
                }
                for turn in list(self.turns)[-3:]
            ],
        }
