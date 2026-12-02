from __future__ import annotations

from datetime import datetime

from app.domain.models import CalendarEvent, Facility, Room
from app.repositories.base import RoomRepository


class RoomNotFound(Exception):
    pass


class CatalogService:
    """Read side of rooms, facilities and calendar events (API 1)."""

    def __init__(self, rooms: RoomRepository) -> None:
        self._rooms = rooms

    def rooms(self) -> list[Room]:
        return self._rooms.rooms()

    def require_room(self, room_id: str) -> Room:
        room = self._rooms.room(room_id)
        if room is None:
            raise RoomNotFound(room_id)
        return room

    def facilities(self, room_id: str) -> list[Facility]:
        self.require_room(room_id)
        return self._rooms.facilities(room_id)

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]:
        self.require_room(room_id)
        return self._rooms.events(room_id, start, end)
