# Sensors and Arduino

**Owner:** Misael

Arduino firmware and sensor wiring for the room sensors (temperature, humidity, sound, light, pressure, air quality; see the component doc for the confirmed list), plus the emergency module if built. Also a **sensor simulator** so the rest of the team can work without the hardware.

Design, contracts and decisions: [docs/components/sensors/](../docs/components/sensors/README.md).

## Interfaces

- Comm. A: sensors to Arduino
- Comm. B: Arduino to Raspberry Pi (message format agreed with the Pi owner)

## Stack and run instructions

TBD. Decided in a `Decision:` issue, then written here.
