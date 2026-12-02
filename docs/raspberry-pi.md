# Raspberry Pi — Core Component

Owner: Erikas Kadiša (core logic).

The Raspberry Pi is the central node (Zone 3 in the [project brief](project-brief.md)). All data flows
through it and all clients talk to it.

## Responsibilities

| Area | Description | Brief ref. |
|---|---|---|
| Ingest sensor data | Receive temperature, CO2, sound, humidity from the Arduino (Comm. B) | T1 |
| Ingest external data | Pull calendar events (Comm. D) and room facilities (Comm. C) from the web services | T1 |
| Database | Store sensor data and room-facility data | T2 |
| Decision logic | Map raw values to compliance values, apply user preferences, aggregate with MCDM (e.g. AHP/TOPSIS), produce ranking | T3, T4 |
| REST API (Comm. E) | REST API 1 (input data) and REST API 2 (ranking results), documented with Swagger | T5 |
| Security (bonus) | JWT-secured API; coordinated with Grégoire | T5 |

## Interfaces with other team members

| With | Interface |
|---|---|
| Misael (sensors) | Comm. B: protocol, message format, topics/endpoints |
| Christopher (web services) | Comm. C / D: protocol, payload format for facilities and agenda |
| Daniel (ML / decision tree) | Criteria and scoring model — **boundary to agree**: does the Pi run his model, or does the Pi implement the MCDM logic itself? |
| Charis (user frontend + docs) | REST API 2 contract (preferences in, ranking out) |
| Grégoire (admin frontend + security) | REST API 1 for dashboards, authentication |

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

## Software design

_TBD — database choice, protocols, API framework, deployment (e.g. systemd/Docker)._

## Open questions

- Which protocol for Comm. B (e.g. MQTT vs. serial/HTTP)? Needs a joint decision with Misael.
- Which database fits time-series sensor data plus relational facilities data on a Pi?
- Where does the decision-tree/ML part run, and who owns the criteria definition (T3)?
