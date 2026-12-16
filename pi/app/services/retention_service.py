from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.repositories.base import ReadingRepository

log = logging.getLogger(__name__)


class RetentionService:
    """Bounded storage (NFR13, decision D23): raw readings for ``days``, then hourly minimum, mean and maximum."""

    def __init__(self, readings: ReadingRepository, days: int = 30, clock=lambda: datetime.now(UTC)) -> None:
        self._readings, self._days, self._clock = readings, days, clock

    def run(self) -> int:
        """Reduce what is older than the retention period. Returns the number of raw readings removed."""
        if self._days <= 0:  # switched off
            return 0
        cutoff = (self._clock() - timedelta(days=self._days)).replace(minute=0, second=0, microsecond=0)
        removed = self._readings.compact(cutoff)
        if removed:
            log.info("reduced %d readings older than %s to hourly values", removed, cutoff.isoformat())
        return removed
