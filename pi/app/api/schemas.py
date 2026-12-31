from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.domain.criteria import Criterion
from app.domain.models import (
    UNITS,
    Alert,
    Booking,
    CalendarEvent,
    Facility,
    PreferenceSet,
    Profile,
    Quantity,
    Reading,
    Room,
    User,
)
from app.services.ranking_service import Ranking, RoomScore


def _as_utc(value: datetime) -> datetime:
    """The API speaks UTC (NFR14). A timestamp without offset is read as UTC, one with an offset is converted."""
    try:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    except OverflowError as exc:  # year 1 or 9999 with an offset: a bad request, not a crash
        raise ValueError("timestamp out of range") from exc


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class RoomOut(BaseModel):
    id: str
    name: str
    capacity: int
    accessible: bool = False

    @staticmethod
    def of(r: Room) -> RoomOut:
        return RoomOut(id=r.id, name=r.name, capacity=r.capacity, accessible=r.accessible)


class FacilityOut(BaseModel):
    type: str
    quantity: int

    @staticmethod
    def of(f: Facility) -> FacilityOut:
        return FacilityOut(type=f.type, quantity=f.quantity)


class CalendarEventOut(BaseModel):
    roomId: str
    start: datetime
    end: datetime

    @staticmethod
    def of(e: CalendarEvent) -> CalendarEventOut:
        return CalendarEventOut(roomId=e.room_id, start=e.start, end=e.end)


class LatestReadingOut(BaseModel):
    quantity: Quantity
    unit: str
    value: float
    timestamp: datetime
    stale: bool


class ReadingPoint(BaseModel):
    timestamp: datetime
    value: float


class ReadingSeriesOut(BaseModel):
    roomId: str
    quantity: Quantity
    unit: str
    readings: list[ReadingPoint]

    @staticmethod
    def group(room_id: str, readings: list[Reading]) -> list[ReadingSeriesOut]:
        by: dict[Quantity, list[ReadingPoint]] = {}
        for r in readings:
            by.setdefault(r.quantity, []).append(ReadingPoint(timestamp=r.timestamp, value=r.value))
        return [ReadingSeriesOut(roomId=room_id, quantity=q, unit=UNITS[q], readings=pts) for q, pts in by.items()]


class SensorGapOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    roomId: str
    quantity: Quantity
    from_: datetime = Field(alias="from")
    to: datetime | None = None  # null while the sensor is still silent


class SensorStatusOut(BaseModel):
    roomId: str
    quantity: Quantity
    lastSeenAt: datetime | None
    stale: bool


class ProfileOut(BaseModel):
    a: float | None = None
    b: float | None = None
    c: float | None = None
    d: float | None = None


class CriterionOut(BaseModel):
    name: Quantity
    unit: str
    profile: ProfileOut
    source: str
    basis: str

    @staticmethod
    def of(c: Criterion) -> CriterionOut:
        return CriterionOut(
            name=c.name,
            unit=c.unit,
            profile=ProfileOut(a=c.profile.a, b=c.profile.b, c=c.profile.c, d=c.profile.d),
            source=c.source,
            basis=c.basis,
        )


class ContributionOut(BaseModel):
    criterion: Quantity
    value: float
    unit: str
    compliance: float
    weight: float
    stale: bool


class SlotOut(BaseModel):
    start: datetime
    end: datetime


class RoomScoreOut(BaseModel):
    rank: int
    room: RoomOut
    score: float
    stale: bool
    freeSlot: SlotOut
    contributions: list[ContributionOut]
    missing: list[Quantity]

    @staticmethod
    def of(s: RoomScore) -> RoomScoreOut:
        return RoomScoreOut(
            rank=s.rank,
            room=RoomOut.of(s.room),
            score=s.score,
            stale=s.stale,
            freeSlot=SlotOut(start=s.free_slot[0], end=s.free_slot[1]),
            contributions=[ContributionOut(**vars(c)) for c in s.contributions],
            missing=list(s.missing),
        )


class ExcludedRoomOut(BaseModel):
    room: RoomOut
    reasons: list[Literal["alert", "facility", "seats", "accessible", "calendar"]]


class RankingOut(BaseModel):
    generatedAt: datetime
    weights: dict[str, float]
    consistencyRatio: float
    rooms: list[RoomScoreOut]
    emptyReason: str | None
    excluded: list[ExcludedRoomOut]

    @staticmethod
    def of(r: Ranking) -> RankingOut:
        return RankingOut(
            generatedAt=r.generated_at,
            weights=r.weights,
            consistencyRatio=r.consistency_ratio,
            rooms=[RoomScoreOut.of(s) for s in r.rooms],
            emptyReason=r.empty_reason,
            excluded=[ExcludedRoomOut(room=RoomOut.of(x.room), reasons=list(x.reasons)) for x in r.excluded],
        )


class AlertOut(BaseModel):
    id: int
    roomId: str
    source: Literal["node", "reading"]
    type: str
    state: Literal["active", "acknowledged", "closed"]
    startedAt: datetime
    acknowledgedAt: datetime | None
    endedAt: datetime | None
    closedByAdmin: bool

    @staticmethod
    def of(a: Alert) -> AlertOut:
        return AlertOut(
            id=a.id,
            roomId=a.room_id,
            source=a.source,
            type=a.type,
            state="closed" if a.ended_at else "acknowledged" if a.acknowledged_at else "active",
            startedAt=a.started_at,
            acknowledgedAt=a.acknowledged_at,
            endedAt=a.ended_at,
            closedByAdmin=a.closed_by_admin,
        )


class BookingIn(BaseModel):
    start: UtcDatetime
    end: UtcDatetime


class BookingOut(BaseModel):
    """Without the account: an administrator sees that a room is booked, not by whom (NFR5)."""

    id: str
    roomId: str
    start: datetime
    end: datetime
    mine: bool

    @staticmethod
    def of(b: Booking, account: str) -> BookingOut:
        return BookingOut(id=b.event_id, roomId=b.room_id, start=b.start, end=b.end, mine=b.account == account)


Finite = Annotated[float, Field(allow_inf_nan=False)]


class FacilityNeed(BaseModel):
    type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    minQuantity: int = Field(1, ge=1, le=10_000)


class ComparisonIO(BaseModel):
    criterionA: Quantity
    criterionB: Quantity
    value: Finite


class ProfileOverride(BaseModel):
    criterion: Quantity
    a: Finite | None = None
    b: Finite | None = None
    c: Finite | None = None
    d: Finite | None = None


class PreferenceSetIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    isDefault: bool = False
    facilities: list[FacilityNeed] = Field([], max_length=20)
    minSeats: int | None = Field(None, ge=1, le=10_000)
    accessible: bool = False
    slotMinutes: int = Field(60, ge=15, le=480)
    comparisons: list[ComparisonIO] = Field([], max_length=50)
    profiles: list[ProfileOverride] = Field([], max_length=10)

    def to_domain(self) -> PreferenceSet:
        return PreferenceSet(
            name=self.name,
            is_default=self.isDefault,
            facilities=tuple(Facility(f.type, f.minQuantity) for f in self.facilities),
            min_seats=self.minSeats,
            accessible=self.accessible,
            slot_minutes=self.slotMinutes,
            comparisons=tuple((x.criterionA.value, x.criterionB.value, x.value) for x in self.comparisons),
            profiles=tuple((p.criterion, Profile(p.a, p.b, p.c, p.d)) for p in self.profiles),
        )


class PreferenceSetOut(PreferenceSetIn):
    id: int

    @staticmethod
    def of(s: PreferenceSet) -> PreferenceSetOut:
        return PreferenceSetOut(
            id=s.id,
            name=s.name,
            isDefault=s.is_default,
            facilities=[FacilityNeed(type=f.type, minQuantity=f.quantity) for f in s.facilities],
            minSeats=s.min_seats,
            accessible=s.accessible,
            slotMinutes=s.slot_minutes,
            comparisons=[ComparisonIO(criterionA=a, criterionB=b, value=v) for a, b, v in s.comparisons],
            profiles=[ProfileOverride(criterion=q, a=p.a, b=p.b, c=p.c, d=p.d) for q, p in s.profiles],
        )


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)  # bounded: every login costs one Argon2 check


class PasswordIn(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=1024)
    newPassword: str = Field(min_length=1, max_length=1024)


class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)
    role: Literal["user", "admin"] = "user"


class UserOut(BaseModel):
    username: str
    role: Literal["user", "admin"]
    createdAt: datetime

    @staticmethod
    def of(user: User) -> UserOut:
        return UserOut(username=user.username, role=user.role, createdAt=user.created_at)


class LoginOut(BaseModel):
    token: str
    expiresAt: datetime
    role: Literal["user", "admin"]
