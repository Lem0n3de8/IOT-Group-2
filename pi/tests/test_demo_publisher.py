"""sensors/tools/demo_publisher.py (issue #88) against the Pi's own ingest, ranking and criteria."""

import importlib.util
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jsonschema
import pytest

from app.adapters.mqtt_ingest import MqttIngest
from app.config import Settings
from app.domain.models import Profile, Quantity, Room
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.scoring.compliance import compliance
from app.services.ingest_service import IngestService

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("demo_publisher", REPO / "sensors" / "tools" / "demo_publisher.py")
demo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demo)

NOW = datetime(2027, 1, 13, 12, 0, tzinfo=UTC)
CRITERIA = json.loads((REPO / "ml" / "criteria.json").read_text())["criteria"]
REAL = {"temperature": 17.0, "humidity": 54.0, "sound": 4, "light": 24, "airQuality": 34, "pressure": 960.8}


def score(room_id, hour):
    message = demo.make_message(room_id, 1, hour, random.Random(1))
    return sum(compliance(message[c["name"]], Profile(**c["profile"])) for c in CRITERIA) / len(CRITERIA)


def test_only_the_rooms_without_a_real_node_are_simulated():
    assert list(demo.ROOMS) == ["Room_2", "Room_3", "Room_4", "Room_5"]


@pytest.mark.parametrize("real", [None, REAL, {"light": 1023, "sound": 100, "humidity": 100, "airQuality": 1023}])
def test_every_message_of_the_day_is_valid_and_accepted_by_the_pi(real):
    validator = jsonschema.Draft202012Validator(json.loads((REPO / "sensors" / "message-schema.json").read_text()))
    readings, rooms = MemoryReadingRepository(), MemoryRoomRepository()
    rooms.replace_rooms([Room(r, r, 20) for r in demo.ROOMS], {})
    ingest = IngestService(readings, rooms, Settings(), clock=lambda: NOW + timedelta(seconds=1))
    mqtt = MqttIngest(ingest, "localhost", clock=lambda: NOW)
    rng = random.Random(1)
    for room_id in demo.ROOMS:
        for seq in range(1, 97):  # every quarter of an hour
            message = demo.make_message(room_id, seq, seq / 4 % 24, rng, real)
            validator.validate(message)
            acks = mqtt.on_message(f"confortroom/{room_id}/sensors", json.dumps(message).encode())
            assert len(acks) == 6 and all(a.accepted for a in acks), [a.reason for a in acks]


def test_the_ranking_changes_over_the_day():
    assert score("Room_2", 8) > score("Room_5", 8)  # cold in the morning
    assert score("Room_5", 15) > score("Room_2", 15)  # stuffy in the afternoon
    assert score("Room_4", 16) > score("Room_4", 12.5)  # loud at lunch


def test_following_the_real_node_moves_the_demo_rooms_with_it():
    alone = demo.make_message("Room_3", 1, 12, random.Random(1))
    following = demo.make_message("Room_3", 1, 12, random.Random(1), REAL)
    shift = REAL["temperature"] - demo.building(12)["temperature"]
    assert following["temperature"] - alone["temperature"] == pytest.approx(shift, abs=0.11)


def test_real_readings_are_used_only_while_fresh_and_complete():
    now = [0.0]
    node = demo.RealNode(clock=lambda: now[0])
    assert node.fresh_values() is None
    node.on_payload(json.dumps({**REAL, "roomId": "Room_1", "temperature": None, "airQualityReady": False}).encode())
    assert set(node.fresh_values()) == {Quantity.HUMIDITY, Quantity.SOUND, Quantity.LIGHT, Quantity.PRESSURE}
    node.on_payload(b"not json")
    now[0] = demo.FRESH_SECONDS + 1
    assert node.fresh_values() is None


def test_simulated_clock_starts_and_runs_as_asked():
    noon = datetime(2027, 1, 13, 12, 30)
    assert demo.simulated_hour(noon, 0, None, 1) == 12.5
    assert demo.simulated_hour(noon, 60, 8, 60) == 9  # one minute later it is one hour later
    assert demo.simulated_hour(noon, 3600, 23, 2) == 1  # past midnight
