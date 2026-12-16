"""Comm. C and D: the facilities and calendar web services (docs/comm-c-d-contract.md, owner: web services).

The Pi pulls; both reads are public. Every problem raises (``OSError`` or ``ValueError``) so that ``SyncService``
keeps the last good data: a partial or misread calendar would make busy rooms look free.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import urlopen

from app.domain.models import CalendarEvent, Facility, Room

BOOKED = {"confirmed", "tentative"}  # both make a room busy
MAX_BYTES = 5_000_000
MAX_PAGES = 100
Get = Callable[[str], dict]


def get_json(url: str, timeout_s: float = 10.0) -> dict:
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"only http(s) addresses are allowed, got {url!r}")
    with urlopen(url, timeout=timeout_s) as response:  # noqa: S310  # nosec B310
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f"answer from {url} is larger than {MAX_BYTES} bytes")
    return json.loads(body)


class HttpFacilities:
    """Comm. C. Asked at most every ``max_age_s`` (the service's cache time), in between the last answer counts."""

    def __init__(
        self, base_url: str, get: Get = get_json, max_age_s: int = 900, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/api/v1/rooms"
        self._get, self._max_age, self._clock = get, max_age_s, clock
        self._cached: tuple[list[Room], dict[str, list[Facility]]] | None = None
        self._read_at = 0.0

    def fetch(self) -> tuple[list[Room], dict[str, list[Facility]]]:
        if self._cached is not None and self._clock() - self._read_at < self._max_age:
            return self._cached
        answer = self._get(self._url)
        try:
            rooms, facilities = [], {}
            for r in answer["rooms"]:
                room = Room(str(r["id"]), str(r["name"]), int(r["capacity"]), bool(r.get("accessible", False)))
                rooms.append(room)
                facilities[room.id] = [Facility(str(f["type"]), int(f["quantity"])) for f in r["facilities"]]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"unexpected facilities answer: {exc!r}") from exc
        if not rooms:
            raise ValueError("the facilities service lists no rooms")
        self._cached, self._read_at = (rooms, facilities), self._clock()
        return self._cached


class HttpCalendar:
    """Comm. D: one calendar per room, read for the whole window on every sync. Time and room only (NFR5)."""

    def __init__(self, base_url: str, get: Get = get_json) -> None:
        self._url, self._get = f"{base_url.rstrip('/')}/calendar/v3/calendars", get

    def fetch(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        try:
            events = []
            for calendar in self._get(self._url)["items"]:
                events += self._room_events(str(calendar["id"]), start, end)
            return events
        except (KeyError, TypeError) as exc:
            raise ValueError(f"unexpected calendar answer: {exc!r}") from exc

    def _room_events(self, room_id: str, start: datetime, end: datetime) -> list[CalendarEvent]:
        query = {"timeMin": _stamp(start), "timeMax": _stamp(end), "maxResults": 2500}
        events = []
        for _ in range(MAX_PAGES):
            page = self._get(f"{self._url}/{quote(room_id, safe='')}/events?{urlencode(query)}")
            for item in page["items"]:
                if item["status"] not in BOOKED:
                    continue
                begins, ends = _time(item["start"]["dateTime"]), _time(item["end"]["dateTime"])
                if ends > begins:
                    events.append(CalendarEvent(room_id, begins, ends))
            if not page.get("nextPageToken"):
                return events
            query["pageToken"] = page["nextPageToken"]
        raise ValueError(f"calendar of {room_id} has more than {MAX_PAGES} pages")


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _time(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError(f"time without offset: {text}")
    return value.astimezone(UTC)
