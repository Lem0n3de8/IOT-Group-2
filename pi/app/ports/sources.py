from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.domain.models import CalendarEvent, Facility, Room


@dataclass(frozen=True)
class IncomingMessage:
    """One message from a sensor node (flow F1). The schema is fixed by decision #1.

    ``kind`` is ``"reading"`` or ``"alert"`` (alert is reserved for the emergency module).
    """

    room_id: str
    quantity: str
    timestamp: datetime
    value: float
    kind: str = "reading"


@dataclass(frozen=True)
class Ack:
    accepted: bool
    reason: str | None = None


class MessageHandler(Protocol):
    """What a sensor transport calls for every message. The Pi acknowledges only after the commit."""

    def accept(self, message: IncomingMessage) -> Ack: ...


class FacilitiesSource(Protocol):
    """Flow F2. Pulled by the Pi (Comm. C)."""

    def fetch(self) -> tuple[list[Room], dict[str, list[Facility]]]: ...


class CalendarSource(Protocol):
    """Flow F3. Pulled by the Pi (Comm. D). Time and room only (NFR5)."""

    def fetch(self, start: datetime, end: datetime) -> list[CalendarEvent]: ...
