"""Deterministic demo bookings.

One calendar per room (calendar id == room id). Bookings are generated for
  * the period covered by the provided sensor data (2024-10-29 .. 2024-11-05), so the
    DSS can correlate occupancy with CO2/temperature, and
  * the next `future_days` days from "today", so the "find me a room in the coming
    days" use case has data.
The generator is seeded by (room, date), so a given day always gets the same bookings.
Bookings are placed at office hours of the building time zone (COMM_CD_SEED_TZ) and
stored in UTC. They carry no title, organizer or attendee (NFR5).
"""
from __future__ import annotations

import hashlib
import random
from datetime import date, datetime, time, timedelta

from common.timeutil import now_utc, seed_tz

from .store import CalendarStore, EventRecord

SENSOR_FIRST_DAY = date(2024, 10, 29)
SENSOR_LAST_DAY = date(2024, 11, 5)

OPEN_HOUR, CLOSE_HOUR = 8, 20


def event_id_for(room_id: str, start: datetime) -> str:
    # base32hex-compatible (hex) id, stable across reseeds
    return hashlib.sha1(f"{room_id}|{start.isoformat()}".encode()).hexdigest()[:26]


def bookings_for_day(room_id: str, day: date) -> list[tuple[datetime, datetime]]:
    """Return [(start, end)] for a weekday, [] for weekends."""
    if day.weekday() >= 5:
        return []
    rng = random.Random(f"{room_id}|{day.isoformat()}")
    tz = seed_tz()
    out = []
    hour = OPEN_HOUR + rng.randint(0, 2)
    for _ in range(rng.randint(1, 4)):
        length = rng.choice([1, 2, 2, 3])
        if hour + length > CLOSE_HOUR:
            break
        start = datetime.combine(day, time(hour), tz)
        end = start + timedelta(hours=length)
        out.append((start, end))
        hour += length + rng.randint(0, 3)
    return out


def seed_calendars(store: CalendarStore, room_ids: list[str], today: date | None = None,
                   future_days: int = 14) -> int:
    """Create one calendar per room and fill it. Returns the number of events created."""
    tz = seed_tz()
    today = today or now_utc().astimezone(tz).date()
    days = [SENSOR_FIRST_DAY + timedelta(d) for d in range((SENSOR_LAST_DAY - SENSOR_FIRST_DAY).days + 1)]
    days += [today + timedelta(d) for d in range(future_days + 1)]
    count = 0
    for room_id in room_ids:
        store.add_calendar(room_id, f"{room_id} bookings", "UTC",
                           f"Resource calendar of {room_id} (shared university agenda)")
        for day in sorted(set(days)):
            for start, end in bookings_for_day(room_id, day):
                ev_id = event_id_for(room_id, start)
                if store.get_event(room_id, ev_id) is not None:
                    continue
                store.insert(EventRecord(
                    id=ev_id, calendar_id=room_id, start=start, end=end,
                ), check_conflict=False)
                count += 1
    return count
