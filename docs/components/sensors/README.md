# Sensors and Arduino

**Owner:** Misael | **Code:** [`sensors/`](../../../sensors/) | **Issues:** [sensors](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Asensors)

## Scope

Reads the room's sensors on an Arduino and sends the readings to the Raspberry Pi (Comm. A and Comm. B). Also provides the data that a sensor simulator imitates, so the rest of the team can work without the hardware.

## Interfaces and contracts

- Comm. A: sensors to Arduino. Interface depends on each sensor module (analog, I2C, UART); document it per sensor here.
- Comm. B: Arduino to Raspberry Pi. Message schema goes in this folder once decision [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1) is closed.

### Sensors, units and calibration (decided with Misael)

The node converts and calibrates; the Pi stays sensor-agnostic. A message carries `value` in the declared `unit`
and, optionally, the uncalibrated `raw` reading. The Pi rejects a message whose unit does not match its quantity.

| Quantity | Unit sent | Calibration and caveats |
|---|---|---|
| Temperature | °C | |
| Humidity | % (relative humidity) | |
| Sound | dB (approximate) | Calibrated against a reference sound meter (a phone app is enough) at 2 to 3 levels. Sent as a short-window average (about a minute), not a single sample. Not true A-weighting |
| Light | lux (approximate) | Converted with a calibration curve against a reference lux meter, or directly if the module is a digital lux chip. Raw reading may be sent in `raw` |
| Air pressure | hPa | Not a comfort criterion |
| Air quality | `index (0-1023)` | Raw analog index of the air-quality sensor. **Not CO2 and never ppm.** Relative to the sensor, needs warm-up, drifts. Its criterion is relative and not regulation-based (decision [#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)) |
| CO2 | ppm | **Not available.** Only if a real CO2 sensor (for example SCD40 or MH-Z19) is obtained |
| Accelerometer, touch, camera | not used yet | Possible later (see the stretch issues) |

Contract: the quantities and units the API can carry are in [`pi/openapi.yaml`](../../../pi/openapi.yaml); the Comm. B message schema follows decision #1.

## Decisions

Transport for Comm. A and B and the message schema: [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1). Criteria that use the sensor values: [#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4).

## Contribution to the report

Wiring diagram and photo of the node, the sensor list with units, sampling interval and calibration method, a disconnect-and-recover test result, and a short justification of the Comm. A and B protocols (brief task T1).
