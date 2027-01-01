from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.domain.criteria import Criterion
from app.domain.models import CalendarEvent, Facility, Room


@dataclass(frozen=True)
class IncomingMessage:
    """One message from a sensor node (flow F1). The schema is fixed by decision #1.

    ``value`` is already converted and calibrated by the node, in ``unit`` (the node knows its sensor; the Pi stays
    sensor-agnostic). ``raw`` is the uncalibrated sensor reading, optional, for diagnostics and recalibration.
    """

    room_id: str
    quantity: str
    timestamp: datetime
    value: float
    unit: str | None
    raw: float | None = None  # not stored yet; keep it in the message so the node can send it from day one


@dataclass(frozen=True)
class Ack:
    accepted: bool
    reason: str | None = None


class MessageHandler(Protocol):
    """What a sensor transport calls for every message. The Pi acknowledges only after the commit."""

    def accept(self, message: IncomingMessage) -> Ack: ...

    def report_alert(self, room_id: str, alert_type: str | None, at: datetime) -> None:
        """Once per node message: the danger the node reports, or None if everything is normal. Never raises."""


class FacilitiesSource(Protocol):
    """Flow F2. Pulled by the Pi (Comm. C)."""

    def fetch(self) -> tuple[list[Room], dict[str, list[Facility]]]: ...


class CalendarSource(Protocol):
    """Flow F3. Pulled by the Pi (Comm. D). Time and room only (NFR5)."""

    def fetch(self, start: datetime, end: datetime) -> list[CalendarEvent]: ...


class BookingCalendar(Protocol):
    """Flow F10: the Pi writes bookings to Comm. D. Room and time only, never the account (NFR5)."""

    def book(self, room_id: str, start: datetime, end: datetime) -> str:
        """Create the event and return its id. Raises ``SlotTaken`` or ``CalendarUnavailable``."""

    def cancel(self, room_id: str, event_id: str) -> None:
        """Remove the event; fine if it is already gone. Raises ``CalendarUnavailable``."""


class CriteriaSource(Protocol):
    """Flow F8: criteria and default profiles delivered by the decision-model work, versioned in the repository."""

    def load(self) -> list[Criterion]:
        """Read and validate. Raises ``CriteriaError`` if the delivery is invalid."""

    def fingerprint(self) -> str:
        """Changes whenever the delivered file changes (used to reload without a restart)."""
