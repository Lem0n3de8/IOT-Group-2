# Raspberry Pi: hardware and limits

Hardware, operating system and the limits they impose on the Pi service. Component overview: [README.md](README.md).

## Hardware / OS specs

| Item | Value |
|---|---|
| Model | Raspberry Pi 4 Model B |
| RAM | 4 GB |
| Storage | microSD, size not yet recorded |
| OS | Raspberry Pi OS Lite (headless, no GUI); Docker needs the 64-bit image |
| Access | SSH only (headless) |
| Network | Ethernet to the same network as the Arduino; address not yet assigned |
| Connection to Arduino | MQTT over Ethernet (USB serial as fallback) |
| Software | Mosquitto broker, PostgreSQL, the RoomRank service (Python 3.11+) |

## Constraints from the hardware

- 4 GB RAM and no GUI: services must be light. Prefer one small API process plus one database; avoid heavy stacks (e.g. full Grafana + Prometheus + ELK on the same Pi).
- microSD wears out under constant writes: keep logging modest and watch the write volume ([database.md](database.md)).
- The Pi has no real-time clock: use NTP so sensor timestamps and calendar comparisons are correct.
