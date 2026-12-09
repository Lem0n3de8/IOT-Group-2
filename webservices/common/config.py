"""Configuration read from environment variables (read at call time so tests can override)."""
from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # .../webservices
DATA_DIR = BASE_DIR / "data"                                # seed file + SQLite files
FACILITIES_FILE = DATA_DIR / "room_facilities_data.json"    # provided project data

_log = logging.getLogger("webservices.config")
_generated_secret: str | None = None


def env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, str(default)))


def seed_timezone_name() -> str:
    """Building time zone, used only to place generated demo bookings at office hours."""
    return env("COMM_CD_SEED_TZ", "Europe/Luxembourg")


def jwt_secret() -> str:
    """HS256 secret shared with the token issuer. No secret is kept in the code (NFR4).

    Without COMM_CD_JWT_SECRET a random secret is generated for this process: the
    services still start, but no externally issued token is accepted (writes fail closed).
    """
    global _generated_secret
    value = os.environ.get("COMM_CD_JWT_SECRET")
    if value:
        return value
    if _generated_secret is None:
        _generated_secret = secrets.token_urlsafe(32)
        _log.warning("COMM_CD_JWT_SECRET is not set: using a random per-process secret; "
                     "write endpoints will reject every externally issued token")
    return _generated_secret


def facilities_file() -> Path:
    return Path(env("COMM_C_SEED_FILE", str(FACILITIES_FILE)))
