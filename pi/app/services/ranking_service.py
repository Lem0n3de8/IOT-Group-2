"""Use case UC1: rank the free rooms for one user (docs/architecture.md section 3.2, sequence diagram 03)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from app.domain.criteria import Criterion, profile_problem
from app.domain.models import CalendarEvent, Facility, Profile, Quantity, Room
from app.repositories.base import RoomRepository
from app.scoring.aggregate import aggregate
from app.scoring.ahp import matrix_from_pairs, priority_vector
from app.scoring.compliance import compliance
from app.scoring.slots import first_free_slot
from app.services.criteria_service import CriteriaService
from app.services.monitoring_service import MonitoringService

DEFAULT_WINDOW = timedelta(hours=48)  # FR8: the next two days
CLOCK_TOLERANCE = timedelta(minutes=1)  # a client asking for "from now" arrives slightly in the past
MIN_COVERAGE = 0.5  # below this share of the total weight a room cannot compete with measured rooms
FILTERS = ("alert", "facility", "seats", "accessible", "calendar")


class RankingError(ValueError):
    """The request cannot be ranked. The message is meant for the caller."""


@dataclass(frozen=True)
class RankingRequest:
    start: datetime | None = None  # None: now
    end: datetime | None = None  # None: start + 48 h
    slot_minutes: int = 60
    facilities: tuple[Facility, ...] = ()  # required type and minimum quantity
    min_seats: int | None = None
    accessible: bool = False
    comparisons: tuple[tuple[str, str, float], ...] = ()  # Saaty: (a, b, how many times more important a is)
    profiles: tuple[tuple[Quantity, Profile], ...] = ()  # overrides for this request only


@dataclass(frozen=True)
class Condition:
    """The value one criterion of a room is expected to have during a slot (decision #64)."""

    value: float
    stale: bool


@dataclass(frozen=True)
class Contribution:
    criterion: Quantity
    value: float
    unit: str
    compliance: float
    weight: float  # share within the criteria this room has data for
    stale: bool


@dataclass(frozen=True)
class RoomScore:
    room: Room
    score: float
    free_slot: tuple[datetime, datetime]
    contributions: tuple[Contribution, ...]
    missing: tuple[Quantity, ...]  # criteria without any reading in this room
    covered: bool  # data for at least MIN_COVERAGE of the total weight
    rank: int = 0

    @property
    def stale(self) -> bool:
        return any(c.stale for c in self.contributions)


@dataclass(frozen=True)
class ExcludedRoom:
    room: Room
    reasons: tuple[str, ...]  # every filter the room failed, in the order of FILTERS


@dataclass(frozen=True)
class Ranking:
    generated_at: datetime
    weights: dict[str, float]
    consistency_ratio: float  # above 0.1 the comparisons contradict each other too much
    rooms: tuple[RoomScore, ...]
    empty_reason: str | None
    excluded: tuple[ExcludedRoom, ...] = ()


class RankingService:
    """Filter, score and order the rooms. No HTTP types, no SQL.

    Scoring sees ``conditions(room, slot)``, not raw readings. Today they are the current readings for every slot
    (decision #64, option 1); a history or prediction source replaces ``_conditions`` only.
    """

    def __init__(
        self,
        rooms: RoomRepository,
        monitoring: MonitoringService,
        criteria: CriteriaService,
        clock=lambda: datetime.now(UTC),
        calendar_days: int = 14,
        calendar_read: Callable[[], bool] = lambda: True,  # has the calendar source answered since start-up?
        rooms_in_alert: Callable[[], set[str]] = set,  # rooms with an active alert are never ranked (BR8)
    ) -> None:
        self._rooms, self._monitoring, self._criteria = rooms, monitoring, criteria
        self._calendar_read = calendar_read
        self._rooms_in_alert = rooms_in_alert
        self._clock, self._calendar_days = clock, calendar_days

    def check(self, request: RankingRequest) -> None:
        """Raise ``RankingError`` if ``rank`` would refuse the comparisons or profiles. For requests saved for later."""
        self._weights(self._with_overrides(self._criteria.criteria(), request.profiles), request.comparisons)

    def rank(self, request: RankingRequest) -> Ranking:
        now = self._clock()
        start, end = self._window(request, now)
        criteria = self._with_overrides(self._criteria.criteria(), request.profiles)
        weights, ratio = self._weights(criteria, request.comparisons)

        rooms = self._rooms.rooms()
        if rooms and not self._calendar_known(rooms, now):
            return Ranking(now, weights, ratio, (), "calendar_unknown")
        excluded: list[ExcludedRoom] = []
        in_alert = self._rooms_in_alert()
        scores = []
        for room in rooms:
            failed = ["alert"] if room.id in in_alert else []
            failed += self._failed_filters(room, request)
            events: list[CalendarEvent] = self._rooms.events(room.id, start, end)
            slot = first_free_slot(events, start, end, timedelta(minutes=request.slot_minutes))
            if slot is None:
                failed.append("calendar")
            if failed:
                excluded.append(ExcludedRoom(room, tuple(failed)))
            else:
                scores.append(self._score(room, slot, criteria, weights))

        reason = None
        if not scores:
            removed = Counter(why for x in excluded for why in x.reasons)
            reason = max(FILTERS, key=lambda f: removed[f]) if rooms else "no_rooms"
        return Ranking(
            now, weights, ratio, self._order(scores), reason, tuple(sorted(excluded, key=lambda x: x.room.id))
        )

    def _calendar_known(self, rooms: list[Room], now: datetime) -> bool:
        """Without a single booking ever read, an empty calendar means "unknown", not "free"."""
        if self._calendar_read():
            return True
        week, ahead = timedelta(days=7), timedelta(days=self._calendar_days)
        return any(self._rooms.events(room.id, now - week, now + ahead) for room in rooms)

    def _window(self, request: RankingRequest, now: datetime) -> tuple[datetime, datetime]:
        horizon = now + timedelta(days=self._calendar_days)  # beyond it every room would look free
        start = request.start or now
        too_far = RankingError(f"the calendar is only known {self._calendar_days} days ahead")
        if start >= horizon:  # checked first: adding to a far-future start could overflow
            raise too_far
        end = request.end or min(start + DEFAULT_WINDOW, horizon)
        if end > horizon:
            raise too_far
        if end <= start:
            raise RankingError("'to' must be after 'from'")
        if end <= now:
            raise RankingError("the time window is in the past")
        if end - start < timedelta(minutes=request.slot_minutes):
            raise RankingError("the time window is shorter than the slot")
        if now - start > CLOCK_TOLERANCE:
            start = now
        return start, end

    @staticmethod
    def _with_overrides(criteria: list[Criterion], overrides: tuple[tuple[Quantity, Profile], ...]) -> list[Criterion]:
        by_name = {c.name: c for c in criteria}
        seen: set[Quantity] = set()
        for name, profile in overrides:
            if name not in by_name:
                raise RankingError(f"{name.value} is not a criterion")
            if name in seen:
                raise RankingError(f"the profile of {name.value} is given twice")
            if problem := profile_problem(profile):
                raise RankingError(f"{name.value}: {problem}")
            seen.add(name)
            by_name[name] = replace(by_name[name], profile=profile)
        return list(by_name.values())

    @staticmethod
    def _weights(criteria: list[Criterion], comparisons) -> tuple[dict[str, float], float]:
        names = [c.name.value for c in criteria]
        try:
            vector, ratio = priority_vector(matrix_from_pairs(names, list(comparisons)))
        except ValueError as exc:
            raise RankingError(str(exc)) from exc
        return dict(zip(names, vector, strict=True)), ratio

    def _failed_filters(self, room: Room, request: RankingRequest) -> list[str]:
        failed = []
        if request.facilities:
            have: Counter[str] = Counter()
            for facility in self._rooms.facilities(room.id):
                have[facility.type.casefold()] += facility.quantity
            if any(have[need.type.casefold()] < need.quantity for need in request.facilities):
                failed.append("facility")
        if request.min_seats is not None and room.capacity < request.min_seats:
            failed.append("seats")
        if request.accessible and not room.accessible:
            failed.append("accessible")
        return failed

    def _conditions(self, room_id: str, slot: tuple[datetime, datetime]) -> dict[Quantity, Condition]:
        """Expected values of this room during ``slot``. The current readings stand in for any slot for now."""
        return {x.reading.quantity: Condition(x.reading.value, x.stale) for x in self._monitoring.latest(room_id)}

    def _score(
        self, room: Room, slot: tuple[datetime, datetime], criteria: list[Criterion], weights: dict[str, float]
    ) -> RoomScore:
        conditions = self._conditions(room.id, slot)
        present = [c for c in criteria if c.name in conditions]
        values = {
            c.name.value: compliance(conditions[c.name].value, c.profile, conditions[c.name].stale) for c in present
        }
        score, parts = aggregate(values, weights)
        contributions = tuple(
            Contribution(c.name, conditions[c.name].value, c.unit, p.compliance, p.weight, conditions[c.name].stale)
            for c, p in zip(present, parts, strict=True)
        )
        coverage = sum(weights[c.name.value] for c in present)
        return RoomScore(
            room,
            min(max(score, 0.0), 1.0),  # rounding must not push a score outside the documented range
            slot,
            contributions,
            tuple(c.name for c in criteria if c.name not in conditions),
            coverage >= MIN_COVERAGE - 1e-9,
        )

    @staticmethod
    def _order(scores: list[RoomScore]) -> tuple[RoomScore, ...]:
        """Best first; poorly measured rooms last. Equal scores share a rank (1, 1, 3) and sort by room id."""

        def value(s: RoomScore) -> tuple[bool, float]:
            return (not s.covered, -round(s.score, 6))

        ordered = sorted(scores, key=lambda s: (value(s), s.room.id))
        ranked: list[RoomScore] = []
        for position, score in enumerate(ordered, start=1):
            tie = ranked and value(ranked[-1]) == value(score)
            ranked.append(replace(score, rank=ranked[-1].rank if tie else position))
        return tuple(ranked)
