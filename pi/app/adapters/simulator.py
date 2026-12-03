from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from app.domain.models import UNITS, CalendarEvent, Facility, Quantity, Room
from app.ports.sources import IncomingMessage

ROOMS = [
    Room("room-a", "Room A", 24, accessible=True),
    Room("room-b", "Room B", 12),
    Room("room-c", "Room C", 40),
]
FACILITIES = {
    "room-a": [Facility("projector", 1), Facility("chair", 24)],
    "room-b": [Facility("chair", 12), Facility("whiteboard", 1)],
    "room-c": [Facility("projector", 1), Facility("chair", 40), Facility("microphone", 1)],
}


class SimulatedFacilities:
    """Stands in for the facilities web service (Comm. C) until it exists."""

    def fetch(self):
        return list(ROOMS), {k: list(v) for k, v in FACILITIES.items()}


class SimulatedCalendar:
    """Stands in for the calendar web service (Comm. D): a lecture every weekday morning in Room C."""

    def fetch(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        events, day = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
        while day < end:
            if day.weekday() < 5:
                events.append(CalendarEvent("room-c", day.replace(hour=9), day.replace(hour=11)))
            day += timedelta(days=1)
        return events


def sensor_messages(now: datetime | None = None) -> list[IncomingMessage]:
    """One round of plausible readings for every room, as a sensor node would push them (F1)."""
    now = now or datetime.now(timezone.utc)
    out = []
    for i, room in enumerate(ROOMS):
        phase = now.timestamp() / 3600 + i
        values = {
            Quantity.TEMPERATURE: 20.5 + i + 1.5 * math.sin(phase),
            Quantity.CO2: 600 + 250 * i + 150 * math.sin(phase),
            Quantity.HUMIDITY: 45 + 3 * i + 5 * math.sin(phase),
            Quantity.SOUND: 38 + 4 * i,
            Quantity.LIGHT: 350 + 80 * i,
            Quantity.AIR_QUALITY: 180 + 40 * i + 20 * math.sin(phase),
        }
        out += [IncomingMessage(room.id, q.value, now, round(v, 1), UNITS[q]) for q, v in values.items()]
    return out
