"""Listen to the sensor nodes on MQTT and show what the Pi receives (Comm. B).

Subscribes to confortroom/+/sensors and confortroom/+/status on the broker, checks each message against
sensors/message-schema.json (if jsonschema is installed), reports lost messages from the seq counter, and prints
the per-quantity records in the shape of the Pi's IncomingMessage (room_id, quantity, timestamp, value).

to_incoming() is the reference mapping for the Pi's MQTT adapter: copy it or import it.

    pip install -r sensors/tools/requirements.txt
    python sensors/tools/mqtt_listen.py                 # broker on this machine
    python sensors/tools/mqtt_listen.py --broker 192.168.1.100
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

TOPIC_PREFIX = "confortroom"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "message-schema.json"

# Message field -> Pi quantity (pi/app/domain/models.py, Quantity). Units are fixed by the message schema.
FIELD_TO_QUANTITY = {
    "temperature": "temperature",
    "humidity": "humidity",
    "sound": "sound",
    "light": "light",
    "airQuality": "airQuality",
    "pressure": "pressure",
}


def to_incoming(message: dict, received_at: datetime) -> list[dict]:
    """Split one node message into one record per quantity.

    The node has no clock, so the timestamp is the UTC receive time unless the message carries one.
    Null values (sensor read failed) are skipped, and airQuality is skipped while the sensor warms up.
    """
    timestamp = received_at
    if message.get("timestamp"):
        timestamp = datetime.fromisoformat(message["timestamp"].replace("Z", "+00:00"))
    records = []
    for field, quantity in FIELD_TO_QUANTITY.items():
        value = message.get(field)
        if value is None:
            continue
        if field == "airQuality" and message.get("airQualityReady") is False:
            continue
        records.append({
            "room_id": message["roomId"],
            "quantity": quantity,
            "timestamp": timestamp.astimezone(timezone.utc).isoformat(),
            "value": float(value),
            "kind": message.get("kind", "reading"),
        })
    return records


class SeqTracker:
    """Detects lost messages per room from the seq counter (a reset to 1 means the node rebooted)."""

    def __init__(self) -> None:
        self._last: dict[str, int] = {}

    def check(self, room_id: str, seq: int) -> str | None:
        last = self._last.get(room_id)
        self._last[room_id] = seq
        if last is None or seq == last + 1:
            return None
        if seq == 1:
            return "node restarted (seq back to 1)"
        if seq > last + 1:
            return f"{seq - last - 1} message(s) lost (seq {last} -> {seq})"
        return f"seq went backwards ({last} -> {seq})"


def load_validator():
    try:
        import jsonschema
    except ImportError:
        print("(jsonschema not installed: messages are not validated)")
        return None
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


def main() -> None:
    import paho.mqtt.client as mqtt  # imported here so to_incoming() can be used without paho

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--broker", default="localhost", help="broker host or IP (default: localhost)")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()

    validator = load_validator()
    seqs = SeqTracker()

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"connected to {args.broker}:{args.port} ({reason_code})")
        client.subscribe(f"{TOPIC_PREFIX}/+/sensors", qos=1)
        client.subscribe(f"{TOPIC_PREFIX}/+/status", qos=1)

    def on_message(client, userdata, msg):
        received_at = datetime.now(timezone.utc)
        room_from_topic = msg.topic.split("/")[1]
        if msg.topic.endswith("/status"):
            print(f"[{received_at:%H:%M:%S}] {room_from_topic}: status {msg.payload.decode(errors='replace')}")
            return
        try:
            message = json.loads(msg.payload)
        except json.JSONDecodeError:
            print(f"[{received_at:%H:%M:%S}] {msg.topic}: not JSON, ignored: {msg.payload[:80]!r}")
            return
        if validator is not None:
            errors = [e.message for e in validator.iter_errors(message)]
            if errors:
                print(f"[{received_at:%H:%M:%S}] {msg.topic}: INVALID: {'; '.join(errors)}")
                return
        if message.get("roomId") != room_from_topic:
            print(f"[{received_at:%H:%M:%S}] {msg.topic}: roomId {message.get('roomId')!r} does not match the topic")
            return
        gap = seqs.check(message["roomId"], message["seq"])
        print(f"[{received_at:%H:%M:%S}] {msg.topic} seq={message['seq']}" + (f"  !! {gap}" if gap else ""))
        for record in to_incoming(message, received_at):
            print(f"    {record['quantity']:<11} {record['value']}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mqtt-listen")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.broker, args.port)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
