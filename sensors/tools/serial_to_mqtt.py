"""USB fallback for Comm. B: read the node's JSON lines from the USB serial port and publish them to MQTT.

Use this when the Arduino runs sensor_node_serial_test (no Ethernet) and is plugged into the Pi by USB. The Pi
then receives exactly the same messages on the same topics as from sensor_node_mqtt, so nothing downstream
changes. Lines starting with '#' and lines that are not JSON are log lines from the node and are only printed.

    pip install -r sensors/tools/requirements.txt
    python sensors/tools/serial_to_mqtt.py                      # auto-detects the Arduino, broker on localhost
    python sensors/tools/serial_to_mqtt.py --port /dev/ttyACM0 --broker 192.168.1.100 --room room-a
"""
from __future__ import annotations

import argparse
import glob
import json
import sys

TOPIC_PREFIX = "confortroom"


def find_port() -> str:
    # Raspberry Pi / Linux: /dev/ttyACM* (Uno) or /dev/ttyUSB* (clones); macOS: /dev/cu.usbmodem* or /dev/cu.usbserial*
    candidates = (glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*")
                  + glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/cu.usbserial*"))
    if not candidates:
        sys.exit("No Arduino found. Is it plugged in, and is the Arduino IDE Serial Monitor closed?")
    return candidates[0]


def main() -> None:
    import paho.mqtt.client as mqtt
    import serial  # pyserial

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", help="serial port (default: auto-detect)")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--broker", default="localhost", help="broker host or IP (default: localhost)")
    parser.add_argument("--broker-port", type=int, default=1883)
    parser.add_argument("--room", default="room-a", help="room id of this node, for the status topic")
    args = parser.parse_args()

    port = args.port or find_port()
    status_topic = f"{TOPIC_PREFIX}/{args.room}/status"

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"serial-bridge-{args.room}")
    client.will_set(status_topic, "offline", qos=1, retain=True)   # broker announces us offline if we vanish
    client.connect(args.broker, args.broker_port)
    client.loop_start()
    client.publish(status_topic, "online", qos=1, retain=True)
    print(f"bridge {port} -> {args.broker}:{args.broker_port} (Ctrl+C to stop)")

    try:
        with serial.Serial(port, args.baud, timeout=10) as ser:
            while True:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                if line.startswith("#"):
                    print("node:", line)
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    print("node (not JSON):", line)
                    continue
                room_id = message.get("roomId")
                if not room_id:
                    print("skipped, no roomId:", line)
                    continue
                client.publish(f"{TOPIC_PREFIX}/{room_id}/sensors", line, qos=1)
                print("published:", line)
    except KeyboardInterrupt:
        pass
    finally:
        client.publish(status_topic, "offline", qos=1, retain=True).wait_for_publish(timeout=2)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
