"""Bounded arbitration for optional proactive match-event narration."""

from __future__ import annotations

from dataclasses import dataclass

from .event_cues import coalesce_event_cues

MERGE_SECONDS = 8.0
DEDUP_SECONDS = 30.0
RETRY_SECONDS = 10.0
MAX_RETRIES = 3
EVENT_LIFETIME = 75.0
RESULT_LIFETIME = 180.0
NARRATION_SETTING = "companion.narration"
NARRATION_EVENT_TYPES = (
    "match_win",
    "match_loss",
    "health_drop",
    "star_up",
    "level_up",
    "augment_picked",
    "item_changed",
    "round_changed",
    "health_recovered",
    "tactical_tip",
)


@dataclass(frozen=True)
class NarrationSettings:
    """Saved controls for automatic event commentary."""

    preview: bool = False
    muted_events: frozenset[str] = frozenset()

    @classmethod
    def from_config(cls, value: object) -> NarrationSettings:
        if not isinstance(value, dict):
            return cls()
        muted = value.get("muted_events")
        return cls(
            preview=value.get("preview") is True,
            muted_events=frozenset(
                event for event in NARRATION_EVENT_TYPES if isinstance(muted, list) and event in muted
            ),
        )

    def view(self) -> dict:
        return {"preview": self.preview, "muted_events": sorted(self.muted_events)}


def narration_priority(event: dict) -> str:
    """Map a confirmed event to the proactive narration tier."""

    event_type = event.get("type")
    summary = str(event.get("summary") or "")
    if event_type in ("match_win", "match_loss") or (event_type == "star_up" and "3 星" in summary):
        return "critical"
    if event_type in NARRATION_EVENT_TYPES:
        return "critical" if event.get("priority") == "critical" else "normal"
    return "environment"


@dataclass(frozen=True)
class PendingCue:
    event: dict
    offered_at: float
    retries: int = 0

    def expired(self, now: float) -> bool:
        if self.event["type"] == "tactical_tip":
            return now - self.offered_at >= 30
        lifetime = RESULT_LIFETIME if self.event["type"] in ("match_win", "match_loss") else EVENT_LIFETIME
        return now - self.offered_at >= lifetime


@dataclass(frozen=True)
class NarrationDecision:
    token: int
    action: str
    priority: str | None
    events: tuple[dict, ...]
    reason: str
    match_generation: int
    decided_at: float

    def view(self) -> dict:
        return {
            "token": self.token,
            "action": self.action,
            "priority": self.priority,
            "count": len(self.events),
            "reason": self.reason,
            "match_generation": self.match_generation,
            "at": self.decided_at,
        }


class EventNarrationArbiter:
    """Keep proactive narration bounded without owning or calling the host."""

    def __init__(
        self,
        *,
        merge_seconds: float = MERGE_SECONDS,
        dedup_seconds: float = DEDUP_SECONDS,
        retry_seconds: float = RETRY_SECONDS,
    ):
        self.merge_seconds = merge_seconds
        self.dedup_seconds = dedup_seconds
        self.retry_seconds = retry_seconds
        self.settings = NarrationSettings()
        self._pending: list[PendingCue] = []
        self._in_flight: tuple[PendingCue, ...] = ()
        self._pending_since: float | None = None
        self._pending_generation: int | None = None
        self._next_flush_at: float | None = None
        self._retry_at: float | None = None
        self._seen: dict[str, float] = {}
        self._token = 0
        self._deferred_for_batch = False
        self._last_decision: NarrationDecision | None = None
        self._sending: NarrationDecision | None = None
        self._last_submitted_at: float | None = None
        self._last_submission: dict | None = None
        self._last_outcome: dict | None = None
        self._deferred_count = 0
        self._dropped_duplicates = 0
        self._ignored_environment = 0
        self._submission_failures = 0

    def clear(self) -> None:
        self._clear_pending()
        self._sending = None
        self._in_flight = ()
        self._seen.clear()
        self._last_decision = None
        self._last_submitted_at = None
        self._last_submission = None
        self._last_outcome = None
        self._deferred_count = 0
        self._dropped_duplicates = 0
        self._ignored_environment = 0
        self._submission_failures = 0

    def _clear_pending(self) -> None:
        self._pending.clear()
        self._pending_since = None
        self._pending_generation = None
        self._next_flush_at = None
        self._retry_at = None
        self._deferred_for_batch = False

    def configure(self, settings: NarrationSettings) -> None:
        previous = self.settings
        if previous == settings:
            return
        self.settings = settings
        if previous.preview != settings.preview:
            # Changing modes must not speak events gathered during a silent preview.
            self.clear()
            return
        self._pending = [cue for cue in self._pending if cue.event["type"] not in settings.muted_events]
        self._last_decision = None
        if not self._pending:
            self._clear_pending()
            if self._last_outcome and self._last_outcome["status"] == "retry_wait":
                self._last_outcome = None
        elif not self._has_priority("critical") and self._pending_since is not None:
            self._next_flush_at = self._pending_since + self.merge_seconds

    def settle_match(self) -> None:
        """Retire earlier tactical advice and invalidate replies still awaiting acknowledgement."""
        self._clear_pending()
        self._last_decision = None
        self._sending = None
        self._in_flight = ()
        if self._last_outcome and self._last_outcome["status"] == "retry_wait":
            self._last_outcome = None

    def retire_tips(self) -> None:
        """A new board or player correction supersedes unspoken advice."""
        self._in_flight = tuple(cue for cue in self._in_flight if cue.event["type"] != "tactical_tip")
        if not any(cue.event["type"] == "tactical_tip" for cue in self._pending):
            return
        self._last_decision = None
        self._pending = [cue for cue in self._pending if cue.event["type"] != "tactical_tip"]
        if not self._pending:
            self._clear_pending()
        else:
            self._pending_since = self._pending[0].offered_at
            if not self._has_priority("critical"):
                self._next_flush_at = self._pending_since + self.merge_seconds
        if not any(cue.retries for cue in self._pending):
            self._retry_at = None
            if self._last_outcome and self._last_outcome["status"] == "retry_wait":
                self._last_outcome = None

    def offer(self, events: list[dict], now: float, match_generation: int) -> None:
        if not events:
            return
        if self._sending and self._sending.match_generation != match_generation:
            self.clear()
        if self._pending and self._pending_generation != match_generation:
            self._clear_pending()
        self._seen = {
            key: timestamp
            for key, timestamp in self._seen.items()
            if now - timestamp < self.dedup_seconds
        }

        accepted: list[dict] = []
        for event in events:
            if not isinstance(event, dict):
                continue
            priority = narration_priority(event)
            if priority == "environment":
                self._ignored_environment += 1
                continue
            if event.get("type") in self.settings.muted_events:
                continue
            fingerprint = self._fingerprint(event, match_generation)
            timestamp = self._seen.get(fingerprint)
            if timestamp is not None and now - timestamp < self.dedup_seconds:
                self._dropped_duplicates += 1
                continue
            self._seen[fingerprint] = now
            accepted.append(event)

        if not accepted:
            return
        self._pending_generation = match_generation
        self._last_decision = None
        self._pending.extend(PendingCue(dict(event), now) for event in accepted)
        self._pending_since = self._pending_since if self._pending_since is not None else now
        if self._has_priority("critical"):
            self._next_flush_at = now
        elif self._next_flush_at is None:
            self._next_flush_at = self._pending_since + self.merge_seconds

    def _discard_expired(self, now: float) -> None:
        if not any(cue.expired(now) for cue in self._pending):
            return
        self._pending = [cue for cue in self._pending if not cue.expired(now)]
        if not any(cue.retries for cue in self._pending):
            self._retry_at = None
            if self._last_outcome and self._last_outcome["status"] == "retry_wait":
                self._last_outcome = {**self._last_outcome, "status": "failed", "at": now}
        if not self._pending:
            self._clear_pending()
            return
        self._pending_since = self._pending[0].offered_at
        self._next_flush_at = now if self._has_priority("critical") else self._pending_since + self.merge_seconds

    def _events(self) -> tuple[dict, ...]:
        # Merge at delivery so a fresh cue cannot extend the lifetime of an older one.
        return tuple(coalesce_event_cues([cue.event for cue in self._pending]))

    def tick(
        self,
        now: float,
        *,
        user_busy: bool,
        mode: str,
        match_needs_confirmation: bool,
        match_generation: int,
    ) -> NarrationDecision:
        if self._sending:
            if self._sending.match_generation == match_generation:
                return self._decision("blocked", None, (), "submitting", now, match_generation)
            self.clear()
        if self._pending and self._pending_generation != match_generation:
            self._clear_pending()
            return self._decision("blocked", None, (), "match_generation_changed", now, match_generation)
        self._discard_expired(now)
        if not self._pending:
            return self._decision("idle", None, (), "empty", now, match_generation)
        events = self._events()
        if mode != "watching":
            return self._decision("blocked", self._priority(), events, "watching_disabled", now, match_generation)
        if match_needs_confirmation:
            return self._decision("blocked", self._priority(), events, "match_confirmation", now, match_generation)
        if user_busy:
            if not self._deferred_for_batch:
                self._deferred_count += 1
                self._deferred_for_batch = True
            return self._decision("deferred", self._priority(), events, "player_or_voice_busy", now, match_generation)
        if self._retry_at is not None and now < self._retry_at:
            return self._decision("deferred", self._priority(), events, "retry_wait", now, match_generation)
        if self._next_flush_at is not None and now >= self._next_flush_at:
            return self._decision("ready", self._priority(), events, "flush_due", now, match_generation)
        return self._decision("deferred", self._priority(), events, "merge_window", now, match_generation)

    def begin_submission(self, decision: NarrationDecision) -> bool:
        """Detach this batch so events arriving during the host call stay pending."""
        if self._sending or decision.action != "ready" or decision is not self._last_decision:
            return False
        self._sending = decision
        self._in_flight = tuple(self._pending)
        self._clear_pending()
        return True

    def mark_submitted(self, decision: NarrationDecision, submitted: bool, now: float) -> None:
        if decision is not self._sending and not self.begin_submission(decision):
            return
        self._sending = None
        attempted, self._in_flight = self._in_flight, ()
        self._last_submission = {
            "token": decision.token,
            "submitted": submitted,
            "count": len(decision.events),
            "priority": decision.priority,
            "at": now,
        }
        if submitted:
            self._record_outcome(decision, "submitted", now)
            self._last_submitted_at = now
            return
        self._submission_failures += 1
        retry = [
            PendingCue(cue.event, cue.offered_at, cue.retries + 1)
            for cue in attempted
            if cue.event["type"] not in self.settings.muted_events
            and cue.retries < MAX_RETRIES and not cue.expired(now)
        ]
        if not retry:
            self._record_outcome(decision, "failed", now)
            return
        self._record_outcome(decision, "retry_wait", now)
        self._pending = [*retry, *self._pending]
        self._pending_generation = decision.match_generation
        self._pending_since = retry[0].offered_at
        self._next_flush_at = now
        self._retry_at = now + self.retry_seconds
        self._deferred_for_batch = False

    def mark_previewed(self, decision: NarrationDecision, now: float) -> None:
        if not self.settings.preview or decision.action != "ready" or decision is not self._last_decision:
            return
        self._record_outcome(decision, "previewed", now)
        self._clear_pending()

    def _record_outcome(self, decision: NarrationDecision, status: str, now: float) -> None:
        self._last_outcome = {
            "status": status,
            "types": [event["type"] for event in decision.events],
            "count": len(decision.events),
            "at": now,
            "summaries": [event["summary"] for event in decision.events],
        }
        self._last_decision = None

    def delivery_status(self, event_type: str) -> str | None:
        """Report only the batch containing this event, never another event's receipt."""
        if self._sending and any(event["type"] == event_type for event in self._sending.events):
            return "pending"
        for cue in self._pending:
            if cue.event["type"] == event_type:
                return "retry_wait" if cue.retries else "pending"
        if self._last_outcome and event_type in self._last_outcome["types"]:
            return self._last_outcome["status"]
        return None

    def view(self, now: float | None = None) -> dict:
        next_flush_at = self._retry_at if self._retry_at is not None else self._next_flush_at
        return {
            "settings": self.settings.view(),
            "event_types": list(NARRATION_EVENT_TYPES),
            "pending_count": len(self._events()),
            "pending_priority": self._priority(),
            "deferred_count": self._deferred_count,
            "dropped_duplicates": self._dropped_duplicates,
            "ignored_environment": self._ignored_environment,
            "submission_failures": self._submission_failures,
            "last_decision": self._last_decision.view() if self._last_decision else None,
            "last_submitted_at": self._last_submitted_at,
            "last_submission": self._last_submission,
            "last_outcome": self._last_outcome,
            "next_flush_at": next_flush_at,
            "next_flush_in_seconds": (
                None
                if now is None or next_flush_at is None
                else max(0, round(next_flush_at - now, 1))
            ),
        }

    @staticmethod
    def _fingerprint(event: dict, match_generation: int) -> str:
        return "|".join(
            (
                str(match_generation),
                str(event.get("type") or ""),
                str(event.get("coalesce_key") or ""),
                str(event.get("summary") or ""),
            )
        )

    def _has_priority(self, priority: str) -> bool:
        return any(narration_priority(cue.event) == priority for cue in self._pending)

    def _priority(self) -> str | None:
        if not self._pending:
            return None
        return "critical" if self._has_priority("critical") else "normal"

    def _decision(
        self,
        action: str,
        priority: str | None,
        events: tuple[dict, ...],
        reason: str,
        now: float,
        match_generation: int,
    ) -> NarrationDecision:
        self._token += 1
        decision = NarrationDecision(self._token, action, priority, events, reason, match_generation, now)
        self._last_decision = decision
        return decision
