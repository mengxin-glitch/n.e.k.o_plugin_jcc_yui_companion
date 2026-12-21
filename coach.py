"""Answer coaching and augment questions using the current match."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from secrets import token_hex
from typing import TYPE_CHECKING

from . import live_dialogue
from .advisor import advice_facts, topic_facts
from .augment_comparison import compare_panel
from .augment_pool import conflicting_tier, previous_offer_round, reports_from_observations
from .augment_pool import report as augment_pool_report
from .augments import clean_options, clean_rarity, resolve_option, selection_rules
from .board_equipment import SCREEN_INVENTORY_TTL, possible_recipes
from .capture import Frame
from .catalogue_entries import name_key_for
from .chase import chase_count_advice
from .coach_screen import prepare_screen
from .companion import LookRequest, ScreenObservation
from .equipment import clean_request as clean_equipment_request
from .equipment import equipment_facts
from .event_cues import atmosphere_hint, match_event_cues
from .knowledge import clean, reference_records
from .lineups import coach_lineups
from .local_board import MATCH_TTL
from .look_feedback import LOOK_WINDOW_SECONDS, LookStatus
from .match_input import FOCUSES, WORN_FIELDS, clean_round, clean_snapshot, round_key
from .match_state import MatchContext
from .personas import PERSONAS
from .pool import copy_estimate
from .prompts import (
    AUGMENT_GUIDE,
    AUGMENT_POOL_GUIDE,
    AUTOMATIC_EVENT_RESPONSE,
    COACH_GUIDE,
    EQUIPMENT_GUIDE,
    SCREEN_ANSWER_GUIDE,
    SHOP_PLAN_GUIDE,
)
from .screen_context import clean_screen_context, is_current_observation
from .season_rules import chat_names_for, rules_for, spoken_advice
from .shared_screen import MIN_COMMENT_INTERVAL, read_shared_board
from .shop import completing_offers, price_offers
from .shop_advice import current_shop, shop_decision, shop_rules, shopping_context, target_rules
from .tactical_cues import tactical_decision
from .tactical_dialogue import analysis_decision, lineup_decision
from .turn_advice import confirm_number, turn_advice

if TYPE_CHECKING:
    from .companion import CompanionSession
    from .reference_queries import ReferenceQueries

LOOKUP_TIMEOUT = "图鉴查询超时，稍后可以再问。"


async def _lookup(deadline: float, query: Callable[..., Awaitable], *args, **kwargs):
    """Bound only the reference read. A turn may already have recorded a purchase or screen."""
    if asyncio.get_running_loop().time() >= deadline:
        return None
    try:
        async with asyncio.timeout_at(deadline):
            return await query(*args, **kwargs)
    except TimeoutError:
        return None


class MatchCoach:
    def __init__(self, session: CompanionSession, references: ReferenceQueries, logger):
        self.session = session
        self.references = references
        self.logger = logger

    async def _shared_question(self, focus: str, view: str, question: int) -> str:
        """Bind a voice question to a verified board without another image or character turn."""
        session = self.session
        with session.lock:
            session.expire_watch(time.monotonic())
            pending = session.pending_look
            if (session.mode != "watching" or session.match_needs_confirmation or session.waiting_for_board
                    or session.path_error or not session.vision_acknowledged
                    or (pending and not pending.shared_retry)):
                return ""
            details = f"请结合玩家刚才的问题重新核实当前棋盘，分析方向为 {focus}。"
            if pending:
                pending.question = details
            context = session.decision_context()
            revision = session.watch_revision
            role, path, pid, since = session.role, session.game_executable, session.match_board_pid, session.vision_since
            scope = session.capture_scope()

        def authorized_locked():
            return (session.mode == "watching" and time.monotonic() < session.watch_until
                    and revision == session.watch_revision and context == session.decision_context()
                    and question == session.live.latest_analysis and session.pending_look is pending
                    and not session.waiting_for_board and session.match_board_pid == pid
                    and not session.match_needs_confirmation)

        def authorized():
            with session.lock:
                return authorized_locked()

        shared = await read_shared_board(session.host, role, path, pid, since=since, authorized=authorized, scope=scope)
        with session.lock:
            now = time.monotonic()
            session.expire_watch(now)
            if not authorized_locked():
                return ""
            if shared is None:
                if not pending and pid is not None and not session.match_outcome and session.look_result != LookStatus.SENT:
                    session.clear_observation()
                    session.pending_look = LookRequest(
                        details, min(now + LOOK_WINDOW_SECONDS, session.watch_until), shared_retry=True,
                    )
                return ""
            if pid not in (None, shared.window.process_id):
                return ""
            # A fresh shared frame replaces the queued fallback, including during the OCR wait.
            if pending:
                session.pending_look = None
                pending = None
            current = session.screen_observation
            if current and current.shared_id == shared.frame_id:
                return current.token
            if current and current.observed_at >= shared.observed_at:
                return ""
            observation = ScreenObservation(token_hex(6), shared.observed_at, requested=True, shared_id=shared.frame_id,
                                            fingerprint=shared.fingerprint)
            session.screen_observation = observation
            session.last_frame = shared.fingerprint
            session.next_watch = now + session.watch_interval
            session.next_shared_check = now + MIN_COMMENT_INTERVAL
            reader = session.local_board
            task = None
            if (reader and shared.jpeg and view in ("own_board", "own_combat", "own_augment_panel", "reference")
                    and now - shared.observed_at <= MATCH_TTL and not reader.matching(shared.fingerprint, now)):
                task = reader.schedule(Frame(shared.jpeg, shared.fingerprint, shared.window),
                                       captured_at=shared.observed_at, requested=True)
        if task is not None and task.get_loop() is asyncio.get_running_loop():
            # Let a warm OCR result supplement this turn. Slow work stays local to the panel.
            await asyncio.wait({task}, timeout=1.0 if view == "own_augment_panel" else 0.12)
            if not authorized():
                return ""
        return observation.token

    async def coach(self, *, focus: str = "auto", snapshot: dict | None = None, source: str | None = None,
                    observation_id: str = "", equipment: dict | None = None, screen_context: dict | None = None, **_):
        deadline = asyncio.get_running_loop().time() + live_dialogue.READ_ONLY_BUDGET_SECONDS
        session = self.session
        if source is None:
            source = "screen" if observation_id or screen_context is not None else "player"
        if focus not in FOCUSES or source not in ("player", "screen", "shared", "example"):
            return {"status": "invalid_input", "message": "请选择一个对局问题，并说明信息来自玩家还是截图。"}

        screen = clean_screen_context(screen_context) if source in ("screen", "shared") else None
        shared_question = source == "shared"
        if shared_question:
            question = session.live.latest_analysis
            observation_id = await self._shared_question(focus, screen["view"], question)
            if question != session.live.latest_analysis:
                return {
                    "status": "cancelled",
                    "answer_guide": "玩家已经追问，只回答最新的问题。跳过这次旧请求，无需重复看图。",
                }
            if not observation_id:
                if session.pending_look or session.look_result == LookStatus.SENT:
                    return {
                        "status": "waiting_for_window",
                        "message": "正在核对棋盘，拿到最新读数后接着回答。",
                        "answer_guide": "已安排一次看图，等待新画面，别重复请求或复述旧局面。",
                    }
                return {
                    "status": "shared_unavailable",
                    "message": "当前没有核对到共享棋盘。需要看图时请用「看一眼棋盘」，也可以直接告诉我这轮情况。",
                    "answer_guide": "不要把刚才的画面记成口述。玩家已要求看棋盘时调用 jcc_companion 的 look，按返回的确认提示处理。",
                }
            source = "screen"
        persona = PERSONAS[session.persona_id]
        reply_guide = session.reply_guide(live=True, persona=persona)
        if isinstance(snapshot, dict) and snapshot.get("round") and not clean_round(snapshot["round"]):
            return {
                "status": "clarify",
                "rules": {"priority": "clarify", "question": "回合没听清，能再说一次吗？比如四杠二。"},
            }
        snapshot = clean_snapshot(snapshot)
        now = time.monotonic()
        example = source == "example"
        name_key = name_key_for(self.references.catalogue.cached_season())
        purchase_status = ""
        star_question = ""
        equipment_question = ""
        disputed_bar = False
        preserve_board = False
        local_values = {}
        equipment_request = clean_equipment_request(equipment) if focus == "equipment" else {}
        with session.lock:
            match = MatchContext() if example else session.match
            match.name_key = name_key
            match.prune(now)
            remembered, _ = match.view(now)
            round_corrected = source == "player" and snapshot.get("round_corrected") is True
            resolving_round = (
                round_corrected and session.match_confirmation_round is not None and "augment_pick_replaces" not in snapshot
            )
            if not example and session.match_needs_confirmation and not resolving_round:
                return {
                    "status": "match_confirmation", "answer_guide": reply_guide + COACH_GUIDE,
                    "rules": {"priority": "clarify", "question": "这是新一局，还是继续刚才那局？"},
                }
            if source == "player" and focus == "augment" and not snapshot and session.local_board:
                reader = session.local_board
                local = reader.view(now, for_chat=True)
                if local and local["status"] == "augments":
                    preview = compare_panel(local, reader.catalogue, remembered, persona)
                    if preview:
                        rules = preview["rules"]
                        if rules.get("option"):
                            reading = reader.reading
                            decision = analysis_decision("augments", {}, rules)

                            def still_visible():
                                state = reader.view(time.monotonic(), for_chat=True)
                                return reader.reading is reading and state and state["status"] == "augments"

                            session.remember_decision(decision, now, current=still_visible)
                        return {"status": "ok", "augment_cards": preview["cards"], "rules": rules,
                                "answer_guide": reply_guide + AUGMENT_GUIDE}
            if source == "player" and "augment_pick_replaces" in snapshot:
                return self._correct_augment(snapshot, now, reply_guide)
            observed_at = now
            requested = source == "player"
            remember_topic = requested
            first_screen_read = False
            if screen is not None:
                # The gear verifier consumes the markers. Keep the independent labels
                # only until the perspective, board and round have passed validation.
                figure_markers = screen.get("wearers", [])
                prepared = prepare_screen(
                    session, self.logger, screen, snapshot, observation_id=observation_id,
                    shared_question=shared_question, focus=focus, remembered=remembered, now=now, reply_guide=reply_guide,
                )
                if isinstance(prepared, dict):
                    return prepared
                observation = prepared.observation
                screen, snapshot = prepared.screen, prepared.snapshot
                requested, first_screen_read = prepared.requested, prepared.first_read
                local_values, preserve_board = prepared.local_values, prepared.preserve_board
                disputed_bar = prepared.disputed_bar
                observed_at = observation.observed_at
                remember_topic = requested and screen["view"] == "own_board"

            reported_round = snapshot.get("round")
            previous = remembered
            if not example and session.mode == "watching" and snapshot and not round_corrected:
                previous = {**match.event_basis(now, session.watch_interval), **remembered}
            last_round = match.current_round or previous.get("round")
            if reported_round and last_round and round_key(reported_round) < round_key(last_round) and not round_corrected:
                if source == "screen" and match.round_recorded_after(observed_at):
                    return {"status": "expired", "message": "已有更新的对局信息。请按最近一轮继续聊。"}
                session.require_match_confirmation(reported_round=reported_round)
                question = (
                    f"图上像是 {reported_round}，你现在开了新一局，还是还在刚才那局？" if source == "screen"
                    else "这是本局回合记错了，还是已经开了新一局？"
                )
                return {
                    "status": "round_confirmation", "answer_guide": reply_guide + COACH_GUIDE,
                    "rules": {"priority": "clarify", "question": question},
                }

            if source == "player" and match.has_future_augment_pick(snapshot):
                current = reported_round or match.current_round
                return {
                    "status": "clarify", "answer_guide": reply_guide + AUGMENT_GUIDE,
                    "rules": {
                        "priority": "clarify",
                        "question": f"现在记的是 {current}，你已经到 {snapshot['augment_pick_round']} 了，还是要补记之前的选择？",
                    },
                }
            if "purchase" in snapshot.get("chase", {}):
                purchase_status = match.record_chase_purchase(snapshot, source, observed_at)
                if purchase_status in ("recorded", "new_round"):
                    session.match_revision += 1
            elif snapshot and not match.update(
                snapshot, source, observed_at,
                confirm_augment_round=focus == "augment_observation", preserve_board=preserve_board,
                gear_change=screen.get("gear_change") if first_screen_read else None,
            ):
                return {"status": "expired", "message": "已有更新的对局信息。请按最近一轮继续聊。"}
            elif snapshot and not example:
                session.match_revision += 1
            inventory_removed = False
            if first_screen_read and screen["view"] == "own_board" and session.local_board:
                if (disputed_bar and not match.equipment_changed_since(observed_at)
                        and not match.round_recorded_after(observed_at) and 0 <= now - observed_at <= SCREEN_INVENTORY_TTL):
                    match.inventory_disputed = True
                elif local_values.get("item_bar") and {"items", "components"}.intersection(snapshot):
                    match.inventory_disputed = False
                inventory_removed = match.discard_screen_inventory(observed_at, snapshot)
                if inventory_removed and not snapshot:
                    session.match_revision += 1
            board_updated = not example and (bool(snapshot) or inventory_removed or (disputed_bar and first_screen_read))
            if board_updated:
                session.retire_tips()
                if source == "player" and session.screen_observation and snapshot.keys() & {
                    "components", "items", "equipment_changed", "equipment_updates",
                }:
                    if session.screen_observation.screen:
                        session.screen_observation.screen.pop("gear_change", None)
                if source == "player" and session.pending_look and session.pending_look.shared_retry:
                    session.pending_look = None
                if session.local_board and (source == "player" or (
                    last_round and reported_round and reported_round != last_round
                    and not local_values
                )):
                    session.local_board.clear(keep_figures=True)
            if resolving_round:
                session.clear_match_confirmation()
            if source != "screen" and snapshot.get("star_updates") and purchase_status not in ("already_recorded", "recount"):
                star_question = match.update_stars(snapshot["star_updates"], now)
            elif purchase_status == "recount" and snapshot.get("star_updates"):
                star_question = "能确认一下现在的上场名单和星级吗？"
            if source != "screen" and snapshot.get("equipment_updates") and purchase_status not in ("already_recorded", "recount"):
                equipment_question = match.update_equipment(
                    snapshot["equipment_updates"], carry_reported="carry_items" in snapshot, now=now,
                )
            facts, provenance = match.advice_view(now)
            if screen is not None and screen.get("visible_board"):
                board_origin = provenance.get("board", {})
                if board_origin.get("player_updates") or board_origin.get("source") == "player":
                    screen = {**screen, "board_basis": "player_confirmed"}
                    screen.pop("visible_board")
                elif now - observed_at > SCREEN_INVENTORY_TTL or not first_screen_read:
                    screen = {**screen, "visible_board": [
                        {key: value for key, value in unit.items() if key not in WORN_FIELDS}
                        for unit in screen["visible_board"]
                    ]}
                if not first_screen_read:
                    observation.screen = screen
            if board_updated:
                session.check_equipment_follow_up(now, snapshot)
            if not example and session.mode == "watching" and snapshot:
                if round_corrected:
                    match.clear_event_basis()
                match.remember_events()
            events = match_event_cues(previous, facts, source=source)
            if source == "player" and snapshot.get("health", 0) > 0 and session.match_outcome == "zero_health":
                session.correct_zero_health()
                events = [event for event in events if event["type"] != "health_recovered"]
            if not example and session.match_outcome is not None:
                events = []
            proactive_events = bool(events) and screen is not None and not requested and session.mode == "watching"
            if not example:
                session.record_events(events, now, narrate=proactive_events)
            if screen is not None and first_screen_read:
                if session.local_board:
                    session.local_board.gear_reading = prepared.gear
                observation.screen = screen
                observation.match_round = match.current_round
                if (session.local_board and screen["view"] == "own_board" and not disputed_bar
                        and not screen.get("unverified_wearers") and not screen.get("board_basis")
                        and provenance.get("board", {}).get("source") != "player"):
                    session.local_board.locate_figures(
                        observation, figure_markers, snapshot.get("board"), snapshot.get("round"), now,
                    )
            if screen is not None and screen["view"] == "own_board" and session.local_board:
                local = session.local_board.view(now, for_chat=True)
                if local and local.get("unit_candidates"):
                    local_values = {**local_values, "unit_candidates": local["unit_candidates"]}
            conflicts = match.number_conflicts()
            if not example and facts.get("shop") and not current_shop(session, now, facts, provenance):
                facts.pop("shop")
                provenance.pop("shop")
            shopping = {}
            if focus in ("shop", "target") or (focus in ("auto", "tempo") and facts.get("shop")):
                shopping = shopping_context(session, self.references.catalogue, now, facts, provenance, example=example)
                if shopping.get("shop_feedback") and not shopping.get("shop_plan") and not conflicts:
                    # A skipped row is still in the match record, but is no longer a purchase candidate.
                    facts.pop("shop", None)
                    provenance.pop("shop", None)
            revision = session.match_revision
            turn_number = session.live.latest_analysis
            prior_decision = session.last_decision
            automatic = bool(
                screen and first_screen_read and not requested and session.mode == "watching"
                and screen["view"] == "own_board" and focus == "auto"
                and not conflicts and not session.match_outcome and snapshot
            )
            if focus == "equipment":
                equipment_request, clarification = match.equipment_request(equipment_request, now)

        result = {
            "status": "ok",
            "sample": example,
            "facts": facts,
            "observations": provenance,
            "events": events,
            "chat_names": chat_names_for(self.references.catalogue.cached_season()),
            "answer_guide": reply_guide + COACH_GUIDE,
        }
        if proactive_events:
            result["event_response"] = AUTOMATIC_EVENT_RESPONSE
        elif hint := atmosphere_hint(events):
            result["atmosphere"] = hint
        if screen is not None:
            result["screen"] = screen
            if local_values.get("unit_candidates"):
                result["unit_candidates"] = local_values["unit_candidates"]
            if local_values.get("augment_cards"):
                result["augment_cards"] = local_values["augment_cards"]
            if local_values.get("worn_groups"):
                result["worn_groups"] = local_values["worn_groups"]
            if local_values.get("equipment"):
                result["visible_equipment"] = local_values["equipment"]
            if local_values.get("item_bar"):
                result["item_bar"] = local_values["item_bar"]
                if focus == "equipment" and screen["view"] == "own_board":
                    recipes = possible_recipes(local_values["item_bar"], self.references.catalogue.cached_rows("equipurl"))
                    if recipes:
                        result["possible_recipes"] = recipes
            result["answer_guide"] += SCREEN_ANSWER_GUIDE
            if disputed_bar:
                result["rules"] = {
                    "priority": "equipment_clarify",
                    "question": "左侧装备栏没核对齐，你手上还有哪些散件？" if requested else "",
                    "next": "这次装备没看清，等确认后再判断能合什么。",
                }
                return result
            if requested:
                self.logger.info("金铲铲看图已核对画面视角")
            if screen["view"] == "opponent_board" or (
                screen["view"] == "own_combat" and (focus == "position" or screen.get("opponent_units"))
            ):
                if screen.get("opponent_units"):
                    return await self._scout(result, observation, deadline, turn_number, requested=requested)
                if screen["view"] == "opponent_board":
                    result["rules"] = {"priority": "scouting", "question": "对面哪几张牌和装备能看清？"}
                    return result
                result["rules"] = {"priority": "position", "next": "按已确认的敌我归属回应这张图。"}
                return result
        if purchase_status:
            result["purchase_status"] = purchase_status
        if purchase_status in ("recount", "new_round") and focus in ("auto", "chase", "chase_count"):
            champion = snapshot["chase"].get("champion") or facts.get("chase", {}).get("champion", "这张牌")
            return {
                **result, "rules": {
                    "priority": "clarify",
                    "question": f"买完后，你场上和备战席一共有几张{champion}？",
                },
            }
        if focus == "synergy" and star_question:
            return {**result, "rules": {"priority": "clarify", "question": star_question}}
        if equipment_question:
            return {**result, "rules": {"priority": "clarify", "question": equipment_question}}
        if focus == "augment_observation":
            return {**result, "rules": self._augment_observation(snapshot, facts)}
        if focus == "equipment":
            if match.inventory_disputed:
                result["rules"] = {"priority": "equipment_clarify", "question": "装备栏没核对齐，能报一下穿戴和剩余物品吗？"}
                return result
            result["answer_guide"] = reply_guide + EQUIPMENT_GUIDE + (SCREEN_ANSWER_GUIDE if screen else "")
            result["equipment_request"] = equipment_request
            if clarification:
                result["rules"] = {"priority": "equipment_clarify", "question": clarification}
                return result
            equipment_answer = await _lookup(
                deadline, self.references.equipment_reference, facts, equipment_request, include_revisions=True,
            )
            if equipment_answer is None:
                reference = {"status": "unavailable", "message": LOOKUP_TIMEOUT}
                result["rules"] = {"priority": "equipment_reference", "next": LOOKUP_TIMEOUT}
            else:
                reference, result["rules"] = equipment_answer
                if not reference.get("stale") and not self.references.current_tables(reference):
                    return {"status": "expired", "message": "弈子或装备图鉴刚更新，请按最新资料再算一次。"}
            result["official_equipment"] = {k: v for k, v in reference.items() if k != "table_revisions"}
            if not example:
                with session.lock:
                    checked = time.monotonic()
                    if revision != session.match_revision or equipment_facts(facts) != equipment_facts(match.view(checked)[0]):
                        return {"status": "expired", "message": "这轮信息已经更新，请结合最新装备再算。"}
                    if equipment_answer is None or reference.get("stale"):
                        return result
                    if (remember_topic and turn_number == session.live.latest_analysis and prior_decision is session.last_decision
                            and persona is PERSONAS[session.persona_id] and (facts.get("health") != 0 or "health" in conflicts)):
                        match.name_key = name_key_for(self.references.catalogue.cached_season())
                        current = self.references.table_guard(reference)
                        match.remember_equipment(equipment_request, result["official_equipment"], now, current=current)
                        decision = analysis_decision("equipment", result["official_equipment"], result["rules"])
                        if decision:
                            if shared_question and session.pending_tip and session.pending_tip.scout_token == observation_id:
                                session.retire_tips()
                            names = chat_names_for(self.references.catalogue.cached_season())
                            session.remember_decision(decision.spoken(names), checked, current=current)
                    match.review.advice(facts, result["rules"], persona_name=persona.label)
            result["chat_names"] = chat_names_for(self.references.catalogue.cached_season())
            result["rules"] = spoken_advice(result["rules"], result["chat_names"])
            return result
        if facts.get("health") == 0 and "health" not in conflicts:
            result["rules"] = turn_advice(facts, focus, {}, [], False)
            return result
        if source != "screen" and snapshot.get("chase", {}).get("clear"):
            result["rules"] = {"priority": "chase_cleared", "next": "先停追这张牌，按现在的战力打一轮。"}
            return result
        if focus == "chase_count" or (purchase_status == "already_recorded" and focus in ("auto", "chase")):
            return await self._chase_count(result, deadline, revision)
        if (focus in ("auto", "augment") and source != "screen" and snapshot.get("augment_picks")
                and not snapshot.get("augment_options") and (snapshot.get("augment_pick_round") or not facts.get("augment_options"))):
            picks = "、".join(snapshot["augment_picks"])
            result["rules"] = {"priority": "augment_recorded", "next": f"记住这局选过{picks}了。"}
            return result
        def same_shop():
            checked = time.monotonic()
            return shopping_context(session, self.references.catalogue, checked, *match.view(checked)) == shopping

        if focus in ("shop", "target"):
            result.update(shopping)
            result["answer_guide"] += SHOP_PLAN_GUIDE
            if focus == "target":
                result["rules"] = target_rules(shopping.get("target_progress"))
                return result
            if conflicts and not example:
                result["rules"] = {"priority": "confirm_number", "question": "画面和口述的数字有出入，现在还剩多少血和金币？"}
                return result
            plan = shopping.get("shop_plan")
            result["rules"] = shop_rules(plan, shopping.get("shop_feedback"))
            if not example and requested and (decision := shop_decision(result["rules"])):
                with session.lock:
                    if not same_shop():
                        return {"status": "expired", "message": "商店已更新，请重新核对。"}
                    if turn_number == session.live.latest_analysis:
                        session.remember_decision(decision, now, current=same_shop)
                        match.review.advice(facts, result["rules"], persona_name=persona.label)
            return result
        wants_augments = focus == "augment" or (
            focus == "auto" and (
                bool(snapshot.get("augment_options")) or bool(screen and screen["view"] == "own_augment_panel")
            )
        )
        if wants_augments:
            result["answer_guide"] = reply_guide + AUGMENT_GUIDE + (SCREEN_ANSWER_GUIDE if screen else "")
        wants_chase = focus == "chase" or (focus == "auto" and "chase" in snapshot)
        changed_board = automatic and any(
            key in snapshot and previous.get(key) != facts.get(key)
            for key in ("board", "bench", "components", "items", "targets")
        )
        result["rules"] = await self._turn_rules(
            result, focus, conflicts, persona, name_key, deadline,
            wants_augments=wants_augments, wants_chase=wants_chase, proactive=changed_board,
        )
        if not wants_augments and not wants_chase and (plan := shopping.get("shop_plan")):
            result.update(shopping)
            result["answer_guide"] += SHOP_PLAN_GUIDE
            prior = result["rules"]["priority"]
            if (prior in ("buy_upgrade", "hold_shop_offer") and shopping.get("shop_feedback")
                    or plan["gold"] is None and prior in ("buy_upgrade", "hold_shop_offer")
                    or any(row["reason"] == "space" for row in plan["deferred"])
                    or plan["buys"] and (len(plan["buys"]) > 1 or shopping.get("target_progress")
                                         or prior in ("save", "buy_upgrade", "hold_shop_offer"))
                    or prior == "buy_upgrade" and any(row["reason"] in ("form", "unverified") for row in plan["deferred"])):
                result["rules"] = shop_rules(plan, shopping.get("shop_feedback"))
        if conflicts:
            result["number_conflicts"] = {
                key: {"player": facts[key], "screen": screen_value} for key, screen_value in conflicts.items()
            }
        if not example:
            with session.lock:
                if revision != session.match_revision:
                    return {"status": "expired", "message": "这轮信息已经更新，请结合最新情况重新判断。"}
                if (wants_augments and facts.get("augment_options") and provenance["augment_options"]["source"] == "screen"
                        and match.view(time.monotonic())[0].get("augment_options") != facts["augment_options"]):
                    return {"status": "expired", "message": "刚才的强化选项已过期，再看一眼当前面板。"}
                if (facts.get("shop") and provenance["shop"]["source"] == "screen"
                        and match.view(time.monotonic())[0].get("shop") != facts["shop"]):
                    return {"status": "expired", "message": "刚才那排牌已经过期，重新看一眼商店再决定。"}
                if "shop_plan" in result and not same_shop():
                    return {"status": "expired", "message": "商店或目标阵容已更新，请按当前这排重新判断。"}
                if automatic:
                    checked = time.monotonic()
                    if (session.mode != "watching" or checked >= session.watch_until
                            or session.screen_observation is not observation or observation.screen != screen
                            or not is_current_observation(observation, observation_id, checked)
                            or session.match_needs_confirmation or session.match_outcome):
                        return {"status": "expired", "message": "当前观察已结束。"}
                    result["chat_names"] = chat_names_for(self.references.catalogue.cached_season())
                    equipment = result.get("automatic_equipment")
                    if equipment and (not self.references.current_tables(equipment[0])
                                      or equipment_facts(facts) != equipment_facts(match.view(checked)[0])):
                        result.pop("automatic_equipment")
                    selected = tactical_decision(facts, previous, result, persona)
                    if selected and persona is PERSONAS[session.persona_id] and turn_number == session.live.latest_analysis:
                        decision, pressure = selected
                        current = self.references.table_guard(equipment[0]) if decision.topic == "equipment" else None
                        if decision.topic == "upgrade" and "shop_plan" in result:
                            current = same_shop
                        if cue := session.offer_tip(decision, observation, checked, pressure=pressure, current=current):
                            result["events"].append(cue)
                            result["event_response"] = AUTOMATIC_EVENT_RESPONSE
                    result.pop("automatic_equipment", None)
                confirmed = {key: value for key, value in facts.items() if key not in conflicts}
                match.review.advice(confirmed, result["rules"], persona_name=persona.label)
                if (requested and not conflicts
                        and turn_number == session.live.latest_analysis and prior_decision is session.last_decision
                        and persona is PERSONAS[session.persona_id]):
                    lineups = result.get("official_lineups", {})
                    if wants_augments and result["rules"].get("option"):
                        decision = analysis_decision("augments", result.get("official_augments", {}), result["rules"])
                        session.remember_decision(decision, time.monotonic())
                    elif ("shop_plan" in result and result["rules"]["priority"] in ("shop_plan", "buy_upgrade", "hold_shop_offer")
                          and (decision := shop_decision(result["rules"]))):
                        session.remember_decision(decision, time.monotonic(), current=same_shop)
                    elif (lineups.get("options") and not lineups.get("stale")
                          and result["rules"].get("priority") == "match_board"):
                        options = lineups["options"]
                        decision = lineup_decision(options[0], options)
                        if decision:
                            session.remember_decision(decision.spoken(result["chat_names"]), time.monotonic())
        return result

    async def _chase_count(self, result: dict, deadline: float, revision: int) -> dict:
        session = self.session
        plan = result["facts"].get("chase", {})
        estimate = await _lookup(deadline, self.references.chase_count_reference, plan)
        if estimate is None:
            estimate = copy_estimate(
                plan.get("own"), plan.get("opponents"), plan.get("starting_copies"), plan.get("target_stars"),
            )
            estimate["catalogue_unavailable"] = True
            result["message"] = LOOKUP_TIMEOUT
        if not result["sample"]:
            with session.lock:
                if revision != session.match_revision:
                    return {"status": "expired", "message": "对局刚更新，请按现在的持有量再查。"}
        result["official_pool"] = estimate
        result["rules"] = chase_count_advice(plan, estimate)
        return result

    async def _scout(self, result: dict, observation: ScreenObservation, deadline: float, turn_number: int,
                     *, requested: bool) -> dict:
        """Analyze confirmed enemies outside the session lock and publish only for this exact view."""
        session = self.session
        screen = result["screen"]
        request = {"topic": "matchup", "opponent": screen["opponent_units"]}
        keys = topic_facts(request)
        basis = advice_facts(result["facts"], keys)
        expired = {"status": "expired", "message": "棋盘或回合已经变化，请再看一眼当前对手。"}
        with session.lock:
            if session.current_scout(time.monotonic()) is not observation or screen != observation.screen:
                return expired
            cached = observation.matchup if observation.matchup_basis == basis else None
            prior_decision = session.last_decision
        if cached and self.references.current_tables(cached):
            report = cached
        else:
            try:
                report = await _lookup(deadline, self.references.advice, result["facts"], request, include_revisions=True)
            except Exception as error:
                self.logger.warning(f"金铲铲对位查询失败（{type(error).__name__}）")
                report = None
        with session.lock:
            now = time.monotonic()
            if (turn_number != session.live.latest_analysis
                    or session.current_scout(now) is not observation or screen != observation.screen
                    or advice_facts(session.match.view(now)[0], keys) != basis):
                return expired
            if isinstance(report, dict) and report.get("status") == "ok" and not report.get("stale"):
                if not self.references.current_tables(report):
                    return expired
                observation.matchup = report
                observation.matchup_basis = basis
                result["matchup"] = {key: value for key, value in report.items() if key != "table_revisions"}
                result["chat_names"] = chat_names_for(self.references.catalogue.cached_season())
                advice = report.get("next") or report.get("threat_summary") or "先看对面已经确认的带装弈子。"
                result["rules"] = spoken_advice({"priority": "scouting", "next": advice}, result["chat_names"])
                decision = analysis_decision("matchup", report)
                if decision and requested and prior_decision is session.last_decision:
                    if session.pending_tip and session.pending_tip.scout_token == observation.token:
                        session.retire_tips()
                    session.remember_decision(
                        decision.spoken(result["chat_names"]), now, scout_token=observation.token,
                        current=lambda: observation.matchup is report and self.references.current_tables(report),
                    )
                elif decision and not requested and (report.get("next") or report.get("likely_carry")):
                    result["event_response"] = AUTOMATIC_EVENT_RESPONSE
                    if report is not cached:
                        session.retire_tips()
                        cue = session.offer_tip(decision.spoken(result["chat_names"]), observation, now)
                        if cue:
                            result["events"].append(cue)
            else:
                question = report.get("question") if isinstance(report, dict) else None
                result["rules"] = {"priority": "scouting", "question": question or "暂时没核实到对位资料，对面谁带了主力装备？"}
        return result

    def _correct_augment(self, snapshot: dict, now: float, reply_guide: str) -> dict:
        session = self.session
        match = session.match
        replaced = snapshot["augment_pick_replaces"]
        pick_round = snapshot.get("augment_pick_round")
        picks = snapshot.get("augment_picks", ())
        if replaced and pick_round and len(picks) == 1 and match.correct_augment(pick_round, replaced, picks[0], now):
            session.match_revision += 1
            session.check_equipment_follow_up(now, snapshot)
            return {
                "status": "ok", "answer_guide": reply_guide + AUGMENT_GUIDE,
                "rules": {"priority": "augment_recorded", "next": f"已把 {pick_round} 的选择订正为{picks[0]}。"},
            }
        return {
            "status": "clarify", "answer_guide": reply_guide + AUGMENT_GUIDE,
            "rules": {"priority": "clarify", "question": "哪一回合的哪条已选强化，需要改成哪一条？"},
        }

    @staticmethod
    def _augment_observation(snapshot: dict, facts: dict) -> dict:
        options = snapshot.get("augment_options", ())
        match_round = facts.get("round")
        if options and not match_round:
            rules = {"priority": "clarify", "question": "你看到这些强化时是哪个回合？"}
        elif options:
            names = "、".join(option["name"] for option in options)
            rules = {"priority": "augment_observed", "next": f"记下 {match_round} 看到的{names}。"}
        elif snapshot.get("augment_refreshed") or "augment_options" in snapshot:
            rules = {"priority": "augment_panel_cleared", "next": "你可以接着告诉我新面板上的候选。"}
        elif match_round and snapshot.get("augment_offer_rarity"):
            rules = {"priority": "augment_observed", "next": f"记下了，{match_round} 是{snapshot['augment_offer_rarity']}面板。"}
        elif match_round and facts.get("augment_options"):
            rules = {"priority": "augment_observed", "next": f"我记下 {match_round} 的强化候选了。"}
        else:
            rules = {"priority": "clarify", "question": "这一轮你看到了哪条强化？"}
        return rules

    async def _turn_rules(self, result: dict, focus: str, conflicts: dict, persona, name_key, deadline: float,
                          *, wants_augments: bool, wants_chase: bool, proactive: bool = False) -> dict:
        facts = result["facts"]
        chase = facts.get("chase", {})
        eligible_offers = completing_offers(facts, name_key=name_key) if focus in ("auto", "tempo", "chase") else []
        shop_price_names = {
            name_key(card["name"]) for offer in eligible_offers for card in offer["cards"]
            if not card.get("form") and ("cost" not in card or offer.get("verify_champion"))
        }
        has_lineup_evidence = any(
            facts.get(key) for key in ("units", "pairs", "components", "items", "targets", "board", "bench")
        )
        has_synergy_evidence = bool(facts.get("board") or facts.get("trait_targets"))
        wants_lineup = focus == "lineup" or (focus == "auto" and facts.get("targets") and not wants_chase)
        wants_synergy = focus in ("synergy", "lineup") or (
            focus == "auto" and (facts.get("trait_targets") or facts.get("bench"))
        ) or ((focus == "tempo" or wants_chase) and facts.get("bench"))
        lookups = {}
        if proactive and facts.get("board"):
            if len(facts.get("components", [])) >= 2 or facts.get("components") and any(
                member.get("equipment") for member in facts["board"]
            ):
                lookups["automatic_equipment"] = _lookup(
                    deadline, self.references.equipment_reference, facts, {}, include_revisions=True,
                )
            if len(facts["board"]) >= 2 and (facts.get("items") or facts.get("components")
                                            or any(member.get("equipment") for member in facts["board"])):
                wants_lineup = True
        if wants_augments:
            lookups["official_augments"] = _lookup(deadline, self.references.augment_reference, facts)
        else:
            if wants_lineup and has_lineup_evidence:
                lookups["official_lineups"] = _lookup(deadline, self.references.catalogue.lookup, "lineup", [], board=facts)
            if wants_synergy and has_synergy_evidence:
                lookups["official_synergies"] = _lookup(deadline, self.references.synergy_reference, facts)
        if wants_chase and chase.get("target_stars") and chase.get("own") is not None:
            lookups["official_pool"] = _lookup(deadline, self.references.chase_reference, chase)
        if shop_price_names:
            lookups["shop_prices"] = _lookup(deadline, self.references.shop_prices, shop_price_names)

        if lookups:
            references = await asyncio.gather(*lookups.values(), return_exceptions=True)
            for key, reference in zip(lookups, references):
                if isinstance(reference, asyncio.CancelledError):
                    raise reference
                failed = isinstance(reference, Exception)
                if failed:
                    self.logger.warning(f"金铲铲官网资料查询失败（{key}，{type(reference).__name__}）")
                elif reference is not None:
                    result[key] = coach_lineups(reference) if key == "official_lineups" else reference
                    continue
                message = "部分图鉴资料暂时查不到，先按已确认的信息判断。" if failed else LOOKUP_TIMEOUT
                result["message"] = message
                if key in ("shop_prices", "automatic_equipment"):
                    continue
                result[key] = {"status": "unavailable", "message": message}
                if key == "official_augments":
                    result[key]["entries"] = [
                        resolve_option(option, [], False) for option in facts.get("augment_options", ())
                    ]

        offers = price_offers(eligible_offers, result.pop("shop_prices", {}), name_key=name_key)

        def recommend(values):
            if wants_augments:
                return selection_rules(result["official_augments"], values, persona=persona)
            return turn_advice(values, focus, result, offers, wants_chase, persona=persona, name_key=name_key)

        rules = confirm_number(facts, conflicts, recommend(facts), recommend)
        if not wants_augments and wants_lineup and not has_lineup_evidence and "question" not in rules:
            rules["question"] = "手上最有把握的主 C 是谁，或者你已经有哪些成装？"
        return rules

    async def augment_pool(self, *, round: str | None = None, augments: list | None = None,
                           offer_rarity: str | None = None, encounter: str = "", other_mode: str = "",
                           previous_augment: str = "", use_match: bool = True, list_all: bool = False,
                           screen_panel: dict | None = None, **_):
        deadline = asyncio.get_running_loop().time() + live_dialogue.READ_ONLY_BUDGET_SECONDS
        session = self.session
        guide = {"answer_guide": session.reply_guide() + AUGMENT_POOL_GUIDE}
        if other_mode := clean(other_mode)[:36]:
            return {
                **guide, "status": "unknown", "mode": other_mode,
                "message": f"还没有核实{other_mode}的强化回合规则。",
            }
        # Models often send "" for an optional argument they mean to leave out.
        round_ = clean_round(round)
        if round not in (None, "") and round_ is None:
            return {**guide, "status": "round_required", "question": "你想查哪个回合？可以说 4-2。"}
        if isinstance(offer_rarity, str):
            offer_rarity = offer_rarity.strip() or None
        rarity = clean_rarity(offer_rarity)
        if offer_rarity is not None and rarity is None:
            return {**guide, "status": "invalid_rarity", "question": "这轮的面板是银色、金色还是棱彩？"}
        offer_rarity = rarity
        queries = clean_options(augments) if isinstance(augments, list) else ()
        if augments and not queries:
            return {**guide, "status": "query_required", "question": "你想查哪一个强化？可以说它的全名。"}
        if isinstance(screen_panel, dict) and use_match is not False:
            recorded = await self.coach(
                focus="augment_observation", source="screen",
                observation_id=screen_panel.get("observation_id", ""),
                screen_context={"view": "own_augment_panel"},
                snapshot={
                    "round": screen_panel.get("round"),
                    "augment_options": screen_panel.get("options"),
                    "augment_offer_rarity": screen_panel.get("rarity"),
                    "opening_encounter": screen_panel.get("encounter"),
                },
            )
            if recorded["status"] != "ok":
                return {**guide, **recorded}
            if recorded["screen"]["view"] != "own_augment_panel":
                return {**guide, "status": "view_required", "question": "可以再看一眼你现在的强化三选一面板吗？"}
        supplied_encounter = clean(encounter)[:60]
        previous_augment = clean(previous_augment)[:60]
        with session.lock:
            if use_match is not False and session.match_needs_confirmation:
                return {**guide, "status": "match_confirmation", "question": "这是新一局，还是继续刚才那局？"}
            if use_match is not False:
                session.match.prune(time.monotonic())
            facts, provenance = session.match.view(time.monotonic()) if use_match is not False else ({}, {})
            revision = session.match_revision
            current_round = facts.get("round")
            round_ = round_ or current_round
            observed = session.match.augment_observations(round_, current_round) if round_ and use_match is not False else []
            screen_choices = provenance.get("augment_options", {}).get("source") == "screen"
            remembered_tier = facts.get("augment_offer_rarity") if round_ == current_round else None
            if round_ and use_match is not False and not remembered_tier:
                remembered_tier = session.match.augment_offer_rarity(round_)
            remembered_encounter = facts.get("opening_encounter", "")
            augment_history = {}
            if (
                use_match is not False and not previous_augment and (supplied_encounter or remembered_encounter)
                and round_
            ):
                augment_history = {
                    entry["round"]: entry["selected_augments"] for entry in session.match.review.entries(topic="augment")
                    if entry.get("selected_augments")
                }
        if not round_:
            return {**guide, "status": "round_required", "question": "现在是哪个回合？可以说 4-2。"}
        panel = facts.get("augment_options", []) if round_ == current_round else []
        if remembered_tier and offer_rarity and remembered_tier != offer_rarity:
            return {**guide, **conflicting_tier(round_)}
        offer_rarity = offer_rarity or remembered_tier
        uses_match_facts = (
            not round or bool(panel or observed or augment_history or remembered_tier)
            or bool(remembered_encounter and not supplied_encounter)
        )
        tables = await _lookup(deadline, self.references.catalogue.tables, ("hexurl",))
        season, data, reference = tables or (None, {}, {})
        if uses_match_facts:
            with session.lock:
                if (revision != session.match_revision or (screen_choices and panel
                        and session.match.view(time.monotonic())[0].get("augment_options") != panel)):
                    return {
                        **guide, "status": "expired", "message": "对局刚更新，请用最新回合再查一次。",
                    }
        records = (
            reference_records("augment", data, season, None)
            if season and "hexurl" in data and not reference.get("stale") else []
        )
        if not records:
            unavailable = {
                "status": "unavailable", "round": round_,
                "message": LOOKUP_TIMEOUT if tables is None else "暂时无法核对当前版本的官网强化图鉴。",
            }
            evidence = reports_from_observations(queries, observed, round_, offer_rarity)
            return {**reference, **guide, **(evidence or unavailable)}
        previous_round = previous_offer_round(round_, rules_for(season).offer_rounds)
        previous_picks = augment_history.get(previous_round, [])
        return {
            **reference,
            **guide,
            **augment_pool_report(
                season, records, round_, queries=queries, panel=panel,
                offer_rarity=offer_rarity, encounter=supplied_encounter or remembered_encounter,
                previous_augment=previous_augment, previous_picks=previous_picks, list_all=list_all is True,
                observations=observed,
            ),
        }
