from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.config import PLAUSIBLE_RANGE, Settings
from app.domain.models import UNITS, Quantity, Reading
from app.ports.sources import Ack, IncomingMessage
from app.repositories.base import ReadingRepository, RoomRepository
from app.services.gap_service import GapService

log = logging.getLogger(__name__)


class IngestService:
    """Use case UC8: validate, store, acknowledge. The acknowledgement follows the commit (reliability).

    An invalid or unsaved message is never acknowledged, so the node retries (sequence diagram 04).
    """

    def __init__(
        self,
        readings: ReadingRepository,
        rooms: RoomRepository,
        settings: Settings,
        clock=lambda: datetime.now(UTC),
        gaps: GapService | None = None,
    ) -> None:
        self._readings, self._rooms, self._settings, self._clock, self._gaps = readings, rooms, settings, clock, gaps

    def accept(self, message: IncomingMessage) -> Ack:
        ack = self._accept(message)
        if not ack.accepted:
            log.warning("rejected message room=%s quantity=%s: %s", message.room_id, message.quantity, ack.reason)
        return ack

    def _accept(self, message: IncomingMessage) -> Ack:
        if message.kind != "reading":
            return Ack(False, "unsupported kind (alerts come with the emergency module)")
        try:
            quantity = Quantity(message.quantity)
        except ValueError:
            return Ack(False, f"unknown quantity {message.quantity!r}")
        if message.unit != UNITS[quantity]:
            return Ack(False, f"unit {message.unit!r} does not match {UNITS[quantity]!r} for {quantity.value}")
        if self._rooms.room(message.room_id) is None:
            return Ack(False, f"unknown room {message.room_id!r}")
        if message.timestamp.tzinfo is None:
            return Ack(False, "timestamp must be timezone-aware (UTC)")
        if message.timestamp > self._clock() + timedelta(seconds=self._settings.max_future_skew_s):
            return Ack(False, "timestamp is in the future")
        low, high = PLAUSIBLE_RANGE[quantity]
        if not (low <= message.value <= high):
            return Ack(False, f"{quantity.value} value {message.value} outside plausible range")
        stamp = message.timestamp.astimezone(UTC)
        try:
            previous = self._readings.latest(message.room_id).get(quantity)
            self._readings.add(Reading(message.room_id, quantity, stamp, message.value))
        except Exception as exc:  # storage failure: do not acknowledge, the node retries
            return Ack(False, f"storage error: {type(exc).__name__}")
        if self._gaps is not None:
            try:
                self._gaps.on_reading(message.room_id, quantity, stamp, previous.timestamp if previous else None)
            except Exception:  # the reading is committed; gap bookkeeping must not undo the acknowledgement
                log.exception("gap tracking failed for room=%s quantity=%s", message.room_id, quantity.value)
        return Ack(True)
