from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.domain.models import Quantity, SensorGap
from app.repositories.base import GapRepository, ReadingRepository

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SensorState:
    room_id: str
    quantity: Quantity
    last_seen: datetime
    stale: bool


class GapService:
    """Sensor gaps and sensor status (FR3, FR18, FR21, US11, US14). Follows docs/diagrams/09-state-sensor-status.puml.

    A sensor is stale when its newest reading is older than ``interval x stale_factor``. A gap is recorded from the
    last reading until the next one. Three paths keep gaps right, so none of them is a single point of failure:

    * ``scan`` (periodic): opens a gap for every silent sensor, closes the gap of a sensor that is fresh again
    * ``on_reading`` (every accepted reading): closes the open gap, or records a gap that was never noticed
      because no scan ran, for example while the Pi itself was off
    * both are idempotent, so running them twice or racing them is harmless
    """

    def __init__(
        self, readings: ReadingRepository, gaps: GapRepository, settings: Settings, clock=lambda: datetime.now(UTC)
    ) -> None:
        self._readings, self._gaps, self._settings, self._clock = readings, gaps, settings, clock

    def limit(self, quantity: Quantity) -> timedelta:
        return timedelta(seconds=self._settings.intervals[quantity] * self._settings.stale_factor)

    def on_reading(self, room_id: str, quantity: Quantity, timestamp: datetime, previous: datetime | None) -> None:
        """Call after a reading was stored. ``previous`` is the newest reading time before it (None if first)."""
        if previous is None or timestamp <= previous:
            return  # first reading of a sensor, or a late reading that fills an old hole: nothing to track
        if self._gaps.close_gap(room_id, quantity, timestamp):
            return
        if timestamp - previous > self.limit(quantity):
            self._gaps.add_closed(room_id, quantity, previous, timestamp)

    def scan(self) -> int:
        """Open gaps for silent sensors and close gaps of recovered ones. Returns how many gaps were opened."""
        now, opened = self._clock(), 0
        for seen in self._readings.last_seen():
            if now - seen.last_seen > self.limit(seen.quantity):
                if self._gaps.open_gap(seen.room_id, seen.quantity, seen.last_seen):
                    opened += 1
                    log.warning(
                        "sensor silent room=%s quantity=%s since=%s",
                        seen.room_id,
                        seen.quantity.value,
                        seen.last_seen.isoformat(),
                    )
            else:
                self._gaps.close_gap(seen.room_id, seen.quantity, seen.last_seen)
        return opened

    def gaps(self, room_id: str, start: datetime, end: datetime) -> list[SensorGap]:
        return self._gaps.gaps(room_id, start, end)

    def status(self) -> list[SensorState]:
        now = self._clock()
        return [
            SensorState(s.room_id, s.quantity, s.last_seen, now - s.last_seen > self.limit(s.quantity))
            for s in self._readings.last_seen()
        ]
