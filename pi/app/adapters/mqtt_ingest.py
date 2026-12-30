"""MQTT ingest adapter (Comm. B, decision #1): the sensor node publishes, the Pi subscribes.

Contract: ``sensors/message-schema.json``. Topics (prefix ``confortroom`` by default):

    <prefix>/<roomId>/sensors   one JSON message per measurement cycle, all quantities
    <prefix>/<roomId>/status    ``online`` or ``offline`` (retained; ``offline`` is the broker's Last Will)

The node has no clock, so a message without ``timestamp`` is stamped with the Pi's UTC receive time. MQTT QoS 0
gives the node no acknowledgement; a rejected message is logged here, and the node's ``seq`` counter shows losses.

Parsing and mapping are pure functions (``parse``, ``to_messages``) tested without a broker; ``MqttIngest`` is the
thin shell around the broker connection.
"""

from __future__ import annotations

import json
import logging
import math
import re
from datetime import UTC, datetime

import paho.mqtt.client as mqtt

from app.domain.models import UNITS, Quantity
from app.ports.sources import Ack, IncomingMessage, MessageHandler

log = logging.getLogger(__name__)

MAX_PAYLOAD_BYTES = 4096
# Message field -> quantity. The units are fixed by the message schema, so the adapter assigns them.
FIELD_TO_QUANTITY = {
    "temperature": Quantity.TEMPERATURE,
    "humidity": Quantity.HUMIDITY,
    "sound": Quantity.SOUND,
    "light": Quantity.LIGHT,
    "airQuality": Quantity.AIR_QUALITY,
    "pressure": Quantity.PRESSURE,
}
RAW_FIELD = {Quantity.SOUND: "soundRaw"}  # the uncalibrated reading, kept for diagnostics and calibration


ALERT_TYPE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")
UNKNOWN_ALERT = "unknown"


class MessageRejected(ValueError):
    """The payload cannot be used. The reason goes to the log; nothing is stored."""


def parse(payload: bytes, topic_room: str) -> dict:
    """Decode and check the envelope of one sensors message."""
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise MessageRejected(f"payload too large ({len(payload)} bytes)")
    try:
        message = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MessageRejected("not valid JSON") from exc
    if not isinstance(message, dict):
        raise MessageRejected("expected a JSON object")
    if message.get("roomId") != topic_room:
        raise MessageRejected(f"roomId {message.get('roomId')!r} does not match the topic room {topic_room!r}")
    if message.get("kind", "reading") not in ("reading", "alert"):
        raise MessageRejected(f"unknown kind {message.get('kind')!r}")
    return message


def alert_type(message: dict) -> str | None:
    """The danger the node reports, or None. A bad or missing type is still an alert: safety before form."""
    if message.get("kind", "reading") != "alert":
        return None
    kind = message.get("alertType")
    return kind if isinstance(kind, str) and ALERT_TYPE.fullmatch(kind) else UNKNOWN_ALERT


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise MessageRejected(f"{field} must be a finite number")
    return float(value)


def to_messages(message: dict, received_at: datetime) -> list[IncomingMessage]:
    """Split one node message into one ``IncomingMessage`` per quantity.

    A null value (the sensor read failed) is skipped. ``airQuality`` is skipped while the gas sensor warms up
    (``airQualityReady`` is false).
    """
    stamp = received_at
    if message.get("timestamp") is not None:
        try:
            stamp = datetime.fromisoformat(str(message["timestamp"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise MessageRejected("timestamp is not ISO 8601") from exc
        if stamp.tzinfo is None:
            raise MessageRejected("timestamp must carry a UTC offset")
        stamp = stamp.astimezone(UTC)
    out = []
    for field, quantity in FIELD_TO_QUANTITY.items():
        value = message.get(field)
        if value is None:
            continue
        if quantity is Quantity.AIR_QUALITY and message.get("airQualityReady") is False:
            continue
        raw_field = RAW_FIELD.get(quantity)
        raw = _number(message[raw_field], raw_field) if raw_field and message.get(raw_field) is not None else None
        out.append(
            IncomingMessage(
                room_id=message["roomId"],
                quantity=quantity.value,
                timestamp=stamp,
                value=_number(value, field),
                unit=UNITS[quantity],
                raw=raw,
            )
        )
    return out


class SeqTracker:
    """Detects lost messages per room from the node's ``seq`` counter (a reset to 1 means the node rebooted)."""

    def __init__(self) -> None:
        self._last: dict[str, int] = {}

    def check(self, room_id: str, seq: object) -> str | None:
        if isinstance(seq, bool) or not isinstance(seq, int):
            return None
        last, self._last[room_id] = self._last.get(room_id), seq
        if last is None or seq == last + 1:
            return None
        if seq == 1:
            return "node restarted (seq back to 1)"
        if seq > last + 1:
            return f"{seq - last - 1} message(s) lost (seq {last} -> {seq})"
        return f"seq went backwards ({last} -> {seq})"


class MqttIngest:
    """Subscribes to the broker and hands every accepted-looking reading to the ingest service."""

    def __init__(
        self,
        handler: MessageHandler,
        host: str,
        port: int = 1883,
        prefix: str = "confortroom",
        username: str | None = None,
        password: str | None = None,
        clock=lambda: datetime.now(UTC),
    ) -> None:
        self._handler, self._host, self._port, self._prefix, self._clock = handler, host, port, prefix, clock
        self._seqs = SeqTracker()
        self.connected = False
        self.accepted = 0
        self.rejected = 0
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="roomrank-pi")
        if username:
            self._client.username_pw_set(username, password)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = lambda _c, _u, msg: self.on_message(msg.topic, msg.payload)

    def start(self) -> None:
        """Connect in the background; the client keeps reconnecting if the broker is not there yet or goes away."""
        self._client.connect_async(self._host, self._port)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties) -> None:
        self.connected = not reason_code.is_failure
        if self.connected:
            log.info("connected to the MQTT broker %s:%s", self._host, self._port)
            client.subscribe(f"{self._prefix}/+/sensors", qos=1)  # re-subscribes after every reconnect
            client.subscribe(f"{self._prefix}/+/status", qos=1)
        else:
            log.error("MQTT broker refused the connection: %s", reason_code)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties) -> None:
        self.connected = False
        log.warning("disconnected from the MQTT broker (%s), reconnecting", reason_code)

    def on_message(self, topic: str, payload: bytes) -> list[Ack]:
        """Handle one broker message. Never raises: a bad message is logged and dropped."""
        parts = topic.split("/")
        if len(parts) != 3 or parts[0] != self._prefix or parts[2] not in ("sensors", "status"):
            log.warning("ignored message on unexpected topic %r", topic)
            return []
        room_id, kind = parts[1], parts[2]
        if kind == "status":  # TODO #34: use the Last Will to open a gap at once instead of waiting for the scan
            log.info("node %s is %s", room_id, payload.decode(errors="replace")[:20])
            return []
        try:
            message = parse(payload, room_id)
            lost = self._seqs.check(room_id, message.get("seq"))
            if lost:
                log.warning("room %s: %s", room_id, lost)
            now = self._clock()
            self._handler.report_alert(room_id, alert_type(message), now)  # first: bad readings must not hide it
            incoming = to_messages(message, now)
        except MessageRejected as exc:
            self.rejected += 1
            log.warning("room %s: message rejected: %s", room_id, exc)
            return []
        acks = []
        for item in incoming:
            ack = self._handler.accept(item)
            self.accepted += ack.accepted
            self.rejected += not ack.accepted
            acks.append(ack)
        return acks
