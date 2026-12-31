"""PostgreSQL repositories (decision D14).

Rules:

* ``add`` commits before returning: the Pi acknowledges a message only after the commit (reliability, NFR3).
* A reading is keyed by (sensor, timestamp) and inserted with ``ON CONFLICT DO NOTHING``, so a retried message is
  stored once.
* All timestamps are ``timestamptz``, read and written in UTC (NFR14).
* No business rules here. Staleness, ranges and filters belong to services.
* Every operation is one transaction. Connections are kept and used again: opening one takes longer on the Pi than
  the query itself, and a ranking needs several queries per room.
* The facilities sync never deletes a room: deleting would cascade to its sensors and readings. Removing a room is
  a deliberate act, not a side effect of a sync.
* Retention and aggregation of old readings: decision #65.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock

import psycopg
from psycopg.types.json import Jsonb

from app.domain.models import (
    Alert,
    Booking,
    CalendarEvent,
    Facility,
    PreferenceSet,
    Profile,
    Quantity,
    Reading,
    Room,
    SensorGap,
    SensorSeen,
    User,
)


class Database:
    """Holds the connection string and the idle connections. The session time zone is always UTC."""

    MAX_IDLE = 10  # more may be open at a busy moment; the extra ones are closed after use

    def __init__(self, url: str) -> None:
        self._url = url
        self._idle: list[psycopg.Connection] = []
        self._lock = Lock()  # routes run in a thread pool, ingest and jobs in their own threads

    @contextmanager
    def connect(self) -> Iterator[psycopg.Connection]:
        """One transaction: committed on leaving the block, rolled back on an error."""
        conn = self._take()
        try:
            yield conn
            conn.commit()
        except BaseException:
            with suppress(psycopg.Error):  # a lost connection cannot roll back; the first error is the one to report
                conn.rollback()
            raise
        finally:
            self._give_back(conn)

    def _take(self) -> psycopg.Connection:
        while True:
            with self._lock:
                conn = self._idle.pop() if self._idle else None
            if conn is None:  # fails at once while the database is down, nothing waits for a free connection
                return psycopg.connect(self._url, options="-c timezone=UTC")
            try:
                conn.execute("SELECT 1")  # the database may have restarted since the last use
                return conn
            except psycopg.Error:
                conn.close()

    def _give_back(self, conn: psycopg.Connection) -> None:
        with self._lock:
            if not conn.closed and len(self._idle) < self.MAX_IDLE:
                self._idle.append(conn)
                return
        conn.close()

    def close(self) -> None:
        """Close the idle connections. The object stays usable."""
        with self._lock:
            idle, self._idle = self._idle, []
        for conn in idle:
            conn.close()

    def ping(self) -> bool:
        try:
            with self.connect() as conn:
                conn.execute("SELECT 1")
            return True
        except psycopg.Error:
            return False


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


class PostgresReadingRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def add(self, reading: Reading) -> None:
        with self._db.connect() as conn:  # commits on leaving the block, rolls back on error
            sensor_id = conn.execute(
                """INSERT INTO sensor (room_id, quantity) VALUES (%s, %s)
                   ON CONFLICT (room_id, quantity) DO UPDATE SET room_id = EXCLUDED.room_id
                   RETURNING id""",
                (reading.room_id, reading.quantity.value),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO reading (sensor_id, ts, value) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (sensor_id, _utc(reading.timestamp), reading.value),
            )

    def latest(self, room_id: str) -> dict[Quantity, Reading]:
        # One index lookup per sensor (primary key sensor_id, ts), never a sort of the room's history: ingest calls
        # this for every reading, and the history grows by about 100,000 rows per room and day.
        with self._db.connect() as conn:
            rows = conn.execute(
                """SELECT s.quantity, r.ts, r.value FROM sensor s
                   CROSS JOIN LATERAL (SELECT ts, value FROM reading WHERE sensor_id = s.id
                                       ORDER BY ts DESC LIMIT 1) r
                   WHERE s.room_id = %s""",
                (room_id,),
            ).fetchall()
        return {Quantity(q): Reading(room_id, Quantity(q), _utc(ts), value) for q, ts, value in rows}

    def last_seen(self) -> list[SensorSeen]:
        with self._db.connect() as conn:  # same rule as latest(): an index lookup per sensor
            rows = conn.execute(
                """SELECT s.room_id, s.quantity, r.ts FROM sensor s
                   CROSS JOIN LATERAL (SELECT ts FROM reading WHERE sensor_id = s.id ORDER BY ts DESC LIMIT 1) r
                   ORDER BY s.room_id, s.quantity"""
            ).fetchall()
        return [SensorSeen(room, Quantity(q), _utc(ts)) for room, q, ts in rows]

    def between(self, room_id: str, quantity: Quantity | None, start: datetime, end: datetime) -> list[Reading]:
        # Raw readings, and hourly means where the raw ones are gone (compact).
        sql = """SELECT s.quantity, r.ts, r.value FROM sensor s JOIN LATERAL (
                     SELECT ts, value FROM reading WHERE sensor_id = s.id AND ts BETWEEN %(start)s AND %(end)s
                     UNION ALL
                     SELECT hour, mean_value FROM reading_hourly
                     WHERE sensor_id = s.id AND hour BETWEEN %(start)s AND %(end)s
                 ) r ON true
                 WHERE s.room_id = %(room)s"""
        args = {"room": room_id, "start": _utc(start), "end": _utc(end)}
        if quantity is not None:
            sql += " AND s.quantity = %(quantity)s"
            args["quantity"] = quantity.value
        with self._db.connect() as conn:
            rows = conn.execute(sql + " ORDER BY r.ts", args).fetchall()
        return [Reading(room_id, Quantity(q), _utc(ts), value) for q, ts, value in rows]

    def compact(self, before: datetime) -> int:
        # One statement, so a reading is either still raw or already in its hour, never both or neither.
        with self._db.connect() as conn:
            row = conn.execute(
                """WITH newest AS (
                       SELECT s.id, r.ts FROM sensor s
                       CROSS JOIN LATERAL (SELECT ts FROM reading WHERE sensor_id = s.id ORDER BY ts DESC LIMIT 1) r
                   ), gone AS (
                       DELETE FROM reading r USING newest n
                       WHERE r.sensor_id = n.id AND r.ts < %s AND r.ts < n.ts
                       RETURNING r.sensor_id, r.ts, r.value
                   ), stored AS (
                       INSERT INTO reading_hourly AS h (sensor_id, hour, min_value, mean_value, max_value, samples)
                       SELECT sensor_id, date_trunc('hour', ts), min(value), avg(value), max(value), count(*)
                       FROM gone GROUP BY 1, 2
                       ON CONFLICT (sensor_id, hour) DO UPDATE SET
                           min_value = least(h.min_value, EXCLUDED.min_value),
                           max_value = greatest(h.max_value, EXCLUDED.max_value),
                           mean_value = (h.mean_value * h.samples + EXCLUDED.mean_value * EXCLUDED.samples)
                                        / (h.samples + EXCLUDED.samples),
                           samples = h.samples + EXCLUDED.samples
                   )
                   SELECT count(*) FROM gone""",
                (_utc(before),),
            ).fetchone()
        return row[0]


class PostgresRoomRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def rooms(self) -> list[Room]:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT id, name, capacity, accessible FROM room ORDER BY id").fetchall()
        return [Room(*row) for row in rows]

    def room(self, room_id: str) -> Room | None:
        with self._db.connect() as conn:
            row = conn.execute("SELECT id, name, capacity, accessible FROM room WHERE id = %s", (room_id,)).fetchone()
        return Room(*row) if row else None

    def facilities(self, room_id: str) -> list[Facility]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT type, quantity FROM facility WHERE room_id = %s ORDER BY type", (room_id,)
            ).fetchall()
        return [Facility(*row) for row in rows]

    def events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """SELECT start_ts, end_ts FROM calendar_event
                   WHERE room_id = %s AND end_ts > %s AND start_ts < %s ORDER BY start_ts""",
                (room_id, _utc(start), _utc(end)),
            ).fetchall()
        return [CalendarEvent(room_id, _utc(s), _utc(e)) for s, e in rows]

    def replace_rooms(self, rooms: list[Room], facilities: dict[str, list[Facility]]) -> None:
        with self._db.connect() as conn:  # one transaction: all or nothing
            for r in rooms:
                conn.execute(
                    """INSERT INTO room (id, name, capacity, accessible) VALUES (%s, %s, %s, %s)
                       ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, capacity = EXCLUDED.capacity,
                                                      accessible = EXCLUDED.accessible""",
                    (r.id, r.name, r.capacity, r.accessible),
                )
                conn.execute("DELETE FROM facility WHERE room_id = %s", (r.id,))
                for f in facilities.get(r.id, []):
                    conn.execute(
                        "INSERT INTO facility (room_id, type, quantity) VALUES (%s, %s, %s)", (r.id, f.type, f.quantity)
                    )

    def replace_events(self, events: list[CalendarEvent], start: datetime, end: datetime) -> None:
        with self._db.connect() as conn:
            known = {row[0] for row in conn.execute("SELECT id FROM room").fetchall()}
            conn.execute("DELETE FROM calendar_event WHERE end_ts > %s AND start_ts < %s", (_utc(start), _utc(end)))
            for e in events:
                if e.room_id in known:  # events of rooms we do not know are ignored, not an error
                    conn.execute(
                        """INSERT INTO calendar_event (room_id, start_ts, end_ts) VALUES (%s, %s, %s)
                           ON CONFLICT DO NOTHING""",
                        (e.room_id, _utc(e.start), _utc(e.end)),
                    )


class PostgresGapRepository:
    """Gaps of a sensor. At most one gap per sensor is open, guaranteed by a partial unique index (migration 002)."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def open_gap(self, room_id: str, quantity: Quantity, start: datetime) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute(
                """INSERT INTO sensor_gap (sensor_id, from_ts)
                   SELECT id, %s FROM sensor WHERE room_id = %s AND quantity = %s
                   ON CONFLICT DO NOTHING""",
                (_utc(start), room_id, quantity.value),
            )
            return cur.rowcount > 0

    def close_gap(self, room_id: str, quantity: Quantity, end: datetime) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute(
                """UPDATE sensor_gap SET to_ts = %s
                   WHERE to_ts IS NULL AND from_ts <= %s
                     AND sensor_id = (SELECT id FROM sensor WHERE room_id = %s AND quantity = %s)""",
                (_utc(end), _utc(end), room_id, quantity.value),
            )
            return cur.rowcount > 0

    def add_closed(self, room_id: str, quantity: Quantity, start: datetime, end: datetime) -> None:
        with self._db.connect() as conn:
            conn.execute(
                """INSERT INTO sensor_gap (sensor_id, from_ts, to_ts)
                   SELECT id, %s, %s FROM sensor WHERE room_id = %s AND quantity = %s""",
                (_utc(start), _utc(end), room_id, quantity.value),
            )

    def gaps(self, room_id: str, start: datetime, end: datetime) -> list[SensorGap]:
        with self._db.connect() as conn:
            rows = conn.execute(
                """SELECT s.quantity, g.from_ts, g.to_ts FROM sensor_gap g JOIN sensor s ON s.id = g.sensor_id
                   WHERE s.room_id = %s AND g.from_ts < %s AND (g.to_ts IS NULL OR g.to_ts > %s)
                   ORDER BY g.from_ts""",
                (room_id, _utc(end), _utc(start)),
            ).fetchall()
        return [SensorGap(room_id, Quantity(q), _utc(a), _utc(b) if b else None) for q, a, b in rows]


class PostgresAlertRepository:
    """At most one active alert per room and cause, guaranteed by a partial unique index (migration 005)."""

    _SELECT = "SELECT id, room_id, source, type, started_at, acknowledged_at, ended_at, closed_by_admin FROM alert"

    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _alert(r) -> Alert:
        return Alert(
            r[0], r[1], r[2], r[3], _utc(r[4]), _utc(r[5]) if r[5] else None, _utc(r[6]) if r[6] else None, r[7]
        )

    def open(self, room_id: str, source: str, alert_type: str, at: datetime) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute(
                """INSERT INTO alert (room_id, source, type, started_at) VALUES (%s, %s, %s, %s)
                   ON CONFLICT DO NOTHING""",
                (room_id, source, alert_type, _utc(at)),
            )
            return cur.rowcount > 0

    def end(self, alert_id: int, at: datetime, by_admin: bool = False) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute(
                "UPDATE alert SET ended_at = %s, closed_by_admin = %s WHERE id = %s AND ended_at IS NULL",
                (_utc(at), by_admin, alert_id),
            )
            return cur.rowcount > 0

    def acknowledge(self, alert_id: int, at: datetime) -> None:
        with self._db.connect() as conn:
            conn.execute(
                "UPDATE alert SET acknowledged_at = %s WHERE id = %s AND acknowledged_at IS NULL", (_utc(at), alert_id)
            )

    def get(self, alert_id: int) -> Alert | None:
        with self._db.connect() as conn:
            row = conn.execute(f"{self._SELECT} WHERE id = %s", (alert_id,)).fetchone()
        return self._alert(row) if row else None

    def active(self, room_id: str | None = None) -> list[Alert]:
        with self._db.connect() as conn:
            rows = conn.execute(
                f"{self._SELECT} WHERE ended_at IS NULL AND (%s::text IS NULL OR room_id = %s) ORDER BY started_at, id",
                (room_id, room_id),
            ).fetchall()
        return [self._alert(r) for r in rows]

    def between(self, start: datetime, end: datetime) -> list[Alert]:
        with self._db.connect() as conn:
            rows = conn.execute(
                f"{self._SELECT} WHERE started_at < %s AND (ended_at IS NULL OR ended_at > %s)"
                " ORDER BY started_at DESC, id DESC",
                (_utc(end), _utc(start)),
            ).fetchall()
        return [self._alert(r) for r in rows]


class PostgresUserRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, username: str) -> User | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT username, password_hash, role, created_at FROM app_user WHERE lower(username) = lower(%s)",
                (username,),
            ).fetchone()
        return User(row[0], row[1], row[2], _utc(row[3])) if row else None

    def add(self, user: User) -> bool:
        with self._db.connect() as conn:
            # The primary key is case-sensitive, so the same name in another case is looked for first; the unique
            # index below closes the race between two parallel requests.
            if conn.execute("SELECT 1 FROM app_user WHERE lower(username) = lower(%s)", (user.username,)).fetchone():
                return False
            try:
                conn.execute(
                    "INSERT INTO app_user (username, password_hash, role, created_at) VALUES (%s, %s, %s, %s)",
                    (user.username, user.password_hash, user.role, _utc(user.created_at)),
                )
            except psycopg.errors.UniqueViolation:
                return False
        return True

    def users(self) -> list[User]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT username, password_hash, role, created_at FROM app_user ORDER BY lower(username)"
            ).fetchall()
        return [User(r[0], r[1], r[2], _utc(r[3])) for r in rows]

    def set_password(self, username: str, password_hash: str) -> bool:
        with self._db.connect() as conn:
            return (
                conn.execute(
                    "UPDATE app_user SET password_hash = %s WHERE lower(username) = lower(%s)",
                    (password_hash, username),
                ).rowcount
                > 0
            )

    def remove(self, username: str) -> bool:
        with self._db.connect() as conn:
            return conn.execute("DELETE FROM app_user WHERE lower(username) = lower(%s)", (username,)).rowcount > 0


class PostgresPreferenceRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _content(s: PreferenceSet) -> Jsonb:
        return Jsonb(
            {
                "facilities": [[f.type, f.quantity] for f in s.facilities],
                "minSeats": s.min_seats,
                "accessible": s.accessible,
                "slotMinutes": s.slot_minutes,
                "comparisons": [list(c) for c in s.comparisons],
                "profiles": {q.value: [p.a, p.b, p.c, p.d] for q, p in s.profiles},
            }
        )

    @staticmethod
    def _set(row) -> PreferenceSet:
        c = row[3]
        return PreferenceSet(
            id=row[0],
            name=row[1],
            is_default=row[2],
            facilities=tuple(Facility(kind, quantity) for kind, quantity in c["facilities"]),
            min_seats=c["minSeats"],
            accessible=c["accessible"],
            slot_minutes=c["slotMinutes"],
            comparisons=tuple((a, b, value) for a, b, value in c["comparisons"]),
            profiles=tuple((Quantity(q), Profile(*sides)) for q, sides in c["profiles"].items()),
        )

    def sets(self, owner: str) -> list[PreferenceSet]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT id, name, is_default, content FROM preference_set WHERE owner = %s ORDER BY lower(name)",
                (owner,),
            ).fetchall()
        return [self._set(r) for r in rows]

    @staticmethod
    def _clear_default(conn: psycopg.Connection, owner: str, item: PreferenceSet) -> None:
        if item.is_default:
            conn.execute("UPDATE preference_set SET is_default = false WHERE owner = %s AND is_default", (owner,))

    def add(self, owner: str, new: PreferenceSet) -> PreferenceSet:
        with self._db.connect() as conn:
            self._clear_default(conn, owner, new)
            row = conn.execute(
                "INSERT INTO preference_set (owner, name, is_default, content) VALUES (%s, %s, %s, %s) RETURNING id",
                (owner, new.name, new.is_default, self._content(new)),
            ).fetchone()
        return replace(new, id=row[0])

    def replace(self, owner: str, changed: PreferenceSet) -> bool:
        with self._db.connect() as conn:
            known = conn.execute(
                "SELECT 1 FROM preference_set WHERE owner = %s AND id = %s FOR UPDATE", (owner, changed.id)
            ).fetchone()
            if known is None:
                return False
            self._clear_default(conn, owner, changed)
            conn.execute(
                "UPDATE preference_set SET name = %s, is_default = %s, content = %s WHERE id = %s",
                (changed.name, changed.is_default, self._content(changed), changed.id),
            )
            return True

    def remove(self, owner: str, set_id: int) -> bool:
        with self._db.connect() as conn:
            cur = conn.execute("DELETE FROM preference_set WHERE owner = %s AND id = %s", (owner, set_id))
            return cur.rowcount > 0

    def remove_all(self, owner: str) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM preference_set WHERE owner = %s", (owner,))


class PostgresBookingRepository:
    _SELECT = "SELECT event_id, room_id, account, start_ts, end_ts, created_at FROM booking"

    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _booking(r) -> Booking:
        return Booking(r[0], r[1], r[2], _utc(r[3]), _utc(r[4]), _utc(r[5]))

    def add(self, booking: Booking) -> None:
        with self._db.connect() as conn:
            conn.execute(
                """INSERT INTO booking (event_id, room_id, account, start_ts, end_ts, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (
                    booking.event_id,
                    booking.room_id,
                    booking.account,
                    _utc(booking.start),
                    _utc(booking.end),
                    _utc(booking.created_at),
                ),
            )

    def get(self, event_id: str) -> Booking | None:
        with self._db.connect() as conn:
            row = conn.execute(f"{self._SELECT} WHERE event_id = %s", (event_id,)).fetchone()
        return self._booking(row) if row else None

    def ending_after(self, moment: datetime, account: str | None = None) -> list[Booking]:
        with self._db.connect() as conn:
            rows = conn.execute(
                f"{self._SELECT} WHERE end_ts > %s AND (%s::text IS NULL OR account = %s) ORDER BY start_ts, room_id",
                (_utc(moment), account, account),
            ).fetchall()
        return [self._booking(r) for r in rows]

    def remove(self, event_id: str) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM booking WHERE event_id = %s", (event_id,))

    def disown(self, account: str) -> None:
        with self._db.connect() as conn:
            conn.execute("UPDATE booking SET account = NULL WHERE account = %s", (account,))

    def purge(self, before: datetime) -> int:
        with self._db.connect() as conn:
            return conn.execute("DELETE FROM booking WHERE end_ts < %s", (_utc(before),)).rowcount
