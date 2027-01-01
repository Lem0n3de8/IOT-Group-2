"""Use case UC10: book a free slot (#94, decision D25, business rules BR6 to BR8)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.domain.models import Booking, CalendarUnavailable
from app.ports.sources import BookingCalendar
from app.repositories.base import BookingRepository, RoomRepository
from app.services.catalog_service import RoomNotFound

log = logging.getLogger(__name__)
MIN_LENGTH = timedelta(minutes=15)
MAX_LENGTH = timedelta(hours=4)
MAX_BOOKINGS = 5  # per account, not yet over
START_TOLERANCE = timedelta(minutes=15)  # the ranking offers slots from "now", and people take a moment to decide
KEEP = timedelta(days=30)  # NFR5


class BookingUnavailable(Exception):
    """No calendar to write to is configured."""


class InvalidBooking(ValueError):
    """The time breaks a rule. The message is meant for the caller."""


class RoomInAlert(Exception):
    """A danger is reported in the room (BR8)."""


class TooManyBookings(Exception):
    def __init__(self) -> None:
        super().__init__(f"an account can have at most {MAX_BOOKINGS} bookings that are not over")


class BookingNotFound(Exception):
    """No such booking, or it belongs to someone else. The caller cannot tell which."""


class BookingService:
    def __init__(
        self,
        bookings: BookingRepository,
        rooms: RoomRepository,
        calendar: BookingCalendar | None,
        rooms_in_alert: Callable[[], set[str]] = set,
        refresh: Callable[[], None] = lambda: None,  # read the calendar again, so the next ranking knows
        calendar_days: int = 14,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._bookings, self._rooms, self._calendar = bookings, rooms, calendar
        self._rooms_in_alert, self._refresh = rooms_in_alert, refresh
        self._horizon, self._clock = timedelta(days=calendar_days), clock
        self._lock = threading.Lock()  # count and book in one step; the service runs with one worker

    def book(self, account: str, room_id: str, start: datetime, end: datetime) -> Booking:
        """The calendar has the last word on whether the room is free (BR7)."""
        if self._calendar is None:
            raise BookingUnavailable
        if self._rooms.room(room_id) is None:
            raise RoomNotFound(room_id)
        length = end - start
        start = start.replace(second=0, microsecond=0)  # a slot of the ranking may start at any second
        end = start + length
        now = self._clock()
        self._check_time(start, end, now)
        with self._lock:
            if room_id in self._rooms_in_alert():
                raise RoomInAlert
            if len(self._bookings.ending_after(now, account)) >= MAX_BOOKINGS:
                raise TooManyBookings
            booking = Booking(self._calendar.book(room_id, start, end), room_id, account, start, end, now)
            try:
                self._bookings.add(booking)
            except Exception:
                self._cancel_event(booking)  # an event nobody could cancel must not block the room
                raise
        self._refresh()
        log.info("room %s booked", room_id)  # never the account (NFR15)
        return booking

    def _check_time(self, start: datetime, end: datetime, now: datetime) -> None:
        if end - start < MIN_LENGTH or end - start > MAX_LENGTH:
            raise InvalidBooking("a booking lasts between 15 minutes and 4 hours")
        if start < now - START_TOLERANCE or end <= now:
            raise InvalidBooking("the time is in the past")
        if end > now + self._horizon:
            raise InvalidBooking(f"bookings are possible {self._horizon.days} days ahead")

    def _cancel_event(self, booking: Booking) -> bool:
        try:
            if self._calendar is None:
                return False
            self._calendar.cancel(booking.room_id, booking.event_id)
            return True
        except CalendarUnavailable:
            log.warning("an event of room %s could not be removed from the calendar", booking.room_id)
            return False

    def bookings(self, account: str | None) -> list[Booking]:
        """Bookings that are not over, of one account or (None) of all."""
        return self._bookings.ending_after(self._clock(), account)

    def cancel(self, event_id: str, account: str, is_admin: bool = False) -> None:
        """The owner or an administrator cancels a booking that is not over."""
        if self._calendar is None:
            raise BookingUnavailable
        booking = self._bookings.get(event_id)
        if booking is None or booking.end <= self._clock() or not (is_admin or booking.account == account):
            raise BookingNotFound
        self._calendar.cancel(booking.room_id, booking.event_id)
        self._bookings.remove(event_id)
        self._refresh()
        log.info("booking of room %s cancelled", booking.room_id)

    def forget(self, account: str) -> None:
        """The account was deleted: free its rooms, and forget who made what is left."""
        with self._lock:
            ahead = self._bookings.ending_after(self._clock(), account)
            for booking in ahead:
                if self._cancel_event(booking):
                    self._bookings.remove(booking.event_id)
            self._bookings.disown(account)
        if ahead:
            self._refresh()

    def purge(self) -> int:
        """Who booked what is deleted 30 days after the event."""
        return self._bookings.purge(self._clock() - KEEP)
