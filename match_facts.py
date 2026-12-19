"""Keep spoken corrections tied to one unit and the fields the player confirmed."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .board_equipment import SCREEN_INVENTORY_TTL
from .catalogue_entries import NameKey, normalize
from .match_input import WORN_FIELDS

PLAYER_PRIORITY = 35


@dataclass(frozen=True)
class Fact:
    value: str | int | bool | tuple[str | dict, ...]
    observed_at: float
    source: str


@dataclass(frozen=True)
class RosterFact(Fact):
    value: tuple[dict, ...]
    # The base clock still applies to every field that the player did not mention.
    confirmed: dict[int, dict[str, float]] = field(default_factory=dict)
    # An omitted unit carried over from a correction has no new screen timestamp.
    unseen: frozenset[int] = frozenset()

    def correct(self, index: int, member: dict, changes: dict, now: float) -> RosterFact:
        members = list(self.value)
        members[index] = member
        times = self.confirmed.get(index, {}).copy()
        for key in ("stars", "equipment", "emblems"):
            if key in changes or (key == "emblems" and changes.get("equipment_complete")):
                times[key] = now
        return replace(self, value=tuple(members), confirmed={**self.confirmed, index: times})

    def without_gear(self) -> RosterFact:
        members = tuple({k: v for k, v in member.items() if k not in WORN_FIELDS} for member in self.value)
        stars = {i: {"stars": times["stars"]} for i, times in self.confirmed.items() if "stars" in times}
        return replace(self, value=members, confirmed=stars)

    def release_wearer(self, name: str, name_key: NameKey) -> RosterFact:
        """Let the next verified frame replace only this holder's equipment."""
        confirmed = {}
        for index, member in enumerate(self.value):
            times = self.confirmed.get(index, {}).copy()
            if self.source == "player":
                for key in ("stars", "equipment", "emblems"):
                    if key in member or (key == "equipment" and member.get("equipment_complete")):
                        times.setdefault(key, self.observed_at)
            if name_key(member["name"]) == name_key(name):
                times.pop("equipment", None)
                times.pop("emblems", None)
            if times:
                confirmed[index] = times
        return replace(self, confirmed=confirmed)

    def discard_screen_gear(self) -> RosterFact:
        if self.source != "screen":
            return self
        members = []
        for index, unit in enumerate(self.value):
            times = self.confirmed.get(index, {})
            member = {key: value for key, value in unit.items() if key not in WORN_FIELDS}
            for key in WORN_FIELDS:
                clock = "equipment" if key == "equipment_complete" else key
                if clock in times and key in unit:
                    member[key] = unit[key]
            members.append(member)
        return replace(self, value=tuple(members))

    def fresh(self, now: float, lifetime: float) -> RosterFact | None:
        if self.source == "screen" and now - self.observed_at > SCREEN_INVENTORY_TTL:
            self = self.discard_screen_gear()
        if not self.confirmed and not self.unseen:
            return self if now - self.observed_at <= lifetime else None
        base_valid = now - self.observed_at <= lifetime
        members, confirmed, unseen = [], {}, set()
        for index, unit in enumerate(self.value):
            times = self.confirmed.get(index, {})
            active = {k: t for k, t in times.items() if now - t <= lifetime}
            if not active and (not base_valid or index in self.unseen):
                continue
            if index in self.unseen:
                unseen.add(len(members))
            if active:
                confirmed[len(members)] = active
            member = {key: unit[key] for key in ("name", "form") if key in unit}
            for key in ("stars", *WORN_FIELDS):
                clock = "equipment" if key == "equipment_complete" else key
                if key in unit and now - times.get(clock, self.observed_at) <= lifetime:
                    member[key] = unit[key]
            members.append(member)
        if not members and (not base_valid or self.unseen):
            return None
        return replace(self, value=tuple(members), confirmed=confirmed, unseen=frozenset(unseen))

    def observation(self, now: float, lifetime: float) -> dict:
        stamps = [t for times in self.confirmed.values() for t in times.values()]
        base_valid = now - self.observed_at <= lifetime
        oldest = min([self.observed_at, *stamps]) if base_valid else min(stamps)
        info = {"source": self.source if base_valid else "player", "age_seconds": max(0, int(now - oldest))}
        if self.source == "screen" and base_valid and self.confirmed:
            info["screen_age"] = max(0, int(now - self.observed_at))
        if self.confirmed:
            info["player_updates"] = [
                {"index": i, "ages": {k: max(0, int(now - t)) for k, t in times.items()}}
                for i, times in self.confirmed.items()
            ]
        return info

    def from_screen(self, members: tuple[dict, ...], now: float, name_key: NameKey, *,
                    partial: bool, elsewhere: set[str], limit: int, new_round: bool = False) -> RosterFact:
        """Rebind only unique identities. Indexes can change as units move or get sold."""
        result = list(members)
        confirmed = {}
        for index, times in self.confirmed.items():
            previous = self.value[index]
            recent = {key: t for key, t in times.items() if now - t < PLAYER_PRIORITY}
            if new_round:
                recent.pop("stars", None)
            if not recent:
                continue
            matches = [
                i for i, member in enumerate(members)
                if name_key(member["name"]) == name_key(previous["name"])
                and normalize(member.get("form", "")) == normalize(previous.get("form", ""))
            ]
            if not matches and partial and not new_round and len(result) < limit:
                identity = name_key(previous["name"])
                if identity in elsewhere or any(name_key(unit["name"]) == identity for unit in members):
                    continue
                matches = [len(result)]
                result.append({key: previous[key] for key in ("name", "form") if key in previous})
            if len(matches) != 1:
                continue
            target = matches[0]
            merged = result[target].copy()
            if new_round and (any(key in merged for key in WORN_FIELDS) or index in self.unseen):
                continue
            for key in ("stars", *WORN_FIELDS):
                clock = "equipment" if key == "equipment_complete" else key
                if clock in recent:
                    merged.pop(key, None)
                    if key in previous:
                        merged[key] = previous[key]
            if "emblems" in recent and "equipment" not in recent and "equipment" in merged:
                merged["equipment"] = [item for item in merged["equipment"] if not normalize(item).endswith("纹章")]
                merged.pop("equipment_complete", None)
            result[target] = merged
            confirmed[target] = recent
        unseen = frozenset(range(len(members), len(result)))
        return RosterFact(tuple(result), now, "screen", confirmed, unseen)
