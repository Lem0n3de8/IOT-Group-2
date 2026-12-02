from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.ports.sources import CalendarSource, FacilitiesSource
from app.repositories.base import RoomRepository


class SyncService:
    """Use case UC9: pull facilities (F2) and calendar (F3), keep the last good data on failure.

    TODO issue #19: scheduler, record ``last_sync_at`` and the age of the data for ``/health``, structured logs
    (NFR15), retry at the next interval. See docs/diagrams/10-seq-sync-external-data.puml.
    """

    def __init__(self, rooms: RoomRepository, facilities: FacilitiesSource, calendar: CalendarSource,
                 clock=lambda: datetime.now(timezone.utc), window_days: int = 14) -> None:
        self._rooms, self._facilities, self._calendar, self._clock, self._days = rooms, facilities, calendar, clock, window_days
        self.last_error: str | None = None

    def sync(self) -> bool:
        ok = True
        try:
            rooms, facilities = self._facilities.fetch()
            self._rooms.replace_rooms(rooms, facilities)
        except Exception as exc:  # keep the last good data
            self.last_error, ok = f"facilities: {exc}", False
        try:
            start = self._clock()
            end = start + timedelta(days=self._days)
            self._rooms.replace_events(self._calendar.fetch(start, end), start, end)
        except Exception as exc:
            self.last_error, ok = f"calendar: {exc}", False
        if ok:
            self.last_error = None
        return ok
