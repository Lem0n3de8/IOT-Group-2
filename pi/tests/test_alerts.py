"""Emergency module (issue #51): from a node message to the ranking, on in-memory and PostgreSQL storage."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_repositories import FAC, PARAMS, ROOMS, T0, _postgres

from app.adapters.mqtt_ingest import MqttIngest
from app.config import Settings
from app.domain.models import Quantity
from app.main import create_app
from app.repositories.memory import MemoryAlertRepository, MemoryReadingRepository, MemoryRoomRepository
from app.repositories.postgres import PostgresAlertRepository
from app.services.alert_service import AlertEnded, AlertNotFound, AlertService
from app.services.ingest_service import IngestService

SENSORS = Path(__file__).resolve().parents[2] / "sensors"
EXAMPLE = json.loads((SENSORS / "message-example.json").read_text())
MINUTE = timedelta(minutes=1)
LIMITS = Settings(critical_limits={Quantity.TEMPERATURE: 60.0})


class World:
    """A node in room-a, the real ingest path and a clock."""

    def __init__(self, alerts, readings, rooms, settings=LIMITS):
        self.now, self.repo, self.readings = T0, alerts, readings
        rooms.replace_rooms(ROOMS, FAC)
        self.alerts = AlertService(alerts, settings, clock=lambda: self.now)
        ingest = IngestService(readings, rooms, settings, clock=lambda: self.now, alerts=self.alerts)
        self.mqtt = MqttIngest(ingest, "localhost", clock=lambda: self.now)

    def send(self, room="room-a", **changes):
        self.now += MINUTE
        payload = json.dumps({**EXAMPLE, "roomId": room, **changes}).encode()
        return self.mqtt.on_message(f"confortroom/{room}/sensors", payload)

    def danger(self, alert_type="gas", **changes):
        return self.send(kind="alert", alertType=alert_type, **changes)

    def active(self):
        return [(a.room_id, a.source, a.type) for a in self.alerts.active()]


@pytest.fixture(params=PARAMS)
def world(request):
    if request.param == "memory":
        return World(MemoryAlertRepository(), MemoryReadingRepository(), MemoryRoomRepository())
    readings, rooms, gaps = _postgres()
    return World(PostgresAlertRepository(gaps._db), readings, rooms)


def test_a_node_alert_lasts_until_the_next_normal_message(world):
    world.send()
    assert world.active() == []
    world.danger()
    world.danger()  # repeated every cycle: still the same alert
    assert world.active() == [("room-a", "node", "gas")]
    world.send()
    assert world.active() == []
    (alert,) = world.alerts.history(T0, T0 + timedelta(hours=1))
    assert (alert.started_at, alert.ended_at) == (T0 + 2 * MINUTE, T0 + 4 * MINUTE) and not alert.closed_by_admin


def test_the_readings_of_an_alert_message_are_stored(world):
    acks = world.danger()
    assert len(acks) == 6 and all(a.accepted for a in acks)
    assert world.readings.latest("room-a")[Quantity.TEMPERATURE].value == EXAMPLE["temperature"]


def test_a_silent_node_keeps_its_alert_until_an_admin_closes_it(world):
    world.danger()
    world.now += timedelta(days=1)
    world.send(room="room-b")  # another room being fine says nothing about this one
    (alert,) = world.alerts.active()
    closed = world.alerts.close(alert.id)
    assert closed.closed_by_admin and closed.ended_at == world.now and world.active() == []
    with pytest.raises(AlertEnded):
        world.alerts.close(alert.id)
    world.danger()  # the danger goes on after all: a new alert
    assert world.alerts.active()[0].id != alert.id


def test_acknowledging_does_not_end_an_alert(world):
    world.danger()
    alert_id = world.alerts.active()[0].id
    seen = world.alerts.acknowledge(alert_id)
    world.now += MINUTE
    assert seen.acknowledged_at and world.alerts.acknowledge(alert_id) == seen  # the first time counts
    assert world.active() == [("room-a", "node", "gas")]
    with pytest.raises(AlertNotFound):
        world.alerts.acknowledge(999)


def test_another_type_ends_the_first_alert(world):
    world.danger("gas")
    world.danger("smoke")
    assert world.active() == [("room-a", "node", "smoke")]


@pytest.mark.parametrize(
    ("changes", "alert_type"),
    [
        ({}, "unknown"),
        ({"alertType": 7}, "unknown"),
        ({"alertType": "<b>"}, "unknown"),
        ({"alertType": "gas", "light": "broken"}, "gas"),
    ],
)
def test_a_malformed_alert_message_still_raises_the_alert(world, changes, alert_type):
    world.send(kind="alert", **changes)
    assert world.active() == [("room-a", "node", alert_type)]


def test_a_reading_over_its_critical_limit_raises_an_alert_without_flicker(world):
    for value, active in ((59.9, False), (60.0, True), (58.0, True), (56.9, False)):
        world.send(temperature=value)
        assert bool(world.active()) is active, value
    world.send(temperature=60)
    world.send(temperature=None)  # a failed read is not a normal value
    assert world.active() == [("room-a", "reading", "temperature")]


def test_node_and_reading_alerts_end_independently(world):
    world.danger(temperature=60)
    world.send(temperature=60)
    assert world.active() == [("room-a", "reading", "temperature")]


def test_history_overlaps_the_window_newest_first(world):
    world.danger("gas")
    world.send()
    world.danger("smoke")
    assert [a.type for a in world.alerts.history(T0, T0 + timedelta(hours=1))] == ["smoke", "gas"]
    assert [a.type for a in world.alerts.history(T0 + 10 * MINUTE, T0 + 20 * MINUTE)] == ["smoke"]  # still active


def test_an_alert_of_an_unknown_room_and_a_storage_failure_do_not_stop_the_node(world):
    world.danger(room="nowhere")
    assert world.active() == []
    world.repo.active = lambda *_: 1 / 0
    assert all(a.accepted for a in world.danger())


def test_critical_limits_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("CRITICAL_LIMITS", "temperature:60, airQuality:900")
    assert Settings.from_env().critical_limits == {Quantity.TEMPERATURE: 60.0, Quantity.AIR_QUALITY: 900.0}
    for bad in ("temprature:60", "temperature", "temperature:nan", "temperature:600"):
        monkeypatch.setenv("CRITICAL_LIMITS", bad)
        with pytest.raises(ValueError, match="CRITICAL_LIMITS"):
            Settings.from_env()


def test_the_message_schema_describes_an_alert():
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(json.loads((SENSORS / "message-schema.json").read_text()))
    assert validator.is_valid({**EXAMPLE, "kind": "alert", "alertType": "gas"})
    assert not validator.is_valid({**EXAMPLE, "kind": "alert"})


def test_a_room_in_alert_is_not_ranked_and_the_api_shows_it():
    client = TestClient(create_app(Settings(simulator=True)))
    alerts = client.app.state.container.alerts
    start = datetime.now(UTC)
    alerts.on_node_message("Room_1", "gas", start)
    ranking = client.get("/api/v1/ranking").json()
    assert "Room_1" not in [r["room"]["id"] for r in ranking["rooms"]]
    assert [(x["room"]["id"], x["reasons"]) for x in ranking["excluded"]] == [("Room_1", ["alert"])]

    (alert,) = client.get("/api/v1/alerts").json()
    assert alert["roomId"] == "Room_1" and alert["type"] == "gas" and alert["state"] == "active"
    url = f"/api/v1/alerts/{alert['id']}"
    assert client.post(f"{url}/acknowledge").json()["state"] == "acknowledged"
    assert client.post(f"{url}/close").json()["closedByAdmin"] is True
    assert client.post(f"{url}/close").json()["code"] == "alert_ended"
    assert client.post("/api/v1/alerts/99/close").status_code == 404
    assert client.get("/api/v1/alerts").json() == []
    window = {"from": (start - MINUTE).isoformat(), "to": (start + MINUTE).isoformat()}
    assert [a["state"] for a in client.get("/api/v1/alerts/history", params=window).json()] == ["closed"]
    assert len(client.get("/api/v1/ranking").json()["excluded"]) == 0
