import json
import logging
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.mqtt_ingest import MAX_PAYLOAD_BYTES, MessageRejected, MqttIngest, SeqTracker, parse, to_messages
from app.adapters.simulator import SimulatedFacilities
from app.config import Settings
from app.domain.models import UNITS, Quantity
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.ingest_service import IngestService

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = (REPO / "sensors" / "message-example.json").read_text()
NOW = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
TOPIC = "confortroom/Room_1/sensors"


def message(**changes):
    return {**json.loads(EXAMPLE), **changes}


def payload(**changes):
    return json.dumps(message(**changes)).encode()


class Recorder:
    def __init__(self):
        self.received, self.alerts = [], []

    def report_alert(self, room_id, alert_type, at):
        self.alerts.append((room_id, alert_type, at))

    def accept(self, incoming):
        from app.ports.sources import Ack

        self.received.append(incoming)
        return Ack(True)


def adapter(handler=None):
    return MqttIngest(handler or Recorder(), "localhost", clock=lambda: NOW)


def real_pipeline():
    readings, rooms = MemoryReadingRepository(), MemoryRoomRepository()
    rooms.replace_rooms(*SimulatedFacilities().fetch())
    ingest = IngestService(readings, rooms, Settings(), clock=lambda: NOW + timedelta(seconds=1))
    return MqttIngest(ingest, "localhost", clock=lambda: NOW), readings


def test_the_example_in_the_sensors_folder_matches_its_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "sensors" / "message-schema.json").read_text())
    jsonschema.validate(json.loads(EXAMPLE), schema)


def test_one_node_message_becomes_one_message_per_quantity_with_units():
    out = to_messages(parse(EXAMPLE.encode(), "Room_1"), NOW)
    assert {m.quantity: m.value for m in out} == {
        "temperature": 21.4,
        "humidity": 45.0,
        "sound": 3.0,
        "light": 160.0,
        "airQuality": 85.0,
        "pressure": 1013.2,
    }
    assert all(m.unit == UNITS[Quantity(m.quantity)] and m.timestamp == NOW and m.room_id == "Room_1" for m in out)


def test_the_real_example_is_fully_accepted_by_the_pi():
    """Misael found every message was rejected by the Pi's old rules; it must not be again."""
    mqtt, readings = real_pipeline()
    acks = mqtt.on_message(TOPIC, EXAMPLE.encode())
    assert len(acks) == 6 and all(a.accepted for a in acks), [a.reason for a in acks if not a.accepted]
    assert set(readings.latest("Room_1")) == {
        Quantity.TEMPERATURE,
        Quantity.HUMIDITY,
        Quantity.SOUND,
        Quantity.LIGHT,
        Quantity.AIR_QUALITY,
        Quantity.PRESSURE,
    }
    assert mqtt.accepted == 6 and mqtt.rejected == 0


def test_the_raw_sound_amplitude_travels_with_the_sound_reading():
    out = to_messages(parse(payload(soundRaw=12), "Room_1"), NOW)
    assert next(m for m in out if m.quantity == "sound").raw == 12.0


def test_failed_sensor_reads_and_warm_up_are_skipped():
    out = to_messages(message(temperature=None, pressure=None, airQualityReady=False), NOW)
    assert {m.quantity for m in out} == {"humidity", "sound", "light"}


def test_a_timestamp_from_the_node_wins_and_is_converted_to_utc():
    out = to_messages(message(timestamp="2026-12-10T11:30:00+01:00"), NOW)
    assert out[0].timestamp == datetime(2026, 12, 10, 10, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "bad",
    [
        {"timestamp": "yesterday"},
        {"timestamp": "2026-12-10T10:00:00"},
        {"temperature": "hot"},
        {"temperature": True},
        {"light": float("nan")},
        {"humidity": float("inf")},
    ],
)
def test_unusable_values_are_rejected(bad):
    with pytest.raises(MessageRejected):
        to_messages(message(**bad), NOW)


@pytest.mark.parametrize(
    "raw,why",
    [
        (b"not json", "JSON"),
        (b"[1, 2]", "object"),
        (b"\xff\xfe", "JSON"),
        (b"x" * (MAX_PAYLOAD_BYTES + 1), "large"),
        (json.dumps({"roomId": "Room_2", "seq": 1}).encode(), "does not match"),
        (payload(kind="boom"), "kind"),
    ],
)
def test_a_broken_envelope_is_rejected(raw, why):
    with pytest.raises(MessageRejected, match=why):
        parse(raw, "Room_1")


def test_lost_messages_and_reboots_are_noticed_from_seq():
    seqs = SeqTracker()
    assert seqs.check("Room_1", 1) is None and seqs.check("Room_1", 2) is None
    assert "2 message(s) lost" in seqs.check("Room_1", 5)
    assert "restarted" in seqs.check("Room_1", 1)
    assert "message(s) lost" in seqs.check("Room_1", 10)
    assert "backwards" in seqs.check("Room_1", 7)
    assert seqs.check("Room_2", 40) is None  # a room is tracked on its own
    assert seqs.check("Room_1", "x") is None  # a bad seq never breaks anything


def test_a_bad_message_is_logged_and_dropped_never_raised(caplog):
    handler = Recorder()
    mqtt = adapter(handler)
    with caplog.at_level(logging.WARNING):
        assert mqtt.on_message(TOPIC, b"garbage") == []
        assert mqtt.on_message("confortroom/Room_1/other", b"{}") == []
        assert mqtt.on_message("somewhere/else", b"{}") == []
        assert mqtt.on_message("confortroom/Room_2/sensors", payload()) == []  # roomId Room_1 on a Room_2 topic
    assert handler.received == [] and mqtt.rejected == 2
    assert "rejected" in caplog.text and "unexpected topic" in caplog.text


def test_a_status_message_is_logged_not_stored(caplog):
    handler = Recorder()
    with caplog.at_level(logging.INFO):
        assert adapter(handler).on_message("confortroom/Room_1/status", b"offline") == []
    assert handler.received == [] and "Room_1 is offline" in caplog.text


def test_a_lost_message_is_reported_in_the_log(caplog):
    mqtt = adapter()
    mqtt.on_message(TOPIC, payload(seq=1))
    with caplog.at_level(logging.WARNING):
        mqtt.on_message(TOPIC, payload(seq=4))
    assert "2 message(s) lost" in caplog.text


@pytest.mark.skipif(not os.environ.get("MQTT_TEST_HOST"), reason="MQTT_TEST_HOST not set (needs a Mosquitto broker)")
def test_against_a_real_broker_a_published_message_reaches_the_database():
    import paho.mqtt.client as paho

    host, port = os.environ["MQTT_TEST_HOST"], int(os.environ.get("MQTT_TEST_PORT", "1883"))
    readings, rooms = MemoryReadingRepository(), MemoryRoomRepository()
    rooms.replace_rooms(*SimulatedFacilities().fetch())
    ingest = IngestService(readings, rooms, Settings(), gaps=None)
    mqtt = MqttIngest(ingest, host, port, "confortroom-test")
    mqtt.start()
    try:
        deadline = time.time() + 10
        while not mqtt.connected and time.time() < deadline:
            time.sleep(0.1)
        assert mqtt.connected
        pub = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id="test-publisher")
        pub.connect(host, port)
        pub.loop_start()
        pub.publish("confortroom-test/Room_1/sensors", EXAMPLE, qos=1).wait_for_publish()
        deadline = time.time() + 10
        while not readings.latest("Room_1") and time.time() < deadline:
            time.sleep(0.1)
        pub.loop_stop()
        assert readings.latest("Room_1")[Quantity.TEMPERATURE].value == 21.4
    finally:
        mqtt.stop()
