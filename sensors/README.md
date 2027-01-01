# Sensors and Arduino

**Owner:** Misael | Design, contracts and decisions: [docs/components/sensors/](../docs/components/sensors/README.md)

Arduino firmware that reads the room sensors and publishes them to the Raspberry Pi over MQTT (Comm. B), the
message contract, and two Python tools for the Pi side.

## Stack

Arduino Uno + Ethernet shield + Arduino Sensor Kit Base (Grove) + Grove Air Quality Sensor v1.3. Arduino IDE 2,
C++. The MQTT firmware uses about 30 KB of the Uno's 32 KB flash: check the size after every change. Mosquitto as MQTT broker on the Pi. Python 3.11 tools with `paho-mqtt` and `pyserial`.

## Layout

```
firmware/sensor_node_mqtt/          final firmware: sensors -> JSON -> MQTT over Ethernet
firmware/sensor_node_serial_test/   same sensors and JSON, printed on USB serial (test, USB fallback)
message-schema.json                 Comm. B contract (JSON Schema), with message-example.json
tools/mqtt_listen.py                subscribes and prints what the Pi receives; reference mapping for the Pi
tools/serial_to_mqtt.py             USB fallback: serial JSON lines -> MQTT, same topics
tools/demo_publisher.py             DEMO DATA: simulated nodes for Room_2 to Room_5
```

## Run

### 1. Broker on the Pi (once)

The Pi's Docker Compose stack includes the broker (`pi/mosquitto.conf`); with that running, skip this step. The full
test on the Pi is in [hardware-test.md](../docs/components/pi/hardware-test.md). Without Docker:

```bash
sudo apt install mosquitto mosquitto-clients
printf "listener 1883\nallow_anonymous true\n" | sudo tee /etc/mosquitto/conf.d/local.conf
sudo systemctl enable --now mosquitto
sudo systemctl restart mosquitto
hostname -I                                   # the Pi's IP, needed in the firmware
```

Mosquitto 2 only accepts local clients without the `listener` line. `allow_anonymous` is for the closed lab
network only; securing the broker is tracked in #20.

### 2. Firmware

1. Arduino IDE, Library Manager: install `PubSubClient` (Nick O'Leary). The DHT and BMP280 drivers (Seeed Grove,
   MIT) are copied into each sketch folder: the full `Arduino_SensorKit` library also links the OLED and accelerometer
   code, and with Ethernet the sketch no longer fits in the Uno (#22). DHT20 module instead of DHT11: uncomment
   `#define USE_DHT20` at the top of the sketch.
2. Stack the boards: Uno, then the Ethernet shield, then the Sensor Kit Base. Air quality sensor on A1.
3. Test the sensors without network: upload `sensor_node_serial_test`, Serial Monitor at 9600 baud. One JSON
   line every 5 s.
4. Open `sensor_node_mqtt`, set `BROKER_IP` (and `ROOM_ID`, last byte of `MAC` for each extra node), upload.
   Connect the Ethernet shield to the same network as the Pi. The LED on D6 is on while connected.

### Emergency module (#51, off by default)

Uncomment `#define USE_EMERGENCY` at the top of either sketch. While the emergency sensor is over `ALERT_ON` for 1 s, the
buzzer (D5) sounds and every message also carries `"kind":"alert"` and `"alertType":"gas"`. The start and the end are sent
at once, without waiting for the 5 s cycle. The buzzer also works without a network, but not while the node is starting up.

- **Not final:** pin, thresholds and `ALERT_TYPE` are placeholders until the sensor is chosen. The message format is
  agreed (`message-schema.json`) and the Pi accepts alerts, so the module can be switched on for a test on the real node.
- **Test without a sensor:** the kit's potentiometer is on A0, the default `ALERT_PIN`. Turn it up to start the alert and
  down to end it. While it is active, `GET /api/v1/alerts` on the Pi shows it (needs a login). A real sensor on A0 would
  share the pin with the potentiometer, so check that first.
- **Size:** `sensor_node_mqtt` grows by about 900 bytes, which leaves about 800 bytes free on the Uno.

### 3. Check on the Pi

```bash
mosquitto_sub -h localhost -t 'confortroom/#' -v            # raw messages
python3 -m venv .venv && . .venv/bin/activate
pip install -r sensors/tools/requirements.txt
python sensors/tools/mqtt_listen.py                          # validated, split per quantity, lost messages
```

Without hardware, publish the example message by hand:

```bash
mosquitto_pub -h localhost -t confortroom/Room_1/sensors -f sensors/message-example.json
```

### USB fallback (no Ethernet)

Upload `sensor_node_serial_test`, plug the Arduino into the Pi by USB, then:

```bash
python sensors/tools/serial_to_mqtt.py --room Room_1        # same topics and messages as the MQTT firmware
```

Close the Arduino IDE Serial Monitor first: only one program can open the serial port.

### Demo rooms (simulated)

There is one real node, in Room_1. `demo_publisher.py` plays the nodes of the other rooms: same topics, same messages,
so the ranking and the dashboards show five rooms. On the Pi, start it as in the
[runbook](../docs/components/pi/runbook.md#demo-rooms-room_2-to-room_5); from a laptop:

```bash
python sensors/tools/demo_publisher.py --broker iot-pi       # Ctrl+C to stop; --help for all options
```

| Room | Simulated behaviour |
|---|---|
| `Room_2` | Good in the morning, warm and stuffy in the afternoon |
| `Room_3` | Quiet and stable, but dim |
| `Room_4` | Noisy around lunch |
| `Room_5` | Too cold in the morning, pleasant later |

Each value is a building baseline that follows the time of day, plus the room's own behaviour, plus a little noise.
With `--follow Room_1` the baseline is the real node's latest reading (while it is less than 2 minutes old), so the demo
rooms react to the real building. The values are invented either way: do not use them as measurements in the report.
The status topic says `online (demo)`, and the tool cannot publish Room_1.
