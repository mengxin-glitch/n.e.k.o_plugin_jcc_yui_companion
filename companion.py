"""Own the active companion session and its shared state."""

from __future__ import annotations

import asyncio
import math
import ntpath
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from secrets import token_hex
from threading import Lock
from time import time as wall_time
from typing import TYPE_CHECKING

from plugin.sdk.plugin import Err, Ok, SdkError

from .augment_comparison import compare_panel
from .board_equipment import SCREEN_INVENTORY_TTL
from .capture import normalize_executable
from .equipment import equipment_facts
from .event_cues import coalesce_event_cues
from .event_narration import NARRATION_EVENT_TYPES, NARRATION_SETTING, EventNarrationArbiter, NarrationSettings
from .game_chat import CHAT_GAME_SETTING, CHAT_MODE_SETTING, CHAT_MODES, GameChat
from .game_process import InstallationProbe
from .invitation import GameLaunch, LaunchInvitation
from .live_dialogue import LiveDialogue
from .look_feedback import (
    LOOK_ACK_SECONDS,
    LOOK_CONFIRM_SECONDS,
    LOOK_FAILED,
    LOOK_TEXT,
    LOOK_WINDOW_SECONDS,
    VISION_NOTICE,
    LookStatus,
)
from .match_input import clean_round
from .match_roster import recorded_roster
from .match_state import MatchContext
from .personas import DEFAULT_PERSONA, PERSONAS, Persona
from .prompts import (
    AUGMENT_GUIDE,
    ITEM_BAR_GUIDE,
    LIVE_REPLY_GUIDE,
    PERSONA_CHANGED_GUIDE,
    PERSONA_REPLY_GUIDE,
    QUIET_REPLY_GUIDE,
    REFERENCE_GUIDE,
    REVIEW_GUIDE,
    ROLE_GUIDE,
    ROSTER_GUIDE,
    SHOP_PLAN_GUIDE,
    SHOP_READING_GUIDE,
    WEARER_GUIDE,
)
from .reactions import MATCH_OUTCOMES, OUTCOMES, REACTION_GUIDE, MatchReaction
from .role_name import valid_role_name
from .screen_context import SCREEN_OBSERVATION_SECONDS, is_current_observation
from .season_rules import chat_names_for
from .shop_advice import shopping_context
from .tactical_cues import tactical_cue
from .tactical_dialogue import FOLLOW_UP_SECONDS, Decision, RememberedDecision
from .voice_status import VoiceStatus
from .window_capture import WindowCapture

if TYPE_CHECKING:
    from plugin.sdk.plugin import NekoPluginBase

    from .local_board import LocalBoardReader

WATCH_DURATION_SECONDS = 90 * 60
POSITION_SECONDS = 20
EVENT_DISPLAY_SECONDS = 45
# Several observations can arrive close together while the player changes
# screens. Keep a short merge window so the panel and the next reply retain the
# whole burst without carrying old events through the rest of the round.
EVENT_MERGE_SECONDS = 8
INVITE_SETTING = "companion.invite_on_launch"
PERSONA_SETTING = "companion.persona"
EXPLAIN_SETTING = "companion.auto_explain"
PLAIN_CAPTURE_SETTING = "companion.plain_capture_only"


@dataclass
class LookRequest:
    question: str
    expires_at: float
    status: LookStatus = LookStatus.WINDOW
    shared_retry: bool = False


@dataclass(frozen=True)
class VisionConfirmation:
    action: str
    question: str
    expires_at: float
    launch: int


@dataclass
class ScreenObservation:
    token: str
    observed_at: float
    requested: bool = False
    screen: dict | None = None
    match_round: str | None = None
    matchup: dict | None = None
    matchup_basis: dict | None = None
    shared_id: str = ""
    fingerprint: bytes = b""
    local_read_blocked: bool = False
    shared_retry: bool = False


class CompanionSession:
    def __init__(self, host: NekoPluginBase):
        self.host = host
        self.shop_target: Callable[[], dict | None] | None = None
        self.role = "YUI"
        self.persona_id = DEFAULT_PERSONA
        self.watch_interval = 90
        self.game_executable = ""
        self.path_error = False
        self._installation = InstallationProbe()
        self.launch_scan_lock = asyncio.Lock()
        # Shared by chat tools, the observation timer, and the Windows mouse monitor.
        self.lock = Lock()
        self.plain_capture_only = False
        self.system_capture_only = False
        self._window_capture: WindowCapture | None = None
        self.capture_closed = False
        self.mode = "idle"
        self.pending_look: LookRequest | None = None
        self.look_result: LookStatus | None = None
        self.vision_confirmation: VisionConfirmation | None = None
        self._panel_tokens = {action: token_hex(16) for action in ("look", "watch")}
        self.look_ack_deadline = 0.0
        self.vision_acknowledged = False
        self.watch_until = 0.0
        self.next_watch = 0.0
        self.vision_since = 0.0
        self.next_shared_check = 0.0
        # Set when watch mode times out, so the panel and chat can say why screenshots stopped.
        self.watch_expired = False
        self.watch_expired_notice = False
        self.last_frame: bytes | None = None
        self.local_board: LocalBoardReader | None = None
        self.watch_revision = 0
        self.capturing = False
        self.match = MatchContext()
        # Identity survives a request to confirm the current match. Generation invalidates in-flight lookups.
        self.match_id = 0
        self.match_generation = 0
        self.match_revision = 0
        self.recent_events: tuple[dict, ...] = ()
        self.recent_events_at = 0.0
        self.event_narration = EventNarrationArbiter()
        self.screen_observation: ScreenObservation | None = None
        self.match_launch = 0
        self.match_board_pid: int | None = None
        self._board_exited = False
        self.match_needs_confirmation = False
        self.match_confirmation_round: str | None = None
        self.waiting_for_board = False
        self.reaction: MatchReaction | None = None
        self.automatic_reaction: MatchReaction | None = None
        self.match_outcome: str | None = None
        self.input_enabled = True
        self.input_always_pass = False
        self.position_until = 0.0
        self.position_active = False
        self.input_game_pid: int | None = None
        self.input_issue = ""
        self.input_notice_pids: set[int] = set()
        self.input_notice_retry_at = 0.0
        self.invite_on_launch = True
        self.game_chat = GameChat(host)
        self.live = LiveDialogue()
        self.voice = VoiceStatus(host)
        self._settings_lock = asyncio.Lock()
        self.launch = GameLaunch()
        self.handled_launch = 0
        self.invitation: LaunchInvitation | None = None
        self.auto_explain = False
        self.last_decision: RememberedDecision | None = None
        self.pending_tip: RememberedDecision | None = None

    def retire_tips(self):
        self.pending_tip = None
        self.event_narration.retire_tips()
        self.recent_events = tuple(event for event in self.recent_events if event["type"] != "tactical_tip")

    def retire_shop_decisions(self):
        if self.pending_tip and self.pending_tip.decision.topic == "upgrade":
            self.retire_tips()
        if self.last_decision and self.last_decision.decision.topic in ("shop", "upgrade"):
            self.last_decision = None

    def offer_tip(self, decision: Decision, observation: ScreenObservation, now: float, *,
                  pressure: bool = False, current=None) -> dict | None:
        lifetime = SCREEN_INVENTORY_TTL if decision.topic == "upgrade" else SCREEN_OBSERVATION_SECONDS
        expires = observation.observed_at + lifetime
        if expires <= now or self.screen_observation is not observation or self.match_outcome:
            return None
        cue = tactical_cue(decision, pressure)
        self.record_events([cue], now, narrate=True)
        if self.event_narration.delivery_status("tactical_tip") == "pending":
            context = self._follow_up_context(decision, now, pending=True)
            self.pending_tip = RememberedDecision(decision, context, expires, observation.token, current)
        return cue

    def expire_tip(self, now: float):
        pending = self.pending_tip
        if not pending:
            return
        if (now >= pending.expires_at or pending.context != self._follow_up_context(pending.decision, now, pending=True)
                or (pending.current and not pending.current())
                or not is_current_observation(self.screen_observation, pending.scout_token, now)):
            self.retire_tips()

    def settle_tip(self, events: tuple[dict, ...], now: float):
        self.expire_tip(now)
        pending = self.pending_tip
        if not pending or self.mode != "watching" or self.match_needs_confirmation or self.match_outcome:
            return
        if any(event["type"] == "tactical_tip" and event["summary"] == pending.decision.action[:220] for event in events):
            self.last_decision = replace(
                pending, context=self._follow_up_context(pending.decision, now),
                scout_token=pending.scout_token if pending.decision.topic == "matchup" else "",
            )
            self.pending_tip = None

    def decision_context(self) -> tuple:
        return self.role, self.persona_id, self.match_generation, self.match_revision, self.match.current_round

    def _follow_up_context(self, decision: Decision, now: float, *, pending: bool = False) -> tuple:
        if decision.topic == "augments":
            facts, _ = self.match.view(now)
            return (*self.decision_context(), facts.get("augment_options"))
        if decision.topic != "equipment":
            return self.decision_context()
        # Pending tips still belong to one observation. Once spoken, only the equipment inputs matter.
        facts, _ = self.match.view(now)
        revision = self.match_revision if pending else None
        return (self.role, self.persona_id, self.match_generation, revision, self.match.current_round,
                equipment_facts(facts), facts.get("health") == 0)

    def check_equipment_follow_up(self, now: float, snapshot: dict):
        """Retire a changed board immediately, even if a later update restores the same lineup."""
        latest = self.last_decision
        if not latest or latest.decision.topic != "equipment":
            return
        if (self.match.inventory_disputed or snapshot.get("equipment_changed") or snapshot.get("equipment_updates")
                or latest.context != self._follow_up_context(latest.decision, now)):
            self.last_decision = None

    def conversation_busy(self, now: float) -> bool:
        return self.live.player_recently_spoke(now) or self.voice.busy(now)

    def remember_decision(self, decision: Decision | None, now: float, *, scout_token: str = "", current=None):
        if decision and not self.match_needs_confirmation and not self.match_outcome:
            self.last_decision = RememberedDecision(
                decision, self._follow_up_context(decision, now), now + FOLLOW_UP_SECONDS, scout_token, current,
            )

    def follow_up(self, intent: str, now: float) -> dict:
        latest = self.last_decision
        scout = self.current_scout(now)
        if (self.match_needs_confirmation or self.match_outcome or not latest
                or now >= latest.expires_at or latest.context != self._follow_up_context(latest.decision, now)
                or (latest.scout_token and (not scout or scout.token != latest.scout_token))
                or (latest.current and not latest.current())):
            self.last_decision = None
            return {"status": "clarify", "question": "你想接着聊哪件装备、哪套阵容，还是刚才那个对手？"}
        answer = latest.decision.answer(intent)
        if intent == "alternative" and answer["status"] == "ok":
            self.last_decision = replace(latest, decision=latest.decision.alternate())
        return {**answer, "answer_guide": self.reply_guide(live=True) + "直接接上刚才的建议，保留适用条件。"}

    def current_scout(self, now: float) -> ScreenObservation | None:
        """Access the opponent through the current observation only, under the session lock."""
        observed = self.screen_observation
        if (not observed or self.match_needs_confirmation or self.match_outcome
                or not is_current_observation(observed, observed.token, now)
                or observed.match_round != self.match.current_round
                or not observed.screen or not observed.screen.get("opponent_units")
                or (not observed.requested and (self.mode != "watching" or now >= self.watch_until))):
            return None
        return observed

    async def load_settings(self):
        config = await self.host.config.dump()
        settings = config.get("companion")
        if isinstance(settings, dict):
            self.auto_explain = settings.get("auto_explain") is True
            self.plain_capture_only = settings.get("plain_capture_only") is True
            self.game_chat.configure(settings)
            self.event_narration.configure(NarrationSettings.from_config(settings.get("narration")))
            self.invite_on_launch = settings.get("invite_on_launch") is not False
            persona = settings.get("persona")
            if isinstance(persona, str) and persona in PERSONAS:
                self.persona_id = persona
            role = settings.get("role_name", "YUI")
            if not valid_role_name(role):
                return False
            if self.role != role.strip() and self.local_board:
                self.local_board.clear()
            self.role = role.strip()
            interval = settings.get("watch_interval_seconds")
            if type(interval) is int:
                self.watch_interval = max(45, min(300, interval))
            path = settings.get("game_executable")
            if isinstance(path, str) and path.strip():
                self.game_executable = normalize_executable(path)
                drive, tail = ntpath.splitdrive(self.game_executable)
                if not (drive and tail.startswith("\\") and tail.endswith(".exe")):
                    self.path_error = True
        return True

    def reply_guide(self, *, live: bool = False, persona: Persona | None = None) -> str:
        guide = ROLE_GUIDE + (LIVE_REPLY_GUIDE if live else "")
        guide += self.game_chat.reply_guidance()
        if persona is None:
            persona = PERSONAS[self.persona_id]
        if persona.guidance:
            guide += PERSONA_REPLY_GUIDE.format(label=persona.label, guidance=persona.guidance)
        return guide

    def retire_capture(self) -> WindowCapture | None:
        """Invalidate queued reads immediately. Joining a worker requires releasing the session lock."""
        self.system_capture_only = False
        scope, self._window_capture = self._window_capture, None
        if scope:
            scope.stop()
        return scope

    def capture_scope(self) -> WindowCapture:
        """Take a capture authorization snapshot while holding the companion lock."""
        watching = self.mode == "watching" and not self.match_outcome
        if self._window_capture:
            if self._window_capture.watching == watching:
                return self._window_capture
            self.retire_capture()
        request = self.pending_look
        generation, role, path = self.match_generation, self.role, self.game_executable

        def authorized(window):
            with self.lock:
                if (self.capture_closed or not self.vision_acknowledged or self.path_error or self.waiting_for_board
                        or self.match_needs_confirmation or self.match_board_pid not in (None, window.process_id)
                        or (generation, role, path) != (self.match_generation, self.role, self.game_executable)):
                    return False
                now = time.monotonic()
                if watching:
                    return self.mode == "watching" and now < self.watch_until and not self.match_outcome
                return request is not None and self.pending_look is request and now < request.expires_at

        self._window_capture = WindowCapture(authorized, watching=watching, plain_only=self.plain_capture_only,
                                             system_only=self.system_capture_only)
        return self._window_capture

    async def set_capture_method(self, action: str):
        system = action == "capture_system"
        plain = action == "capture_plain"
        async with self._settings_lock:
            # Direct system capture is a temporary choice for an already authorized watch.
            # It cannot replace a saved basic-only preference or start a new watch.
            if not system and plain != self.plain_capture_only:
                try:
                    await self.host.config.set(PLAIN_CAPTURE_SETTING, plain, timeout=3.0)
                except SdkError:
                    return Err(SdkError("截图设置保存失败，请重试。"))
            with self.lock:
                if system and (self.plain_capture_only or self.mode != "watching" or not self.vision_acknowledged
                               or time.monotonic() >= self.watch_until or self.capture_closed or self.match_outcome
                               or self.match_needs_confirmation or self.waiting_for_board or self.path_error):
                    return Err(SdkError("请在自动截图方式下开启「边看边聊」，再切换到系统捕获。"))
                if (plain, system) == (self.plain_capture_only, self.system_capture_only):
                    return Ok({"plain_capture_only": plain, "system_capture_only": system})
                previous = self.retire_capture()
                self.plain_capture_only, self.system_capture_only = plain, system
            if previous:
                await asyncio.to_thread(previous.join)
        return Ok({"plain_capture_only": plain, "system_capture_only": system})

    def set_mode(self, mode: str):
        self.retire_capture()
        if mode == "idle":
            self.input_enabled = False
            self.input_always_pass = False
            self.position_until = 0.0
            self.position_active = False
            self.match_launch = 0
            self.match_board_pid = None
            self._board_exited = False
            self.waiting_for_board = False
        else:
            self.mark_launch_handled("陪伴已开启。")
            if self.mode == "idle":
                self.input_enabled = True
        if mode in ("idle", "quiet"):
            self.event_narration.clear()
            self.match.clear_event_basis()
        self.mode = mode
        self.watch_expired = False
        self.watch_expired_notice = False
        self.clear_observation()
        self.last_frame = None
        self.watch_until = 0.0
        self.next_watch = 0.0

    def clear_observation(self):
        if self.mode != "watching" or self.match_needs_confirmation or self.match_outcome:
            self.retire_capture()
        self.retire_tips()
        if self.local_board:
            self.local_board.clear()
        self.vision_since = wall_time()
        self.next_shared_check = 0.0
        self.watch_revision += 1
        self.pending_look = None
        self.vision_confirmation = None
        self._panel_tokens = {action: token_hex(16) for action in ("look", "watch")}
        self.look_result = None
        self.look_ack_deadline = 0.0
        self.screen_observation = None

    def reset_match(self, *, keep_plan: bool = False):
        self.retire_capture()
        self.pending_tip = None
        if self.local_board:
            self.local_board.clear()
        self.vision_since = wall_time()
        self.voice.clear()
        self.screen_observation = None
        self.last_decision = None
        # A lineup picked in the lobby belongs to the first game. Explicit new
        # matches still discard it, and all old lookups are invalidated below.
        if not (keep_plan and self.mode == "idle" and not self.match_outcome
                and not self.match.review and not self.match.view(time.monotonic())[0]):
            self.match_id += 1
        self.match.clear()
        self.match_generation += 1
        self.match_revision += 1
        self.recent_events = ()
        self.recent_events_at = 0.0
        self.event_narration.clear()
        self.confirm_match()
        self.reaction = None
        self.automatic_reaction = None
        self.match_outcome = None
        self.input_notice_pids.clear()
        self.input_notice_retry_at = 0.0

    def confirm_match(self):
        self.match_launch = self.launch.number if self.launch.is_open else 0
        self.match_board_pid = self.launch.board_pid
        self._board_exited = False
        self.waiting_for_board = False
        self.clear_match_confirmation()

    def clear_match_confirmation(self):
        self.match_needs_confirmation = False
        self.match_confirmation_round = None

    def require_match_confirmation(self, *, reported_round: str | None = None):
        if not self.match_needs_confirmation:
            self.last_decision = None
            self.match_needs_confirmation = True
            self.match_confirmation_round = reported_round
            self.recent_events = ()
            self.recent_events_at = 0.0
            self.event_narration.clear()
            self.match.clear_event_basis()
            self.clear_observation()
            if reported_round is None:
                self.waiting_for_board = False
                self.last_frame = None
                self.next_watch = 0.0
            self.match_generation += 1
            self.match_revision += 1

    def correct_zero_health(self) -> None:
        """A positive player correction cancels only an inferred elimination."""
        if self.match_outcome == "zero_health":
            self.match_outcome = None
            self.recent_events = ()
            self.event_narration.clear()

    def record_events(self, events: list[dict], now: float, *, narrate: bool = False) -> None:
        if self.match_outcome is not None or not events:
            return
        for event in events:
            if event.get("type") in MATCH_OUTCOMES:
                self.match_outcome = "zero_health" if event["type"] == "match_loss" else event["type"]
                self.retire_capture()
                if self.local_board:
                    self.local_board.clear()
                self.event_narration.settle_match()
                self.recent_events = ()
                events = [event]
                break
        merged = list(events)
        if self.recent_events and now - self.recent_events_at <= EVENT_MERGE_SECONDS:
            merged = coalesce_event_cues([*self.recent_events, *events])
        self.recent_events = tuple(merged[-6:])
        self.recent_events_at = now
        if narrate and self.mode == "watching":
            self.event_narration.offer(events, now, self.match_generation)

    def observe_launch(self) -> bool:
        if self.mode == "idle" or self.match_needs_confirmation:
            return False
        if not self.match_launch:
            if self.launch.is_open:
                self.confirm_match()
            return False
        board_pid = self.launch.board_pid
        new_launch = self.launch.is_open and self.launch.number != self.match_launch
        # The launcher can outlive a closed board and keep the same launch number.
        returned = self._board_exited and board_pid is not None
        new_board = returned or (board_pid is not None and self.match_board_pid not in (None, board_pid))
        if ((new_launch or returned) and self.mode == "quiet" and not self.match_outcome and not self.match.current_round
                and not self.match.review and not self.match.view(time.monotonic())[0] and not self.pending_look):
            self.clear_observation()
            self.confirm_match()
            return False
        if new_launch or new_board:
            self.require_match_confirmation()
            return True
        if board_pid is not None:
            if self.waiting_for_board:
                self.vision_since = wall_time()
            self.match_board_pid = board_pid
            self.waiting_for_board = False
        elif self.match_board_pid is not None and not self.waiting_for_board:
            self.waiting_for_board = True
            self.retire_capture()
            if self.local_board:
                self.local_board.clear()
            self.vision_since = wall_time()
            # Expire the old image and any upload underway. A pending look can still use the returning board.
            self.watch_revision += 1
            self.screen_observation = None
            self.last_frame = None
            if self.look_result in (LookStatus.SENT, LookStatus.READ, LookStatus.ACK_TIMEOUT):
                self.look_result = None
                self.look_ack_deadline = 0.0
        return False

    def start_quiet(self, *, new_match: bool, keep_plan: bool = False) -> dict:
        if new_match:
            self.reset_match(keep_plan=keep_plan)
        self.set_mode("quiet")
        return {
            "mode": self.mode,
            "message": PERSONAS[self.persona_id].welcome,
            "answer_guide": self.reply_guide() + QUIET_REPLY_GUIDE,
        }

    def start_watching(self, now: float, *, new_match: bool = False, keep_plan: bool = False) -> dict:
        if problem := self._capture_problem():
            return {"message": problem}
        if self.mode != "watching" or new_match:
            until = self.watch_until if self.mode == "watching" else now + WATCH_DURATION_SECONDS
            if new_match:
                self.reset_match(keep_plan=keep_plan)
            self.set_mode("watching")
            self.watch_until = until
        message = f"边看边聊已开启。空闲时约每 6 秒在本机读盘，普通看图间隔 {self.watch_interval} 秒。共享棋盘明显变化时可提前分析。"
        if not self.plain_capture_only:
            message += "遇到黑图时会复用前台游戏窗口的系统捕获，可能持续显示边框。"
        if not self.vision_acknowledged:
            self.vision_acknowledged = True
            message += VISION_NOTICE
        return {"mode": self.mode, "message": message}

    def panel_vision(self, action: str, token: str) -> dict:
        with self.lock:
            now = time.monotonic()
            self.expire_watch(now)
            if action not in ("look", "watch") or token != self._panel_tokens[action]:
                return {"status": "expired", "message": "面板状态已更新，请刷新后再点一次。"}
            return self._request_vision(action, "", now, from_panel=True, confirmed=False)

    def _request_vision(self, action: str, details: str, now: float, *, from_panel: bool, confirmed: bool) -> dict:
        if problem := self._capture_problem():
            return {"message": problem}
        if self.match_needs_confirmation:
            return {"message": "请先确认已经开了新一局，还是继续刚才那局。"}
        if not from_panel and self.mode != "watching":
            pending = self.vision_confirmation
            if not (confirmed and pending and pending.action == action and pending.launch == self.launch.number
                    and now < pending.expires_at):
                self.vision_confirmation = VisionConfirmation(action, details, now + LOOK_CONFIRM_SECONDS, self.launch.number)
                scope = (
                    f"空闲时约每 6 秒在本机识别前台棋盘，最长 {WATCH_DURATION_SECONDS // 60} 分钟，随时可暂停。"
                    "遇到黑图时可能保持窗口捕获，Windows 会显示边框。要开启吗？"
                    if action == "watch" else "这次只看一张，确认吗？"
                )
                return {
                    "status": "vision_confirmation",
                    "message": VISION_NOTICE + scope,
                    "answer_guide": f"告诉玩家截图去向和使用范围，等玩家明确同意后再调用 {action} 并传 confirm_vision=true。",
                }
            details = pending.question or details
        if action == "watch":
            return self.start_watching(now, new_match=from_panel and self.mode == "idle", keep_plan=True)
        self.vision_acknowledged = True
        self.mark_launch_handled("已开始处理看图请求。")
        self.clear_observation()
        self.pending_look = LookRequest(details, now + LOOK_WINDOW_SECONDS)
        self.host.logger.info("金铲铲看图收到主动请求")
        return {"status": "waiting_for_window", "message": "切回游戏，我抓到画面就回答你。"}

    def mark_look_sent(self, now: float):
        self.look_result = LookStatus.SENT
        self.look_ack_deadline = now + LOOK_ACK_SECONDS

    def waiting_for_analysis(self, now: float) -> bool:
        """Protect the observation ID until the coach acknowledges the requested frame."""
        if self.look_result == LookStatus.SENT and now >= self.look_ack_deadline:
            self.look_result = LookStatus.ACK_TIMEOUT
        observation = self.screen_observation
        if (self.look_result == LookStatus.ACK_TIMEOUT and observation and observation.shared_retry
                and now > observation.observed_at + SCREEN_OBSERVATION_SECONDS):
            # A voice fallback can no longer be acknowledged. Keep the normal watch interval and deduplication.
            self.look_result = None
            self.look_ack_deadline = 0.0
        return self.look_result in (LookStatus.SENT, LookStatus.ACK_TIMEOUT)

    def mark_look_read(self, observation: ScreenObservation):
        if observation.requested and self.look_result in (LookStatus.SENT, LookStatus.ACK_TIMEOUT):
            self.look_result = LookStatus.READ

    def _capture_problem(self) -> str:
        if sys.platform != "win32":
            return "棋盘截图需要在 Windows 上运行猫娘计划。可以继续文字陪聊。"
        if self.path_error:
            return "请在插件设置填写游戏程序的 .exe 完整路径，或清空该设置后重启插件。"
        return ""

    def expire_watch(self, now: float):
        if self.mode == "watching" and now >= self.watch_until:
            self.retire_capture()
            self.retire_tips()
            self.mode = "quiet"
            self.event_narration.clear()
            self.match.clear_event_basis()
            self.watch_expired = True
            self.watch_expired_notice = True
            if self.local_board:
                self.local_board.clear()
            if self.pending_look and self.pending_look.shared_retry:
                self.pending_look = None
            self._panel_tokens = {action: token_hex(16) for action in ("look", "watch")}
            self.last_frame = None
            if self.screen_observation and not self.screen_observation.requested:
                self.screen_observation = None

    def can_receive_invitation(self) -> bool:
        return (
            self.invite_on_launch and self.mode in ("idle", "quiet") and self.pending_look is None
            and not self.match_needs_confirmation and not self.match_outcome
        )

    def mark_launch_handled(self, message: str):
        self.handled_launch = self.launch.number
        if self.invitation and not self.invitation.resolution:
            self.invitation.resolution = message

    async def set_launch_invitation(self, enabled: bool):
        if type(enabled) is not bool:
            return Err(SdkError("请选择开启或关闭邀请。"))
        async with self._settings_lock:
            try:
                await self.host.config.set(INVITE_SETTING, enabled, timeout=3.0)
            except SdkError:
                return Err(SdkError("这次没能保存邀请设置，请再试一次。"))
            with self.lock:
                self.invite_on_launch = enabled
                if not enabled and self.invitation and not self.invitation.resolution:
                    self.mark_launch_handled("已关闭开游戏邀请。")
        return Ok({"invite_on_launch": enabled})

    async def set_auto_explain(self, enabled: bool):
        if type(enabled) is not bool:
            return Err(SdkError("请选择开启或关闭自动讲解。"))
        async with self._settings_lock:
            try:
                await self.host.config.set(EXPLAIN_SETTING, enabled, timeout=3.0)
            except SdkError:
                return Err(SdkError("自动讲解设置保存失败，请重试。"))
            with self.lock:
                self.auto_explain = enabled
        return Ok({"auto_explain": enabled})

    async def set_event_narration(self, setting: str, enabled: bool):
        if type(enabled) is not bool or setting not in ("preview", *NARRATION_EVENT_TYPES):
            return Err(SdkError("请选择一个有效的播报设置。"))
        async with self._settings_lock:
            current = self.event_narration.settings
            if setting == "preview":
                settings = NarrationSettings(enabled, current.muted_events)
            else:
                muted = current.muted_events - {setting} if enabled else current.muted_events | {setting}
                settings = NarrationSettings(current.preview, muted)
            if settings != current:
                try:
                    await self.host.config.set(NARRATION_SETTING, settings.view(), timeout=3.0)
                except SdkError:
                    return Err(SdkError("这次没能保存播报设置，请再试一次。"))
                with self.lock:
                    self.event_narration.configure(settings)
                    if settings.preview != current.preview or "tactical_tip" in settings.muted_events:
                        self.retire_tips()
            return Ok(settings.view())

    async def _change_persona(self, persona: str) -> dict:
        if not isinstance(persona, str) or persona not in PERSONAS:
            labels = "、".join(choice.label for choice in PERSONAS.values())
            return {"status": "invalid_persona", "message": f"可以选{labels}。"}
        async with self._settings_lock:
            if persona != self.persona_id:
                try:
                    await self.host.config.set(PERSONA_SETTING, persona, timeout=3.0)
                except SdkError:
                    return {"status": "save_failed", "message": "这次没能保存陪玩人设，请再试一次。"}
                with self.lock:
                    self.persona_id = persona
                    self.last_decision = None
                    self.retire_tips()
            label = PERSONAS[persona].label
            return {
                "status": "ok",
                "persona": persona,
                "message": f"陪玩已切换为「{label}」。",
                "answer_guide": self.reply_guide() + PERSONA_CHANGED_GUIDE,
            }

    async def change_game_chat_mode(self, preference: str, game: str = "") -> dict:
        if preference not in CHAT_MODES:
            return {"status": "invalid_game_mode", "message": "请选择自动、游戏或日常。"}
        profile = self.game_chat.resolve_game(game) if preference == "game" else None
        async with self._settings_lock:
            try:
                if preference != self.game_chat.preference:
                    await self.host.config.set(CHAT_MODE_SETTING, preference, timeout=3.0)
                if profile is not None and profile != self.game_chat.manual_game:
                    await self.host.config.set(CHAT_GAME_SETTING, profile.name, timeout=3.0)
            except SdkError:
                return {"status": "save_failed", "message": "这次没能保存聊天模式，请再试一次。"}
            return {"status": "ok", **self.game_chat.select(preference, self.role, profile)}

    def pause_for_game_exit(self) -> str:
        """Stop screenshots after 金铲铲之战 closes; keep the match record for a relaunch."""
        with self.lock:
            self.retire_capture()
            self.position_until = 0.0
            self.position_active = False
            self.input_game_pid = None
            self.input_notice_pids.clear()
            self.input_notice_retry_at = 0.0
            if self.match_board_pid is not None:
                self._board_exited = True
            self.match_board_pid = None
            self.waiting_for_board = False
            self.last_decision = None
            # Retire pending tools, panel receipts and one-shot looks in every mode.
            self.match_generation += 1
            self.match_revision += 1
            self.recent_events = ()
            self.recent_events_at = 0.0
            self.event_narration.clear()
            self.match.clear_event_basis()
            self.clear_observation()
            self.last_frame = None
            self.watch_until = 0.0
            self.next_watch = 0.0
            if self.mode != "watching":
                return ""
            self.mode = "quiet"
        return "金铲铲已关闭，先停下看图，本局记录还在。重新打开后说「继续本局」或「开新一局」就能接着聊。"

    def match_status(self, now: float, provenance: dict) -> dict:
        status = {
            "match_revision": self.match_revision,
            "event_narration": self.event_narration.view(now),
            "match_fact_provenance": {
                key: provenance[key] for key in ("round", "health", "gold", "level")
                if key in provenance and not self.match_needs_confirmation
            },
        }
        if self.recent_events and now - self.recent_events_at <= EVENT_DISPLAY_SECONDS and not self.match_needs_confirmation:
            status["recent_events"] = list(self.recent_events)
            status["recent_event_age_seconds"] = max(0, int(now - self.recent_events_at))
        return status

    async def companion(self, *, action: str, details: str = "", round: str | None = None, outcome: str | None = None,
                        review_topic: str = "", persona: str = "", confirm_vision: bool = False,
                        from_panel: bool = False, game_mode: str = "", game: str = "", follow_up: str = "", **_):
        if action == "persona":
            return await self._change_persona(persona)
        if action == "game_mode":
            return await self.change_game_chat_mode(game_mode, game)
        if action == "status":
            installation_status = await self._installation.status(self.game_executable)
            if from_panel:
                await self.voice.refresh(self.role)
        now = time.monotonic()
        details = details.strip()[:240] if isinstance(details, str) else ""

        with self.lock:
            self.expire_watch(now)
            if action == "follow_up":
                return self.follow_up(follow_up, now)
            if self.match_needs_confirmation and action in ("start", "watch"):
                return {"mode": self.mode, "message": "请先确认是继续本局，还是新开一局。"}
            if action == "start":
                if self.mode != "idle":
                    return {"mode": self.mode, "message": "陪伴已经开启。"}
                return self.start_quiet(new_match=True, keep_plan=True)
            if action == "new_match":
                if self.mode == "watching":
                    return self.start_watching(now, new_match=True)
                return self.start_quiet(new_match=True)
            if action == "resume_match":
                if self.match_confirmation_round is not None:
                    self.clear_match_confirmation()
                elif self.match_needs_confirmation:
                    self.confirm_match()
                if self.waiting_for_board:
                    return {"mode": self.mode, "message": "本局记录还在，等棋盘窗口回来就能继续。"}
                return {"mode": self.mode, "message": "已继续刚才这局，记录还在。"}
            if action in ("adjust_position", "finish_position"):
                if action == "adjust_position" and self.input_enabled:
                    self.position_until = now + POSITION_SECONDS
                    return {"mode": self.mode, "position_seconds": POSITION_SECONDS,
                            "message": "可以拖动我的角色和对话框顶栏了。20 秒后自动恢复游戏鼠标放行。"}
                self.position_until = 0.0
                return {"mode": self.mode, "position_seconds": 0,
                        "message": "已结束临时调整。" if self.input_enabled else "桌宠和对话框已可点按。"}
            if action in ("restore_mouse", "pass_mouse", "auto_mouse"):
                self.position_until = 0.0
                self.input_enabled = action != "restore_mouse"
                self.input_always_pass = action == "pass_mouse"
                if self.input_enabled:
                    self.input_notice_pids.clear()
                    self.input_notice_retry_at = 0.0
                return {"mode": self.mode, "mouse_assist": self.input_enabled}
            if action == "quiet":
                return self.start_quiet(new_match=False)
            if action in ("look", "watch"):
                return self._request_vision(action, details, now, from_panel=from_panel, confirmed=confirm_vision is True)
            if action == "reaction":
                if outcome not in OUTCOMES:
                    return {"status": "invalid_outcome", "message": "请确认是刚打完一轮，还是已经打完整局。"}
                if self.match_needs_confirmation:
                    return {"status": "match_confirmation", "message": "请先确认是继续本局，还是新开一局。"}
                match_round = self.match.view(now)[0].get("round") if outcome not in MATCH_OUTCOMES else None
                if outcome in MATCH_OUTCOMES:
                    self.match_outcome = outcome
                    self.retire_capture()
                    self.event_narration.settle_match()
                    self.recent_events = tuple(
                        event for event in self.recent_events if event["type"] == outcome
                    )
                self.reaction = MatchReaction(outcome, self.persona_id, match_round)
                return {
                    "status": "ok", "reaction": self.reaction.view(),
                    "answer_guide": self.reply_guide(live=True) + REACTION_GUIDE,
                }
            if action == "review":
                match_round = clean_round(round)
                if round not in (None, "") and match_round is None:
                    return {"status": "invalid_round", "question": "你想回看哪个回合？可以说 4-2。"}
                topic = review_topic if review_topic in ("augment", "equipment", "shop") else ""
                records = self.match.review.entries(match_round, topic)
                return {
                    "mode": self.mode,
                    "status": "ok" if records else "no_review",
                    "key_rounds": records[-1:] if topic else records[-2:],
                    "message": "" if records else "这局暂时没有对应的回合记录。",
                    "answer_guide": self.reply_guide() + REVIEW_GUIDE,
                }
            if action in ("finish", "stop"):
                if outcome == "":
                    outcome = None
                if action == "finish" and outcome is not None and outcome not in MATCH_OUTCOMES:
                    return {"status": "invalid_outcome", "message": "结束本局时请选择整局结果，也可以省略结果。"}
                facts, _ = self.match.view(now)
                review = self.match.review.entries() if action == "finish" else []
                reaction = self.reaction
                self.mark_launch_handled("这次陪伴已结束。")
                self.reset_match()
                self.set_mode("idle")
                if action == "finish":
                    if outcome is not None:
                        self.reaction = MatchReaction(outcome, self.persona_id)
                    elif reaction and reaction.outcome in MATCH_OUTCOMES:
                        self.reaction = reaction
                    return {
                        "mode": self.mode,
                        "player_report": details,
                        "last_reported_board": facts,
                        "key_rounds": review,
                        "message": "本局陪伴已结束。从关键回合记录里挑一两轮复盘。",
                        "answer_guide": self.reply_guide() + (REACTION_GUIDE if self.reaction else "") + REVIEW_GUIDE,
                        **({"reaction": self.reaction.view()} if self.reaction else {}),
                    }
                return {"mode": self.mode, "message": "金铲铲陪伴已结束。"}
            if action == "status":
                pending = self.pending_look if self.pending_look and now < self.pending_look.expires_at else None
                match_facts, match_provenance = self.match.view(now)
                self.waiting_for_analysis(now)
                result = {
                    "mode": self.mode,
                    "look_pending": pending is not None,
                    "role": self.role,
                    "persona": self.persona_id,
                    "persona_name": PERSONAS[self.persona_id].label,
                    "persona_choices": [persona.label for persona in PERSONAS.values()],
                    "personas": [
                        {"id": key, "label": persona.label, "approach": persona.approach, "preview": persona.preview}
                        for key, persona in PERSONAS.items()
                    ],
                    "invite_on_launch": self.invite_on_launch,
                    "auto_explain": self.auto_explain,
                    "game_chat": self.game_chat.view(),
                    "live": self.live.view(now),
                    **self.match_status(now, match_provenance),
                    "vision_acknowledged": self.vision_acknowledged,
                    "match_needs_confirmation": self.match_needs_confirmation,
                    "match_confirmation_round": self.match_confirmation_round,
                    "waiting_for_board": self.waiting_for_board,
                    "watch_expired": self.watch_expired and self.mode == "quiet",
                    "mouse_assist": self.input_enabled,
                    "mouse_always_pass": self.input_always_pass,
                    "game_detected": self.launch.is_open,
                    "board_window_available": self.launch.board_pid is not None,
                    "game_installation": {"status": installation_status},
                    "match_facts": {
                        key: match_facts[key]
                        for key in ("round", "health", "gold", "level")
                        if key in match_facts and not self.match_needs_confirmation
                    },
                }
                invitation = self.invitation
                if from_panel:
                    result["plain_capture_only"] = self.plain_capture_only
                    result["system_capture_only"] = self.system_capture_only
                    if self._window_capture:
                        result["capture_stats"] = self._window_capture.diagnostics()
                if from_panel and not self.match_needs_confirmation:
                    result["vision_tokens"] = self._panel_tokens.copy()
                if self.local_board and (reading := self.local_board.view(
                    now, for_chat=not from_panel, for_panel=from_panel,
                )):
                    result["local_board"] = reading
                    if not from_panel and any(reading.get(field) for field in ("guide_units", "guide_options", "worn_groups", "item_bar")):
                        result["chat_names"] = chat_names_for(self.local_board.catalogue.cached_season())
                    if not from_panel and reading.get("item_bar"):
                        result["answer_guide"] = ITEM_BAR_GUIDE
                        if recipes := self.local_board.chat_recipes(now):
                            result["possible_recipes"] = recipes
                    if not from_panel and reading["status"] == "augments":
                        result["augment_panel"] = compare_panel(reading, self.local_board.catalogue, match_facts, PERSONAS[self.persona_id])
                        result["answer_guide"] = AUGMENT_GUIDE
                    if not from_panel and reading["status"] == "reference":
                        result["answer_guide"] = REFERENCE_GUIDE
                    if not from_panel and reading.get("worn_groups"):
                        result["answer_guide"] = result.get("answer_guide", "") + WEARER_GUIDE
                    if not from_panel and reading.get("shop"):
                        result["answer_guide"] = result.get("answer_guide", "") + SHOP_READING_GUIDE
                if (not from_panel and not self.match_needs_confirmation and not self.match_outcome
                        and result.get("local_board", {}).get("status") not in ("lobby", "reference", "augments")):
                    if self.local_board and (context := shopping_context(
                        self, self.local_board.catalogue, now, match_facts, match_provenance,
                    )):
                        result.update(context)
                        if (plan := context.get("shop_plan")) and (options := self.local_board.shop_options(
                            now, match_facts, plan, result.get("local_board"),
                        )):
                            result["shop_upgrades"] = options
                        result["answer_guide"] = result.get("answer_guide", "") + SHOP_PLAN_GUIDE
                    if roster := recorded_roster(match_facts, match_provenance):
                        result["roster"] = roster
                        result["answer_guide"] = result.get("answer_guide", "") + ROSTER_GUIDE
                if from_panel:
                    result["voice"] = self.voice.view(result["live"], now)
                    if self.screen_observation:
                        result["last_board_source"] = "shared" if self.screen_observation.shared_id else "window"
                        result["last_board_age"] = max(0, int(now - self.screen_observation.observed_at))
                if (
                    from_panel and self.can_receive_invitation() and self.launch.is_open
                    and invitation and not invitation.resolution and invitation.launch == self.launch.number
                ):
                    result["launch_invitation"] = invitation.token
                if self.input_enabled and now < self.position_until:
                    result["position_seconds"] = math.ceil(self.position_until - now)
                if self.input_enabled and self.position_active:
                    result["position_active"] = True
                elif self.input_game_pid is not None and self.input_enabled:
                    result["mouse_passthrough"] = True
                if self.input_issue:
                    result["mouse_passthrough_issue"] = self.input_issue
                look_status = self.pending_look.status if self.pending_look else self.look_result
                if look_status is not None:
                    failed = pending is None and look_status not in (
                        LookStatus.SENT, LookStatus.READ, LookStatus.ACK_TIMEOUT,
                    )
                    result["look_status"] = look_status.value
                    result["look_failed"] = failed
                    result["look_feedback"] = (LOOK_FAILED if failed else "") + LOOK_TEXT[look_status].format(role=self.role)
                return result

        return {"status": "unknown_action", "message": "请选一种金铲铲陪伴操作。"}
