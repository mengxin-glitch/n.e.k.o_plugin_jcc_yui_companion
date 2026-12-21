"""Track a game launch across the lobby, board, and foreground changes."""

from __future__ import annotations

import asyncio
import inspect
import sys
import time
from copy import copy
from dataclasses import dataclass
from secrets import token_hex
from typing import TYPE_CHECKING

from plugin.sdk.plugin import ChatCard, Err, Ok, SdkError

from .capture import Window, Windows, game_window_executable, is_pc_launcher, windows_api
from .look_feedback import VISION_NOTICE
from .panel_window import open_panel

if TYPE_CHECKING:
    from plugin.sdk.plugin import NekoPluginBase

    from .companion import CompanionSession

CARD_RETRY_SECONDS = 10
INVITE_ACTION = "answer_launch_invitation"
INVITE_DECISIONS = ("watch", "accept", "skip")
STABLE_WINDOW_SECONDS = 1.5
HANDOFF_SECONDS = 20.0
INVITATION_TEXT = "要一起玩金铲铲吗？"
MATCH_CHANGE_TEXT = "检测到新的金铲铲游戏窗口。可以在陪伴面板选择「新一局」或「继续本局」。"
INVITATION_HTML = f"""
<strong>开金铲铲啦，这把要我陪你吗？</strong>
<p>接受邀请会同时打开金铲铲战术面板。</p>
<p>边看边聊会在空闲时约每 6 秒在本机识别前台棋盘，最长 90 分钟，可随时暂停。遇到黑图时可能保持窗口捕获，Windows 会显示边框。{VISION_NOTICE}</p>
<div class="choices">
  <button type="button" data-neko-action="watch">边看边聊</button>
  <button type="button" data-neko-action="accept">安静陪聊</button>
  <button type="button" data-neko-action="skip">这次跳过</button>
</div>
"""
INVITATION_CSS = """
.choices { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
button { color: inherit; font: inherit; background: transparent; border: 1px solid currentColor;
         border-radius: 8px; padding: 5px 12px; cursor: pointer; }
button[data-neko-action="watch"] { color: white; background: #5550a3; border-color: #5550a3; }
button:focus-visible { outline: 2px solid currentColor; outline-offset: 2px; }
"""


class GameLaunch:
    def __init__(self):
        self.number = 0
        self.is_open = False
        self._windows: dict[Window, bool] = {}
        self._missing_since: float | None = None
        self._invite_window: Window | None = None
        self._invite_since = 0.0
        self._board_pid: int | None = None

    @property
    def tracking(self) -> bool:
        return bool(self._windows)

    @property
    def board_pid(self) -> int | None:
        return self._board_pid

    def poll(self, api: Windows, configured_path: str, now: float, *, enabled: bool,
             board_detected: bool = False) -> bool:
        foreground = api.foreground() if enabled else None
        executable = game_window_executable(api, foreground, configured_path) if foreground else ""
        windows: dict[Window, bool] = {}
        if executable or self.tracking or board_detected:
            for window in api.visible_windows():
                path = executable if window == foreground else game_window_executable(api, window, configured_path)
                if path:
                    windows[window] = not is_pc_launcher(path)

        verified_foreground = foreground if executable and api.foreground() == foreground else None
        if verified_foreground:
            windows[verified_foreground] = not is_pc_launcher(executable)
        self._update_windows(api, windows, now)
        boards = {window.process_id for window, is_board in windows.items() if is_board}
        if verified_foreground and verified_foreground.process_id in boards:
            self._board_pid = verified_foreground.process_id
        elif len(boards) == 1:
            self._board_pid = next(iter(boards))
        elif self._board_pid not in boards:
            self._board_pid = None

        candidate = verified_foreground
        # Reloading while the panel has focus should still offer the running game.
        # Capture independently requires an explicit opt-in and a foreground board.
        if candidate is None and enabled and board_detected and len(boards) == 1:
            visible = [window for window, board in windows.items() if board and not api.is_iconic(window.handle)]
            if len(visible) == 1:
                candidate = visible[0]
        if candidate is None:
            self._invite_window = None
            return False
        if candidate != self._invite_window:
            self._invite_window = candidate
            self._invite_since = now
            return False
        return now - self._invite_since >= STABLE_WINDOW_SECONDS

    def _update_windows(self, api: Windows, windows: dict[Window, bool], now: float) -> None:
        self.is_open = bool(windows)
        if self._missing_since is not None and now - self._missing_since >= HANDOFF_SECONDS:
            # A hidden window can still belong to the same launch after the handoff grace period.
            self._windows = {window: kind for window, kind in self._windows.items() if api.window(window.handle) == window}
            if not self._windows:
                self._missing_since = None
        if not windows:
            if self.tracking and self._missing_since is None:
                self._missing_since = now
            return

        previous_pids = {window.process_id for window in self._windows}
        same_process = any(window.process_id in previous_pids for window in windows)
        # The lobby and the board can replace one another between samples.
        handoff = self.tracking and set(self._windows.values()).isdisjoint(windows.values())
        if not (same_process or handoff):
            self.number += 1
            self._invite_window = None
            self._board_pid = None
        self._windows = windows
        self._missing_since = None


@dataclass
class LaunchInvitation:
    token: str
    launch: int
    card: ChatCard | None = None
    resolution: str = ""
    card_retry_at: float = 0.0
    # Set while create_card is awaited, so an overlapping check cannot post a second card.
    card_pending: bool = False
    floating: bool = False


async def dismiss_invitation(host: NekoPluginBase, invitation: LaunchInvitation) -> None:
    """Retire the original display, including a late result from a previous launch."""
    card = invitation.card
    if card is None:
        return
    invitation.card = None
    try:
        if invitation.floating:
            await card.close()
        else:
            message = invitation.resolution or "这次游戏邀请已结束。"
            await card.update(html=f"<p>{message}</p>", summary=message, actions={})
    except Exception as error:
        host.logger.warning(f"金铲铲邀请收起失败（{type(error).__name__}）")


async def _present_invitation(host: NekoPluginBase, role: str, offer: LaunchInvitation) -> ChatCard:
    fields = {
        "target_lanlan": role,
        "summary": INVITATION_TEXT,
        "html": INVITATION_HTML,
        "css": INVITATION_CSS,
        "actions": {
            choice: {"entry": INVITE_ACTION, "args": {
                "token": offer.token, "decision": choice, "show_panel": choice != "skip",
            }}
            for choice in INVITE_DECISIONS
        },
    }
    create_view = getattr(host.ctx, "create_view", None)
    if inspect.iscoroutinefunction(create_view):
        try:
            view = await create_view(title="金铲铲 · 一起玩", **fields)
        except Exception as error:
            host.logger.warning(f"金铲铲浮窗暂不可用，改发聊天邀请（{type(error).__name__}）")
        else:
            offer.floating = True
            return view
    return await host.ctx.create_card(**fields)


async def _poll_launch(session: CompanionSession, now: float, *, enabled: bool) -> bool:
    # Poll a private copy. Readers see the previous complete launch until enumeration finishes.
    async with session.launch_scan_lock:
        with session.lock:
            launch = copy(session.launch)
            path = session.game_executable
        ready = await asyncio.to_thread(
            launch.poll, windows_api(), path, now, enabled=enabled,
            board_detected=enabled and session.game_chat.auto_detected_jcc(),
        )
        with session.lock:
            if path != session.game_executable or session.path_error:
                return False
            session.launch = launch
        return ready


async def answer_launch_invitation(session: CompanionSession, token: str, decision: str, *, show_panel: bool = False):
    result = await _answer(session, token, decision, show_panel=show_panel)
    with session.lock:
        invitation = session.invitation
        if not invitation or invitation.token != token or not invitation.resolution or not invitation.floating:
            return result
        session.invitation = None
    await dismiss_invitation(session.host, invitation)
    return result


async def _answer(session: CompanionSession, token: str, decision: str, *, show_panel: bool):
    with session.lock:
        if not session.invitation or session.invitation.token != token or decision not in INVITE_DECISIONS:
            return Ok({"message": "这张邀请已结束。"})
    try:
        await _poll_launch(session, time.monotonic(), enabled=False)
    except OSError:
        return Ok({"message": "暂时读不到游戏窗口，请稍后再点一次。"})
    with session.lock:
        invitation = session.invitation
        if (
            not session.can_receive_invitation()
            or invitation is None or invitation.token != token or invitation.resolution
            or decision not in INVITE_DECISIONS
        ):
            return Ok({"message": "这张邀请已结束。"})
        now = time.monotonic()
        if invitation.launch != session.launch.number or not session.launch.tracking:
            invitation.resolution = "这次游戏邀请已结束。"
            return Ok({"message": invitation.resolution})
        if not session.launch.is_open:
            return Ok({"message": "游戏窗口正在切换。等窗口出现后可以再点一次。"})
        if session.observe_launch():
            invitation.resolution = MATCH_CHANGE_TEXT
            return Ok({"message": invitation.resolution})
        new_match = session.mode == "idle"
        if decision == "skip":
            message = "这次先跳过。想一起玩时，随时喊我。"
            session.mark_launch_handled(message)
            return Ok({"message": message})
        if decision == "watch":
            result = session.start_watching(now, new_match=new_match, keep_plan=True)
            if "mode" not in result:
                return Err(SdkError(result["message"]))
            invitation.resolution = result["message"]
        else:
            session.start_quiet(new_match=new_match, keep_plan=True)
            invitation.resolution = "安静陪聊已开启。想聊这局，随时喊我。"
        message = invitation.resolution

    if show_panel is True:
        hint = await asyncio.to_thread(open_panel, session.host)
        if hint:
            message += hint
            with session.lock:
                invitation.resolution = message
            try:
                session.host.push_message(
                    source=session.host.plugin_id, target_lanlan=session.role,
                    visibility=["chat", "hud"], ai_behavior="blind",
                    parts=[{"type": "text", "text": hint}], coalesce_key="jcc-panel-open",
                )
            except Exception as error:
                session.host.logger.warning(f"金铲铲面板提示未提交（{type(error).__name__}）")
    return Ok({"message": message})


async def check_launch_invitation(host: NekoPluginBase, session: CompanionSession, now: float):
    if sys.platform != "win32" or session.path_error:
        return
    finished = None
    window_ready = await _poll_launch(session, now, enabled=True)
    with session.lock:
        # The panel needs the board status even when launch invitations are off.
        match_changed = session.observe_launch() and session.invite_on_launch
        eligible = session.can_receive_invitation()
        ready = window_ready and eligible
        invitation = session.invitation
        if invitation and (invitation.launch != session.launch.number or not session.launch.tracking):
            invitation.resolution = invitation.resolution or "这次游戏邀请已结束。"
        if session.invite_on_launch and not eligible:
            session.mark_launch_handled("陪伴已开启。")
        if invitation and invitation.resolution:
            finished = invitation
            invitation = None
            session.invitation = None
        if ready and invitation is None and session.handled_launch != session.launch.number:
            invitation = LaunchInvitation(token_hex(12), session.launch.number)
            session.invitation = invitation
            session.handled_launch = invitation.launch
        offer = (
            invitation if ready and invitation and invitation.card is None and not invitation.card_pending
            and now >= invitation.card_retry_at else None
        )
        if offer is not None:
            offer.card_pending = True

    if match_changed:
        try:
            host.push_message(
                source=host.plugin_id,
                target_lanlan=session.role,
                visibility=["chat", "hud"],
                ai_behavior="blind",
                parts=[{"type": "text", "text": MATCH_CHANGE_TEXT}],
                coalesce_key="jcc-match-change",
            )
        except Exception as error:
            host.logger.warning(f"金铲铲换局提示未提交（{type(error).__name__}）")
    if finished:
        await dismiss_invitation(host, finished)
    if offer is None:
        return
    with session.lock:
        if offer.resolution:
            offer.card_pending = False
            return

    try:
        card = await _present_invitation(host, session.role, offer)
    except BaseException as error:
        with session.lock:
            offer.card_retry_at = time.monotonic() + CARD_RETRY_SECONDS
            offer.card_pending = False
        if not isinstance(error, Exception):
            raise
        host.logger.warning(f"金铲铲邀请未提交（{type(error).__name__}）")
        return

    with session.lock:
        offer.card = card
        offer.card_pending = False
        expired = bool(offer.resolution) or session.invitation is not offer
        role = session.role
    if expired:
        await dismiss_invitation(host, offer)
        return
    if offer.floating:
        host.logger.info("金铲铲陪伴邀请已提交给猫娘计划浮窗")
        return
    try:
        host.push_message(
            source=host.plugin_id,
            target_lanlan=role,
            visibility=["hud"],
            ai_behavior="blind",
            parts=[{"type": "text", "text": INVITATION_TEXT + "可以在角色聊天或陪伴面板里回应。"}],
            coalesce_key="jcc-launch-invitation",
        )
    except Exception as error:
        host.logger.warning(f"金铲铲邀请提示未提交（{type(error).__name__}）")
    host.logger.info("金铲铲陪伴邀请已提交给角色聊天")
