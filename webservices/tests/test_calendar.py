from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from calendar_service.app import create_app
from calendar_service.store import CalendarStore, EventRecord
from common.timeutil import UTC, parse_rfc3339, seed_tz

from .conftest import ROOMS

TZ = seed_tz()
DAY_START = "2024-10-30T00:00:00+01:00"
DAY_END = "2024-10-31T00:00:00+01:00"


def test_calendar_list(cal_client):
    items = cal_client.get("/calendar/v3/calendars").json()["items"]
    assert [c["id"] for c in items] == ROOMS
    assert items[0]["timeZone"] == "UTC"


def test_events_time_window(cal_client):
    r = cal_client.get("/calendar/v3/calendars/Room_1/events",
                       params={"timeMin": DAY_START, "timeMax": DAY_END, "orderBy": "startTime"})
    assert r.status_code == 200
    body = r.json()
    assert body["kind"] == "calendar#events"
    assert body["items"], "seed should create bookings on a weekday"
    lo, hi = parse_rfc3339(DAY_START), parse_rfc3339(DAY_END)
    starts = []
    for ev in body["items"]:
        s, e = parse_rfc3339(ev["start"]["dateTime"]), parse_rfc3339(ev["end"]["dateTime"])
        assert e > lo and s < hi
        assert ev["location"] == "Room_1"
        assert ev["start"]["dateTime"].endswith("Z") and ev["start"]["timeZone"] == "UTC"
        starts.append(s)
    assert starts == sorted(starts)
    assert "nextSyncToken" in body


def test_paging_returns_everything_once(cal_client):
    full = cal_client.get("/calendar/v3/calendars/Room_2/events").json()
    ids, token, pages = [], None, 0
    while True:
        params = {"maxResults": 3, **({"pageToken": token} if token else {})}
        body = cal_client.get("/calendar/v3/calendars/Room_2/events", params=params).json()
        pages += 1
        ids += [e["id"] for e in body["items"]]
        token = body.get("nextPageToken")
        if not token:
            assert "nextSyncToken" in body
            break
        assert "nextSyncToken" not in body
    assert pages > 1
    assert ids == [e["id"] for e in full["items"]]


def test_synctoken_with_timemin_is_400(cal_client):
    tok = cal_client.get("/calendar/v3/calendars/Room_1/events").json()["nextSyncToken"]
    r = cal_client.get("/calendar/v3/calendars/Room_1/events",
                       params={"syncToken": tok, "timeMin": DAY_START})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == 400


def _booking(start: datetime, hours: int = 1) -> dict:
    return {"start": {"dateTime": start.isoformat(), "timeZone": "Europe/Luxembourg"},
            "end": {"dateTime": (start + timedelta(hours=hours)).isoformat(), "timeZone": "Europe/Luxembourg"}}


def test_incremental_sync_reports_insert_patch_delete(cal_client, editor_headers):
    base = "/calendar/v3/calendars/Room_3/events"
    first = cal_client.get(base).json()
    tok = first["nextSyncToken"]

    # nothing changed yet
    empty = cal_client.get(base, params={"syncToken": tok}).json()
    assert empty["items"] == [] and empty["nextSyncToken"] == tok

    # insert on a Sunday (seed leaves weekends free, so no conflict)
    sunday = datetime(2024, 11, 3, 10, 0, tzinfo=TZ)
    new = cal_client.post(base, json=_booking(sunday), headers=editor_headers)
    assert new.status_code == 200, new.text
    new_id = new.json()["id"]

    existing = first["items"]
    patched_id, deleted_id = existing[0]["id"], existing[1]["id"]
    r = cal_client.patch(f"{base}/{patched_id}", json={"status": "tentative"}, headers=editor_headers)
    assert r.status_code == 200 and r.json()["status"] == "tentative"
    assert cal_client.delete(f"{base}/{deleted_id}", headers=editor_headers).status_code == 204
    assert cal_client.delete(f"{base}/{deleted_id}", headers=editor_headers).status_code == 410

    delta = cal_client.get(base, params={"syncToken": tok}).json()
    by_id = {e["id"]: e for e in delta["items"]}
    assert set(by_id) == {new_id, patched_id, deleted_id}
    assert by_id[deleted_id]["status"] == "cancelled"
    assert by_id[patched_id]["status"] == "tentative"

    # cancelled events are hidden from normal listing but visible with showDeleted
    listed = {e["id"] for e in cal_client.get(base).json()["items"]}
    assert deleted_id not in listed
    listed_all = {e["id"] for e in cal_client.get(base, params={"showDeleted": True}).json()["items"]}
    assert deleted_id in listed_all

    # the new token sees nothing further
    again = cal_client.get(base, params={"syncToken": delta["nextSyncToken"]}).json()
    assert again["items"] == []


def test_invalid_or_expired_tokens_are_410(cal_client, cal_store):
    base = "/calendar/v3/calendars/Room_1/events"
    assert cal_client.get(base, params={"syncToken": "garbage"}).status_code == 410
    other = cal_client.get("/calendar/v3/calendars/Room_2/events").json()["nextSyncToken"]
    assert cal_client.get(base, params={"syncToken": other}).status_code == 410
    tok = cal_client.get(base).json()["nextSyncToken"]
    cal_store.purge_tombstones()
    r = cal_client.get(base, params={"syncToken": tok})
    assert r.status_code == 410
    assert r.json()["error"]["errors"][0]["reason"] == "fullSyncRequired"


def test_write_auth_and_conflicts(cal_client, editor_headers):
    base = "/calendar/v3/calendars/Room_4/events"
    sunday = datetime(2024, 11, 3, 9, 0, tzinfo=TZ)
    assert cal_client.post(base, json=_booking(sunday)).status_code == 401
    assert cal_client.post(base, json=_booking(sunday), headers=editor_headers).status_code == 200
    overlap = cal_client.post(base, json=_booking(sunday + timedelta(minutes=30)), headers=editor_headers)
    assert overlap.status_code == 409
    bad = _booking(sunday + timedelta(hours=5))
    bad["end"]["dateTime"] = bad["start"]["dateTime"]
    assert cal_client.post(base, json=bad, headers=editor_headers).status_code == 400
    assert cal_client.post("/calendar/v3/calendars/Nope/events", json=_booking(sunday),
                           headers=editor_headers).status_code == 404


def test_freebusy_merges_overlaps():
    store = CalendarStore(":memory:")
    store.add_calendar("R", "R", "UTC")
    d = datetime(2024, 10, 30, tzinfo=UTC)
    for h0, h1 in [(9, 11), (10, 12), (12, 13), (15, 16)]:      # 9-13 merged, 15-16 separate
        store.insert(EventRecord(id="", calendar_id="R", start=d.replace(hour=h0), end=d.replace(hour=h1)),
                     check_conflict=False)
    client = TestClient(create_app(store))
    body = {"timeMin": d.replace(hour=8).isoformat(), "timeMax": d.replace(hour=20).isoformat(),
            "items": [{"id": "R"}, {"id": "Missing"}]}
    r = client.post("/calendar/v3/freeBusy", json=body).json()
    busy = r["calendars"]["R"]["busy"]
    assert [(b["start"][11:16], b["end"][11:16]) for b in busy] == [("09:00", "13:00"), ("15:00", "16:00")]
    assert r["calendars"]["Missing"]["errors"][0]["reason"] == "notFound"


def test_ics_export(cal_client):
    events = cal_client.get("/calendar/v3/calendars/Room_5/events",
                            params={"timeMin": DAY_START, "timeMax": DAY_END}).json()["items"]
    r = cal_client.get("/calendar/v3/calendars/Room_5/events.ics",
                       params={"timeMin": DAY_START, "timeMax": DAY_END})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    text = r.text
    assert text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    assert text.endswith("END:VCALENDAR\r\n")
    assert "SUMMARY:Busy" in text
    assert text.count("BEGIN:VEVENT") == len(events) == text.count("END:VEVENT")
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
