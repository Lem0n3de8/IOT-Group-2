from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

from app.ports.sources import CalendarSource, FacilitiesSource
from app.repositories.base import RoomRepository

log = logging.getLogger(__name__)


class SyncService:
    """Use case UC9: pull facilities (F2) and calendar (F3), keep the last good data on failure.

    TODO issue #19: scheduler, record ``last_sync_at`` and the age of the data for ``/health``, structured logs
    (NFR15), retry at the next interval. See docs/diagrams/10-seq-sync-external-data.puml.
    """

    def __init__(
        self,
        rooms: RoomRepository,
        facilities: FacilitiesSource,
        calendar: CalendarSource,
        clock=lambda: datetime.now(UTC),
        window_days: int = 14,
        history_days: int = 7,
    ) -> None:
        self._rooms, self._facilities, self._calendar, self._clock, self._days = (
            rooms,
            facilities,
            calendar,
            clock,
            window_days,
        )
        self._history = timedelta(days=history_days)  # past bookings, for API 1 and the admin plots
        self._calendar_lock = threading.Lock()
        self.last_error: str | None = None
        self.last_ok_at: datetime | None = None  # last time both sources synced (shown in /health)
        self.calendar_ok_at: datetime | None = None  # last time the calendar alone was read

    def sync(self) -> bool:
        errors: list[str] = []
        try:
            rooms, facilities = self._facilities.fetch()
            self._rooms.replace_rooms(rooms, facilities)
        except Exception as exc:  # keep the last good data
            errors.append(f"facilities: {exc}")
        try:
            self._read_calendar()
        except Exception as exc:
            errors.append(f"calendar: {exc}")
        self.last_error = "; ".join(errors) or None
        if not errors:
            self.last_ok_at = self._clock()
        if errors:
            log.warning("sync failed, keeping last good data: %s", self.last_error)
        return not errors

    def _read_calendar(self) -> None:
        with self._calendar_lock:  # an older answer must never overwrite a newer one
            now = self._clock()
            start, end = now - self._history, now + timedelta(days=self._days)
            self._rooms.replace_events(self._calendar.fetch(start, end), start, end)
            self.calendar_ok_at = now

    def refresh_calendar(self) -> None:
        """Read the calendar at once, after a booking or a cancellation. If that fails, the next sync does it."""
        try:
            self._read_calendar()
        except Exception as exc:
            log.warning("calendar not read after a booking, the next sync will: %s", exc)
