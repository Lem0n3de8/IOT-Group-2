from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta

from app.domain.models import UNITS, CalendarEvent, Facility, Quantity, Room, SlotTaken
from app.ports.sources import IncomingMessage

# Same ids, seats and facility names as the first three rooms of the facilities service (Comm. C).
ROOMS = [
    Room("Room_1", "Room_1", 62, accessible=True),
    Room("Room_2", "Room_2", 23),
    Room("Room_3", "Room_3", 30),
]
FACILITIES = {
    "Room_1": [Facility("videoprojector", 1)],
    "Room_2": [Facility("computers", 20), Facility("robots_for_training", 10), Facility("videoprojector", 1)],
    "Room_3": [Facility("computers", 10), Facility("videoprojector", 1)],
}


class SimulatedFacilities:
    """Stands in for the facilities web service (Comm. C) until it exists."""

    def fetch(self):
        return list(ROOMS), {k: list(v) for k, v in FACILITIES.items()}


class SimulatedCalendar:
    """Stands in for the calendar web service (Comm. D): a lecture every weekday morning in Room_3, and bookings."""

    def __init__(self) -> None:
        self._booked: dict[str, CalendarEvent] = {}

    def book(self, room_id: str, start: datetime, end: datetime) -> str:
        if any(e.room_id == room_id and e.start < end and e.end > start for e in self.fetch(start, end)):
            raise SlotTaken
        event_id = uuid.uuid4().hex
        self._booked[event_id] = CalendarEvent(room_id, start, end)
        return event_id

    def cancel(self, room_id: str, event_id: str) -> None:
        self._booked.pop(event_id, None)

    def fetch(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        events, day = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
        while day < end:
            if day.weekday() < 5:
                events.append(CalendarEvent("Room_3", day.replace(hour=9), day.replace(hour=11)))
            day += timedelta(days=1)
        return events + [e for e in self._booked.copy().values() if e.start < end and e.end > start]


def sensor_messages(now: datetime | None = None, room_ids: list[str] | None = None) -> list[IncomingMessage]:
    """One round of plausible readings for every room, as a sensor node would push them (F1)."""
    now = now or datetime.now(UTC)
    out = []
    for i, room_id in enumerate(room_ids if room_ids is not None else [r.id for r in ROOMS]):
        phase = now.timestamp() / 3600 + i
        values = {
            Quantity.TEMPERATURE: 20.5 + i + 1.5 * math.sin(phase),
            Quantity.CO2: 600 + 250 * i + 150 * math.sin(phase),
            Quantity.HUMIDITY: 45 + 3 * i + 5 * math.sin(phase),
            Quantity.SOUND: 38 + 4 * i,
            Quantity.LIGHT: 350 + 80 * i,
            Quantity.AIR_QUALITY: 180 + 40 * i + 20 * math.sin(phase),
        }
        out += [IncomingMessage(room_id, q.value, now, round(v, 1), UNITS[q]) for q, v in values.items()]
    return out
