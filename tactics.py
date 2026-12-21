"""Provide a read-only view of match facts and on-demand lineup references."""

from __future__ import annotations

import asyncio
import hashlib
import time
from dataclasses import dataclass
from time import time as wall_time
from typing import TYPE_CHECKING

from .advisor import advice_facts, topic_facts
from .advisor import clean_request as clean_advisor_request
from .augment_comparison import compare_panel
from .bilibili import BilibiliSearch
from .board_equipment import SCREEN_INVENTORY_TTL
from .catalogue_art import illustrated_entries
from .catalogue_entries import NameKey, canonical_name, name_key_for
from .equipment import cached_equipment, clean_request, equipment_facts
from .equipment_feedback import assignment, can_report, panel_equipment
from .knowledge import OfficialKnowledge
from .match_roster import equipment_icons, guide_cards, local_lineups, recorded_roster, roster_cards
from .personas import PERSONAS
from .prompts import EXPLANATION_GUIDE
from .reactions import OUTCOME_LABELS, REACTION_GUIDE
from .season_rules import chat_names_for
from .shop_advice import report_shop, shop_decision, shop_rules, shopping_context
from .shop_plan import lineup_holdings
from .tactical_dialogue import EXPLAIN_TOPICS, Decision, analysis_decision, lineup_decision

if TYPE_CHECKING:
    from .companion import CompanionSession
    from .reactions import MatchReaction
    from .reference_queries import ReferenceQueries

LINEUP_MODES = ("fit", "browse", "search")
LINEUP_QUERY_LIMIT = 30
QUESTION_LIMIT = 80
LINEUP_FACTS = ("board", "bench", "units", "pairs", "items", "components", "targets", "carry_items")
EQUIPMENT_RESULT_FIELDS = ("status", "version", "stale", "actions", "comparisons", "builds", "unmatched_items")
SEARCH_CATEGORIES = ("auto", "hero", "trait", "equipment", "augment")
SEARCH_RESULT_FIELDS = ("status", "message", "season", "version", "version_checked_at", "source_url", "stale", "bundled")
SEARCH_ENTRY_LIMIT = 6
# Results of these topics depend on the current match; library entries do not.
MATCH_TOPICS = ("craft", "loadout", "strength", "augments", "matchup", "emblems", "needs", "carousel")
ANALYSIS_DROPPED_FIELDS = ("answer_guide", "table_revisions")
REFRESH_RESOURCES = ("herourl", "raceurl", "joburl", "traiturl", "equipurl", "hexurl", "missionurl", "lineup")
PREVIEW_RESOURCES = ("lineup", "herourl", "equipurl", "raceurl", "joburl")


def lineup_facts(facts: dict) -> dict:
    return {key: facts[key] for key in LINEUP_FACTS if facts.get(key)}


def lineup_progress(lineup: dict, facts: dict, name_key: NameKey = canonical_name) -> dict | None:
    return _guide_progress(lineup, lineup_holdings(lineup, facts, name_key))


def _guide_progress(lineup: dict, progress: dict) -> dict | None:
    if not progress["has_records"]:
        return None
    missing = progress["pending"]
    return {"have": [label for label in lineup.get("units", ()) if label not in missing], "missing": missing}


def lineup_summary(lineup: dict) -> str:
    parts = [f"阵容「{lineup.get('name', '')}」"]
    if units := lineup.get("units"):
        parts.append("成型弈子：" + "、".join(units))
    for carry in lineup.get("carries", ()):
        hero = " ".join(filter(None, (carry.get("form"), carry.get("hero"))))
        parts.append(f"{hero} 出装：{'、'.join(carry.get('items', ())) or '未写明'}")
    for field, label in (("early_game", "前期"), ("leveling", "运营"), ("positioning", "站位"), ("augments", "强化")):
        if lineup.get(field):
            parts.append(f"{label}：{lineup[field]}")
    return "；".join(parts)


@dataclass(frozen=True)
class EquipmentView:
    result: dict
    request: dict
    generation: int
    inputs: dict
    table_revisions: dict[str, int]
    match_round: str | None


@dataclass(frozen=True)
class AnalysisView:
    generation: int
    keys: tuple[str, ...]
    facts: dict
    table_revisions: dict[str, int]
    result: dict


class TacticsPanel:
    def __init__(self, session: CompanionSession, references: ReferenceQueries):
        self.session = session
        session.shop_target = self._shop_target
        self.references = references
        self.lineups: dict | None = None
        self._previews: list[dict] = []
        self._preview_version = ""
        self._preview_revisions: dict[str, int] = {}
        self._preview_retry_at = 0.0
        self._preview_loading = False
        self._target_version = ""
        self._target_stale = False
        self._target_revisions: dict[str, int] = {}
        self._lineup_revisions: dict[str, int] = {}
        self._fit_basis: tuple[int, dict] | None = None
        self._equipment: EquipmentView | None = None
        self._query_number = 0
        self._equip_query_number = 0
        self._equipment_loading = False
        self._reaction_number = 0
        self._reaction_delivery: tuple[int, MatchReaction, bool] | None = None
        self.search: dict | None = None
        self._search_number = 0
        self.catalogue_refresh: dict | None = None
        self._analysis: dict[str, AnalysisView] = {}
        self._analysis_numbers: dict[str, int] = {}
        self.target: tuple[int, dict] | None = None
        self._question_number = 0
        self._lineup_question: tuple[int, dict] | None = None
        self.videos: dict | None = None
        self._video_number = 0
        self.video_search = BilibiliSearch()
        self._explain_number = 0
        self._receipt: tuple[str, str, float] | None = None
        self._auto_sent: dict[tuple[int, bytes], float] = {}

    def _equipment_for_match(self, facts: dict) -> EquipmentView | None:
        view = self._equipment
        if view is None:
            return None
        if view.generation != self.session.match_generation or view.match_round != self.session.match.current_round:
            self._equipment = None
            return None
        if self.session.match_needs_confirmation or view.inputs != equipment_facts(facts):
            return None
        return view

    def _equipment_catalogue_status(self, view: EquipmentView) -> str:
        status = "current"
        for resource, revision in view.table_revisions.items():
            table = self.references.catalogue.resource_status(resource)
            if table.get("revision") != revision:
                if table.get("status") == "unavailable":
                    return "catalogue_unavailable"
                status = "catalogue_refreshing"
            elif table.get("status") != "current" and status == "current":
                status = "stale"
        return status

    def _equipment_state(self, facts: dict) -> dict | None:
        view = self._equipment_for_match(facts)
        if self._equipment and self.session.match.inventory_disputed:
            return {"status": "disputed", "request": self._equipment.request}
        if view is None:
            return None
        status = self._equipment_catalogue_status(view)
        if status in ("catalogue_unavailable", "catalogue_refreshing"):
            return {"status": status}
        if status == "stale" or view.result.get("stale"):
            return cached_equipment(view.result)
        return {**view.result, "request": view.request} if view.request else view.result

    def _current_lineups(self, board: dict) -> dict | None:
        if self.lineups and (self._version_changed(self.lineups.get("version"))
                             or self._lineup_revisions and self._lineup_revisions != self._preview_stamp()):
            return {"mode": self.lineups["mode"], "status": "updated", "entries": [], "stale": True}
        if self.lineups and self.lineups["mode"] == "fit":
            if self.session.match_needs_confirmation:
                return None
            if self._fit_basis and self._fit_basis != (self.session.match_generation, board):
                return None
        return self.lineups

    def _version_changed(self, version: str | None) -> bool:
        if not version:
            return False
        current = self.references.catalogue.season_status()
        return isinstance(current, dict) and bool(current.get("version")) and current["version"] != version

    async def refresh_previews(self) -> None:
        """Load the home preview independently of the player's current lineup search."""
        catalogue = self.references.catalogue
        season = catalogue.cached_season()
        if not season or self._preview_loading or time.monotonic() < self._preview_retry_at:
            return
        if self._current_previews():
            return
        self._preview_loading = True
        try:
            async with asyncio.timeout(10):
                result = await catalogue.lookup("lineup", [])
            if result.get("status") != "ok" or result.get("stale") or result.get("version") != season.version:
                self._preview_retry_at = time.monotonic() + 60
                return
            entries = [entry for group in result.get("matches", []) for entry in group.get("entries", [])]
            revisions = self._preview_stamp()
            if not entries or not revisions:
                self._preview_retry_at = time.monotonic() + 60
                return
            with self.session.lock:
                if not self._version_changed(season.version):
                    self._previews = local_lineups(entries[:3], catalogue)
                    self._preview_version = season.version
                    self._preview_revisions = revisions
        except (TimeoutError, OSError, ValueError):
            self._preview_retry_at = time.monotonic() + 60
        finally:
            self._preview_loading = False

    def _preview_stamp(self) -> dict[str, int]:
        catalogue = self.references.catalogue
        season = catalogue.cached_season()
        if not season or not isinstance(season.urls, dict):
            return {}
        revisions = {}
        for resource in PREVIEW_RESOURCES:
            if resource not in season.urls:
                continue
            table = catalogue.resource_status(resource)
            if table.get("status") != "current" or table.get("revision") is None:
                return {}
            revisions[resource] = table["revision"]
        return revisions

    def _current_previews(self) -> list[dict]:
        if not self._previews or self._version_changed(self._preview_version):
            return []
        if self._preview_revisions != self._preview_stamp():
            return []
        return self._previews

    def _current_delivery(self) -> dict | None:
        session = self.session
        reaction = session.reaction
        if not reaction or session.match_needs_confirmation:
            return None
        if self._reaction_delivery:
            generation, sent_reaction, submitted = self._reaction_delivery
            if generation == session.match_generation and sent_reaction is reaction:
                return {**reaction.view(), "submitted": submitted, "status": "submitted" if submitted else "failed"}
        if reaction is session.automatic_reaction:
            status = session.event_narration.delivery_status(reaction.outcome)
            if not status and reaction.outcome in session.event_narration.settings.muted_events:
                status = "muted"
            return {**reaction.view(), "status": status or "recorded", "submitted": status == "submitted"}
        return None

    def _current_analysis(self, facts: dict) -> dict:
        session = self.session
        analysis = {}
        for topic, view in self._analysis.items():
            if topic in MATCH_TOPICS and (
                session.match_needs_confirmation or view.generation != session.match_generation
                or view.facts != advice_facts(facts, view.keys)
            ):
                continue
            stale = bool(view.result.get("stale"))
            for resource, revision in view.table_revisions.items():
                table = self.references.catalogue.resource_status(resource)
                if table.get("revision") != revision:
                    break
                stale = stale or table.get("status") != "current"
            else:
                analysis[topic] = {**view.result, "stale": True} if stale else view.result
        scout = session.current_scout(time.monotonic())
        if (scout and scout.matchup and self.references.current_tables(scout.matchup)
                and scout.matchup_basis == advice_facts(facts, topic_facts({"topic": "matchup"}))):
            report = {k: v for k, v in scout.matchup.items() if k not in ANALYSIS_DROPPED_FIELDS}
            analysis["scout"] = {**report, "opponent_source": "screen"}
        return analysis

    def _decisions(
        self,
        facts: dict,
        analysis: dict,
        equipment: dict | None,
        shopping: dict | None = None,
    ) -> dict[str, tuple[str, Decision]]:
        session = self.session
        if session.match_needs_confirmation or session.match_outcome:
            return {}
        decisions = {}
        context = session.decision_context()
        choices = self._current_lineups(lineup_facts(facts)) or {}
        entries = [] if choices.get("stale") else list(choices.get("entries", []))
        target = self._current_target()
        if target and (not self._target_revisions or self._target_revisions == self._preview_stamp()):
            entries = [target, *(entry for entry in entries if entry.get("lineup_id") != target.get("lineup_id"))]
        if not target and not lineup_facts(facts):
            for entry in self._current_previews():
                if decision := lineup_decision(entry, self._previews):
                    key = "preview." + entry["lineup_id"]
                    decisions[key] = (decision.token((*context, key, self._preview_revisions)), decision)
        for entry in entries:
            progress = shopping.get("target_progress") if shopping and entry is target else None
            held = _guide_progress(entry, progress) if progress else self._lineup_progress(entry, facts)
            if entry.get("lineup_id") and (decision := lineup_decision(entry, entries, held)):
                key = "lineup." + entry["lineup_id"]
                decisions[key] = (decision.token((*context, key, self._query_number)), decision)
        if facts.get("shop"):
            if shopping is None:
                # The deadline is independent of how often the panel requests fresh tokens.
                now = time.monotonic()
                current, provenance = session.match.view(now)
                shopping = shopping_context(session, self.references.catalogue, now, current, provenance)
            plan = shopping.get("shop_plan")
            if plan and (decision := shop_decision(shop_rules(plan, shopping.get("shop_feedback")))):
                decisions["shop"] = (decision.token((*context, plan, target and target.get("lineup_id"))), decision)
        if equipment:
            if decision := analysis_decision("equipment", equipment):
                decisions["equipment"] = (decision.token((*context, self._equip_query_number)), decision)
        for key, data in analysis.items():
            topic = "matchup" if key == "scout" else key
            if topic not in EXPLAIN_TOPICS or not (decision := analysis_decision(topic, data)):
                continue
            stamp = self._analysis_numbers.get(topic, 0)
            if key == "scout":
                stamp = session.screen_observation.token
            decisions[key] = (decision.token((*context, stamp)), decision)
        return decisions

    def _explanation_source(self, key: str, token: str) -> tuple:
        """Bind a follow-up to the evidence behind a result, independent of repeat queries."""
        if key == "equipment" and self._equipment:
            return self._equipment.table_revisions, self._equipment.inputs
        if key.startswith("lineup."):
            return self._lineup_revisions, self._target_revisions
        if view := self._analysis.get(key):
            return view.table_revisions, view.facts, view.result.get("request")
        # Scout and preview buttons already identify their observation or catalogue.
        return (token,)

    def explain(self, key: str, token: str = "", *, automatic: bool = False) -> dict:
        session = self.session
        now = time.monotonic()
        with session.lock:
            settings = session.event_narration.settings
            if automatic and (not session.auto_explain or session.mode == "idle" or settings.preview
                              or "tactical_tip" in settings.muted_events or session.conversation_busy(now)):
                return {"status": "quiet"}
            facts, _ = session.match.advice_view(now)
            analysis = self._current_analysis(facts)
            options = self._decisions(facts, analysis, self._equipment_state(facts))
            if automatic and key == "lineup":
                entries = (self._current_lineups(lineup_facts(facts)) or {}).get("entries", [])
                if not entries:
                    return {"status": "updated"}
                key = "lineup." + entries[0]["lineup_id"]
            if key not in options or (not automatic and options[key][0] != token):
                return {"status": "updated"}
            token, original = options[key]
            if self._receipt and self._receipt[0] == token and self._receipt[1] in ("sending", "submitted") and now - self._receipt[2] < 3:
                return {"status": "duplicate"}
            decision = original.spoken(chat_names_for(self.references.catalogue.cached_season()))
            message = EXPLANATION_GUIDE.format(
                action=decision.action, reason=decision.reason, recipient=decision.recipient,
            )
            if automatic:
                generation = session.match_generation
                fingerprint = (generation, hashlib.sha256(message.encode()).digest())
                self._auto_sent = {
                    sent: at for sent, at in self._auto_sent.items() if sent[0] == generation and now < at + 45
                }
                if fingerprint in self._auto_sent or any(now < at + 8 for at in self._auto_sent.values()):
                    return {"status": "duplicate"}
                self._auto_sent[fingerprint] = now
            source = self._explanation_source(key, token)
            self._explain_number += 1
            number, context, role = self._explain_number, session.decision_context(), session.role
            guide = session.reply_guide(live=True)
            self._receipt = token, "sending", now
        submitted = self._ask(role, guide + message, "jcc-tactics-explanation", "战术讲解")
        with session.lock:
            if automatic and not submitted and self._auto_sent.get(fingerprint) == now:
                self._auto_sent.pop(fingerprint)
            now = time.monotonic()
            if number != self._explain_number or context != session.decision_context():
                return {"status": "updated"}
            self._receipt = token, "submitted" if submitted else "failed", now
            if submitted:
                def current(*, require_token=False):
                    latest, _ = session.match.view(time.monotonic())
                    choice = self._decisions(latest, self._current_analysis(latest), self._equipment_state(latest)).get(key)
                    if not choice or (require_token and choice[0] != token):
                        return False
                    return choice[1] == original and self._explanation_source(key, choice[0]) == source

                if current(require_token=True):
                    session.voice.submitted(now)
                    session.remember_decision(decision, now, current=current)
        return {"status": "submitted" if submitted else "failed"}

    def record_shop_feedback(self, token: str, status: str, gold: int | None = None, *,
                             slots: list[int] | None = None, reserve_gold: int | None = None,
                             bench_slots: int | None = None) -> dict:
        with self.session.lock:
            result = report_shop(self.session, self.references.catalogue, time.monotonic(), token, status, gold,
                                 slots=slots, reserve_gold=reserve_gold, bench_slots=bench_slots)
            if result == "ok":
                self.session.retire_shop_decisions()
            return {"status": result}

    def state(self) -> dict:
        session = self.session
        with session.lock:
            now = time.monotonic()
            session.expire_watch(now)
            session.waiting_for_analysis(now)
            facts, provenance = session.match.advice_view(now)
            checking_match = session.match_needs_confirmation
            board = lineup_facts(facts)
            generation = session.match_generation
            target = self._current_target()
            reader = session.local_board
            reading = reader.view(now, for_panel=True) if reader else None
            has_augments = reading and reading.get("status") == "augments"
            ended = bool(session.match_outcome) and not checking_match
            show_roster = not (checking_match or ended or has_augments or reading and reading.get("status") in ("lobby", "reference"))
            roster = recorded_roster(facts, provenance) if show_roster else {}
            shopping = shopping_context(session, self.references.catalogue, now, facts, provenance) if show_roster else {}
            analysis = self._current_analysis(facts)
            equipment = self._equipment_state(facts)
            tokens = {key: row[0] for key, row in self._decisions(facts, analysis, equipment, shopping).items()}
            equip_token = tokens.get("equipment") if show_roster and not self._equipment_loading else None
            equipment = panel_equipment(session, equipment, facts, provenance, equip_token, now, wall_time())
            receipt = None
            if self._receipt and self._receipt[0] in tokens.values() and time.monotonic() - self._receipt[2] < 30:
                receipt = {"token": self._receipt[0], "status": self._receipt[1]}
            recent_rounds = session.match.review.entries()
            latest = recent_rounds[-1] if recent_rounds and not checking_match else {}
            plan = shopping.get("shop_plan")
            if plan or "shop_inputs" in shopping:
                shopping["shop_source"] = provenance["shop"]["source"]
                window = session.match.shop_window()
                until_ms = int((wall_time() + window[1] - time.monotonic()) * 1000)
                shopping["shop_input_until_ms"] = until_ms
                if plan:
                    plan["until_ms"] = until_ms
            recipes = reader.chat_recipes(now) if reader and not checking_match and not ended else []
            upgrades = reader.shop_options(now, facts, plan, reading) if reader and plan else []
            deadline = 0
            has_guide = reading and (reading.get("guide_units") or reading.get("guide_options"))
            has_gear = reading and any(reading.get(key) for key in ("worn_groups", "item_bar", "equipment"))
            if recipes or has_guide or has_augments or has_gear or (reading and reading.get("shop")):
                remaining = reader.reading.observed_at + SCREEN_INVENTORY_TTL - time.monotonic()
                deadline = int((wall_time() + remaining) * 1000)
            augment_panel = None
            if has_augments and not checking_match and not ended:
                augment_panel = compare_panel(reading, self.references.catalogue, facts, PERSONAS[session.persona_id], artwork=True)
                if augment_panel:
                    augment_panel["until_ms"] = deadline
            guide = None
            if has_guide and not checking_match and not ended:
                guide = guide_cards(reading, self.references.catalogue, deadline)
            worn = [
                {key: member[key] for key in ("name", "form", "equipment") if key in member}
                for member in facts.get("board", ()) if member.get("equipment")
            ] if show_roster else []
            return {
                **session.match_status(now, provenance),
                "role": session.role,
                "local_board": reading,
                "scan": reader.diagnostics(now) if reader and reading else None,
                "figures": reader.figure_panel(now, wall_time()) if reader and show_roster else None,
                "guide": guide,
                "augment_panel": augment_panel,
                "worn_until_ms": deadline if has_gear else 0,
                "possible_recipes": recipes,
                "recipes_until_ms": deadline if recipes else 0,
                **shopping,
                "shop_upgrades": upgrades,
                "shop_until_ms": deadline if reading and reading.get("shop") else 0,
                "worn_equipment": worn,
                "roster": roster_cards(roster, self.references.catalogue, wall_time(), shop_plan=plan),
                "item_icons": reader.icon_status() if reader else None,
                "auto_explain": session.auto_explain,
                "explain_tokens": tokens,
                "explanation": receipt,
                "facts": {
                    key: facts[key] for key in (
                        "round", "health", "gold", "level", "win_streak", "loss_streak",
                    )
                    if key in facts and not checking_match
                },
                "match_needs_confirmation": checking_match,
                "match_outcome": None if checking_match else session.match_outcome,
                "recap": [
                    {
                        "round": row["round"],
                        "picked": list(row.get("selected_augments", ())),
                        "advice": [item["next"] for item in row.get("advice", ()) if item.get("next")][-2:],
                        **{key: row[key] for key in ("action", "outcome", "spent", "shop_feedback") if key in row},
                    }
                    for row in recent_rounds[-6:]
                ] if ended else [],
                "preview_lineups": self._current_previews() if not (checking_match or ended or target or board) else [],
                "has_lineup_facts": not checking_match and bool(board),
                "advice_round": latest.get("round"),
                "advice": [] if ended or has_augments else [
                    row for row in latest.get("advice", [])
                    if row.get("topic") != "shop" and (row.get("topic") != "augment" or facts.get("augment_options"))
                ][-3:],
                "lineups": self._current_lineups(board),
                "equipment": equipment,
                "search": self.search,
                "analysis": analysis,
                "target_lineup": target and {
                    "lineup": target,
                    "progress": (_guide_progress(target, shopping["target_progress"])
                                 if "target_progress" in shopping else self._lineup_progress(target, facts)),
                },
                "lineup_question": (
                    self._lineup_question[1]
                    if self._lineup_question and self._lineup_question[0] == generation else None
                ),
                "videos": self.videos,
                "catalogue": self.references.catalogue.season_status(),
                "catalogue_refresh": self.catalogue_refresh,
                "reaction": session.reaction.view() if session.reaction and not checking_match else None,
                "reaction_delivery": self._current_delivery(),
            }

    async def load_lineups(self, mode: str, query: str = "", page: int = 1) -> dict:
        session = self.session
        query = " ".join(query.split())[:LINEUP_QUERY_LIMIT] if isinstance(query, str) else ""
        if mode == "search" and not query:
            return {"status": "query_required"}
        with session.lock:
            self._query_number += 1
            query_number = self._query_number
            generation = session.match_generation
            facts, _ = session.match.view(time.monotonic())
            board = lineup_facts(facts)
            if mode == "fit" and (session.match_needs_confirmation or not board):
                self.lineups = {"mode": mode, "status": "needs_board", "entries": []}
                self._lineup_revisions = {}
                self._fit_basis = None
                return {"status": "needs_board"}
        try:
            async with asyncio.timeout(10):
                result = await self.references.catalogue.lookup(
                    "lineup", [query] if mode == "search" else [], board=board if mode == "fit" else None,
                    page=page if type(page) is int and page > 0 else 1,
                )
        except TimeoutError:
            result = {"status": "unavailable"}
        entries = result.get("options", []) if mode == "fit" else [
            entry for match in result.get("matches", ()) for entry in match.get("entries", ())
        ]
        status = "ok" if entries else "unavailable" if result.get("status") == "unavailable" else "not_found"
        lineups = {
            "mode": mode,
            "query": query,
            "status": status,
            "entries": local_lineups(entries, self.references.catalogue),
            "total": result.get("total", len(entries)),
            "page": result.get("page", 1),
            "pages": result.get("pages", 1),
            "bundled": result.get("bundled", False),
            "season": result.get("season"),
            "version": result.get("version"),
            "stale": result.get("stale", False),
        }
        with session.lock:
            if self._query_number != query_number:
                return {"status": "superseded"}
            if mode == "fit":
                current_facts, _ = session.match.view(time.monotonic())
                if generation != session.match_generation or board != lineup_facts(current_facts):
                    self.lineups = {"mode": mode, "status": "updated", "entries": []}
                    self._fit_basis = None
                    return {"status": "updated"}
            self._fit_basis = (generation, board) if mode == "fit" else None
            self.lineups = lineups
            self._lineup_revisions = self._preview_stamp() if entries and not lineups["stale"] else {}
        if mode == "fit" and status == "ok" and session.auto_explain and page == 1:
            self.explain("lineup", automatic=True)
        return {"status": status}

    async def confirm_equipment(self, token: str) -> dict:
        session = self.session
        with session.lock:
            now = time.monotonic()
            facts, _ = session.match.view(now)
            view = self._equipment_for_match(facts)
            if not view or self._equipment_loading or not can_report(session, now):
                return {"status": "updated"}
            equipment = self._equipment_state(facts)
            if not equipment or not equipment.get("actions"):
                return {"status": "updated"}
            decision = analysis_decision("equipment", equipment)
            if not decision or token != decision.token((*session.decision_context(), self._equip_query_number)):
                return {"status": "updated"}
            move = assignment(facts, equipment["actions"][0], session.match.name_key)
            if not move or not session.match.record_assignment(move.update, move.field, move.remaining, now):
                return {"status": "updated"}
            session.match_revision += 1
            session.retire_tips()
            session.check_equipment_follow_up(now, {"equipment_updates": (move.update,)})
            if session.local_board:
                session.local_board.gear_reading = None
            self._equipment = None
        await self.load_equipment(view.request, refresh=True)
        return {"status": "recorded"}

    async def follow_equipment(self):
        """Re-evaluate an open comparison on a changed inventory, without network or narration."""
        session = self.session
        with session.lock:
            view = self._equipment
            if (not view or self._equipment_loading or not view.request.get("champion")
                    or view.generation != session.match_generation or view.match_round != session.match.current_round
                    or self._equipment_catalogue_status(view) != "current"):
                return
            now = time.monotonic()
            facts, _ = session.match.view(now)
            if not facts.get("round") or not can_report(session, now) or not facts.get("board"):
                return
            if not {"items", "components"}.intersection(facts) or view.inputs == equipment_facts(facts):
                return
            if not any(session.match.name_key(unit["name"]) == session.match.name_key(view.request["champion"])
                       for unit in facts["board"]):
                return
        await self.load_equipment(view.request, refresh=True, following=view)

    async def load_equipment(self, request: dict, *, refresh: bool = False, following: EquipmentView | None = None) -> dict:
        session = self.session
        request = clean_request(request)
        with session.lock:
            if session.match_needs_confirmation:
                return {"status": "match_confirmation"}
            if following and (self._equipment is not following or self._equipment_loading
                              or following.generation != session.match_generation
                              or following.match_round != session.match.current_round):
                return {"status": "superseded"}
            self._equip_query_number += 1
            query_number = self._equip_query_number
            self._equipment_loading = True
            generation = session.match_generation
            match_round = session.match.current_round
            facts, _ = session.match.view(time.monotonic())
            inputs = equipment_facts(facts)
        try:
            options = {"cached_only": True} if following else {}
            result, rules = await self.references.equipment_reference(inputs, request, include_revisions=True, **options)
        finally:
            with session.lock:
                if self._equip_query_number == query_number:
                    self._equipment_loading = False
        equipment = {
            **{key: result[key] for key in EQUIPMENT_RESULT_FIELDS if key in result},
            "advice": rules.get("next"),
            "reason": rules.get("reason"),
            "question": rules.get("question"),
        }
        names = set(inputs.get("components", ())) | set(inputs.get("items", ()))
        for choice in (*equipment.get("actions", ()), *equipment.get("comparisons", ())):
            names.add(choice["item"])
            names.update(choice.get("recipe", ()))
        if names and (icons := equipment_icons(self.references.catalogue, names)):
            equipment["icons"] = icons
        with session.lock:
            if self._equip_query_number != query_number:
                return {"status": "superseded"}
            if generation != session.match_generation or match_round != session.match.current_round:
                self._equipment = None
                return {"status": "updated"}
            latest, _ = session.match.view(time.monotonic())
            latest_inputs = equipment_facts(latest)
            if inputs != latest_inputs:
                self._equipment = EquipmentView({"status": "updated"}, request, generation, inputs, {}, match_round)
                return {"status": "updated"}
            revisions = dict(result.get("table_revisions", {}))
            self._equipment = EquipmentView(equipment, request, generation, inputs, revisions, match_round)
            if self._equipment_catalogue_status(self._equipment) in ("catalogue_unavailable", "catalogue_refreshing"):
                return {"status": "updated"}
        if not refresh and session.auto_explain:
            self.explain("equipment", automatic=True)
        return {"status": equipment.get("status", "ok")}

    async def search_catalogue(self, query: str, category: str = "auto") -> dict:
        """Search the official catalogue through the same lookup the chat tool uses."""
        query = query.strip()[:60] if isinstance(query, str) else ""
        if category not in SEARCH_CATEGORIES:
            category = "auto"
        with self.session.lock:
            self._search_number += 1
            search_number = self._search_number
        if not query:
            result = {"status": "query_required"}
        elif category == "augment" and isinstance(self.references.catalogue, OfficialKnowledge):
            result = self.references.catalogue.local_augments(query) or {"status": "unavailable"}
        else:
            result = await self.references.knowledge(category=category, names=[query])
        entries = [
            entry for match in result.get("matches", ()) for entry in match.get("entries", ())
        ][:SEARCH_ENTRY_LIMIT]
        search = {
            "query": query,
            "category": category,
            **{key: result[key] for key in SEARCH_RESULT_FIELDS if key in result},
            "entries": illustrated_entries(entries, result, self.references.catalogue),
        }
        if result.get("unavailable_categories"):
            search["unavailable_categories"] = result["unavailable_categories"]
        with self.session.lock:
            if self._search_number != search_number:
                return {"status": "superseded"}
            self.search = search
        return {"status": search.get("status", "ok"), "count": len(entries)}

    async def analyze(self, raw_request: dict) -> dict:
        """Run one advisor topic with the confirmed match facts and keep the latest result per topic."""
        request = clean_advisor_request(raw_request)
        topic = request["topic"]
        if not topic:
            return {"status": "invalid_topic"}
        session = self.session
        with session.lock:
            if topic in MATCH_TOPICS and session.match_needs_confirmation:
                return {"status": "match_confirmation"}
            number = self._analysis_numbers.get(topic, 0) + 1
            self._analysis_numbers[topic] = number
            generation = session.match_generation
            facts, _ = session.match.advice_view(time.monotonic())
            keys = topic_facts(request) if topic in MATCH_TOPICS else ()
            analysis_facts = advice_facts(facts, keys)
        result = await self.references.advice(
            facts if topic in MATCH_TOPICS else {}, request, include_revisions=True,
        )
        table_revisions = result.get("table_revisions", {})
        table_revisions = dict(table_revisions) if isinstance(table_revisions, dict) else {}
        result = {key: value for key, value in result.items() if key not in ANALYSIS_DROPPED_FIELDS}
        result["request"] = {key: value for key, value in request.items() if key != "topic"}
        with session.lock:
            if self._analysis_numbers.get(topic) != number:
                return {"status": "superseded"}
            latest_facts, _ = session.match.advice_view(time.monotonic())
            if topic in MATCH_TOPICS and (
                generation != session.match_generation
                or session.match_needs_confirmation
                or analysis_facts != advice_facts(latest_facts, keys)
            ):
                self._analysis.pop(topic, None)
                return {"status": "updated"}
            if any(
                self.references.catalogue.resource_status(resource).get("revision") != revision
                for resource, revision in table_revisions.items()
            ):
                self._analysis.pop(topic, None)
                return {"status": "updated"}
            self._analysis[topic] = AnalysisView(
                generation,
                keys,
                analysis_facts,
                table_revisions,
                result,
            )
        if session.auto_explain and topic in EXPLAIN_TOPICS:
            self.explain(topic, automatic=True)
        return {"status": result.get("status", "ok"), "topic": topic}

    async def refresh_catalogue(self) -> dict:
        """Re-download the season index and the main tables, keeping the old copy if the site is down."""
        catalogue = self.references.catalogue
        if (self.catalogue_refresh or {}).get("status") == "refreshing" or not catalogue.expire_all():
            return {"status": "too_soon"}
        self.catalogue_refresh = {"status": "refreshing"}
        refresh = {"status": "unavailable"}
        try:
            async with asyncio.timeout(12):
                season, tables, result = await catalogue.tables(REFRESH_RESOURCES)
                await catalogue.save_library()
            if season is not None:
                missing = [resource for resource in REFRESH_RESOURCES if resource in season.urls and resource not in tables]
                refresh = {
                    "status": "stale" if result.get("stale") or missing else "current",
                    "version": season.version,
                    "checked_at": result.get("version_checked_at"),
                }
        except Exception as error:
            self.session.host.logger.warning(f"金铲铲资料刷新失败（{type(error).__name__}）")
        finally:
            self.catalogue_refresh = refresh
        if refresh["status"] == "current":
            self._preview_retry_at = 0.0
        await self.refresh_equipment()
        return refresh

    async def refresh_equipment(self):
        session = self.session
        with session.lock:
            if self._equipment is None or self._equipment_loading:
                return
            facts, _ = session.match.view(time.monotonic())
            view = self._equipment_for_match(facts)
            if view is None:
                return
            table = self.references.catalogue.resource_status("equipurl")
            if table["status"] != "current":
                return
            needs_refresh = self._equipment_catalogue_status(view) in ("catalogue_unavailable", "catalogue_refreshing")
            if not needs_refresh and view.result.get("status") != "unavailable":
                return
        await self.load_equipment(view.request, refresh=True)

    def _current_target(self) -> dict | None:
        """Keep the target while confirmation is pending, even if the board expires."""
        if self.target and (self.target[0] != self.session.match_id or self._version_changed(self._target_version)):
            self.target = None
            self._target_version = ""
        if self.session.match_needs_confirmation or self.target is None:
            return None
        return self.target[1]

    def _shop_target(self) -> dict | None:
        target = self._current_target()
        if self._target_stale or self._target_revisions and self._target_revisions != self._preview_stamp():
            return None
        return target

    def _lineup_progress(self, lineup: dict, facts: dict) -> dict | None:
        if self.session.match_needs_confirmation:
            return None
        return lineup_progress(lineup, facts, name_key_for(self.references.catalogue.cached_season()))

    def pick_lineup(self, lineup_id: str) -> dict:
        """Make one of the shown guides the target lineup for this match."""
        session = self.session
        with session.lock:
            if session.match_needs_confirmation:
                return {"status": "not_found"}
            facts, _ = session.match.view(time.monotonic())
            current = self._current_lineups(lineup_facts(facts)) or {}
            entries = current.get("entries", ())
            target = self._current_target()
            if target and target.get("lineup_id") == lineup_id:
                entry = target
                version = self._target_version
                revisions = self._target_revisions
            else:
                entry = next((entry for entry in entries if entry.get("lineup_id") == lineup_id), None)
                version = current.get("version", "")
                revisions = self._lineup_revisions
                if entry is None and not lineup_facts(facts) and not session.match_outcome:
                    entry = next((row for row in self._current_previews() if row.get("lineup_id") == lineup_id), None)
                    version = self._preview_version
                    revisions = self._preview_revisions
            if entry is None:
                return {"status": "not_found"}
            if not target or target.get("lineup_id") != lineup_id:
                self.session.retire_shop_decisions()
                self._target_stale = bool(current.get("stale") and entry in entries)
            self.target = (session.match_id, entry)
            self._target_version = version
            self._target_revisions = revisions
        return {"status": "ok", "name": entry.get("name")}

    def clear_target(self) -> dict:
        with self.session.lock:
            self.session.retire_shop_decisions()
            self._target_stale = False
            self.target = None
            self._target_version = ""
            self._target_revisions = {}
        return {"status": "ok"}

    def ask_about_lineup(self, lineup_id: str = "", question: str = "") -> dict:
        """Hand the chosen guide to the companion so the player can keep talking about it."""
        session = self.session
        question = " ".join(question.split())[:QUESTION_LIMIT] if isinstance(question, str) else ""
        with session.lock:
            now = time.monotonic()
            facts, provenance = session.match.view(now)
            candidates = list((self._current_lineups(lineup_facts(facts)) or {}).get("entries", ()))
            target = self._current_target()
            if target:
                candidates.insert(0, target)
            lineup = next(
                (entry for entry in candidates if not lineup_id or entry.get("lineup_id") == lineup_id), None,
            )
            if lineup is None:
                return {"status": "not_found"}
            progress = self._lineup_progress(lineup, facts)
            message = f"玩家在战术面板问到{lineup_summary(lineup)}。"
            if progress:
                message += (
                    f"按已确认的棋盘，已有：{'、'.join(progress['have']) or '无'}；"
                    f"还缺：{'、'.join(progress['missing']) or '无'}。"
                )
            if target is lineup:
                context = shopping_context(session, self.references.catalogue, now, facts, provenance)
                if context.get("shop_plan") or context.get("shop_feedback"):
                    rules = shop_rules(context.get("shop_plan"), context.get("shop_feedback"))
                    message += rules.get("next", rules.get("question", "")) + rules.get("reason", "")
            message += "未核对到的弈子请先问玩家是否已拿，别把攻略当成实有持牌。"
            message += (
                f"玩家想问：{question}" if question
                else "请结合本局已确认的信息，简短说说这套怎么玩、还缺什么、什么时候该转。"
            )
            message += "只依据上面的攻略内容和已确认的对局信息，不确定就问玩家。"
            guide = session.reply_guide(live=True, persona=PERSONAS[session.persona_id])
            self._question_number += 1
            number, generation, role = self._question_number, session.match_generation, session.role
            details = {
                "lineup_id": lineup.get("lineup_id"),
                "name": lineup.get("name"),
                "question": question,
            }
        submitted = self._ask(role, guide + message, "jcc-tactics-lineup-question", "阵容提问")
        with session.lock:
            if number == self._question_number and generation == session.match_generation:
                self._lineup_question = (generation, {**details, "submitted": submitted})
                if submitted:
                    session.voice.submitted(time.monotonic())
        return {"status": "ok" if submitted else "not_submitted"}

    def _ask(self, role: str, text: str, key: str, label: str) -> bool:
        host = self.session.host
        try:
            result = host.push_message(
                source=host.plugin_id,
                target_lanlan=role,
                visibility=[],
                ai_behavior="respond",
                parts=[{"type": "text", "text": text}],
                priority=5,
                coalesce_key=key,
            )
            return result.get("submitted") is True
        except Exception as error:
            host.logger.warning(f"金铲铲{label}未提交（{type(error).__name__}）")
            return False

    async def search_videos(self, query: str) -> dict:
        with self.session.lock:
            self._video_number += 1
            number = self._video_number
        result = await self.video_search.search(query)
        with self.session.lock:
            if number != self._video_number:
                return {"status": "superseded"}
            self.videos = result
        return {"status": result["status"], "count": len(result.get("videos", ()))}

    async def load_matchup(self) -> dict:
        """Keep the legacy panel action honest while matchup queries use the shared advisor."""
        with self.session.lock:
            if self.session.match_needs_confirmation:
                return {"status": "match_confirmation"}
        return {"status": "needs_opponent", "message": "请在对位面板填写侦察到的对手弈子，再运行对位分析。"}

    def ask_for_reaction(self) -> bool:
        session = self.session
        with session.lock:
            reaction = session.reaction
            if reaction is None or session.match_needs_confirmation:
                return False
            outcome = OUTCOME_LABELS[reaction.outcome]
            message = f"玩家说{outcome}。{REACTION_GUIDE}"
            guide = session.reply_guide(live=True, persona=PERSONAS[reaction.persona])
            self._reaction_number += 1
            number, generation, role = self._reaction_number, session.match_generation, session.role
        submitted = self._ask(role, guide + message, "jcc-tactics-reaction", "胜负回应")
        with session.lock:
            if number == self._reaction_number and generation == session.match_generation and reaction is session.reaction:
                self._reaction_delivery = (generation, reaction, submitted)
                if submitted:
                    session.voice.submitted(time.monotonic())
        return submitted
