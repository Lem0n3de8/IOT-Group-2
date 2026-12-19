"""Contract tests from the consumer's point of view (the Raspberry Pi, Comm C and D).

A minimal reference consumer runs the sync algorithm that docs/comm-c-d-contract.md
requires of the Pi, against both services in process (FastAPI TestClient, no
network). The consumer uses only the HTTP interface, so it works the same against a
running service. These tests pin the parts of the contract the Pi depends on:
  * full sync, then delta / incremental sync after a write, then 410 -> full resync;
  * every timestamp is ISO 8601 UTC (D10, NFR10);
  * calendar events expose room, period and status only (NFR5);
  * every write route answers 401 without a token (NFR4).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from .conftest import ROOMS

UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
TIME_KEYS = {"updated", "created", "dateTime", "timeMin", "timeMax", "start", "end"}
EVENT_KEYS = {"kind", "id", "status", "location", "start", "end", "created", "updated"}
PAGE_SIZE = 10
FORBIDDEN_EVENT_KEYS = {"summary", "description", "organizer", "attendees", "creator",
                        "extendedProperties"}


def _assert_utc(obj) -> None:
    """Every timestamp-valued field anywhere in a JSON body is UTC with a Z suffix."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in TIME_KEYS and isinstance(value, str):
                assert UTC_RE.match(value), f"{key}={value!r} is not ISO 8601 UTC"
            _assert_utc(value)
    elif isinstance(obj, list):
        for item in obj:
            _assert_utc(item)


@pytest.fixture
def fac(fac_app):
    return TestClient(fac_app)


@pytest.fixture
def cal(cal_app):
    return TestClient(cal_app)


# -- reference consumer ------------------------------------------------------------
class FacilitiesConsumer:
    """Comm C: conditional GET for the full list, /changes?since= for deltas."""

    def __init__(self, http):
        self.http, self.rooms, self.version, self.etag = http, {}, None, None

    def full_sync(self):
        r = self.http.get("/api/v1/rooms")
        assert r.status_code == 200
        body = r.json()
        self.rooms = {room["id"]: room for room in body["rooms"]}
        self.version, self.etag = body["version"], r.headers["ETag"]
        return body

    def poll(self) -> int:
        if self.version is None:
            self.full_sync()
            return 200
        r = self.http.get("/api/v1/changes", params={"since": self.version},
                          headers={"If-None-Match": self.etag})
        if r.status_code == 304:
            return 304
        if r.status_code == 410:
            self.full_sync()
            return 410
        assert r.status_code == 200
        body = r.json()
        for room in body["changed"]:
            self.rooms[room["id"]] = room
        for room_id in body["deleted"]:
            self.rooms.pop(room_id, None)
        self.version, self.etag = body["version"], r.headers["ETag"]
        return 200


class CalendarConsumer:
    """Comm D: windowed full sync with paging, then syncToken; 410 -> full resync."""

    def __init__(self, http, room: str):
        self.http, self.room, self.events, self.token = http, room, {}, None
        self.base = f"/calendar/v3/calendars/{room}/events"

    def _pages(self, params):
        page = None
        while True:
            r = self.http.get(self.base, params={**params, **({"pageToken": page} if page else {})})
            if r.status_code == 410:
                return None
            assert r.status_code == 200
            body = r.json()
            yield body
            page = body.get("nextPageToken")
            if not page:
                self.token = body["nextSyncToken"]
                return

    def full_sync(self):
        self.events = {}
        for body in self._pages({"maxResults": PAGE_SIZE}):
            for ev in body["items"]:
                self.events[ev["id"]] = ev

    def poll(self) -> str:
        if self.token is None:
            self.full_sync()
            return "full"
        gone = True
        for body in self._pages({"syncToken": self.token}):
            gone = False
            for ev in body["items"]:
                if ev["status"] == "cancelled":
                    self.events.pop(ev["id"], None)
                else:
                    self.events[ev["id"]] = ev
        if gone:
            self.token = None
            self.full_sync()
            return "resync"
        return "incremental"


# -- tests -------------------------------------------------------------------------
def test_facilities_consumer_full_delta_and_resync(fac, fac_store, admin_headers):
    c = FacilitiesConsumer(fac)
    c.full_sync()
    assert sorted(c.rooms) == ROOMS
    assert c.poll() == 304                                   # nothing changed

    body = {"capacity": 12, "facilities": [{"type": "videoprojector", "quantity": 1}]}
    assert fac.put("/api/v1/rooms/Room_3", json=body, headers=admin_headers).status_code == 200
    assert fac.delete("/api/v1/rooms/Room_5", headers=admin_headers).status_code == 204
    assert c.poll() == 200
    assert c.rooms["Room_3"]["capacity"] == 12
    assert "Room_5" not in c.rooms

    c.version = c.version + 1000                             # e.g. the service was reset
    assert c.poll() == 410
    assert sorted(c.rooms) == ["Room_1", "Room_2", "Room_3", "Room_4"]


def test_calendar_consumer_full_incremental_and_resync(cal, cal_store, editor_headers):
    c = CalendarConsumer(cal, "Room_2")
    assert c.poll() == "full"
    n = len(c.events)
    assert n > PAGE_SIZE                                     # paging was exercised

    sunday = datetime(2024, 11, 3, 9, 0, tzinfo=timezone.utc)
    new = cal.post(c.base, json={"start": {"dateTime": sunday.isoformat()},
                                 "end": {"dateTime": (sunday + timedelta(hours=1)).isoformat()}},
                   headers=editor_headers).json()
    victim = next(iter(c.events))
    assert cal.delete(f"{c.base}/{victim}", headers=editor_headers).status_code == 204
    assert c.poll() == "incremental"
    assert new["id"] in c.events and victim not in c.events
    assert len(c.events) == n

    cal_store.purge_tombstones()
    assert c.poll() == "resync"
    assert len(c.events) == n


def test_all_timestamps_are_utc(fac, cal):
    _assert_utc(fac.get("/api/v1/rooms").json())
    _assert_utc(fac.get("/api/v1/changes", params={"since": 0}).json())
    _assert_utc(cal.get("/calendar/v3/calendars/Room_1/events").json())
    fb = cal.post("/calendar/v3/freeBusy",
                  json={"timeMin": "2024-10-30T00:00:00+01:00", "timeMax": "2024-10-31T00:00:00+01:00",
                        "items": [{"id": r} for r in ROOMS]}).json()
    _assert_utc(fb)
    assert fb["timeMin"] == "2024-10-29T23:00:00Z"
    for item in cal.get("/calendar/v3/calendars").json()["items"]:
        assert item["timeZone"] == "UTC"


def test_events_carry_no_personal_data(cal, editor_headers):
    items = cal.get("/calendar/v3/calendars/Room_1/events", params={"showDeleted": True}).json()["items"]
    assert items
    for ev in items:
        assert set(ev) <= EVENT_KEYS, set(ev) - EVENT_KEYS
    # personal fields sent by a client are dropped, never stored or echoed
    t0 = datetime(2024, 11, 2, 9, 0, tzinfo=timezone.utc)
    body = {"summary": "Meeting with Jane Doe", "organizer": {"email": "jane@example.org"},
            "description": "private", "start": {"dateTime": t0.isoformat()},
            "end": {"dateTime": (t0 + timedelta(hours=1)).isoformat()}}
    created = cal.post("/calendar/v3/calendars/Room_1/events", json=body, headers=editor_headers).json()
    assert not FORBIDDEN_EVENT_KEYS & set(created)
    fetched = cal.get(f"/calendar/v3/calendars/Room_1/events/{created['id']}").json()
    assert not FORBIDDEN_EVENT_KEYS & set(fetched)
    assert "Jane" not in cal.get("/calendar/v3/calendars/Room_1/events.ics").text


@pytest.mark.parametrize("method,path", [
    ("put", "/api/v1/rooms/Room_1"),
    ("delete", "/api/v1/rooms/Room_1"),
])
def test_facilities_writes_need_token(fac, method, path):
    r = fac.request(method.upper(), path, json={"capacity": 1, "facilities": []})
    assert r.status_code == 401


@pytest.mark.parametrize("method,path", [
    ("post", "/calendar/v3/calendars/Room_1/events"),
    ("patch", "/calendar/v3/calendars/Room_1/events/any"),
    ("delete", "/calendar/v3/calendars/Room_1/events/any"),
])
def test_calendar_writes_need_token(cal, method, path):
    t0 = "2024-11-02T09:00:00Z"
    r = cal.request(method.upper(), path, json={"start": {"dateTime": t0}, "end": {"dateTime": t0}})
    assert r.status_code == 401
