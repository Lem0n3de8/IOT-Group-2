from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

from app.domain.models import (
    Alert,
    Booking,
    CalendarEvent,
    Facility,
    PreferenceSet,
    Quantity,
    Reading,
    Room,
    SensorGap,
    SensorSeen,
    User,
)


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


class MemoryAlertRepository:
    def __init__(self) -> None:
        self._alerts: dict[int, Alert] = {}
        self._lock = Lock()

    def open(self, room_id: str, source: str, alert_type: str, at: datetime) -> bool:
        with self._lock:
            if any((a.source, a.type) == (source, alert_type) for a in self.active(room_id)):
                return False
            new_id = len(self._alerts) + 1
            self._alerts[new_id] = Alert(new_id, room_id, source, alert_type, at)
            return True

    def end(self, alert_id: int, at: datetime, by_admin: bool = False) -> bool:
        with self._lock:
            alert = self._alerts.get(alert_id)
            if alert is None or alert.ended_at is not None:
                return False
            self._alerts[alert_id] = replace(alert, ended_at=at, closed_by_admin=by_admin)
            return True

    def acknowledge(self, alert_id: int, at: datetime) -> None:
        with self._lock:
            alert = self._alerts.get(alert_id)
            if alert and alert.acknowledged_at is None:
                self._alerts[alert_id] = replace(alert, acknowledged_at=at)

    def get(self, alert_id: int) -> Alert | None:
        return self._alerts.get(alert_id)

    def active(self, room_id: str | None = None) -> list[Alert]:
        found = [a for a in self._alerts.copy().values() if a.ended_at is None and room_id in (None, a.room_id)]
        return sorted(found, key=lambda a: (a.started_at, a.id))

    def between(self, start: datetime, end: datetime) -> list[Alert]:
        found = [
            a for a in self._alerts.copy().values() if a.started_at < end and (a.ended_at is None or a.ended_at > start)
        ]
        return sorted(found, key=lambda a: (a.started_at, a.id), reverse=True)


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


class MemoryPreferenceRepository:
    def __init__(self) -> None:
        self._sets: dict[int, tuple[str, PreferenceSet]] = {}  # id -> owner, set
        self._last_id = 0
        self._lock = Lock()

    def sets(self, owner: str) -> list[PreferenceSet]:
        return sorted((s for o, s in self._sets.copy().values() if o == owner), key=lambda s: s.name.lower())

    def _store(self, owner: str, item: PreferenceSet) -> None:
        if item.is_default:
            for other in self.sets(owner):
                self._sets[other.id] = (owner, replace(other, is_default=False))
        self._sets[item.id] = (owner, item)

    def add(self, owner: str, new: PreferenceSet) -> PreferenceSet:
        with self._lock:
            self._last_id += 1
            stored = replace(new, id=self._last_id)
            self._store(owner, stored)
            return stored

    def replace(self, owner: str, changed: PreferenceSet) -> bool:
        with self._lock:
            if self._sets.get(changed.id, ("", None))[0] != owner:
                return False
            self._store(owner, changed)
            return True

    def remove(self, owner: str, set_id: int) -> bool:
        with self._lock:
            if self._sets.get(set_id, ("", None))[0] != owner:
                return False
            del self._sets[set_id]
            return True

    def remove_all(self, owner: str) -> None:
        with self._lock:
            self._sets = {i: (o, s) for i, (o, s) in self._sets.items() if o != owner}


class MemoryBookingRepository:
    def __init__(self) -> None:
        self._bookings: dict[str, Booking] = {}
        self._lock = Lock()

    def add(self, booking: Booking) -> None:
        with self._lock:
            self._bookings[booking.event_id] = booking

    def get(self, event_id: str) -> Booking | None:
        return self._bookings.get(event_id)

    def ending_after(self, moment: datetime, account: str | None = None) -> list[Booking]:
        found = [b for b in self._bookings.copy().values() if b.end > moment and account in (None, b.account)]
        return sorted(found, key=lambda b: (b.start, b.room_id))

    def remove(self, event_id: str) -> None:
        with self._lock:
            self._bookings.pop(event_id, None)

    def disown(self, account: str) -> None:
        with self._lock:
            for b in list(self._bookings.values()):
                if b.account == account:
                    self._bookings[b.event_id] = replace(b, account=None)

    def purge(self, before: datetime) -> int:
        with self._lock:
            old = [b.event_id for b in self._bookings.values() if b.end < before]
            for event_id in old:
                del self._bookings[event_id]
        return len(old)
