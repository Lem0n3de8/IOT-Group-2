"""SQLite store for room calendars.

Each change (insert / patch / cancel) stamps the event with a new value of a global,
monotonic sequence number `seq`. Incremental sync = "all events of this calendar with
seq > the seq encoded in the client's syncToken". Deletions are soft (status
"cancelled") so they are visible to incremental sync; purge_tombstones() removes them
and invalidates older sync tokens (the API then answers 410 Gone, as Google does).

Privacy (NFR5): an event holds only its room, time period and status. No title,
description, organizer or attendee is stored, so none can leak through Comm D.
"""
from __future__ import annotations

import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from common.timeutil import from_storage, now_utc, to_storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS calendars (
    id          TEXT PRIMARY KEY,
    summary     TEXT NOT NULL,
    timezone    TEXT NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id           TEXT PRIMARY KEY,
    calendar_id  TEXT NOT NULL REFERENCES calendars(id),
    start_utc    TEXT NOT NULL,
    end_utc      TEXT NOT NULL,
    status       TEXT NOT NULL,
    created      TEXT NOT NULL,
    updated      TEXT NOT NULL,
    seq          INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_cal_start ON events(calendar_id, start_utc, id);
CREATE INDEX IF NOT EXISTS ix_events_cal_seq   ON events(calendar_id, seq);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

ACTIVE = ("confirmed", "tentative")


class NotFound(Exception):
    pass


class Conflict(Exception):
    """The room is already booked during the requested period."""


class Gone(Exception):
    """The event was already cancelled."""


@dataclass
class EventRecord:
    id: str
    calendar_id: str
    start: datetime
    end: datetime
    status: str = "confirmed"
    created: Optional[datetime] = None
    updated: Optional[datetime] = None
    seq: int = 0


@dataclass
class CalendarRecord:
    id: str
    summary: str
    timezone: str
    description: Optional[str] = None


class CalendarStore:
    def __init__(self, path: str = ":memory:", clock: Callable[[], datetime] = now_utc):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._clock = clock
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            self._conn.execute("INSERT OR IGNORE INTO meta VALUES ('seq', '0')")
            self._conn.execute("INSERT OR IGNORE INTO meta VALUES ('min_sync_seq', '0')")

    # -- calendars -----------------------------------------------------------
    def add_calendar(self, cal_id: str, summary: str, timezone: str,
                     description: str | None = None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO calendars VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "summary=excluded.summary, timezone=excluded.timezone, description=excluded.description",
                (cal_id, summary, timezone, description))

    def list_calendars(self) -> list[CalendarRecord]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM calendars ORDER BY id").fetchall()
        return [CalendarRecord(r["id"], r["summary"], r["timezone"], r["description"]) for r in rows]

    def get_calendar(self, cal_id: str) -> CalendarRecord | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM calendars WHERE id=?", (cal_id,)).fetchone()
        return CalendarRecord(r["id"], r["summary"], r["timezone"], r["description"]) if r else None

    def is_empty(self) -> bool:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM calendars").fetchone()[0] == 0

    # -- sequence ------------------------------------------------------------
    def current_seq(self) -> int:
        return int(self._meta("seq"))

    def min_sync_seq(self) -> int:
        return int(self._meta("min_sync_seq"))

    def last_updated(self, cal_id: str) -> datetime | None:
        with self._lock:
            r = self._conn.execute("SELECT MAX(updated) FROM events WHERE calendar_id=?",
                                   (cal_id,)).fetchone()
        return from_storage(r[0]) if r and r[0] else None

    # -- queries -------------------------------------------------------------
    def get_event(self, cal_id: str, event_id: str) -> EventRecord | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM events WHERE calendar_id=? AND id=?",
                                   (cal_id, event_id)).fetchone()
        return self._record(r) if r else None

    def list_window(self, cal_id: str, time_min: datetime | None, time_max: datetime | None,
                    show_deleted: bool, after: tuple[str, str] | None, limit: int) -> list[EventRecord]:
        """Events overlapping [time_min, time_max), ordered by (start, id), keyset-paged
        after the (start_utc, id) pair `after`."""
        sql = ["SELECT * FROM events WHERE calendar_id=?"]
        args: list = [cal_id]
        if time_min is not None:
            sql.append("AND end_utc > ?")
            args.append(to_storage(time_min))
        if time_max is not None:
            sql.append("AND start_utc < ?")
            args.append(to_storage(time_max))
        if not show_deleted:
            sql.append("AND status != 'cancelled'")
        if after is not None:
            sql.append("AND (start_utc > ? OR (start_utc = ? AND id > ?))")
            args.extend([after[0], after[0], after[1]])
        sql.append("ORDER BY start_utc, id LIMIT ?")
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(" ".join(sql), args).fetchall()
        return [self._record(r) for r in rows]

    def list_changes(self, cal_id: str, after_seq: int, upto_seq: int, limit: int) -> list[EventRecord]:
        """Events (including cancelled ones) changed in (after_seq, upto_seq], by seq."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE calendar_id=? AND seq>? AND seq<=? ORDER BY seq LIMIT ?",
                (cal_id, after_seq, upto_seq, limit)).fetchall()
        return [self._record(r) for r in rows]

    def busy(self, cal_id: str, time_min: datetime, time_max: datetime) -> list[tuple[datetime, datetime]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT start_utc, end_utc FROM events WHERE calendar_id=? AND status IN (?,?) "
                "AND end_utc > ? AND start_utc < ? ORDER BY start_utc",
                (cal_id, *ACTIVE, to_storage(time_min), to_storage(time_max))).fetchall()
        return [(from_storage(r[0]), from_storage(r[1])) for r in rows]

    # -- writes --------------------------------------------------------------
    def insert(self, rec: EventRecord, check_conflict: bool = True) -> EventRecord:
        with self._lock, self._conn:
            if self.get_calendar(rec.calendar_id) is None:
                raise NotFound(rec.calendar_id)
            if rec.end <= rec.start:
                raise ValueError("end must be after start")
            if check_conflict and rec.status in ACTIVE:
                self._check_conflict(rec.calendar_id, rec.start, rec.end, exclude=None)
            seq, now = self._bump()
            rec.id = rec.id or uuid.uuid4().hex
            rec.created = rec.updated = from_storage(now)
            rec.seq = seq
            self._conn.execute(
                "INSERT INTO events(id, calendar_id, start_utc, end_utc, status, created, updated, seq) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (rec.id, rec.calendar_id, to_storage(rec.start), to_storage(rec.end),
                 rec.status, now, now, seq))
        return rec

    def patch(self, cal_id: str, event_id: str, changes: dict) -> EventRecord:
        """Apply changes (keys among start, end, status)."""
        with self._lock, self._conn:
            rec = self.get_event(cal_id, event_id)
            if rec is None:
                raise NotFound(event_id)
            for key, value in changes.items():
                setattr(rec, key, value)
            if rec.end <= rec.start:
                raise ValueError("end must be after start")
            if rec.status in ACTIVE:
                self._check_conflict(cal_id, rec.start, rec.end, exclude=event_id)
            seq, now = self._bump()
            self._conn.execute(
                "UPDATE events SET start_utc=?, end_utc=?, status=?, updated=?, seq=? WHERE id=?",
                (to_storage(rec.start), to_storage(rec.end), rec.status, now, seq, event_id))
        return self.get_event(cal_id, event_id)

    def cancel(self, cal_id: str, event_id: str) -> None:
        with self._lock:
            rec = self.get_event(cal_id, event_id)
            if rec is None:
                raise NotFound(event_id)
            if rec.status == "cancelled":
                raise Gone(event_id)
            self.patch(cal_id, event_id, {"status": "cancelled"})

    def purge_tombstones(self) -> int:
        """Physically delete cancelled events. Sync tokens issued before now become
        invalid (clients get 410 and must do a full sync)."""
        with self._lock, self._conn:
            n = self._conn.execute("DELETE FROM events WHERE status='cancelled'").rowcount
            # Advance seq so every token issued so far (s <= old seq) is now < min_sync_seq,
            # while tokens issued after the purge (s >= new seq) stay valid.
            seq, _ = self._bump()
            self._conn.execute("UPDATE meta SET value=? WHERE key='min_sync_seq'", (str(seq),))
        return n

    # -- internals -----------------------------------------------------------
    def _meta(self, key: str) -> str:
        with self._lock:
            return self._conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()[0]

    def _bump(self) -> tuple[int, str]:
        seq = self.current_seq() + 1
        self._conn.execute("UPDATE meta SET value=? WHERE key='seq'", (str(seq),))
        return seq, to_storage(self._clock())

    def _check_conflict(self, cal_id: str, start: datetime, end: datetime, exclude: str | None) -> None:
        row = self._conn.execute(
            "SELECT id FROM events WHERE calendar_id=? AND status IN (?,?) AND start_utc < ? "
            "AND end_utc > ? AND id != ? LIMIT 1",
            (cal_id, *ACTIVE, to_storage(end), to_storage(start), exclude or "")).fetchone()
        if row is not None:
            raise Conflict(row[0])

    @staticmethod
    def _record(r: sqlite3.Row) -> EventRecord:
        return EventRecord(
            id=r["id"], calendar_id=r["calendar_id"],
            start=from_storage(r["start_utc"]), end=from_storage(r["end_utc"]),
            status=r["status"],
            created=from_storage(r["created"]), updated=from_storage(r["updated"]),
            seq=r["seq"],
        )
