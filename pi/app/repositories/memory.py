from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

from app.domain.models import CalendarEvent, Facility, Quantity, Reading, Room, SensorGap, SensorSeen, User


class MemoryReadingRepository:
    def __init__(self) -> None:
        self._rows: list[Reading] = []
        self._hourly: dict[tuple[str, Quantity, datetime], tuple[float, float, float, int]] = {}  # min, mean, max, n
        self._lock = Lock()  # compact() replaces the list while the sensor thread appends

    def add(self, reading: Reading) -> None:
        reading = replace(reading, timestamp=reading.timestamp.astimezone(UTC))  # as PostgreSQL returns it
        # Same key as the database (sensor, timestamp): a retried message is stored once.
        with self._lock:
            if not any(
                r.room_id == reading.room_id and r.quantity == reading.quantity and r.timestamp == reading.timestamp
                for r in self._rows
            ):
                self._rows.append(reading)

    def latest(self, room_id: str) -> dict[Quantity, Reading]:
        out: dict[Quantity, Reading] = {}
        for r in self._rows:
            if r.room_id == room_id and (r.quantity not in out or r.timestamp > out[r.quantity].timestamp):
                out[r.quantity] = r
        return out

    def last_seen(self) -> list[SensorSeen]:
        seen: dict[tuple[str, Quantity], datetime] = {}
        for r in self._rows:
            key = (r.room_id, r.quantity)
            if key not in seen or r.timestamp > seen[key]:
                seen[key] = r.timestamp
        return [
            SensorSeen(room, q, ts) for (room, q), ts in sorted(seen.items(), key=lambda kv: (kv[0][0], kv[0][1].value))
        ]

    def between(self, room_id, quantity, start: datetime, end: datetime) -> list[Reading]:
        hourly = [Reading(room, q, hour, v[1]) for (room, q, hour), v in list(self._hourly.items())]
        return sorted(
            (
                r
                for r in self._rows + hourly
                if r.room_id == room_id and (quantity is None or r.quantity == quantity) and start <= r.timestamp <= end
            ),
            key=lambda r: r.timestamp,
        )

    def compact(self, before: datetime) -> int:
        with self._lock:
            newest = {(s.room_id, s.quantity): s.last_seen for s in self.last_seen()}
            keep, removed = [], 0
            for r in self._rows:
                if r.timestamp >= before or r.timestamp >= newest[(r.room_id, r.quantity)]:
                    keep.append(r)
                    continue
                key = (r.room_id, r.quantity, r.timestamp.replace(minute=0, second=0, microsecond=0))
                low, mean, high, n = self._hourly.get(key, (r.value, 0.0, r.value, 0))
                self._hourly[key] = (min(low, r.value), (mean * n + r.value) / (n + 1), max(high, r.value), n + 1)
                removed += 1
            self._rows = keep
        return removed


class MemoryRoomRepository:
    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._facilities: dict[str, list[Facility]] = {}
        self._events: list[CalendarEvent] = []

    def rooms(self) -> list[Room]:
        return list(self._rooms.values())

    def room(self, room_id: str) -> Room | None:
        return self._rooms.get(room_id)

    def facilities(self, room_id: str) -> list[Facility]:
        return list(self._facilities.get(room_id, []))

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]:
        return sorted(
            (e for e in self._events if e.room_id == room_id and e.end > start and e.start < end),
            key=lambda e: e.start,
        )

    def replace_rooms(self, rooms: list[Room], facilities: dict[str, list[Facility]]) -> None:
        # Upsert. A sync never removes a room (same rule as the PostgreSQL repository).
        for r in rooms:
            self._rooms[r.id] = r
            self._facilities[r.id] = list(facilities.get(r.id, []))

    def replace_events(self, events: list[CalendarEvent], start: datetime, end: datetime) -> None:
        keep = [e for e in self._events if not (e.end > start and e.start < end)]
        # An event is unique by room, start and end, like the database key: a source may repeat finished events.
        self._events = list(dict.fromkeys(keep + [e for e in events if e.room_id in self._rooms]))


class MemoryGapRepository:
    def __init__(self) -> None:
        self._gaps: list[SensorGap] = []

    def open_gap(self, room_id: str, quantity: Quantity, start: datetime) -> bool:
        if any(g.room_id == room_id and g.quantity == quantity and g.end is None for g in self._gaps):
            return False
        self._gaps.append(SensorGap(room_id, quantity, start, None))
        return True

    def close_gap(self, room_id: str, quantity: Quantity, end: datetime) -> bool:
        for i, g in enumerate(self._gaps):
            if g.room_id == room_id and g.quantity == quantity and g.end is None and g.start <= end:
                self._gaps[i] = SensorGap(room_id, quantity, g.start, end)
                return True
        return False

    def add_closed(self, room_id: str, quantity: Quantity, start: datetime, end: datetime) -> None:
        self._gaps.append(SensorGap(room_id, quantity, start, end))

    def gaps(self, room_id: str, start: datetime, end: datetime) -> list[SensorGap]:
        return sorted(
            (g for g in self._gaps if g.room_id == room_id and g.start < end and (g.end is None or g.end > start)),
            key=lambda g: g.start,
        )


class MemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[str, User] = {}  # key: lower-case username
        self._lock = Lock()

    def get(self, username: str) -> User | None:
        return self._users.get(username.lower())

    def add(self, user: User) -> bool:
        with self._lock:
            if user.username.lower() in self._users:
                return False
            self._users[user.username.lower()] = user
            return True

    def users(self) -> list[User]:
        return sorted(self._users.values(), key=lambda u: u.username.lower())

    def set_password(self, username: str, password_hash: str) -> bool:
        with self._lock:
            user = self._users.get(username.lower())
            if user is None:
                return False
            self._users[username.lower()] = replace(user, password_hash=password_hash)
            return True

    def remove(self, username: str) -> bool:
        with self._lock:
            return self._users.pop(username.lower(), None) is not None
