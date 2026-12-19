"""ISO 8601 / RFC 3339 time helpers.

Project rule (docs/architecture.md D10, NFR10): every timestamp is UTC, ISO 8601.
  * Databases store "+00:00" strings with second precision, so lexicographic order is
    chronological order.
  * API responses use the "Z" suffix (e.g. 2024-10-29T09:00:00Z).
The building time zone (seed_tz) is used only by the demo-data seeder, to place
bookings at local office hours.
"""
from __future__ import annotations

from datetime import datetime, timezone, tzinfo
from email.utils import format_datetime
from zoneinfo import ZoneInfo

from . import config

UTC = timezone.utc


def seed_tz() -> ZoneInfo:
    return ZoneInfo(config.seed_timezone_name())


def now_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def parse_rfc3339(value: str, assume_tz: tzinfo | None = None) -> datetime:
    """Parse an RFC 3339 / ISO 8601 string into an aware datetime.

    A trailing "Z" is accepted. A value without offset is read in `assume_tz`
    (default UTC).
    """
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=assume_tz or UTC)
    return dt


def to_storage(dt: datetime) -> str:
    """Canonical UTC string used in databases."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(microsecond=0).isoformat()


def from_storage(value: str) -> datetime:
    return datetime.fromisoformat(value)


def to_rfc3339(dt: datetime) -> str:
    """Render for an API response: UTC with a "Z" suffix."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_http_date(dt: datetime) -> str:
    """RFC 7231 IMF-fixdate, for Last-Modified headers."""
    return format_datetime(dt.astimezone(UTC), usegmt=True)


def to_ics(dt: datetime) -> str:
    """RFC 5545 UTC DATE-TIME (e.g. 20241029T080000Z)."""
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
