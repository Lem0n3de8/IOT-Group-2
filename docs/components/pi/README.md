# Raspberry Pi: core component

**Owner:** Erikas | **Code:** [`pi/`](../../../pi/) | **Issues:** [pi](https://github.com/Lem0n3de8/IOT-Group-2/issues?q=is%3Aissue+label%3Api)

## Scope

The Raspberry Pi is the central node (zone 3 in the [project brief](../../project-brief.md)). All data flows
through it and all clients talk to it. It ingests sensor data, syncs facilities and calendar, stores everything,
scores and ranks rooms, and serves both REST APIs. Hardware and limits: [hardware.md](hardware.md).
Test on the real devices: [hardware-test.md](hardware-test.md). Team access over Tailscale and SSH: [access.md](access.md).

| Area | Description | Brief |
|---|---|---|
| Ingest | Sensor data from the Arduino (Comm. B) | T1 |
| Sync | Calendar (Comm. D) and room facilities (Comm. C) from the web services | T1 |
| Database | Sensor data and room-facility data | T2 |
| Decision logic | Compliance mapping, user preferences, MCDM aggregation, ranking | T3, T4 |
| Accounts, login, booking (planned) | One login for everyone, bookings written to the calendar service | bonus, extension |
| REST API (Comm. E) | API 1 (input data) and API 2 (ranking), documented with Swagger | T5 |

## Interfaces and contracts

| With | Interface | Contract |
|---|---|---|
| Misael (sensors) | Comm. B (MQTT) | [`sensors/message-schema.json`](../../../sensors/message-schema.json) |
| Christopher (web services) | Comm. C and D | REST/JSON over HTTP, pulled by the Pi (decision D22) |
| Daniel (criteria and model) | Criteria and profile file | [`ml/criteria.schema.json`](../../../ml/criteria.schema.json); model hand-off after [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5) |
| Charis and Grégoire (UIs) | Comm. E | [`pi/openapi.yaml`](../../../pi/openapi.yaml) (draft) |

## Code and design

Layout, dependency rules and how to run: [`pi/README.md`](../../../pi/README.md). Database: [database.md](database.md).
Running it on the Pi: [runbook.md](runbook.md).
The rules are checked by `pi/tests/test_architecture.py`, so cohesion and coupling are tested, not just written.

## Decisions

Decided (see [architecture.md](../../architecture.md) section 4.1): Python with FastAPI (D13), PostgreSQL (D14),
Docker Compose (D15). Data flows: [data-flow.md](../../data-flow.md). Authentication: D21 and D24, booking: D25, rules in
[security.md](../frontend-admin/security.md).

## Contribution to the report

Database choice and justification (task T2), the REST API documentation (Swagger), the scoring pseudocode (see
[architecture.md](../../architecture.md) section 3.2), performance and memory measurements on the Pi, and the
setup instructions.
