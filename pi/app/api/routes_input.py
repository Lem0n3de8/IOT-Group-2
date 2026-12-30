"""API 1: input data (tag ``API 1 - Input data``). Routes marked admin follow decision #7."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Container, container, require_admin, require_login, require_user
from app.api.errors import ApiError
from app.api.schemas import (
    CalendarEventOut,
    FacilityOut,
    LatestReadingOut,
    ReadingSeriesOut,
    RoomOut,
    SensorGapOut,
    SensorStatusOut,
    UtcDatetime,
)
from app.domain.models import UNITS, Quantity

router = APIRouter(prefix="/api/v1", tags=["API 1 - Input data"])
MAX_WINDOW = timedelta(days=366)
RAW_WINDOW = timedelta(hours=24)


@router.get("/rooms", response_model=list[RoomOut], dependencies=[Depends(require_user)])
def list_rooms(c: Container = Depends(container)):
    return [RoomOut.of(r) for r in c.catalog.rooms()]


@router.get("/rooms/{roomId}/facilities", response_model=list[FacilityOut], dependencies=[Depends(require_user)])
def get_facilities(roomId: str, c: Container = Depends(container)):
    return [FacilityOut.of(f) for f in c.catalog.facilities(roomId)]


@router.get("/rooms/{roomId}/events", response_model=list[CalendarEventOut], dependencies=[Depends(require_user)])
def get_events(
    roomId: str,
    start: Annotated[UtcDatetime, Query(alias="from")],
    end: Annotated[UtcDatetime, Query(alias="to")],
    c: Container = Depends(container),
):
    _check_window(start, end)
    return [CalendarEventOut.of(e) for e in c.catalog.events(roomId, start, end)]


@router.get(
    "/rooms/{roomId}/readings/latest", response_model=list[LatestReadingOut], dependencies=[Depends(require_user)]
)
def get_latest_readings(roomId: str, c: Container = Depends(container)):
    c.catalog.require_room(roomId)
    return [
        LatestReadingOut(
            quantity=x.reading.quantity,
            unit=UNITS[x.reading.quantity],
            value=x.reading.value,
            timestamp=x.reading.timestamp,
            stale=x.stale,
        )
        for x in c.monitoring.latest(roomId)
    ]


@router.get("/rooms/{roomId}/readings", response_model=list[ReadingSeriesOut], dependencies=[Depends(require_login)])
def get_readings(
    roomId: str,
    start: Annotated[UtcDatetime, Query(alias="from")],
    end: Annotated[UtcDatetime, Query(alias="to")],
    quantity: Quantity | None = None,
    bucketMinutes: int | None = Query(None, ge=1, le=1440),
    c: Container = Depends(container),
):
    c.catalog.require_room(roomId)
    _check_window(start, end)
    if bucketMinutes is None and end - start > RAW_WINDOW:
        raise ApiError(400, "window_too_long", "raw readings are limited to 24 hours; pass bucketMinutes")
    rows = (
        c.monitoring.bucketed(roomId, quantity, start, end, bucketMinutes)
        if bucketMinutes
        else c.monitoring.history(roomId, quantity, start, end)
    )
    return ReadingSeriesOut.group(roomId, rows)


@router.get("/rooms/{roomId}/gaps", response_model=list[SensorGapOut], dependencies=[Depends(require_login)])
def get_sensor_gaps(
    roomId: str,
    start: Annotated[UtcDatetime, Query(alias="from")],
    end: Annotated[UtcDatetime, Query(alias="to")],
    c: Container = Depends(container),
):
    c.catalog.require_room(roomId)
    _check_window(start, end)
    return [
        SensorGapOut(roomId=g.room_id, quantity=g.quantity, from_=g.start, to=g.end)
        for g in c.gaps.gaps(roomId, start, end)
    ]


@router.get("/sensors/status", response_model=list[SensorStatusOut], dependencies=[Depends(require_admin)])
def get_sensor_status(c: Container = Depends(container)):
    return [
        SensorStatusOut(roomId=s.room_id, quantity=s.quantity, lastSeenAt=s.last_seen, stale=s.stale)
        for s in c.gaps.status()
    ]


def _check_window(start, end) -> None:
    if end <= start:
        raise ApiError(400, "invalid_parameter", "'to' must be after 'from'")
    if end - start > MAX_WINDOW:
        raise ApiError(400, "window_too_long", "the maximum window is 366 days")
