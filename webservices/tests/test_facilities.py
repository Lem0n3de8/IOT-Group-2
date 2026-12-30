import json

import pytest

from common import config
from common.auth import ROLE_CALENDAR_EDITOR, issue_token
from facilities_service.seed import load_facilities_file, strip_trailing_commas


# -- seed loader ----------------------------------------------------------------
def test_provided_file_is_not_strict_json():
    with pytest.raises(json.JSONDecodeError):
        json.loads(config.FACILITIES_FILE.read_text())


def test_seed_loader_tolerates_trailing_commas():
    rooms = load_facilities_file(config.FACILITIES_FILE)
    assert sorted(rooms) == ["Room_1", "Room_2", "Room_3", "Room_4", "Room_5"]
    assert rooms["Room_1"].capacity == 62
    assert [(f.type, f.quantity) for f in rooms["Room_1"].facilities] == [("videoprojector", 1)]
    room2 = {f.type: f.quantity for f in rooms["Room_2"].facilities}
    assert rooms["Room_2"].capacity == 23
    assert room2 == {"computers": 20, "robots_for_training": 10, "videoprojector": 1}


def test_false_boolean_facility_is_left_out():
    from facilities_service.models import RoomInput
    room = RoomInput.from_raw({"seating_capacity": 4, "videoprojector": False, "computers": 0})
    assert room.capacity == 4 and room.facilities == []


def test_accessible_key_is_a_room_attribute_not_a_facility():
    from facilities_service.models import RoomInput
    room = RoomInput.from_raw({"seating_capacity": 4, "accessible": True, "videoprojector": True})
    assert room.accessible is True
    assert [f.type for f in room.facilities] == ["videoprojector"]
    assert RoomInput.from_raw({"seating_capacity": 4}).accessible is False


def test_provided_file_marks_accessible_rooms():
    rooms = load_facilities_file(config.FACILITIES_FILE)
    assert {name for name, room in rooms.items() if room.accessible} == {
        "Room_1", "Room_2", "Room_3", "Room_4"}
    assert not any(f.type == "accessible" for room in rooms.values() for f in room.facilities)


def test_strip_trailing_commas_leaves_strings_alone():
    text = '{"a": "x,}", "b": [1, 2,], }'
    assert json.loads(strip_trailing_commas(text)) == {"a": "x,}", "b": [1, 2]}


# -- reads ----------------------------------------------------------------------
def test_list_rooms_headers_and_links(fac_client):
    r = fac_client.get("/api/v1/rooms")
    assert r.status_code == 200
    body = r.json()
    assert len(body["rooms"]) == 5
    assert r.headers["ETag"] == f'"v{body["version"]}"'
    assert r.headers["Cache-Control"] == "public, max-age=900"
    assert "Last-Modified" in r.headers
    room = body["rooms"][0]
    assert set(room) == {"id", "name", "capacity", "accessible", "facilities", "version",
                         "updated", "links"}
    assert room["name"] == "Room_1" and room["capacity"] == 62
    assert room["accessible"] is True
    assert room["updated"].endswith("Z")
    assert room["links"] == {"self": "/api/v1/rooms/Room_1",
                             "facilities": "/api/v1/rooms/Room_1/facilities",
                             "calendar": "/calendar/v3/calendars/Room_1/events"}


def test_conditional_get_returns_304(fac_client):
    etag = fac_client.get("/api/v1/rooms").headers["ETag"]
    r = fac_client.get("/api/v1/rooms", headers={"If-None-Match": etag})
    assert r.status_code == 304
    assert r.content == b""
    assert r.headers["ETag"] == etag


def test_room_and_facilities_endpoints(fac_client):
    room = fac_client.get("/api/v1/rooms/Room_2").json()
    assert room["capacity"] == 23
    assert {"type": "computers", "quantity": 20} in room["facilities"]
    assert fac_client.get("/api/v1/rooms/Room_2/facilities").json() == room["facilities"]
    r = fac_client.get("/api/v1/rooms/Nope")
    assert r.status_code == 404


# -- writes and auth ------------------------------------------------------------
NEW_FAC = {"capacity": 70, "facilities": [{"type": "videoprojector", "quantity": 1},
                                         {"type": "computers", "quantity": 5}]}


def test_duplicate_facility_type_is_422(fac_client, admin_headers):
    body = {"capacity": 5, "facilities": [{"type": "computers", "quantity": 1},
                                          {"type": "computers", "quantity": 2}]}
    assert fac_client.put("/api/v1/rooms/Room_1", json=body, headers=admin_headers).status_code == 422


def test_write_requires_token(fac_client):
    assert fac_client.put("/api/v1/rooms/Room_1", json=NEW_FAC).status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert fac_client.put("/api/v1/rooms/Room_1", json=NEW_FAC, headers=bad).status_code == 401
    wrong_role = {"Authorization": f"Bearer {issue_token('x', [ROLE_CALENDAR_EDITOR])}"}
    assert fac_client.put("/api/v1/rooms/Room_1", json=NEW_FAC,
                          headers=wrong_role).status_code == 403
    assert fac_client.delete("/api/v1/rooms/Room_1").status_code == 401


def test_put_changes_etag_and_delta(fac_client, admin_headers):
    first = fac_client.get("/api/v1/rooms")
    v0, etag0 = first.json()["version"], first.headers["ETag"]

    r = fac_client.put("/api/v1/rooms/Room_1", json=NEW_FAC, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["capacity"] == 70
    assert r.json()["name"] == "Room_1"

    # old ETag no longer matches
    assert fac_client.get("/api/v1/rooms", headers={"If-None-Match": etag0}).status_code == 200

    delta = fac_client.get("/api/v1/changes", params={"since": v0}).json()
    assert delta["version"] == v0 + 1
    assert [room["id"] for room in delta["changed"]] == ["Room_1"]
    assert delta["deleted"] == []


def test_filter_rooms_by_seeded_accessible_flag(fac_client):
    only = fac_client.get("/api/v1/rooms", params={"accessible": "true"}).json()["rooms"]
    assert [room["id"] for room in only] == ["Room_1", "Room_2", "Room_3", "Room_4"]
    others = fac_client.get("/api/v1/rooms", params={"accessible": "false"}).json()["rooms"]
    assert [room["id"] for room in others] == ["Room_5"]
    assert len(fac_client.get("/api/v1/rooms").json()["rooms"]) == 5


def test_put_accessible_and_filter_rooms(fac_client, admin_headers):
    r = fac_client.put("/api/v1/rooms/Room_5", json={**NEW_FAC, "accessible": True},
                       headers=admin_headers)
    assert r.status_code == 200 and r.json()["accessible"] is True
    assert fac_client.get("/api/v1/rooms/Room_5").json()["accessible"] is True

    only = fac_client.get("/api/v1/rooms", params={"accessible": "true"}).json()["rooms"]
    assert [room["id"] for room in only] == ["Room_1", "Room_2", "Room_3", "Room_4", "Room_5"]
    assert fac_client.get("/api/v1/rooms", params={"accessible": "false"}).json()["rooms"] == []

    # a PUT without the flag resets it to false (PUT replaces the whole room)
    fac_client.put("/api/v1/rooms/Room_5", json=NEW_FAC, headers=admin_headers)
    assert fac_client.get("/api/v1/rooms/Room_5").json()["accessible"] is False


def test_create_and_delete_room(fac_client, admin_headers):
    v0 = fac_client.get("/api/v1/rooms").json()["version"]
    r = fac_client.put("/api/v1/rooms/Room_9", json=NEW_FAC, headers=admin_headers)
    assert r.status_code == 201
    assert fac_client.delete("/api/v1/rooms/Room_9", headers=admin_headers).status_code == 204
    assert fac_client.delete("/api/v1/rooms/Room_9", headers=admin_headers).status_code == 404
    delta = fac_client.get("/api/v1/changes", params={"since": v0}).json()
    assert delta["changed"] == []
    assert delta["deleted"] == ["Room_9"]


def test_changes_conditional_and_gone(fac_client):
    r = fac_client.get("/api/v1/rooms")
    v, etag = r.json()["version"], r.headers["ETag"]
    assert fac_client.get("/api/v1/changes", params={"since": v},
                          headers={"If-None-Match": etag}).status_code == 304
    assert fac_client.get("/api/v1/changes", params={"since": v + 100}).status_code == 410


def test_health_and_openapi(fac_client):
    assert fac_client.get("/health").json()["status"] == "ok"
    spec = fac_client.get("/openapi.json").json()
    assert "/api/v1/rooms" in spec["paths"]
    assert fac_client.get("/docs").status_code == 200
