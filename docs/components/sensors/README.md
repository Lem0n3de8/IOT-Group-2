# Sensors and Arduino

**Owner:** Misael | **Code:** [`sensors/`](../../../sensors/) | **Issues:** [sensors](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Asensors)

## Scope

Reads the room's sensors on an Arduino and sends the readings to the Raspberry Pi (Comm. A and Comm. B). Also provides the data that a sensor simulator imitates, so the rest of the team can work without the hardware.

## Interfaces and contracts

- Comm. A: sensors to Arduino. Interface depends on each sensor module (analog, I2C, UART); document it per sensor here.
- Comm. B: Arduino to Raspberry Pi. Message schema goes in this folder once decision [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1) is closed.

### Hardware reported available (Misael, to be confirmed in [#12](https://github.com/Lem0n3de8/IOT-Group-2/issues/12))

| Sensor | Note |
|---|---|
| Air quality | Unclear whether it reports CO2 (ppm) or only an index. Matters for the criteria ([#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)) |
| Temperature | |
| Humidity | |
| Air pressure | |
| Light | Matches the brief's luminance example |
| Sound | |
| Accelerometer, touch sensor, others | Less important |
| Vision (camera) | Possible if needed |

## Decisions

Draft in [`pi/openapi.yaml`](../../../pi/openapi.yaml) lists the quantities the API can carry; the Comm. B schema follows decision #1.

## Contribution to the report

Transport for Comm. A and B and the message schema: [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1).
