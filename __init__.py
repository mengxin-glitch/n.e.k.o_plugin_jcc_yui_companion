"""Bind the companion's lifecycle, panel, and timer to N.E.K.O."""

from __future__ import annotations

import asyncio
import time

from plugin.sdk.plugin import (
    Err,
    NekoPluginBase,
    Ok,
    SdkError,
    lifecycle,
    neko_plugin,
    plugin_entry,
    timer_interval,
    tr,
    ui,
)

from .advisor import TOOL_PARAMETERS as ADVISOR_PARAMETERS
from .coach import MatchCoach
from .companion import CompanionSession
from .desktop_input import GameInputMonitor
from .equipment import REQUEST_SCHEMA as EQUIPMENT_REQUEST_SCHEMA
from .event_narration import NARRATION_EVENT_TYPES
from .game_chat import CHAT_GAME_PARAMETER, CHAT_MODE_PARAMETER
from .game_profiles import JCC_GAME
from .invitation import INVITE_ACTION, INVITE_DECISIONS, answer_launch_invitation, dismiss_invitation
from .live_dialogue import cancel_background_tasks
from .local_board import LocalBoardReader
from .match_input import TOOL_PARAMETERS as COACH_PARAMETERS
from .observation import BoardObservation
from .panel_window import WINDOW_ACTIONS, PanelDock, open_panel
from .personas import PERSONA_PARAMETER
from .reactions import OUTCOME_PARAMETER
from .reference_queries import ReferenceQueries
from .shared_screen import frame_reader
from .shop import SHOP_SIZE
from .shop_advice import SHOP_INPUT_LIMITS
from .tactics import LINEUP_MODES, SEARCH_CATEGORIES, TacticsPanel
from .tool_registration import register_tools

PANEL_ACTIONS = (
    "start", "quiet", "stop", "new_match", "resume_match", "restore_mouse", "pass_mouse",
    "auto_mouse", "adjust_position", "finish_position", "capture_plain", "capture_auto", "capture_system",
)


@neko_plugin
class YuiJccCompanion(NekoPluginBase):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.session = CompanionSession(self)
        self.references = ReferenceQueries(self.session)
        self.session.local_board = LocalBoardReader(self.session, self.references.catalogue)
        self.match_coach = MatchCoach(self.session, self.references, self.logger)
        self.tactics = TacticsPanel(self.session, self.references)
        self.observation = BoardObservation(self, self.session)
        self.game_input = GameInputMonitor(self.session, self.logger)
        self.panel_dock = PanelDock(self.session, self.logger)
        self.dedicated_panel_available = False
        self._preview_task: asyncio.Task | None = None
        self._warmup: asyncio.Task | None = None

    @lifecycle(id="startup")
    async def startup(self, **_):
        if not await self.session.load_settings():
            return Err(SdkError("角色名称无效。请在金铲铲插件设置中填写猫娘计划里已有的角色名，再重启插件。"))
        await self.references.catalogue.open_pack(self.logger)
        store = getattr(self, "store", None)
        if getattr(store, "enabled", False) is True:
            await self.references.catalogue.open_library(store, self.logger)
            await self.session.local_board.restore_icons()
        register_panel = getattr(self, "register_static_ui", None)
        self.dedicated_panel_available = bool(register_panel and register_panel(cache_control="no-cache"))
        register_tools(self, self.session, self.references, self.match_coach)
        self.game_input.start()
        return Ok({"role": self.session.role})

    @lifecycle(id="shutdown")
    async def shutdown(self, **_):
        tasks = self._preview_task, self._warmup
        self._preview_task = self._warmup = None
        with self.session.lock:
            self.session.capture_closed = True
            capture = self.session.retire_capture()
            invitation, self.session.invitation = self.session.invitation, None
        try:
            if capture:
                await asyncio.to_thread(capture.join)
            if invitation:
                await dismiss_invitation(self, invitation)
            await cancel_background_tasks(tasks)
            if self.session.local_board:
                await self.session.local_board.close()
            await self.session.live.close()
            await self.references.catalogue.close()
            await self.session.voice.close()
            self.session.game_chat.close(self.session.role)
        finally:
            with self.session.lock:
                self.session.reset_match()
                self.session.set_mode("idle")
            try:
                await asyncio.to_thread(self.panel_dock.stop)
            finally:
                await self.game_input.stop()
        return Ok({"status": "stopped"})

    @timer_interval(id="observe_board", seconds=2)
    async def observe_board(self, **_):
        session = self.session
        await session.voice.expire()
        await self.observation.observe_board()
        if session.local_board:
            await session.local_board.finish_timer_scan()

    @timer_interval(id="detect_game_chat", seconds=2)
    async def detect_game_chat(self, **_):
        transition = await self.session.game_chat.refresh(self.session.role)
        if transition is None:
            return
        if transition.left(JCC_GAME) and (notice := self.session.pause_for_game_exit()):
            try:
                self.push_message(
                    source=self.plugin_id,
                    target_lanlan=self.session.role,
                    visibility=["chat", "hud"],
                    ai_behavior="blind",
                    coalesce_key="jcc-game-exit",
                    parts=[{"type": "text", "text": notice}],
                )
            except Exception as error:
                self.logger.warning(f"金铲铲退出提示未提交（{type(error).__name__}）")

    @timer_interval(id="refresh_equipment_catalogue", seconds=15)
    async def refresh_equipment_catalogue(self, **_):
        # N.E.K.O. runs each timer in a separate asyncio.run(). Finish the preload
        # here so loop cleanup cannot cancel it or stall two-second game detection.
        catalogue = self.references.catalogue
        if getattr(self, "_warmup", None) is None or self.session.game_chat.playing_jcc() or catalogue.missing_tables_due():
            self._warmup = asyncio.create_task(self.references.warm())
            await self._warmup
        else:
            await catalogue.tables(("equipurl",))
            await catalogue.save_library()
            if reader := getattr(self.session, "local_board", None):
                await reader.refresh_icons(preload=True)
        await self.tactics.refresh_equipment()

    @ui.context(id="companion_state")
    async def companion_state(self):
        status = await self.session.companion(action="status", from_panel=True)
        status["sharing_supported"] = callable(frame_reader(self))
        if self.session.local_board:
            status["local_test"] = self.session.local_board.test_status
            status["figure_model"] = self.session.local_board.encoder.status
        status["dedicated_panel_available"] = self.dedicated_panel_available
        status["catalogue"] = self.references.catalogue.season_status()
        status["equipment_catalogue"] = self.references.catalogue.resource_status("equipurl")
        return status

    @ui.context(id="tactics_state")
    async def tactics_state(self):
        await self.tactics.follow_equipment()
        state = self.tactics.state()
        if not (state.get("has_lineup_facts") or state.get("target_lineup") or state.get("match_outcome")
                or state.get("match_needs_confirmation") or state.get("preview_lineups")):
            task = getattr(self, "_preview_task", None)
            if task is None or task.done():
                self._preview_task = asyncio.create_task(self.tactics.refresh_previews())
        return state

    @ui.action(label=tr("desktop.overlay", default="Floating panel"), refresh_context=False)
    @plugin_entry(
        id="tactics_window",
        input_schema={
            "type": "object",
            "properties": {"action": {"type": "string", "enum": list(WINDOW_ACTIONS)}},
            "required": ["action"], "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_window(self, action: str, **_):
        if action not in WINDOW_ACTIONS or not self.dedicated_panel_available:
            return Err(SdkError("专属面板操作不可用。"))
        if action == "open":
            hint = await asyncio.to_thread(open_panel, self)
            return Err(SdkError(hint)) if hint else Ok({"status": "opened"})
        try:
            state = await asyncio.to_thread(self.panel_dock.command, action)
        except Exception as error:
            self.logger.warning(f"金铲铲窗口操作失败（{type(error).__name__}）")
            state = None
        return Ok(state or {"status": "unavailable"})

    @ui.action(label=tr("tactics.explain", default="Explain this"), refresh_context=True)
    @plugin_entry(
        id="tactics_explain",
        input_schema={
            "type": "object",
            "properties": {
                "key": {"type": "string", "minLength": 1, "maxLength": 48},
                "token": {"type": "string", "minLength": 24, "maxLength": 24},
            },
            "required": ["key", "token"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_explain(self, key: str, token: str, **_):
        result = self.tactics.explain(key, token)
        if result["status"] == "updated":
            return Err(SdkError("这条建议已经更新，请重新分析后再讲解。"))
        if result["status"] == "failed":
            return Err(SdkError("讲解没能送到角色会话，请稍后重试。"))
        return Ok(result)

    @ui.action(label=tr("tactics.autoExplain", default="Automatic explanations"), refresh_context=True)
    @plugin_entry(
        id="tactics_auto_explain",
        input_schema={
            "type": "object",
            "properties": {"enabled": {"type": "boolean"}},
            "required": ["enabled"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=6,
    )
    async def tactics_auto_explain(self, enabled: bool, **_):
        return await self.session.set_auto_explain(enabled)

    @ui.action(label=tr("tactics.lineups", default="Lineups"), refresh_context=True)
    @plugin_entry(
        id="tactics_lineups",
        input_schema={
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(LINEUP_MODES)},
                "query": {"type": "string", "maxLength": 30},
                "page": {"type": "integer", "minimum": 1},
            },
            "required": ["mode"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_lineups(self, mode: str, query: str = "", page: int = 1, **_):
        if mode not in LINEUP_MODES:
            return Err(SdkError("请选择按本局推荐、按主C或羁绊找，或浏览攻略。"))
        result = await self.tactics.load_lineups(mode, query, page)
        if result["status"] == "query_required":
            return Err(SdkError("请输入想玩的主C、羁绊或阵容名。"))
        return Ok(result)

    @ui.action(label=tr("tactics.pickLineup", default="Set target lineup"), refresh_context=True)
    @plugin_entry(
        id="tactics_pick_lineup",
        input_schema={
            "type": "object",
            "properties": {"lineup_id": {"type": "string", "maxLength": 40}},
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_pick_lineup(self, lineup_id: str = "", **_):
        if not lineup_id:
            return Ok(self.tactics.clear_target())
        result = self.tactics.pick_lineup(lineup_id)
        if result["status"] != "ok":
            return Err(SdkError("这套阵容已经不在列表里了，请重新查一次。"))
        return Ok(result)

    @ui.action(label=tr("tactics.askLineupDefault", default="Ask how to play this"), refresh_context=True)
    @plugin_entry(
        id="tactics_ask_lineup",
        input_schema={
            "type": "object",
            "properties": {
                "lineup_id": {"type": "string", "maxLength": 40},
                "question": {"type": "string", "maxLength": 80},
            },
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_ask_lineup(self, lineup_id: str = "", question: str = "", **_):
        result = self.tactics.ask_about_lineup(lineup_id, question)
        if result["status"] == "not_found":
            return Err(SdkError("先查出或选定一套阵容，再来问。"))
        if result["status"] != "ok":
            return Err(SdkError("这次没有把问题送到角色聊天，可以稍后再试。"))
        return Ok(result)

    @ui.action(label=tr("tactics.videos", default="Bilibili videos"), refresh_context=True)
    @plugin_entry(
        id="tactics_videos",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 40}},
            "required": ["query"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_videos(self, query: str, **_):
        if not isinstance(query, str) or not query.strip():
            return Err(SdkError("请输入要找的阵容、弈子或问题。"))
        return Ok(await self.tactics.search_videos(query))

    @ui.action(label=tr("tactics.matchup", default="Matchups and builds"), refresh_context=True)
    @plugin_entry(
        id="tactics_matchup",
        input_schema={"type": "object", "additionalProperties": False},
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_matchup(self, **_):
        result = await self.tactics.load_matchup()
        if result["status"] == "match_confirmation":
            return Err(SdkError("请先确认已经开了新一局，还是继续刚才那局。"))
        return Ok(result)

    @ui.action(label=tr("tactics.equipment", default="Equipment fit"), refresh_context=True)
    @plugin_entry(
        id="tactics_equipment",
        input_schema={
            "type": "object",
            "properties": {
                **{key: EQUIPMENT_REQUEST_SCHEMA["properties"][key] for key in ("champion", "form", "options")},
                "confirm_token": {"type": "string", "minLength": 24, "maxLength": 24},
            },
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_equipment(self, champion: str = "", form: str = "", options: list | None = None,
                                confirm_token: str = "", **_):
        if confirm_token:
            result = await self.tactics.confirm_equipment(confirm_token)
            if result["status"] != "recorded":
                return Err(SdkError("局面或装备已变化，请重新核对后再告诉 Yui。"))
            return Ok(result)
        result = await self.tactics.load_equipment({"champion": champion, "form": form, "options": options})
        if result["status"] == "match_confirmation":
            return Err(SdkError("请先确认已经开了新一局，还是继续刚才那局。"))
        return Ok(result)

    @ui.action(label=tr("tactics.search", default="Search the catalogue"), refresh_context=True)
    @plugin_entry(
        id="tactics_search",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 60},
                "category": {"type": "string", "enum": list(SEARCH_CATEGORIES)},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_search(self, query: str, category: str = "auto", **_):
        if not isinstance(query, str) or not query.strip():
            return Err(SdkError("请输入要查的弈子、羁绊、装备或强化名称。"))
        return Ok(await self.tactics.search_catalogue(query, category))

    @ui.action(label=tr("tactics.analyze", default="Catalogue and advice"), refresh_context=True)
    @plugin_entry(
        id="tactics_analyze",
        input_schema={
            "type": "object",
            "properties": {
                key: ADVISOR_PARAMETERS["properties"][key]
                for key in ("topic", "category", "cost", "kind", "names", "champion", "opponent", "carousel")
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_analyze(self, topic: str, **request):
        result = await self.tactics.analyze({"topic": topic, **request})
        if result["status"] == "invalid_topic":
            return Err(SdkError("请选择要看的资料库或建议类型。"))
        if result["status"] == "match_confirmation":
            return Err(SdkError("请先确认已经开了新一局，还是继续刚才那局。"))
        return Ok(result)

    @ui.action(label=tr("tactics.refreshCatalogue", default="Refresh catalogue"), refresh_context=True)
    @plugin_entry(
        id="tactics_refresh_catalogue",
        input_schema={"type": "object", "additionalProperties": False},
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def tactics_refresh_catalogue(self, **_):
        result = await self.tactics.refresh_catalogue()
        if result["status"] == "too_soon":
            return Err(SdkError("刚刚刷新过官网资料，请半分钟后再试。"))
        return Ok(result)

    @ui.action(label=tr("tactics.report", default="Report outcome"), refresh_context=True)
    @plugin_entry(
        id="tactics_reaction",
        input_schema={
            "type": "object",
            "properties": {"outcome": OUTCOME_PARAMETER},
            "required": ["outcome"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_reaction(self, outcome: str, **_):
        result = await self.session.companion(action="reaction", outcome=outcome)
        if result["status"] != "ok":
            return Err(SdkError(result["message"]))
        submitted = self.tactics.ask_for_reaction()
        return Ok({"reaction": result["reaction"], "response_submitted": submitted})

    @ui.action(label=tr("tactics.ask", default="Ask the companion to react"), refresh_context=True)
    @plugin_entry(
        id="tactics_ask_reaction",
        input_schema={"type": "object", "additionalProperties": False},
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_ask_reaction(self, **_):
        if not self.tactics.ask_for_reaction():
            return Err(SdkError("这次没有把结果送到角色聊天，可以稍后再试。"))
        return Ok({"submitted": True})

    @ui.action(label=tr("tactics.shopFeedback", default="Report shop result"), refresh_context=True)
    @plugin_entry(
        id="tactics_shop_feedback",
        input_schema={
            "type": "object",
            "properties": {
                "token": {"type": "string", "minLength": 24, "maxLength": 24},
                "status": {"type": "string", "enum": [
                    "bought", "skipped", "inputs", "balance", "still_losing", "stabilized", "pending",
                ]},
                "slots": {"type": "array", "maxItems": SHOP_SIZE, "uniqueItems": True,
                          "items": {"type": "integer", "minimum": 0, "maximum": SHOP_SIZE - 1}},
                **{key: {"type": "integer", "minimum": 0, "maximum": limit} for key, limit in SHOP_INPUT_LIMITS.items()},
            },
            "required": ["token", "status"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_shop_feedback(self, token: str, status: str, gold: int | None = None,
                                    slots: list[int] | None = None, reserve_gold: int | None = None,
                                    bench_slots: int | None = None, **_):
        result = self.tactics.record_shop_feedback(
            token, status, gold, slots=slots, reserve_gold=reserve_gold, bench_slots=bench_slots,
        )
        if result["status"] == "updated":
            return Err(SdkError("这排商店已经更新，请重新看一眼当前建议。"))
        if result["status"] != "ok":
            return Err(SdkError("请核对本局余钱和商店反馈。"))
        return Ok(result)

    @plugin_entry(
        id="jcc_coach",
        name="金铲铲对局教练兼容入口",
        description="兼容旧宿主把金铲铲教练误路由成普通插件入口。正式模型工具仍使用 jcc_coach。",
        input_schema=COACH_PARAMETERS,
        metadata={"agent_auto": False},
        persist=False,
        timeout=14,
    )
    async def jcc_coach(self, **request):
        """Forward the legacy unprefixed route to the canonical coach handler."""
        handler = self.session.live.wrap("jcc_coach", self.match_coach.coach)
        return Ok(await handler(**request))

    @ui.action(label=tr("panel.look", default="Look at the board"), refresh_context=True)
    @plugin_entry(
        id="companion_vision",
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["look", "watch"]},
                "token": {"type": "string", "maxLength": 32},
            },
            "required": ["action", "token"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def companion_vision(self, action: str, token: str, **_):
        result = self.session.panel_vision(action, token)
        if "mode" not in result and result.get("status") != "waiting_for_window":
            return Err(SdkError(result["message"]))
        return Ok(result)

    @ui.action(label=tr("panel.companionControl", default="Change companion mode"), refresh_context=True)
    @plugin_entry(
        id="companion_control",
        name="陪伴面板操作",
        description="执行玩家在陪伴面板选择的操作。",
        input_schema={
            "type": "object",
            "properties": {"action": {"type": "string", "enum": list(PANEL_ACTIONS)}},
            "required": ["action"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def companion_control(self, action: str, **_):
        if action not in PANEL_ACTIONS:
            return Err(SdkError("请在陪伴面板选择一个操作。"))
        if action in ("capture_plain", "capture_auto", "capture_system"):
            return await self.session.set_capture_method(action)
        result = await self.session.companion(action=action)
        if "mode" not in result:
            return Err(SdkError(result["message"]))
        return Ok(result)

    @ui.action(label=tr("panel.localTest", default="Test local recognition"), refresh_context=True)
    @plugin_entry(
        id="test_local_board",
        input_schema={"type": "object", "additionalProperties": False},
        metadata={"agent_auto": False},
        persist=False,
        timeout=15,
    )
    async def test_local_board(self, **_):
        reader = self.session.local_board
        return Ok({"status": await reader.self_test(), "figure_model": reader.encoder.status})

    @ui.action(label=tr("tactics.figureConfirm", default="Confirm ally"), refresh_context=True)
    @plugin_entry(
        id="tactics_identify",
        input_schema={
            "type": "object",
            "properties": {
                "token": {"type": "string", "minLength": 24, "maxLength": 24},
                "index": {"type": "integer", "minimum": 0, "maximum": 11},
                "name": {"type": "string", "minLength": 1, "maxLength": 36},
            },
            "required": ["token", "index", "name"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_identify(self, token: str, index: int, name: str, **_):
        with self.session.lock:
            reader = self.session.local_board
            if not reader or not reader.confirm_figure(token, index, name, time.monotonic()):
                return Err(SdkError("画面已更新或位置无效，请核对新画面后再选。"))
        return Ok({"status": "ok"})

    @ui.action(label=tr("tactics.figureEdit", default="Edit unit labels"), refresh_context=True)
    @plugin_entry(
        id="tactics_figure_edit",
        input_schema={
            "type": "object",
            "properties": {
                "token": {"type": "string", "minLength": 24, "maxLength": 24},
                "operation": {"type": "string", "enum": ["hold", "release", "forget"]},
                "name": {"type": "string", "minLength": 1, "maxLength": 36},
            },
            "required": ["token", "operation"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def tactics_figure_edit(self, token: str, operation: str, name: str = "", **_):
        with self.session.lock:
            reader = self.session.local_board
            if not reader or not reader.edit_figures(token, operation, name, time.monotonic()):
                return Err(SdkError("画面或弈子已变化，请核对当前编号后再操作。"))
        return Ok({"status": "ok"})

    @ui.action(label=tr("panel.inviteOnLaunch", default="Invite me when Golden Spatula opens"), refresh_context=True)
    @plugin_entry(
        id="set_launch_invitation",
        name="设置开游戏邀请",
        input_schema={
            "type": "object",
            "properties": {"enabled": {"type": "boolean"}},
            "required": ["enabled"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=6,
    )
    async def set_launch_invitation(self, enabled: bool, **_):
        return await self.session.set_launch_invitation(enabled)

    @ui.action(label=tr("panel.eventNarrationSettings", default="Event narration settings"), refresh_context=True)
    @plugin_entry(
        id="set_event_narration",
        input_schema={
            "type": "object",
            "properties": {
                "setting": {"type": "string", "enum": ["preview", *NARRATION_EVENT_TYPES]},
                "enabled": {"type": "boolean"},
            },
            "required": ["setting", "enabled"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=6,
    )
    async def set_event_narration(self, setting: str, enabled: bool, **_):
        return await self.session.set_event_narration(setting, enabled)

    @ui.action(label=tr("gameChat.title", default="Chat mode"), refresh_context=True)
    @plugin_entry(
        id="set_game_chat_mode",
        input_schema={
            "type": "object",
            "properties": {"game_mode": CHAT_MODE_PARAMETER, "game": CHAT_GAME_PARAMETER},
            "required": ["game_mode"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=6,
    )
    async def set_game_chat_mode(self, game_mode: str, game: str = "", **_):
        result = await self.session.change_game_chat_mode(game_mode, game)
        return Ok(result) if result["status"] == "ok" else Err(SdkError(result["message"]))

    @ui.action(label=tr("panel.personas", default="Companion style"), refresh_context=True)
    @plugin_entry(
        id="set_companion_persona",
        name="切换陪玩人设",
        input_schema={
            "type": "object",
            "properties": {"persona": PERSONA_PARAMETER},
            "required": ["persona"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=6,
    )
    async def set_companion_persona(self, persona: str, **_):
        result = await self.session.companion(action="persona", persona=persona)
        return Ok(result) if result["status"] == "ok" else Err(SdkError(result["message"]))

    @ui.action(id=INVITE_ACTION, label=tr("panel.answerInvitation", default="Answer game invitation"), refresh_context=True)
    @plugin_entry(
        id=INVITE_ACTION,
        name="回应金铲铲邀请",
        input_schema={
            "type": "object",
            "properties": {
                "token": {"type": "string", "minLength": 24, "maxLength": 24},
                "decision": {"type": "string", "enum": list(INVITE_DECISIONS)},
                "show_panel": {"type": "boolean"},
            },
            "required": ["token", "decision"],
            "additionalProperties": False,
        },
        metadata={"agent_auto": False},
        persist=False,
        timeout=5,
    )
    async def answer_launch_invitation(self, token: str, decision: str, show_panel: bool = False, **_):
        return await answer_launch_invitation(self.session, token, decision, show_panel=show_panel)
