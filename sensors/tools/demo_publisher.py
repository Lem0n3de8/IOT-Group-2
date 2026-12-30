"""Publish simulated sensor messages for the rooms without a real node, Room_2 to Room_5 (DEMO DATA, issue #88).

Room_1 has the only real Arduino. This tool plays the nodes of the other rooms: one MQTT client per room, the same
topics and the same JSON as the firmware (sensors/message-schema.json), so nothing on the Pi has to know about it.
The status topic says "online (demo)" instead of "online". Room_1 has no entry in ROOMS and cannot be published.

A value is: building baseline (follows the time of day) + what is special about the room + a little noise.
With --follow Room_1 the baseline is the real node's latest reading, as long as it is fresh.

    pip install -r sensors/tools/requirements.txt
    python sensors/tools/demo_publisher.py                          # broker on this machine, Ctrl+C to stop
    python sensors/tools/demo_publisher.py --broker iot-pi --follow Room_1
    python sensors/tools/demo_publisher.py --start-hour 8 --speed 60   # a day in 24 minutes, starting at 8:00

On the Pi it runs in Docker: docs/components/pi/runbook.md, "Demo rooms".
"""
from __future__ import annotations

import argparse
import json
import math
import random
import signal
import threading
import time
from datetime import datetime

TOPIC_PREFIX = "confortroom"
FRESH_SECONDS = 120    # --follow: older readings of the real node are not used (the Pi's stale limit is the same)
SOUND_FLOOR = 80       # background peak-to-peak ADC value, as measured on the real node in #22
SOUND_LOUD = 500       # same constant as in the firmware: the value that counts as 100 %

Values = dict[str, float]


def bump(hour: float, peak: float, width: float) -> float:
    """A smooth hill over the day: 1 at the peak hour, about 0.6 one width away, close to 0 after three."""
    distance = abs(hour - peak)
    distance = min(distance, 24 - distance)  # 23:00 and 1:00 are two hours apart
    return math.exp(-0.5 * (distance / width) ** 2)


def building(hour: float) -> Values:
    """An average room of the building at this hour, without anything special going on."""
    return {
        "temperature": 21.0 + 0.8 * bump(hour, 15, 4),
        "humidity": 45.0,
        "sound": 4.0,
        "light": 30.0 + 450 * bump(hour, 13, 3.5),
        "airQuality": 60.0,
        "pressure": 961.0,
    }


def stuffy_computer_room(hour: float) -> Values:
    """Best in the morning; 20 computers and a full class make it warm and stuffy in the afternoon."""
    afternoon = bump(hour, 15.5, 2)
    return {"temperature": 3.4 * afternoon, "humidity": 19 * afternoon, "sound": 5 * afternoon,
            "light": 60, "airQuality": 330 * afternoon}


def quiet_dim_room(hour: float) -> Values:
    """Stable and quiet all day, but it gets little daylight."""
    return {"temperature": 0.3, "sound": -3, "light": -270 * bump(hour, 13, 3.5), "airQuality": -10}


def noisy_room(hour: float) -> Values:
    """Next to the cafeteria: loud around lunch, otherwise fine."""
    return {"temperature": 0.5, "humidity": 3, "sound": 8 + 30 * bump(hour, 12.5, 1.5), "light": 40, "airQuality": 40}


def cold_morning_room(hour: float) -> Values:
    """The heating starts late: too cold in the morning, pleasant in the afternoon."""
    return {"temperature": -2.4 * bump(hour, 7, 2.5), "humidity": -4, "sound": 2, "light": 80}


ROOMS = {
    "Room_2": stuffy_computer_room,
    "Room_3": quiet_dim_room,
    "Room_4": noisy_room,
    "Room_5": cold_morning_room,
}
NOISE = {"temperature": 0.1, "humidity": 0.6, "sound": 1.5, "light": 6, "airQuality": 4, "pressure": 0.1}
LIMITS = {"temperature": (-30, 60), "humidity": (0, 100), "sound": (0, 100), "light": (0, 1023),
          "airQuality": (0, 1023), "pressure": (800, 1100)}


def make_message(room_id: str, seq: int, hour: float, rng: random.Random, real: Values | None = None) -> dict:
    """One Comm. B message. ``real`` holds fresh values of the real node, which replace the building baseline."""
    baseline = {**building(hour), **(real or {})}
    special = ROOMS[room_id](hour)
    value = {}
    for name, base in baseline.items():
        low, high = LIMITS[name]
        value[name] = min(max(base + special.get(name, 0) + rng.gauss(0, NOISE[name]), low), high)
    sound = round(value["sound"])
    return {
        "roomId": room_id,
        "seq": seq,
        "temperature": round(value["temperature"], 1),
        "humidity": round(value["humidity"], 1),
        "sound": sound,
        "soundRaw": SOUND_FLOOR + sound * (SOUND_LOUD - SOUND_FLOOR) // 100,
        "light": round(value["light"]),
        "airQuality": round(value["airQuality"]),
        "airQualityReady": True,
        "pressure": round(value["pressure"], 1),
    }


class RealNode:
    """Remembers the last message of the real node for --follow. It only listens and never publishes there."""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._values: Values = {}
        self._received = -math.inf

    def on_payload(self, payload: bytes) -> None:
        try:
            message = json.loads(payload)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        values = {name: message[name] for name in NOISE if type(message.get(name)) in (int, float)}
        if message.get("airQualityReady") is False:
            values.pop("airQuality", None)  # the gas sensor is still heating up
        self._values, self._received = values, self._clock()

    def fresh_values(self) -> Values | None:
        return self._values if self._clock() - self._received <= FRESH_SECONDS else None


def simulated_hour(now: datetime, elapsed_s: float, start_hour: float | None, speed: float) -> float:
    """Hour of the day (0 to 24) that the demo rooms are in."""
    start = start_hour if start_hour is not None else now.hour + now.minute / 60 + now.second / 3600
    return (start + elapsed_s * speed / 3600) % 24


def connect_room(mqtt, room_id: str, broker: str, port: int):
    """One client per room, like a real node: the broker then reports each room offline by itself (Last Will)."""
    topic = f"{TOPIC_PREFIX}/{room_id}/status"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"demo-{room_id}")
    client.will_set(topic, "offline (demo)", qos=1, retain=True)

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"{room_id}: {reason_code}", flush=True)
        client.publish(topic, "online (demo)", qos=1, retain=True)  # again after every reconnect

    client.on_connect = on_connect
    client.connect_async(broker, port)  # keeps trying if the broker is not up yet, for example after a reboot
    client.loop_start()
    return client


def follow_real_node(mqtt, room_id: str, broker: str, port: int):
    node = RealNode()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"demo-follows-{room_id}")
    client.on_connect = lambda c, *_: c.subscribe(f"{TOPIC_PREFIX}/{room_id}/sensors")
    client.on_message = lambda _c, _u, msg: node.on_payload(msg.payload)
    client.connect_async(broker, port)
    client.loop_start()
    return node, client


def positive(text: str) -> float:
    value = float(text)
    if not (0 < value < math.inf):
        raise argparse.ArgumentTypeError("must be above 0")
    return value


def main() -> None:
    import paho.mqtt.client as mqtt  # imported here so make_message() can be used without paho

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--broker", default="localhost", help="broker host or IP (default: localhost)")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--rooms", nargs="+", choices=ROOMS, default=list(ROOMS), metavar="ROOM",
                        help="demo rooms to publish (default: %(default)s)")
    parser.add_argument("--interval", type=positive, default=30,
                        help="seconds between rounds (default: 30; the Pi calls a sensor stale after 120)")
    parser.add_argument("--follow", metavar="ROOM", help="start from the readings of this real room, e.g. Room_1")
    parser.add_argument("--start-hour", type=float, help="hour of the day to start at, 0 to 24 (default: now)")
    parser.add_argument("--speed", type=positive, default=1, help="how fast the simulated day runs (default: 1)")
    args = parser.parse_args()
    if args.follow in ROOMS:
        parser.error(f"{args.follow} is a demo room, --follow needs a real one")

    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):  # Ctrl+C, and "docker compose stop"
        signal.signal(name, lambda *_: stop.set())

    node, follower = None, None
    if args.follow:
        node, follower = follow_real_node(mqtt, args.follow, args.broker, args.port)
    clients = {room_id: connect_room(mqtt, room_id, args.broker, args.port) for room_id in args.rooms}
    print(f"DEMO DATA for {', '.join(args.rooms)} -> {args.broker}:{args.port}", flush=True)

    rng = random.Random()
    started, started_at, seq = time.monotonic(), datetime.now(), 0
    stop.wait(1)  # let the clients connect, so that the first round is not lost
    while not stop.is_set():
        hour = simulated_hour(started_at, time.monotonic() - started, args.start_hour, args.speed)
        real = node.fresh_values() if node else None
        seq += 1
        for room_id, client in clients.items():
            if client.is_connected():  # like the firmware: what cannot be sent is lost, not sent late
                message = make_message(room_id, seq, hour, rng, real)
                client.publish(f"{TOPIC_PREFIX}/{room_id}/sensors", json.dumps(message))
        source = f"following {args.follow}" if real else "built-in day"
        print(f"round {seq}, simulated time {int(hour):02d}:{int(hour % 1 * 60):02d}, {source}", flush=True)
        stop.wait(args.interval)

    for room_id, client in clients.items():
        if client.is_connected():
            client.publish(f"{TOPIC_PREFIX}/{room_id}/status", "offline (demo)", qos=1, retain=True).wait_for_publish(2)
        client.disconnect()
        client.loop_stop()
    if follower:
        follower.disconnect()
        follower.loop_stop()


if __name__ == "__main__":
    main()
