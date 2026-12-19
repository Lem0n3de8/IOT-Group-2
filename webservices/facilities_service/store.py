"""SQLite store for room facilities, with a monotonic version counter.

Every write increments the store version and stamps the changed row with it. Deleted
rooms are kept as tombstones so that GET /changes?since=N can report deletions.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from common.timeutil import from_storage, now_utc, to_storage

from .models import RoomInput

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    room_id     TEXT PRIMARY KEY,
    data        TEXT NOT NULL,
    version     INTEGER NOT NULL,
    updated     TEXT NOT NULL,
    deleted     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@dataclass
class RoomRecord:
    room_id: str
    data: RoomInput
    version: int
    updated: datetime
    deleted: bool = False


class FacilitiesStore:
    def __init__(self, path: str = ":memory:", clock: Callable[[], datetime] = now_utc):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._clock = clock
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            self._conn.execute("INSERT OR IGNORE INTO meta VALUES ('version', '0')")
            self._conn.execute("INSERT OR IGNORE INTO meta VALUES ('updated', ?)",
                               (to_storage(self._clock()),))

    # -- reads ---------------------------------------------------------------
    def version(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key='version'").fetchone()
            return int(row["value"])

    def last_modified(self) -> datetime:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key='updated'").fetchone()
            return from_storage(row["value"])

    def is_empty(self) -> bool:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0

    def list_rooms(self) -> list[RoomRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM rooms WHERE deleted=0 ORDER BY room_id").fetchall()
        return [self._record(r) for r in rows]

    def get_room(self, room_id: str) -> RoomRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM rooms WHERE room_id=? AND deleted=0", (room_id,)).fetchone()
        return self._record(row) if row else None

    def changes_since(self, since: int) -> tuple[int, list[RoomRecord], list[str]]:
        with self._lock:
            version = self.version()
            rows = self._conn.execute(
                "SELECT * FROM rooms WHERE version>? ORDER BY version", (since,)).fetchall()
        changed = [self._record(r) for r in rows if not r["deleted"]]
        deleted = [r["room_id"] for r in rows if r["deleted"]]
        return version, changed, deleted

    # -- writes --------------------------------------------------------------
    def upsert(self, room_id: str, data: RoomInput) -> tuple[RoomRecord, bool]:
        """Create or replace a room (name, capacity, accessible, facilities). Returns (record, created)."""
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT deleted FROM rooms WHERE room_id=?", (room_id,)).fetchone()
            created = existing is None or bool(existing["deleted"])
            version, now = self._bump()
            self._conn.execute(
                "INSERT INTO rooms(room_id, data, version, updated, deleted) "
                "VALUES (?,?,?,?,0) ON CONFLICT(room_id) DO UPDATE SET "
                "data=excluded.data, version=excluded.version, "
                "updated=excluded.updated, deleted=0",
                (room_id, data.model_dump_json(), version, now))
        return self.get_room(room_id), created

    def delete(self, room_id: str) -> bool:
        with self._lock, self._conn:
            if self._conn.execute("SELECT 1 FROM rooms WHERE room_id=? AND deleted=0",
                                  (room_id,)).fetchone() is None:
                return False
            version, now = self._bump()
            self._conn.execute("UPDATE rooms SET deleted=1, version=?, updated=? WHERE room_id=?",
                               (version, now, room_id))
        return True

    def seed(self, rooms: dict[str, RoomInput]) -> None:
        for room_id, data in sorted(rooms.items()):
            self.upsert(room_id, data)

    # -- internals -----------------------------------------------------------
    def _bump(self) -> tuple[int, str]:
        version = self.version() + 1
        now = to_storage(self._clock())
        self._conn.execute("UPDATE meta SET value=? WHERE key='version'", (str(version),))
        self._conn.execute("UPDATE meta SET value=? WHERE key='updated'", (now,))
        return version, now

    @staticmethod
    def _record(row: sqlite3.Row) -> RoomRecord:
        return RoomRecord(
            room_id=row["room_id"],
            data=RoomInput.model_validate(json.loads(row["data"])),
            version=row["version"],
            updated=from_storage(row["updated"]),
            deleted=bool(row["deleted"]),
        )
