from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.models import (
    Alert,
    Booking,
    CalendarEvent,
    Facility,
    PreferenceSet,
    Quantity,
    Reading,
    Room,
    SensorGap,
    SensorSeen,
    User,
)


class ReadingRepository(Protocol):
    def add(self, reading: Reading) -> None:
        """Persist one reading. Must be durable before returning: the Pi acknowledges after this."""

    def latest(self, room_id: str) -> dict[Quantity, Reading]: ...

    def between(self, room_id: str, quantity: Quantity | None, start: datetime, end: datetime) -> list[Reading]: ...

    def last_seen(self) -> list[SensorSeen]:
        """The newest reading time of every sensor that has ever reported."""

    def compact(self, before: datetime) -> int:
        """Reduce readings older than ``before`` (a whole hour) to hourly minimum, mean and maximum, keeping the
        newest reading of every sensor. ``between`` then returns the hourly mean, stamped with the start of the
        hour. Returns the number of readings removed. All or nothing."""


class GapRepository(Protocol):
    def open_gap(self, room_id: str, quantity: Quantity, start: datetime) -> bool:
        """Open a gap unless one is already open for this sensor. True if one was opened."""

    def close_gap(self, room_id: str, quantity: Quantity, end: datetime) -> bool:
        """Close the open gap of this sensor at ``end``. True if there was one."""

    def add_closed(self, room_id: str, quantity: Quantity, start: datetime, end: datetime) -> None:
        """Record a gap that was only noticed afterwards (for example while the Pi itself was down)."""

    def gaps(self, room_id: str, start: datetime, end: datetime) -> list[SensorGap]:
        """Gaps overlapping the window, oldest first. An open gap has ``end`` None."""


class AlertRepository(Protocol):
    def open(self, room_id: str, source: str, alert_type: str, at: datetime) -> bool:
        """Start an alert unless this cause already has an active one. True if one was started."""

    def end(self, alert_id: int, at: datetime, by_admin: bool = False) -> bool:
        """True if the alert was active."""

    def acknowledge(self, alert_id: int, at: datetime) -> None: ...

    def get(self, alert_id: int) -> Alert | None: ...

    def active(self, room_id: str | None = None) -> list[Alert]:
        """Active alerts of one room or of all, oldest first."""

    def between(self, start: datetime, end: datetime) -> list[Alert]:
        """Alerts overlapping the window, newest first."""


class RoomRepository(Protocol):
    def rooms(self) -> list[Room]: ...

    def room(self, room_id: str) -> Room | None: ...

    def facilities(self, room_id: str) -> list[Facility]: ...

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]: ...

    def replace_rooms(self, rooms: list[Room], facilities: dict[str, list[Facility]]) -> None:
        """Upsert from the facilities sync (F2)."""

    def replace_events(self, events: list[CalendarEvent], start: datetime, end: datetime) -> None:
        """Upsert from the calendar sync (F3) for the synced window."""


class BookingRepository(Protocol):
    def add(self, booking: Booking) -> None: ...

    def get(self, event_id: str) -> Booking | None: ...

    def ending_after(self, moment: datetime, account: str | None = None) -> list[Booking]:
        """Bookings that end after ``moment``, of one account or of all, earliest first."""

    def remove(self, event_id: str) -> None: ...

    def disown(self, account: str) -> None:
        """Forget who made the bookings of this account."""

    def purge(self, before: datetime) -> int:
        """Delete the bookings that ended before ``before``. Returns their number."""


class PreferenceRepository(Protocol):
    """Every call names the owner, so one account can never reach the sets of another."""

    def sets(self, owner: str) -> list[PreferenceSet]:
        """Ordered by name."""

    def add(self, owner: str, new: PreferenceSet) -> PreferenceSet:
        """Store a set and return it with its id. If it is the default, no other set of the owner stays the default."""

    def replace(self, owner: str, changed: PreferenceSet) -> bool:
        """Overwrite the set with this id, with the same rule for the default. True if the owner has it."""

    def remove(self, owner: str, set_id: int) -> bool:
        """True if the owner had it."""

    def remove_all(self, owner: str) -> None: ...


class UserRepository(Protocol):
    def get(self, username: str) -> User | None: ...

    def add(self, user: User) -> bool:
        """Store the user. False, and nothing stored, if the username is taken (compared without case)."""

    def users(self) -> list[User]:
        """All users, ordered by username."""

    def set_password(self, username: str, password_hash: str) -> bool:
        """True if the user existed."""

    def remove(self, username: str) -> bool:
        """True if the user existed."""
