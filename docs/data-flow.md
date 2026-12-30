# Data Flow

Who gives what to whom, who asks for it, in which format and what happens when it fails. Interface contracts
(schemas, OpenAPI) are linked from here; the components are described in [architecture.md](architecture.md).

## 1. Rules

1. **The Pi owns storage.** Every component gets its data from the Pi or gives it to the Pi; components do not
   talk to each other directly (except sensor to Pi).
2. **Who initiates.** Producers that cannot be asked push: the sensor node. Passive sources are pulled: the Pi polls
   the web services. Consumers always ask: UIs and third parties request over REST; the Pi never calls a client.
3. **Offline hand-offs go through the repository.** Daniel's criteria and model are versioned files, not a live
   service. The Pi never needs another component's code at runtime.
4. **One format.** JSON payloads, UTC ISO 8601 timestamps, units fixed in the OpenAPI `Quantity` schema.
5. **Every flow states its failure behaviour** (section 3). Missing data is shown as missing, never invented.
   The simulated demo rooms are the declared exception (section 2).

## 2. Flows

![Data flows](assets/11-data-flow.png)
*Data flows F1 to F8. Source: [11-data-flow.puml](diagrams/11-data-flow.puml).*

| # | From | To | Data | Initiator | Format and contract | Frequency |
|---|---|---|---|---|---|---|
| F1 | Sensor node | Pi | Readings, online/offline status, alerts (off on the node until the emergency sensor is chosen, [#51](https://github.com/Lem0n3de8/IOT-Group-2/issues/51)) | Node publishes to the Pi's broker; no acknowledgement | [`sensors/message-schema.json`](../sensors/message-schema.json) over MQTT (Comm. B), decision [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1) | One message per node every 5 s |
| F2 | Facilities service | Pi | Rooms with seats, accessibility and facilities | Pi pulls | REST/JSON (Comm. C), decision D22 | At most every 15 minutes |
| F3 | Calendar service | Pi | Events per room and period, time and room only | Pi pulls | REST/JSON (Comm. D), decision D22 | Every 5 minutes |
| F4 | Pi | UI1 | Ranking, criteria, latest readings, facilities, events | UI1 requests | [`pi/openapi.yaml`](../pi/openapi.yaml) | On user action |
| F5 | Pi | UI2 | Readings history, gaps, sensor status, facilities, events | UI2 requests | `pi/openapi.yaml` | On page load, polling |
| F6 | Pi | Third-party apps | Same routes as F4 and F5 within their access | Client requests | `pi/openapi.yaml` | Client's choice |
| F7 | Pi | Daniel | Dataset of readings for training and analysis | Daniel requests (API 1 export or database dump) | The same JSON as API 1, or CSV | Once, then on demand |
| F8 | Daniel | Pi | Criteria and profile file, model artifact | Delivered by pull request into `ml/` | [`ml/criteria.json`](../ml/criteria.json) and [`ml/criteria.schema.json`](../ml/criteria.schema.json); model format agreed in [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5) | Per release |
| F9 | Grégoire | Pi | Accounts, roles, token and booking rules | Rules written in the security document; Pi implements them | `docs/components/frontend-admin/security.md` | Once, then on change |
| F10 | UI1, through the Pi | Calendar service | New and cancelled bookings, room and time only (planned, [#94](https://github.com/Lem0n3de8/IOT-Group-2/issues/94)) | User; the Pi writes with a `calendar_editor` token | Comm. D, [comm-c-d-contract.md](comm-c-d-contract.md) | On user action |
| F11 | UI2, through the Pi | Facilities service | Changed room data (planned, [#91](https://github.com/Lem0n3de8/IOT-Group-2/issues/91)) | Administrator; the Pi writes with a `facility_admin` token | Comm. C, [comm-c-d-contract.md](comm-c-d-contract.md) | On user action |

Only `Room_1` has a real node. The other four rooms are played by a demo publisher that uses F1 like a real node
([#88](https://github.com/Lem0n3de8/IOT-Group-2/issues/88)); its status is `online (demo)`.

Browsers never talk to the web services: every write goes through the Pi, which checks the user and the rules first.

Without hardware, the Pi's **simulator** feeds the ingest service with the same values and units (it does not go
through the broker; `mosquitto_pub` with `sensors/message-example.json` tests that path). F2 and F3 come from the web
services when `FACILITIES_URL` and `CALENDAR_URL` are set, and from a built-in mock otherwise (decision D6).

## 3. Failure behaviour

| Flow | If it fails | Result visible to users |
|---|---|---|
| F1 | Messages are lost (QoS 0, no node buffer). An invalid or unsaved value is dropped and logged | The sensor turns stale and a gap is recorded; the ranking flags the room |
| F2, F3 | The Pi keeps the last good data and retries at the next interval | `/health` shows `degraded` and the last successful sync. The age of the data is **not** yet shown in API answers |
| F4 to F6 | The Pi returns `400`, `401`, `404` or `429` (too many failed logins) with `{code, message}`; never a partial ranking | The UI shows the error and the reason |
| F10, F11 | The Pi stores nothing and does not retry by itself; after a timeout it removes an event that was created after all | The user sees the reason and can try again |
| F7 | Export is read-only; history requests are bounded (24 h raw, 366 days bucketed) | Nothing in production is affected |
| F8 | The Pi validates the file at start-up and on change; an invalid change is refused and the previous criteria stay. With no valid file the service does not start | Ranking continues with the previous profiles |

## 4. What each party gives and needs

| Party | Gives | Needs |
|---|---|---|
| Misael (sensors) | F1 messages; the sensor list with units and interval | The Pi's accepted ranges and room ids; the broker address |
| Christopher (web services) | F2 and F3 data; write routes for F10 and F11 | Payload contracts agreed with the Pi owner; polling interval |
| Daniel (criteria and model) | F8 files with sources | F7 dataset or the simulator's output; the profile schema and the scoring interface |
| Charis (UI1) | F10 booking requests | F4 routes with examples; the login; the criteria list with sources for the profile editor |
| Grégoire (UI2, security) | F9 rules; the admin UI | F5 routes; the list of protected routes; token format |
| Pi (Erikas) | F4 to F7 | F1, F2, F3 and F8 in the agreed formats; F9 rules |

## 5. Security of the flows

The rules are Grégoire's: [security.md](components/frontend-admin/security.md) (decisions D21, D24 and D25). The Pi
provides hook points: a route is marked protected in OpenAPI, and a single authentication dependency decides access,
so changing the scheme does not touch the route code. Every route except the login, `/health` and Swagger needs a token (decision D24); history, gap, sensor-status and
account routes need the `admin` role. Simulator mode switches the checks off (see [`pi/openapi.yaml`](../pi/openapi.yaml)).
