"""Use case UC12: alerts of the emergency module (FR27, BR8, issue #51).

Two sources raise an alert: a node whose emergency sensor reports danger, and a normal reading at or above a critical
limit. An alert ends when the same source reports normal values again. Silence never ends it: a node that goes
offline during an alert may have failed because of the danger. For that case an administrator can close it.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.config import Settings
from app.domain.models import Alert, Quantity
from app.repositories.base import AlertRepository

log = logging.getLogger(__name__)

NODE, READING = "node", "reading"
END_FACTOR = 0.95  # a reading alert ends below 95 % of its limit, so a value around the limit does not flicker


class AlertNotFound(Exception):
    pass


class AlertEnded(Exception):
    """The alert has already ended, so it cannot be acknowledged or closed."""


class AlertService:
    def __init__(self, alerts: AlertRepository, settings: Settings, clock=lambda: datetime.now(UTC)) -> None:
        self._alerts, self._limits, self._clock = alerts, settings.critical_limits, clock

    def on_node_message(self, room_id: str, alert_type: str | None, at: datetime) -> None:
        """Call for every node message: ``alert_type`` is None when the node reports no danger."""
        if alert_type is not None:
            self._open(room_id, NODE, alert_type, at)
        for alert in self._alerts.active(room_id):
            if alert.source == NODE and alert.type != alert_type:
                self._end(alert, at)

    def on_reading(self, room_id: str, quantity: Quantity, value: float, at: datetime) -> None:
        limit = self._limits.get(quantity)
        if limit is None:
            return
        if value >= limit:
            self._open(room_id, READING, quantity.value, at)
        elif value < limit * END_FACTOR:
            for alert in self._alerts.active(room_id):
                if alert.source == READING and alert.type == quantity.value:
                    self._end(alert, at)

    def active(self) -> list[Alert]:
        return self._alerts.active()

    def history(self, start: datetime, end: datetime) -> list[Alert]:
        return self._alerts.between(start, end)

    def acknowledge(self, alert_id: int) -> Alert:
        """Somebody has seen it. This does not end the alert (BR8). A second time changes nothing."""
        alert = self._still_active(alert_id)
        if alert.acknowledged_at is None:
            self._alerts.acknowledge(alert_id, self._clock())
        return self._get(alert_id)

    def close(self, alert_id: int) -> Alert:
        """End it by hand, for a node that went silent. If the danger goes on, the next message opens a new alert."""
        alert = self._still_active(alert_id)
        self._alerts.end(alert_id, max(self._clock(), alert.started_at), by_admin=True)
        log.warning("alert %s in room %s closed by an administrator", alert_id, alert.room_id)
        return self._get(alert_id)

    def _open(self, room_id: str, source: str, alert_type: str, at: datetime) -> None:
        if self._alerts.open(room_id, source, alert_type, at):
            log.warning("ALERT in room %s: %s (%s)", room_id, alert_type, source)

    def _end(self, alert: Alert, at: datetime) -> None:
        if at < alert.started_at:
            return  # a late message from before the alert says nothing about now
        if self._alerts.end(alert.id, at):
            log.warning("alert ended in room %s: %s (%s)", alert.room_id, alert.type, alert.source)

    def _get(self, alert_id: int) -> Alert:
        alert = self._alerts.get(alert_id)
        if alert is None:
            raise AlertNotFound
        return alert

    def _still_active(self, alert_id: int) -> Alert:
        alert = self._get(alert_id)
        if alert.ended_at is not None:
            raise AlertEnded
        return alert
