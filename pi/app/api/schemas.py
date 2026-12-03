from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.domain.criteria import Criterion
from app.domain.models import UNITS, CalendarEvent, Facility, Quantity, Reading, Room


def _as_utc(value: datetime) -> datetime:
    """The API speaks UTC (NFR14). A timestamp without offset is read as UTC, one with an offset is converted."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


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
