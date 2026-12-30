from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.models import CalendarEvent, Facility, Quantity, Reading, Room, SensorGap, SensorSeen, User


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


class RoomRepository(Protocol):
    def rooms(self) -> list[Room]: ...

    def room(self, room_id: str) -> Room | None: ...

    def facilities(self, room_id: str) -> list[Facility]: ...

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]: ...

    def replace_rooms(self, rooms: list[Room], facilities: dict[str, list[Facility]]) -> None:
        """Upsert from the facilities sync (F2)."""

    def replace_events(self, events: list[CalendarEvent], start: datetime, end: datetime) -> None:
        """Upsert from the calendar sync (F3) for the synced window."""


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
