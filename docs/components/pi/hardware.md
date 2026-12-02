# Raspberry Pi: hardware and limits

Hardware, operating system and the limits they impose on the Pi service. Component overview: [README.md](README.md).

## Hardware / OS specs

| Item | Value |
|---|---|
| Model | Raspberry Pi 4 Model B |
| RAM | 4 GB |
| Storage | TBD (microSD size) |
| OS | Raspberry Pi OS Lite (headless, no GUI); 32/64-bit TBD |
| Access | SSH only (headless) |
| Network (Wi-Fi / Ethernet, IP) | TBD |
| Connection to Arduino | |
| Installed software / runtime | |

## Constraints from the hardware

- 4 GB RAM and no GUI: services must be light. Prefer one small API process plus one database; avoid heavy stacks (e.g. full Grafana + Prometheus + ELK on the same Pi).
- microSD wears out under constant writes: batch sensor writes and keep logging modest.
- The Pi has no real-time clock: use NTP so sensor timestamps and calendar comparisons are correct.
