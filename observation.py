"""Schedule board screenshots and send observation feedback to the character."""

from __future__ import annotations

import asyncio
import time
from secrets import token_hex
from typing import TYPE_CHECKING

from .capture import CaptureUnavailable, Frame, MouseBusy, capture_game, is_current_board_window
from .companion import WATCH_DURATION_SECONDS, ScreenObservation
from .event_cues import atmosphere_hint
from .event_narration import NarrationDecision
from .invitation import check_launch_invitation
from .local_board import MATCH_TTL
from .look_feedback import LOOK_FAILED, LOOK_TEXT, LookStatus
from .prompts import (
    AUTOMATIC_OBSERVATION_GUIDE,
    EVENT_NARRATION_GUIDE,
    OBSERVATION_GUIDE,
    OBSERVATION_HEADER,
    SHARED_OBSERVATION_GUIDE,
    WEARER_POSITION_GUIDE,
)
from .shared_screen import CHECK_INTERVAL, MIN_COMMENT_INTERVAL, WindowCheck, major_change, read_shared_board

if TYPE_CHECKING:
    from plugin.sdk.plugin import NekoPluginBase

    from .companion import CompanionSession, LookRequest

AUTOMATIC_RETRY_SECONDS = 10
UPLOAD_TIMEOUT_SECONDS = 3.0
# Keep automatic window analysis on the same frame for the full OCR matching window.
LOBBY_CHECK_SECONDS = MATCH_TTL
WATCH_EXPIRED_NOTICE = (
    f"边看边聊已满 {WATCH_DURATION_SECONDS // 60} 分钟，先转为安静陪聊，本局记录还在。"
    "想继续让我看，在陪伴面板点「边看边聊」或直接喊我。"
)
MOUSE_NOTICE = "可以直接拖动 Yui 和对话框顶栏了。从棋盘拖装备时会自动让开。"
FULL_PASS_NOTICE = "已开启全程穿透，聊天浮窗已退到游戏后面。"


class BoardObservation:
    def __init__(self, host: NekoPluginBase, session: CompanionSession):
        self.host = host
        self.session = session

    def _send(self, role: str, text: str, coalesce_key: str, *, notice: bool = False, image: dict | None = None) -> bool:
        # The host can call back into the session synchronously. Only pass snapshotted data here.
        parts = [{"type": "text", "text": text}]
        if image is not None:
            parts.append(image)
        try:
            result = self.host.push_message(
                source=self.host.plugin_id,
                target_lanlan=role,
                visibility=["chat", "hud"] if notice else [],
                ai_behavior="blind" if notice else "respond",
                parts=parts,
                coalesce_key=coalesce_key,
            )
            if result.get("submitted") is True:
                return True
            self.host.logger.warning(f"金铲铲消息未提交（{coalesce_key}）")
        except Exception as error:
            self.host.logger.warning(f"金铲铲消息未提交（{coalesce_key}，{type(error).__name__}）")
        return False

    def _narration_text(self, decision: NarrationDecision) -> str:
        summaries = "；".join(str(event.get("summary") or "") for event in decision.events)
        hint = atmosphere_hint(list(decision.events))
        direction = hint["instruction"] if hint else ""
        text = EVENT_NARRATION_GUIDE.format(summaries=summaries, direction=direction)
        return self.session.reply_guide(live=True) + text

    def _watch_key(self) -> tuple[int, int]:
        return self.session.match_generation, self.session.watch_revision

    def _still_wanted(self, key: tuple[int, int], request: LookRequest | None) -> bool:
        session = self.session
        now = time.monotonic()
        session.expire_watch(now)
        if key != self._watch_key() or session.match_needs_confirmation or session.waiting_for_board:
            return False
        if session.pending_look is not request or session.path_error:
            return False
        if request is not None:
            return now < request.expires_at
        if session.mode != "watching" or session.waiting_for_analysis(now):
            return False
        # A player turn can start while preparing a message or uploading a frame.
        if session.conversation_busy(now):
            self._postpone_automatic_watch(now)
            return False
        return True

    def _postpone_automatic_watch(self, now: float) -> None:
        self.session.live.note_deferred()
        self.session.next_watch = now + AUTOMATIC_RETRY_SECONDS

    def _deliver_notices(self) -> None:
        session = self.session
        with session.lock:
            session.expire_watch(time.monotonic())
            expired, key, role = session.watch_expired_notice, self._watch_key(), session.role
        if expired and self._send(role, WATCH_EXPIRED_NOTICE, "jcc-watch-expired", notice=True):
            with session.lock:
                if key == self._watch_key():
                    session.watch_expired_notice = False
        with session.lock:
            pid = session.input_game_pid
            if (pid is None or pid in session.input_notice_pids or time.monotonic() < session.input_notice_retry_at
                    or not session.input_enabled or session.waiting_for_board):
                return
            generation, role = session.match_generation, session.role
            notice = FULL_PASS_NOTICE if session.input_always_pass else MOUSE_NOTICE
        sent = self._send(role, notice, "jcc-mouse-passthrough", notice=True)
        with session.lock:
            if generation != session.match_generation or pid != session.input_game_pid or not session.input_enabled:
                return
            if sent:
                session.input_notice_pids.add(pid)
            else:
                session.input_notice_retry_at = time.monotonic() + AUTOMATIC_RETRY_SECONDS

    async def observe_board(self):
        session = self.session
        try:
            await check_launch_invitation(self.host, session, time.monotonic())
        except OSError as error:
            self.host.logger.warning(f"金铲铲窗口检查失败（{type(error).__name__}）")
        with session.lock:
            if session.capturing:
                return
            session.capturing = True
        try:
            self._deliver_notices()
            await self._observe_once()
        finally:
            with session.lock:
                session.capturing = False

    async def _observe_once(self):
        session = self.session
        with session.lock:
            now = time.monotonic()
            if session.path_error or session.match_needs_confirmation:
                return
            request, role, key = session.pending_look, session.role, self._watch_key()
            auto = request is None and session.mode == "watching" and not session.waiting_for_board
            if request and request.expires_at <= now:
                session.pending_look = None
                session.look_result = request.status
        if request and request.expires_at <= now:
            self.host.logger.info("金铲铲看图请求到期")
            self._send(role, LOOK_FAILED + LOOK_TEXT[request.status], "jcc-look-failure", notice=True)
            return
        allow_reply = auto and await session.voice.allow_automatic_reply(role)
        with session.lock:
            now = time.monotonic()
            session.expire_watch(now)
            if key != self._watch_key() or session.pending_look is not request or role != session.role:
                return
            if session.waiting_for_board or session.match_needs_confirmation or session.path_error:
                return
            player_busy = session.conversation_busy(now)
            if request is None and session.waiting_for_analysis(now):
                if session.mode == "watching" and session.local_board:
                    session.local_board.schedule()
                return
            session.expire_tip(now)
            narration_decision = session.event_narration.tick(
                now,
                user_busy=request is not None or player_busy or not allow_reply,
                mode=session.mode,
                match_needs_confirmation=session.match_needs_confirmation,
                match_generation=session.match_generation,
            )
            narrating = narration_decision.action == "ready"
            if narrating and session.event_narration.settings.preview:
                session.event_narration.mark_previewed(narration_decision, now)
                narrating = False
            early = request is None and now < session.next_watch
            if not narrating and request is None:
                if session.mode != "watching":
                    return
                if not allow_reply or player_busy:
                    if session.local_board:
                        session.local_board.schedule()
                    if player_busy and allow_reply and not early:
                        self._postpone_automatic_watch(now)
                    return
                if early and session.local_board and (now < session.next_shared_check or not session.last_frame
                                                       or not session.vision_acknowledged):
                    session.local_board.schedule()
                if early and (now < session.next_shared_check or not session.last_frame or not session.vision_acknowledged):
                    return
                if early:
                    session.next_shared_check = now + CHECK_INTERVAL
        if narrating:
            try:
                text = self._narration_text(narration_decision)
            except Exception as error:
                self.host.logger.warning(f"金铲铲播报准备失败（{type(error).__name__}）")
                submitted = False
            else:
                # Keep the batch revocable while formatting, then claim it just before the host call.
                with session.lock:
                    if role != session.role or not self._still_wanted(key, request):
                        return
                    session.expire_tip(time.monotonic())
                    if not session.event_narration.begin_submission(narration_decision):
                        return
                submitted = self._send(role, text, "jcc-event-narration")
            submitted_at = time.monotonic()
            with session.lock:
                session.event_narration.mark_submitted(narration_decision, submitted, submitted_at)
                if key == self._watch_key() and session.mode == "watching":
                    if submitted:
                        session.voice.submitted(submitted_at)
                        session.settle_tip(narration_decision.events, submitted_at)
                    session.next_watch = max(session.next_watch, submitted_at + AUTOMATIC_RETRY_SECONDS)
            return
        await self._capture(key, request, role, early=early)

    async def _capture(self, key: tuple[int, int], request: LookRequest | None, role: str, *, early: bool = False):
        session = self.session

        def authorized():
            with session.lock:
                return self._still_wanted(key, request) and role == session.role

        try:
            shared = None
            check = WindowCheck()
            with session.lock:
                if not self._still_wanted(key, request) or role != session.role:
                    return
                scope = session.capture_scope()
            if session.vision_acknowledged and not (request and request.shared_retry):
                shared = await read_shared_board(
                    self.host, role, session.game_executable, session.match_board_pid, since=session.vision_since,
                    authorized=authorized, scope=scope, check=check,
                )
            if early and shared is None:
                with session.lock:
                    if session.local_board and self._still_wanted(key, request):
                        if not check.attempted:
                            session.local_board.schedule()
                        elif check.frame:
                            session.local_board.schedule(check.frame, captured_at=check.observed_at)
                        else:
                            session.local_board.capture_missed("window")
                return
            with session.lock:
                if not self._still_wanted(key, request):
                    return
            frame = shared or check.frame
            if not check.attempted and frame is None:
                frame = await asyncio.to_thread(capture_game, session.game_executable, scope)
            if frame is None:
                with session.lock:
                    if session.local_board and self._still_wanted(key, request):
                        session.local_board.capture_missed("window")
                return
            captured_at = shared.observed_at if shared else check.observed_at or time.monotonic()
            scan = None
            with session.lock:
                if not self._still_wanted(key, request):
                    return
                if session.match_board_pid not in (None, frame.window.process_id):
                    return
                reader = session.local_board
                if reader and request is None:
                    scan = reader.schedule(Frame(frame.jpeg, frame.fingerprint, frame.window), captured_at=captured_at)
                previous = session.screen_observation
                if shared and previous and (shared.frame_id == previous.shared_id or captured_at <= previous.observed_at):
                    return
                if early and not major_change(frame.fingerprint, session.last_frame):
                    return
                if request is None and session.last_frame:
                    change = sum(abs(a - b) for a, b in zip(frame.fingerprint, session.last_frame))
                    if change < 4 * len(frame.fingerprint):
                        session.next_watch = time.monotonic() + AUTOMATIC_RETRY_SECONDS
                        return

            # Wait only for automatic window observations. Voice and explicit looks keep their own deadlines.
            if reader and request is None and shared is None:
                if scan is not None:
                    await asyncio.wait({scan}, timeout=LOBBY_CHECK_SECONDS)
                with session.lock:
                    if not self._still_wanted(key, request) or role != session.role:
                        return
                    if reader.task and not reader.task.done():
                        # A cold OCR engine can outlast this tick. Recheck with a fresh frame.
                        return
                    if reader.non_match_frame(captured_at):
                        session.screen_observation = None
                        session.last_frame = None
                        session.next_watch = reader.next_scan
                        session.next_shared_check = reader.next_scan
                        return
            if not is_current_board_window(frame.window, session.game_executable):
                return
            image = None
            if shared is None:
                async with asyncio.timeout(UPLOAD_TIMEOUT_SECONDS):
                    image = await self.host.ctx.images.upload(frame.jpeg, mime="image/jpeg", timeout=UPLOAD_TIMEOUT_SECONDS)
            # Capture, OCR and upload can outlast the panel's last voice status.
            if request is None and not await session.voice.allow_automatic_reply(role, fresh=True):
                with session.lock:
                    if key == self._watch_key() and role == session.role and not session.pending_look:
                        self._postpone_automatic_watch(time.monotonic())
                return
            if not is_current_board_window(frame.window, session.game_executable):
                return
            with session.lock:
                if (not self._still_wanted(key, request) or role != session.role
                        or session.match_board_pid not in (None, frame.window.process_id)):
                    return
                observation = ScreenObservation(
                    token_hex(6), captured_at, requested=request is not None,
                    shared_id=shared.frame_id if shared else "", fingerprint=frame.fingerprint,
                    shared_retry=request is not None and request.shared_retry,
                )
                prompt = OBSERVATION_HEADER.format(token=observation.token)
                prompt += SHARED_OBSERVATION_GUIDE if shared else "这是刚取得的游戏窗口快照。"
                prompt += OBSERVATION_GUIDE
                if request is None:
                    if reader and shared is None and scan is not None:
                        positions = reader.wearer_positions(observation, time.monotonic())
                        if positions:
                            prompt += WEARER_POSITION_GUIDE.format(positions="、".join(f"({x},{y})" for x, y in positions))
                    prompt += AUTOMATIC_OBSERVATION_GUIDE
                elif request.question:
                    prompt += f"玩家想确认的棋盘问题是「{request.question}」。请先回答这个问题。"
                else:
                    prompt += "玩家请你看一下这轮，指出画面上最值得关注的一件事。"
                text = prompt + session.reply_guide(live=True)
                previous_observation = session.screen_observation
                previous_look = session.look_result, session.look_ack_deadline
                # The host may invoke the coach while push_message is still returning.
                session.screen_observation = observation
                if request is not None:
                    session.mark_look_sent(time.monotonic())
            accepted = self._send(role, text, "jcc-watch" if request is None else "jcc-look", image=image)
            with session.lock:
                session.expire_watch(time.monotonic())
                if key != self._watch_key() or session.pending_look is not request:
                    return
                if request is None and session.mode != "watching":
                    return
                if accepted:
                    session.voice.submitted(time.monotonic())
                    session.pending_look = None
                    if session.local_board and request and session.mode == "watching":
                        session.local_board.schedule(Frame(frame.jpeg, frame.fingerprint, frame.window),
                                                     captured_at=captured_at, requested=True)
                    session.last_frame = frame.fingerprint
                    session.next_watch = time.monotonic() + session.watch_interval
                    session.next_shared_check = time.monotonic() + MIN_COMMENT_INTERVAL
                    if request is not None:
                        self.host.logger.info("金铲铲看图已将画面提交给角色会话")
                else:
                    if session.screen_observation is observation:
                        session.screen_observation = previous_observation
                        session.look_result, session.look_ack_deadline = previous_look
                    if request:
                        request.status = LookStatus.DELIVERY_ERROR
                    else:
                        session.next_watch = time.monotonic() + AUTOMATIC_RETRY_SECONDS
        except MouseBusy:
            with session.lock:
                if self._still_wanted(key, request):
                    if session.local_board:
                        session.local_board.capture_missed("mouse_busy")
                    if request:
                        request.status = LookStatus.MOUSE_BUSY
        except CaptureUnavailable as error:
            with session.lock:
                if self._still_wanted(key, request):
                    if session.local_board:
                        session.local_board.capture_missed(str(error.status))
                    if request:
                        request.status = error.status
                    else:
                        session.next_watch = time.monotonic() + AUTOMATIC_RETRY_SECONDS
        except Exception as error:
            self.host.logger.warning(f"金铲铲画面处理失败（{type(error).__name__}）")
            with session.lock:
                if self._still_wanted(key, request):
                    if request:
                        request.status = LookStatus.PROCESSING_ERROR
                    else:
                        session.next_watch = time.monotonic() + AUTOMATIC_RETRY_SECONDS
