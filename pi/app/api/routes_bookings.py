"""Booking a free slot (#94, UC10, decision D25)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.deps import Container, container, current_user
from app.api.errors import ApiError
from app.api.schemas import BookingIn, BookingOut
from app.domain.models import CalendarUnavailable, SlotTaken
from app.services.auth_service import Identity
from app.services.booking_service import (
    BookingNotFound,
    BookingUnavailable,
    InvalidBooking,
    RoomInAlert,
    TooManyBookings,
)

router = APIRouter(prefix="/api/v1", tags=["Bookings"])


@contextmanager
def _as_answers():
    try:
        yield
    except InvalidBooking as exc:
        raise ApiError(400, "invalid_parameter", str(exc)) from exc
    except BookingNotFound as exc:
        raise ApiError(404, "not_found", "no such booking") from exc
    except RoomInAlert as exc:
        raise ApiError(409, "room_alert", "a danger is reported in this room") from exc
    except TooManyBookings as exc:
        raise ApiError(409, "limit_reached", str(exc)) from exc
    except SlotTaken as exc:
        raise ApiError(409, "slot_taken", "the room is already booked during this time") from exc
    except CalendarUnavailable as exc:
        raise ApiError(503, "calendar_unavailable", "the calendar does not answer, nothing was changed") from exc
    except BookingUnavailable as exc:
        raise ApiError(501, "booking_unavailable", "booking is not configured on this Pi") from exc


@router.post("/rooms/{roomId}/bookings", response_model=BookingOut, status_code=201)
def book_room(roomId: str, body: BookingIn, who: Identity = Depends(current_user), c: Container = Depends(container)):
    with _as_answers():
        return BookingOut.of(c.bookings.book(who.account, roomId, body.start, body.end), who.account)


@router.get("/bookings", response_model=list[BookingOut])
def list_bookings(
    everyone: Annotated[bool, Query(alias="all")] = False,
    who: Identity = Depends(current_user),
    c: Container = Depends(container),
):
    if everyone and not who.is_admin:
        raise ApiError(403, "forbidden", "only an administrator may list the bookings of everyone")
    return [BookingOut.of(b, who.account) for b in c.bookings.bookings(None if everyone else who.account)]


@router.delete("/bookings/{bookingId}", status_code=204)
def cancel_booking(
    bookingId: Annotated[str, Path(min_length=1, max_length=128)],
    who: Identity = Depends(current_user),
    c: Container = Depends(container),
):
    with _as_answers():
        c.bookings.cancel(bookingId, who.account, who.is_admin)
    return Response(status_code=204)
