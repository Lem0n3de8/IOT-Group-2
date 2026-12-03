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
4. **One format.** JSON, UTC ISO 8601 timestamps, units fixed in the OpenAPI `Quantity` schema.
5. **Every flow states its failure behaviour** (section 3). Missing data is shown as missing, never invented.

## 2. Flows

![Data flows](assets/11-data-flow.png)
*Data flows F1 to F8. Source: [11-data-flow.puml](diagrams/11-data-flow.puml).*

| # | From | To | Data | Initiator | Format and contract | Frequency |
|---|---|---|---|---|---|---|
| F1 | Sensor node | Pi | Readings, alerts | Node pushes, Pi acknowledges after commit | [`sensors/message-schema.json`](../sensors/message-schema.json) over MQTT (Comm. B), decision [#1](https://github.com/Lem0n3de8/IOT-Group-2/issues/1) | Every few seconds to minutes per sensor |
| F2 | Facilities service | Pi | Facilities per room | Pi pulls | JSON payload (Comm. C), decision [#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2) | Hourly, or on demand |
| F3 | Calendar service | Pi | Events per room and period, time and room only | Pi pulls | JSON payload (Comm. D), decision #2 | Every few minutes |
| F4 | Pi | UI1 | Ranking, criteria, latest readings, facilities, events | UI1 requests | [`pi/openapi.yaml`](../pi/openapi.yaml) | On user action |
| F5 | Pi | UI2 | Readings history, gaps, sensor status, facilities, events | UI2 requests | `pi/openapi.yaml` | On page load, polling |
| F6 | Pi | Third-party apps | Same routes as F4 and F5 within their access | Client requests | `pi/openapi.yaml` | Client's choice |
| F7 | Pi | Daniel | Dataset of readings for training and analysis | Daniel requests (API 1 export or database dump) | The same JSON as API 1, or CSV | Once, then on demand |
| F8 | Daniel | Pi | Criteria and profile file, model artifact | Delivered by pull request into `ml/` | [`ml/criteria.json`](../ml/criteria.json) and [`ml/criteria.schema.json`](../ml/criteria.schema.json); model format agreed in [#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5) | Per release |
| F9 | Grégoire | Pi | Roles, token rules | Rules written in the security document; Pi implements them | `docs/components/frontend-admin/security.md` | Once, then on change |

Until real sensors exist, a **simulator** produces F1 messages with the same schema, and a mock produces F2 and
F3; the Pi cannot tell the difference (decision D6).

## 3. Failure behaviour

| Flow | If it fails | Result visible to users |
|---|---|---|
| F1 | Node keeps the latest readings and retries; Pi does not acknowledge an invalid or unsaved message | Gap recorded; ranking flags the room as stale |
| F2, F3 | Pi keeps the last good data and records its age; retries at the next interval | Ranking uses the old data and shows its age |
| F4 to F6 | Pi returns a clear error code (400, 401, 404); no partial ranking | The UI shows the error and the reason |
| F7 | Export is read-only and bounded in size | Nothing in production is affected |
| F8 | The Pi loads the file at start-up and validates it against the schema; an invalid file is refused and the previous one stays | Ranking continues with the previous profiles |

## 4. What each party gives and needs

| Party | Gives | Needs |
|---|---|---|
| Misael (sensors) | F1 messages; the sensor list with units and interval | Message schema and acknowledgement rules from the Pi owner; a time source for timestamps |
| Christopher (web services) | F2 and F3 data | Payload contracts agreed with the Pi owner; polling interval |
| Daniel (criteria and model) | F8 files with sources | F7 dataset or the simulator's output; the profile schema and the scoring interface |
| Charis (UI1) | Nothing to the Pi | F4 routes with examples; the criteria list with sources for the profile editor |
| Grégoire (UI2, security) | F9 rules; the admin UI | F5 routes; the list of protected routes; token format |
| Pi (Erikas) | F4 to F7 | F1, F2, F3 and F8 in the agreed formats; F9 rules |

## 5. Security of the flows

The rules are Grégoire's. The Pi provides hook points: a route is marked protected in OpenAPI, and a single
authentication dependency decides access, so changing the scheme does not touch the route code. Until the rules
exist, history routes are open (see [`pi/openapi.yaml`](../pi/openapi.yaml)). Decision: [#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7).
