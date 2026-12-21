"""Check image identity, ownership and local inventory before updating a match."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .board_augments import panel_options
from .board_equipment import SCREEN_INVENTORY_TTL, observed_assignment
from .board_guides import GUIDE_FIELDS
from .event_cues import atmosphere_hint
from .local_board import supplement
from .prompts import AUTOMATIC_EVENT_RESPONSE, REFERENCE_GUIDE, SCREEN_ANSWER_GUIDE, UNVERIFIED_FRAME_GUIDE
from .reactions import MatchReaction
from .screen_context import clarification_rules, extend_screen_context, is_current_observation, screen_facts
from .screen_gear import GearReading, check_wearers
from .season_rules import chat_names_for

if TYPE_CHECKING:
    from .companion import CompanionSession, ScreenObservation


@dataclass(frozen=True, slots=True)
class PreparedScreen:
    observation: ScreenObservation
    screen: dict
    snapshot: dict
    local_values: dict
    requested: bool
    first_read: bool
    preserve_board: bool
    disputed_bar: bool
    gear: GearReading | None


def prepare_screen(session: CompanionSession, logger, screen: dict, snapshot: dict, *, observation_id: str,
                   shared_question: bool, focus: str, remembered: dict, now: float, reply_guide: str) -> PreparedScreen | dict:
    """Run under the session lock. Return a final reply for unusable or terminal views."""
    match = session.match
    name_key = match.name_key
    local_values = {}
    preserve_board = disputed_bar = False
    session.expire_watch(now)
    observation = session.screen_observation
    if not is_current_observation(observation, observation_id, now):
        if not observation_id:
            issue = "missing_id"
        elif observation and observation.token != observation_id:
            issue = "wrong_id"
        else:
            issue = "expired" if observation else "no_frame"
        candidates = session.local_board.recent_candidates(now) if session.local_board else {}
        return {
            "status": "expired", "observation_issue": issue, "answer_guide": UNVERIFIED_FRAME_GUIDE,
            "message": "这张图没核对上，只能参考刚才的本地读数。" if candidates else "这次没看清当前棋盘。",
            **({"local_board": candidates} if candidates else {}),
        }
    # A voice question can reuse an automatic frame without changing how it was captured.
    requested = shared_question or observation.requested
    session.mark_look_read(observation)
    first_screen_read = observation.screen is None
    gear = None
    if screen["view"] == "own_augment_panel":
        latest = session.local_board.reading if session.local_board else None
        if (now - observation.observed_at > SCREEN_INVENTORY_TTL
                or (latest and latest.observed_at > observation.observed_at)):
            return {"status": "expired", "message": "刚才的强化面板已过期，请再看一眼当前选项。"}
    if first_screen_read:
        retired = False
        if screen["view"] != "own_augment_panel":
            retired = match.retire_screen_panel(observation.observed_at)
        if screen["view"] != "own_board":
            retired |= match.discard_screen_inventory(observation.observed_at, {})
        if retired:
            session.match_revision += 1
            session.retire_tips()
            remembered, _ = match.view(now)
    reference = session.local_board.reference_frame(observation, now) if session.local_board else None
    if reference or screen["view"] == "reference" or (observation.screen or {}).get("view") == "reference":
        observation.screen = {"view": "reference"}
        observation.match_round = match.current_round
        if session.local_board:
            session.local_board.gear_reading = None
            reading = session.local_board.reading
            if not reference and reading and reading.observed_at <= observation.observed_at:
                session.local_board.reading = None
        return {"status": "reference", "screen": observation.screen,
                "chat_names": chat_names_for(session.local_board.catalogue.cached_season() if session.local_board else None),
                **{key: value for key, value in (reference or {}).items() if key in GUIDE_FIELDS},
                "answer_guide": reply_guide + REFERENCE_GUIDE}

    if observation.screen is not None:
        if observation.match_round != match.current_round:
            return {"status": "expired", "message": "已经到了新回合，可以再看一眼当前棋盘。"}
        if screen["view"] not in ("unknown", observation.screen["view"]):
            return {
                "status": "view_required", "screen": {"view": "unknown"},
                "answer_guide": reply_guide + SCREEN_ANSWER_GUIDE,
                "rules": {"priority": "clarify", "question": "这张图的归属有冲突，可以再看一眼当前棋盘吗？"},
            }
        screen = extend_screen_context(observation.screen, screen, name_key=name_key)
        if screen != observation.screen:
            observation.matchup = None
            observation.matchup_basis = None
        observation.screen = screen
        snapshot = {}
    if first_screen_read and session.local_board:
        # An unclear view can still be clarified on the same observation.
        observation.local_read_blocked = screen["view"] not in ("own_board", "own_combat", "own_augment_panel", "lobby")
        if screen["view"] == "lobby" and not session.local_board.confirm_lobby(observation.observed_at, now):
            return {
                "status": "view_required", "screen": {"view": "unknown"},
                "rules": {"priority": "screen_unidentified", "next": "本地读到了对局信息，视角还没确认。"},
                "answer_guide": "保留本地候选，等下一张棋盘确认视角。本轮跳过大厅判断和操作建议。",
            }
        elif observation.local_read_blocked:
            session.local_board.clear(keep_figures=True)
    response = _screen_reply(session, logger, observation, screen, focus, remembered, now, reply_guide, requested=requested)
    if response is not None:
        return response
    if session.local_board and (panel := session.local_board.augment_frame(observation, now)):
        if (screen["view"] != "own_augment_panel" or not panel["augment_cards"]
                or (panel.get("round") and snapshot.get("round") not in (None, panel["round"]))):
            return {"status": "view_required", "rules": {"priority": "clarify", "question": "能再看一眼当前强化面板吗？"}}
        local_values = panel
        if first_screen_read:
            if panel.get("round"):
                snapshot["round"] = panel["round"]
            snapshot["augment_options"] = panel_options(panel)
            snapshot.pop("augment_offer_rarity", None)
            rarities = {option["rarity"] for option in snapshot["augment_options"]}
            if len(rarities) == 1 and len(snapshot["augment_options"]) == 3:
                snapshot["augment_offer_rarity"] = rarities.pop()
    if first_screen_read and screen["view"] == "own_augment_panel" and not snapshot.get("augment_options"):
        if match.retire_screen_panel(observation.observed_at):
            session.match_revision += 1
            session.retire_tips()
    if session.local_board and screen["view"] in ("own_board", "own_combat"):
        local_values = session.local_board.matching(observation.fingerprint, now)
        if screen["view"] == "own_combat":
            local_values = {key: local_values[key] for key in ("round", "gold", "health") if key in local_values}
        if first_screen_read:
            snapshot = supplement(snapshot, local_values, screen["view"])
            if (screen["view"] == "own_board" and not session.local_board.verify_inventory(
                snapshot, local_values, observation, now, name_key,
            )):
                disputed_bar = True
                if snapshot.get("round") and local_values.get("round") not in (None, snapshot["round"]):
                    snapshot = {}
                    local_values = {}
        elif focus == "equipment":
            disputed_bar = match.inventory_disputed
        if focus == "equipment" and screen["view"] == "own_board" and "item_bar" not in local_values:
            if slots := session.local_board.pending_item_bar(observation, now):
                local_values = {**local_values, "item_bar": slots}
                disputed_bar = True
    if first_screen_read:
        if session.local_board and screen["view"] == "own_board":
            reader = session.local_board
            heroes = reader.catalogue.cached_rows("herourl")
            current_round = snapshot.get("round", match.current_round)
            verified_frame = (not disputed_bar and local_values.get("item_bar") and local_values.get("worn_groups")
                              and reader.reading and reader.reading.fingerprint == observation.fingerprint
                              and local_values.get("round") == current_round and current_round == remembered.get("round")
                              and bool({"components", "items"}.intersection(snapshot)))
            if "worn_groups" not in local_values and (groups := reader.pending_values(observation, now).get("worn_groups")):
                local_values = {**local_values, "worn_groups": groups}
            if current_round and local_values.get("round") not in (None, current_round):
                local_values = {}
            context = (session.match_generation, session.watch_revision, current_round, reader.icon_version)
            gear = check_wearers(snapshot, screen, local_values, heroes, name_key,
                                 reader.gear_reading, context, observation.observed_at)
            if verified_frame and not screen.get("unverified_wearers"):
                change = observed_assignment(remembered, snapshot, reader.catalogue.cached_rows("equipurl"), name_key)
                if change:
                    screen["gear_change"] = change
                    snapshot.setdefault(change["field"], ())
            if not screen.get("gear_change") and not disputed_bar:
                disputed_bar = match.inventory_conflict(local_values.get("item_bar", []), snapshot, observation.observed_at)
            if disputed_bar:
                snapshot.pop("items", None)
                snapshot.pop("components", None)
        snapshot, preserve_board = screen_facts(screen, snapshot, remembered, name_key=name_key)
        if screen.get("unverified_wearers"):
            preserve_board = False
            screen.pop("board_basis", None)
    return PreparedScreen(observation, screen, snapshot, local_values, requested, first_screen_read,
                          preserve_board, disputed_bar, gear)


def _screen_reply(session: CompanionSession, logger, observation: ScreenObservation, screen: dict, focus: str, remembered: dict,
                  now: float, reply_guide: str, *, requested: bool) -> dict | None:
    """Resolve scouting, ambiguous views and personal results before writing board facts."""
    match = session.match
    if screen["view"] == "lobby":
        observation.screen = screen
        observation.match_round = match.current_round
        return {
            "status": "lobby", "screen": screen,
            "rules": {"priority": "waiting_for_match", "next": "还在游戏大厅，等开局再看棋盘。"},
            "answer_guide": reply_guide + "只在玩家提问时回应。大厅里可以聊阵容和配装，等开局后再判断局势。",
        }
    if rules := clarification_rules(screen, focus, requested=requested):
        if requested:
            logger.info("金铲铲看图等待玩家确认棋子归属")
        return {
            "status": "view_required", "screen": screen, "rules": rules,
            "answer_guide": reply_guide + SCREEN_ANSWER_GUIDE,
        }
    if screen["view"] == "own_result":
        if match.round_recorded_after(observation.observed_at):
            return {"status": "expired", "message": "已有更新的回合，请核对当前结算页。"}
        if session.match_outcome in ("match_loss", "zero_health") or remembered.get("health") == 0:
            return {
                "status": "view_required", "screen": {"view": "unknown"},
                "rules": {"priority": "clarify", "question": "结算名次和本局记录有出入，这是你刚打完的那局吗？"},
            }
        observation.screen = screen
        observation.match_round = match.current_round
        return _victory_result(session, screen, requested, now, reply_guide)
    if screen["view"] == "opponent_board":
        observation.screen = screen
        observation.match_round = match.current_round
        if requested:
            logger.info("金铲铲看图已核对为对手棋盘")
        return None
    return None


def _victory_result(session: CompanionSession, screen: dict, requested: bool, now: float, reply_guide: str) -> dict:
    """Record a verified personal first-place screen under the session lock."""
    result = {
        "status": "ok", "screen": screen, "events": [],
        "rules": {"priority": "ended", "next": "本局结算显示玩家第一名。"},
        "answer_guide": reply_guide,
    }
    if session.match_outcome == "match_win":
        result["answer_guide"] += "这局第一名已经记过了，只回答玩家的追问。"
        return result
    session.reaction = MatchReaction("match_win", session.persona_id)
    if not requested:
        session.automatic_reaction = session.reaction
    session.match_revision += 1
    events = [{
        "type": "match_win", "priority": "critical", "source": "screen",
        "coalesce_key": "jcc-event-match-result", "summary": "本人整局结算第一名，吃鸡了！",
    }]
    session.record_events(events, now, narrate=not requested)
    result["events"] = events
    if requested:
        result["atmosphere"] = atmosphere_hint(events)
    else:
        result["event_response"] = AUTOMATIC_EVENT_RESPONSE
        result["answer_guide"] += AUTOMATIC_EVENT_RESPONSE
    return result
