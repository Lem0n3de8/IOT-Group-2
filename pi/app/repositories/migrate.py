"""Apply the versioned SQL files in ``migrations/`` in order, once each.

A schema change is a new file, never an edit of an applied one. Applied files are recorded in
``schema_migration`` with a checksum; a changed file that was already applied is an error, not silently skipped.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from app.repositories.postgres import Database

log = logging.getLogger(__name__)
MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


class MigrationError(Exception):
    pass


def migrate(db: Database, directory: Path = MIGRATIONS) -> list[str]:
    """Return the names of the files applied by this call."""
    applied_now: list[str] = []
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(727274)")  # two starting services must not migrate at once
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migration (
                          name text PRIMARY KEY, checksum text NOT NULL,
                          applied_at timestamptz NOT NULL DEFAULT now())""")
        done = dict(conn.execute("SELECT name, checksum FROM schema_migration").fetchall())
        for path in sorted(directory.glob("*.sql")):
            text = path.read_text()
            checksum = hashlib.sha256(text.encode()).hexdigest()
            if path.name in done:
                if done[path.name] != checksum:
                    raise MigrationError(f"{path.name} was changed after it was applied; add a new migration instead")
                continue
            conn.execute(text)
            conn.execute("INSERT INTO schema_migration (name, checksum) VALUES (%s, %s)", (path.name, checksum))
            applied_now.append(path.name)
            log.info("applied migration %s", path.name)
    return applied_now
