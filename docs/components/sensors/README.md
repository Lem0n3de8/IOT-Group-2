# Sensors and Arduino

**Owner:** Misael | **Code:** [`sensors/`](../../../sensors/) | **Issues:** [sensors](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Asensors)

## Scope

Reads the room's sensors on an Arduino (Comm. A) and publishes the readings to the Raspberry Pi over MQTT
(Comm. B). Provides the message contract, a USB fallback and a listener that shows the Pi side how to consume the
messages. Run instructions: [`sensors/README.md`](../../../sensors/README.md).

## Hardware

Answers the inventory part of [#12](https://github.com/Lem0n3de8/IOT-Group-2/issues/12).

| Item | Model | Note |
|---|---|---|
| Board | Arduino Uno (ATmega328P, 2 KB RAM) | Firmware built with the Arduino IDE 2 |
| Network | Arduino Ethernet shield | Gives the Uno a wired network connection, used for MQTT |
| Sensor board | Arduino Sensor Kit Base (Seeed Grove) | Ten pre-wired modules, Grove sockets |
| Air quality | Grove Air Quality Sensor v1.3 (Winsen MP503) | Separate module, on the free A1 socket |
| Spare | Grove Starter Kit | Includes a second sound sensor |

## Comm. A: sensors to Arduino

| Quantity | Module | Pin | Interface | Message field and unit |
|---|---|---|---|---|
| Temperature | DHT11 (Sensor Kit) | D3 | Single-wire digital (DHT protocol) | `temperature`, °C |
| Humidity | DHT11 (Sensor Kit) | D3 | Single-wire digital (DHT protocol) | `humidity`, % |
| Sound | Grove sound sensor (Sensor Kit) | A2 | Analog 0 to 5 V, 10-bit ADC | `sound`, 0 to 100 % relative |
| Light | Grove light sensor, photoresistor (Sensor Kit) | A3 | Analog, 10-bit ADC | `light`, raw 0 to 1023 |
| Air quality | Grove Air Quality Sensor v1.3 | A1 | Analog, 10-bit ADC | `airQuality`, raw 0 to 1023, higher is worse |
| Air pressure | BMP280 (Sensor Kit) | SDA/SCL | I2C, address 0x76 or 0x77 | `pressure`, hPa |

Not used for the ranking: potentiometer (A0), button (D4), buzzer (D5), LED (D6, shows the broker connection),
accelerometer and OLED (I2C). D4 is also the Ethernet shield's SD card select, so the SD card is disabled. Newer
Sensor Kits have a DHT20 on I2C instead of the DHT11; the firmware has a one-line switch for it.

Measurement details:

- **Sound** is sampled for 50 ms per reading and reported as peak-to-peak amplitude, because a single sample
  catches a random point of the sound wave. The background level is measured at start-up (the room must be quiet
  then) and subtracted, then scaled to 0 to 100 %. This is relative loudness, not dB(A).
- **Air quality** is a heated gas sensor. It needs about 2 minutes after power-on; `airQualityReady` is false
  until then. It reacts to gases such as carbon monoxide, alcohol, acetone and formaldehyde and gives a
  qualitative index only. **It does not measure CO2** (answers the question in #4 and #12).
- **Light** is a photoresistor: higher means brighter, but the value is not lux.

## Comm. B: Arduino to Raspberry Pi

**Transport: MQTT over Ethernet** (TCP/IP), broker Mosquitto on the Pi, port 1883. This is option 1 of
[#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1), possible because the Uno has the Ethernet shield. A USB
serial fallback republishes the same messages on the same topics (`tools/serial_to_mqtt.py`), so the Pi has a
single input path either way.

| Topic | Payload | Publisher | Note |
|---|---|---|---|
| `confortroom/<roomId>/sensors` | JSON message, every 5 s | node | QoS 0 (the Arduino MQTT library cannot publish QoS 1) |
| `confortroom/<roomId>/status` | `online` or `offline` | node; `offline` by the broker | Retained. `offline` is the MQTT Last Will, sent by the broker when the node disappears |

The simulated rooms (`tools/demo_publisher.py`, Room_2 to Room_5) use the same topics and messages, every 30 s. Their
status is `online (demo)` or `offline (demo)`, so demo data can be told apart on the broker.

**Message:** one JSON object per measurement cycle with all quantities.
Contract: [`sensors/message-schema.json`](../../../sensors/message-schema.json), example:

```json
{"roomId":"Room_1","seq":42,"temperature":21.4,"humidity":45.0,"sound":3,"soundRaw":12,"light":160,"airQuality":85,"airQualityReady":true,"pressure":1013.2}
```

- Field names and room ids use the Pi's vocabulary (`Quantity` in `pi/app/domain/models.py`, room ids `Room_1` to `Room_5` from the facilities service).
- Units are fixed by the schema and not repeated in each message.
- **No timestamp from the node:** the Uno has no clock, so the Pi stamps each message with its UTC receive time
  (the Pi has NTP). The schema reserves an optional `timestamp` for a node with NTP.
- `seq` counts messages and restarts at 1 when the node reboots. A jump shows lost messages.
- A failed sensor read is sent as `null` and not stored.

### Using the messages on the Pi

The Pi's `IngestService` takes one `IncomingMessage` per quantity. An MQTT adapter in `pi/app/adapters/`
(Pi owner) subscribes to `confortroom/+/sensors`, splits each message and calls `accept()` once per quantity.
`to_incoming()` in [`sensors/tools/mqtt_listen.py`](../../../sensors/tools/mqtt_listen.py) is the reference
mapping: it drops `null` values, drops `airQuality` during warm-up and uses the receive time as timestamp. The
status topic gives connection and disconnection times directly for gap detection (#34) and UI2 (#43).

Running `mqtt_listen.py` on the Pi shows every message validated against the schema, split per quantity, with
lost messages from `seq` and online/offline changes.

### Agreed with the Pi (answers to the earlier open points)

| Topic | Agreed |
|---|---|
| `sound` | Relative loudness 0 to 100 %, unit `% (relative loudness)`; dB only if calibrated later |
| `light` | Raw 0 to 1023, unit `raw (0-1023)`; lux only if calibrated later |
| `airQuality` | Raw index 0 to 1023; skipped while warming up |
| `co2` | Not available with this hardware |
| Interval | The node sends every 5 s; the Pi's stale threshold is configurable |
| Acknowledgement | None for now (QoS 0). Losses are logged from `seq`; an application ack is added only if losses turn out to matter |

Details: [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1).

## Decisions

- Comm. A is fixed by the modules: analog for sound, light and air quality; DHT single-wire for temperature and
  humidity; I2C for pressure.
- Comm. B: MQTT over Ethernet with a JSON message per cycle, USB serial bridge as fallback. Agreed in
  [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1) (D17, D18) and implemented on the Pi in #72.

- Rooms without hardware are simulated by a separate tool, not by the Arduino (#88): the Uno's flash is 94 % full, and
  extra rooms on the node would go offline together with it and mix invented values with the real measurements.
- The node is switched on on request, not all the time. The Uno's flash is about 94 % full, so an extra sensor for alerts
  must do without a large library ([#51](https://github.com/Lem0n3de8/IOT-Group-2/issues/51)).

## Contribution to the report

- Protocol choice for Comm. A and B with the reasons above: MQTT is light, decouples the node from the
  consumers, and Last Will reports disconnections for free; Modbus and Profibus are factory fieldbuses needing
  extra hardware; HTTP from the node needs its own retry logic; USB serial does not scale to several rooms.
- **Finding: 50 Hz mains interference on the sound sensor.** The built-in sound sensor jumped between 646 and
  1023 with no sound. Sampling at 112 µs showed about 10 ms high and 10 ms low, a 20 ms period: 50 Hz, the mains
  frequency in Luxembourg and France. The slow pattern seen at first (cycles of a few seconds) was aliasing from
  sampling every 100 ms. Checks used: the potentiometer and the light sensor stayed stable (so the power supply was fine),
  and the same test without the sensor library gave the same pattern (so not a software cause). Mitigation: peak-to-peak over 50 ms with a start-up baseline, and keeping the board away from mains
  cables and chargers. Verify again in the final room.
- Apple Silicon note for the setup section: the Arduino AVR compiler needs Rosetta 2 on M-series Macs
  (`softwareupdate --install-rosetta`).
