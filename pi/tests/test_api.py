from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

client = TestClient(create_app(Settings(simulator=True)))


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["lastReadingAt"]


def test_rooms_and_facilities_from_the_simulator():
    rooms = client.get("/api/v1/rooms").json()
    assert {r["id"] for r in rooms} == {"Room_1", "Room_2", "Room_3"}
    assert {"type": "videoprojector", "quantity": 1} in client.get("/api/v1/rooms/Room_1/facilities").json()


def test_latest_readings_have_units_and_stale_flag():
    latest = client.get("/api/v1/rooms/Room_1/readings/latest").json()
    temp = next(x for x in latest if x["quantity"] == "temperature")
    assert temp["unit"] == "°C" and temp["stale"] is False


def test_unknown_room_is_404_with_error_body():
    r = client.get("/api/v1/rooms/nope/facilities")
    assert r.status_code == 404 and r.json()["code"] == "room_not_found"


def test_events_expose_time_and_room_only():
    now = datetime.now(UTC)
    r = client.get(
        "/api/v1/rooms/Room_3/events", params={"from": now.isoformat(), "to": (now + timedelta(days=3)).isoformat()}
    )
    assert r.status_code == 200
    for e in r.json():
        assert set(e) == {"roomId", "start", "end"}


def test_raw_history_over_24h_needs_buckets():
    now = datetime.now(UTC)
    p = {"from": (now - timedelta(days=2)).isoformat(), "to": now.isoformat()}
    assert client.get("/api/v1/rooms/Room_1/readings", params=p).status_code == 400
    assert client.get("/api/v1/rooms/Room_1/readings", params={**p, "bucketMinutes": 60}).status_code == 200


def test_login_says_so_when_no_admin_is_configured():
    # Simulator mode without an admin account: UI2 opens a demo session on this answer.
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "anything"})
    assert r.status_code == 501 and r.json()["code"] == "login_unavailable"


def test_timestamp_without_offset_is_read_as_utc_not_a_crash():
    r = client.get("/api/v1/rooms/Room_3/events", params={"from": "2026-12-10T10:00:00", "to": "2026-12-11T10:00:00"})
    assert r.status_code == 200
    mixed = client.get(
        "/api/v1/rooms/Room_3/events", params={"from": "2026-12-10T10:00:00", "to": "2026-12-11T10:00:00Z"}
    )
    assert mixed.status_code == 200


def test_invalid_parameters_are_400_with_the_documented_body():
    for params in (
        {"from": "2026-12-10T10:00:00Z", "to": "2026-12-10T11:00:00Z", "quantity": "radon"},
        {"from": "2026-12-10T10:00:00Z", "to": "2026-12-10T11:00:00Z", "bucketMinutes": 0},
        {"from": "yesterday", "to": "now"},
    ):
        r = client.get("/api/v1/rooms/Room_1/readings", params=params)
        assert r.status_code == 400 and set(r.json()) == {"code", "message"}
    assert client.get("/api/v1/rooms/Room_1/events").status_code == 400  # missing from/to


def test_reversed_and_oversized_windows_are_400():
    t = "2026-12-10T10:00:00Z"
    assert (
        client.get("/api/v1/rooms/Room_1/events", params={"from": t, "to": "2026-12-09T10:00:00Z"}).status_code == 400
    )
    assert (
        client.get("/api/v1/rooms/Room_1/events", params={"from": t, "to": "2028-12-10T10:00:00Z"}).status_code == 400
    )


def test_unknown_route_has_the_same_error_shape():
    r = client.get("/api/v1/nothing")
    assert r.status_code == 404 and set(r.json()) == {"code", "message"}


def test_ranking_answers_with_the_contract_fields():
    body = client.get("/api/v1/ranking").json()
    assert set(body) == {"generatedAt", "weights", "consistencyRatio", "rooms", "emptyReason", "excluded"}
    assert {r["room"]["id"] for r in body["rooms"]} == {"Room_1", "Room_2", "Room_3"}
    assert sum(body["weights"].values()) == pytest.approx(1.0)
    first = body["rooms"][0]
    assert set(first) == {"rank", "room", "score", "stale", "freeSlot", "contributions", "missing"}
    assert first["rank"] == 1 and set(first["freeSlot"]) == {"start", "end"}
    assert set(first["contributions"][0]) == {"criterion", "value", "unit", "compliance", "weight", "stale"}
    assert sum(c["compliance"] * c["weight"] for c in first["contributions"]) == pytest.approx(first["score"])


def test_ranking_reads_every_query_format():
    params = {
        "minSeats": 20,
        "facility": ["videoprojector"],
        "compare": ["temperature:airQuality:3", "temperature:sound:1/5"],
        "profile": ["temperature:20,23,,"],
        "accessible": "true",
        "slotMinutes": 90,
    }
    r = client.get("/api/v1/ranking", params=params)
    assert r.status_code == 200, r.json()
    assert [x["room"]["id"] for x in r.json()["rooms"]] == ["Room_1"]


def test_ranking_with_no_match_explains_itself():
    body = client.get("/api/v1/ranking", params={"facility": "telescope"}).json()
    assert body["rooms"] == [] and body["emptyReason"] == "facility"


@pytest.mark.parametrize(
    "params",
    [
        {"slotMinutes": 5},
        {"facility": ":3"},
        {"facility": "computers:many"},
        {"facility": "computers:0"},
        {"compare": "temperature:sound"},
        {"compare": "temperature:sound:lots"},
        {"compare": "temperature:sound:1/0"},
        {"compare": "temperature:sound:nan"},
        {"compare": "temperature:radon:3"},
        {"compare": "temperature:temperature:5"},
        {"profile": "temperature:20,23"},
        {"profile": "radon:1,2,3,4"},
        {"profile": "temperature:a,b,c,d"},
        {"profile": "temperature:24,20,,"},
        {"profile": "temperature:,,,inf"},
        {"to": "2020-01-01T00:00:00Z"},
        {"from": "9999-12-31T23:00:00Z"},
    ],
)
def test_ranking_rejects_bad_parameters_with_400(params):
    r = client.get("/api/v1/ranking", params=params)
    assert r.status_code == 400 and set(r.json()) == {"code", "message"}, r.json()


def test_sensor_status_lists_every_known_sensor():
    status = client.get("/api/v1/sensors/status").json()
    assert {s["roomId"] for s in status} == {"Room_1", "Room_2", "Room_3"}
    assert all(set(s) == {"roomId", "quantity", "lastSeenAt", "stale"} for s in status)


def test_gaps_use_the_contract_field_names():
    t = datetime.now(UTC)
    r = client.get(
        "/api/v1/rooms/Room_1/gaps", params={"from": (t - timedelta(days=1)).isoformat(), "to": t.isoformat()}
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


def test_a_timestamp_that_overflows_when_converted_is_400():
    p = {"from": "9999-12-31T23:00:00-05:00", "to": "9999-12-31T23:30:00-05:00"}
    assert client.get("/api/v1/rooms/Room_1/events", params=p).status_code == 400
