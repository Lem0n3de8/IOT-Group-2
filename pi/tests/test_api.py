from datetime import UTC, datetime, timedelta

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
    now = datetime.now(UTC)
    r = client.get(
        "/api/v1/rooms/room-c/events", params={"from": now.isoformat(), "to": (now + timedelta(days=3)).isoformat()}
    )
    assert r.status_code == 200
    for e in r.json():
        assert set(e) == {"roomId", "start", "end"}


def test_raw_history_over_24h_needs_buckets():
    now = datetime.now(UTC)
    p = {"from": (now - timedelta(days=2)).isoformat(), "to": now.isoformat()}
    assert client.get("/api/v1/rooms/room-a/readings", params=p).status_code == 400
    assert client.get("/api/v1/rooms/room-a/readings", params={**p, "bucketMinutes": 60}).status_code == 200


def test_planned_routes_say_so():
    for path in ("/api/v1/ranking",):
        r = client.get(path)
        assert r.status_code == 501 and r.json()["code"] == "not_implemented"
    assert client.post("/api/v1/auth/login").status_code == 501


def test_timestamp_without_offset_is_read_as_utc_not_a_crash():
    r = client.get("/api/v1/rooms/room-c/events", params={"from": "2026-12-10T10:00:00", "to": "2026-12-11T10:00:00"})
    assert r.status_code == 200
    mixed = client.get(
        "/api/v1/rooms/room-c/events", params={"from": "2026-12-10T10:00:00", "to": "2026-12-11T10:00:00Z"}
    )
    assert mixed.status_code == 200


def test_invalid_parameters_are_400_with_the_documented_body():
    for params in (
        {"from": "2026-12-10T10:00:00Z", "to": "2026-12-10T11:00:00Z", "quantity": "radon"},
        {"from": "2026-12-10T10:00:00Z", "to": "2026-12-10T11:00:00Z", "bucketMinutes": 0},
        {"from": "yesterday", "to": "now"},
    ):
        r = client.get("/api/v1/rooms/room-a/readings", params=params)
        assert r.status_code == 400 and set(r.json()) == {"code", "message"}
    assert client.get("/api/v1/rooms/room-a/events").status_code == 400  # missing from/to


def test_reversed_and_oversized_windows_are_400():
    t = "2026-12-10T10:00:00Z"
    assert (
        client.get("/api/v1/rooms/room-a/events", params={"from": t, "to": "2026-12-09T10:00:00Z"}).status_code == 400
    )
    assert (
        client.get("/api/v1/rooms/room-a/events", params={"from": t, "to": "2028-12-10T10:00:00Z"}).status_code == 400
    )


def test_unknown_route_has_the_same_error_shape():
    r = client.get("/api/v1/nothing")
    assert r.status_code == 404 and set(r.json()) == {"code", "message"}


def test_ranking_stub_validates_its_parameters():
    assert client.get("/api/v1/ranking", params={"slotMinutes": 5}).status_code == 400
    assert (
        client.get("/api/v1/ranking", params={"minSeats": 10, "facility": ["projector", "chair:10"]}).status_code == 501
    )


def test_sensor_status_lists_every_known_sensor():
    status = client.get("/api/v1/sensors/status").json()
    assert {s["roomId"] for s in status} == {"room-a", "room-b", "room-c"}
    assert all(set(s) == {"roomId", "quantity", "lastSeenAt", "stale"} for s in status)


def test_gaps_use_the_contract_field_names():
    t = datetime.now(UTC)
    r = client.get(
        "/api/v1/rooms/room-a/gaps", params={"from": (t - timedelta(days=1)).isoformat(), "to": t.isoformat()}
    )
    assert r.status_code == 200 and r.json() == []
    assert (
        client.get(
            "/api/v1/rooms/nope/gaps", params={"from": t.isoformat(), "to": (t + timedelta(days=1)).isoformat()}
        ).status_code
        == 404
    )


def test_health_reports_the_last_sync_and_runs_background_jobs():
    with TestClient(create_app(Settings(simulator=True, gap_scan_interval_s=1))) as live:  # lifespan starts the jobs
        assert live.get("/health").json()["lastSyncAt"] is not None
