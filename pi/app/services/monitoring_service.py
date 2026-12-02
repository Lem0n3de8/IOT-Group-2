from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.domain.models import Quantity, Reading
from app.repositories.base import ReadingRepository


@dataclass(frozen=True)
class LatestReading:
    reading: Reading
    stale: bool


class MonitoringService:
    """Read side of the sensor data: latest values with a stale flag, history.

    TODO issue #34: gap detection (``SensorGap``) and ``sensor_status`` following the state diagram
    docs/diagrams/09-state-sensor-status.puml. Staleness uses the configured interval (FR21).
    """

    def __init__(self, readings: ReadingRepository, settings: Settings,
                 clock=lambda: datetime.now(timezone.utc)) -> None:
        self._readings, self._settings, self._clock = readings, settings, clock

    def latest(self, room_id: str) -> list[LatestReading]:
        now = self._clock()
        out = []
        for quantity, reading in self._readings.latest(room_id).items():
            limit = timedelta(seconds=self._settings.intervals[quantity] * self._settings.stale_factor)
            out.append(LatestReading(reading, stale=now - reading.timestamp > limit))
        return sorted(out, key=lambda x: x.reading.quantity.value)

    def history(self, room_id: str, quantity: Quantity | None, start: datetime, end: datetime) -> list[Reading]:
        return self._readings.between(room_id, quantity, start, end)

    def bucketed(self, room_id: str, quantity: Quantity | None, start: datetime, end: datetime,
                 minutes: int) -> list[Reading]:
        """Average values into buckets of ``minutes`` (for plots). Returns one reading per bucket start."""
        size = timedelta(minutes=minutes)
        buckets: dict[tuple[Quantity, datetime], list[float]] = {}
        for r in self._readings.between(room_id, quantity, start, end):
            offset = (r.timestamp - start) // size
            buckets.setdefault((r.quantity, start + offset * size), []).append(r.value)
        return [Reading(room_id, q, ts, sum(v) / len(v)) for (q, ts), v in sorted(buckets.items(), key=lambda kv: (kv[0][0].value, kv[0][1]))]
