from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.config import PLAUSIBLE_RANGE, Settings
from app.domain.models import UNITS, Quantity, Reading
from app.ports.sources import Ack, IncomingMessage
from app.repositories.base import ReadingRepository, RoomRepository
from app.services.alert_service import AlertService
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
        alerts: AlertService | None = None,
    ) -> None:
        self._readings, self._rooms, self._settings, self._clock, self._gaps = readings, rooms, settings, clock, gaps
        self._alerts = alerts

    def accept(self, message: IncomingMessage) -> Ack:
        ack = self._accept(message)
        if not ack.accepted:
            log.warning("rejected message room=%s quantity=%s: %s", message.room_id, message.quantity, ack.reason)
        return ack

    def report_alert(self, room_id: str, alert_type: str | None, at: datetime) -> None:
        """What the node says about danger, once per message. The node repeats it, so a failure here is retried."""
        if self._alerts is None:
            return
        try:
            if self._rooms.room(room_id) is None:
                if alert_type is not None:
                    log.error("alert %r from unknown room %r", alert_type, room_id)
                return
            self._alerts.on_node_message(room_id, alert_type, at)
        except Exception:
            log.exception("alert handling failed for room=%s", room_id)

    def _accept(self, message: IncomingMessage) -> Ack:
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
        if self._alerts is not None:
            try:
                self._alerts.on_reading(message.room_id, quantity, message.value, stamp)
            except Exception:
                log.exception("alert check failed for room=%s quantity=%s", message.room_id, quantity.value)
        return Ack(True)
