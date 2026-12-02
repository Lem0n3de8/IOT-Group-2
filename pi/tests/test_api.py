from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

client = TestClient(create_app(Settings(simulator=True)))


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["lastReadingAt"]


def test_rooms_and_facilities_from_the_simulator():
    rooms = client.get("/api/v1/rooms").json()
    assert {r["id"] for r in rooms} == {"room-a", "room-b", "room-c"}
    assert {"type": "projector", "quantity": 1} in client.get("/api/v1/rooms/room-a/facilities").json()


def test_latest_readings_have_units_and_stale_flag():
    latest = client.get("/api/v1/rooms/room-a/readings/latest").json()
    temp = next(x for x in latest if x["quantity"] == "temperature")
    assert temp["unit"] == "°C" and temp["stale"] is False


def test_unknown_room_is_404_with_error_body():
    r = client.get("/api/v1/rooms/nope/facilities")
    assert r.status_code == 404 and r.json()["code"] == "room_not_found"


def test_events_expose_time_and_room_only():
    now = datetime.now(timezone.utc)
    r = client.get("/api/v1/rooms/room-c/events", params={"from": now.isoformat(), "to": (now + timedelta(days=3)).isoformat()})
    assert r.status_code == 200
    for e in r.json():
        assert set(e) == {"roomId", "start", "end"}


def test_raw_history_over_24h_needs_buckets():
    now = datetime.now(timezone.utc)
    p = {"from": (now - timedelta(days=2)).isoformat(), "to": now.isoformat()}
    assert client.get("/api/v1/rooms/room-a/readings", params=p).status_code == 400
    assert client.get("/api/v1/rooms/room-a/readings", params={**p, "bucketMinutes": 60}).status_code == 200


def test_planned_routes_say_so():
    for path in ("/api/v1/ranking", "/api/v1/criteria", "/api/v1/sensors/status"):
        r = client.get(path)
        assert r.status_code == 501 and r.json()["code"] == "not_implemented"
    assert client.post("/api/v1/auth/login").status_code == 501
