from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.models import CalendarEvent, Facility, Quantity, Reading, Room


class ReadingRepository(Protocol):
    def add(self, reading: Reading) -> None:
        """Persist one reading. Must be durable before returning: the Pi acknowledges after this."""

    def latest(self, room_id: str) -> dict[Quantity, Reading]: ...

    def between(self, room_id: str, quantity: Quantity | None, start: datetime, end: datetime) -> list[Reading]: ...


class RoomRepository(Protocol):
    def rooms(self) -> list[Room]: ...

    def room(self, room_id: str) -> Room | None: ...

    def facilities(self, room_id: str) -> list[Facility]: ...

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]: ...

    def replace_rooms(self, rooms: list[Room], facilities: dict[str, list[Facility]]) -> None:
        """Upsert from the facilities sync (F2)."""

    def replace_events(self, events: list[CalendarEvent], start: datetime, end: datetime) -> None:
        """Upsert from the calendar sync (F3) for the synced window."""
