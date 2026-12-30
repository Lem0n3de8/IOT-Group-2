# Software Architecture

The architecture of RoomRank and the reasons behind it: context and quality attributes (section 1), patterns
(section 2), the structure in the five views of the 4+1 model (section 3) and the design decisions (section 4).
Requirements and use cases are in [requirements.md](requirements.md); the technical task is in
[project-brief.md](project-brief.md).

This document states only what is decided. Undecided choices are `Decision:` issues on the project board and are
written here when closed (list in section 4.4).

## 1. Context and quality attributes

### Context

| Question | Answer |
|---|---|
| Who uses it, how much | Students and teachers of one building: tens of concurrent readers, a handful of rooms (3 in the demo, designed for tens). One administrator |
| Team | Six students, one owner per component, parallel work from the first week (section 4.3) |
| Constraints | Raspberry Pi 4 (4 GB, headless OS) as the central node; REST for the user-facing API (Comm. E); report due 2027-01-25, pitch 2027-02-01; hardware held by one member |
| Lifetime | One semester. A demo, but described and built as if a facility team would run it |
| What is likely to change | Communication protocols, database, sensor types, criteria and thresholds, the aggregation method, the set of rooms |

### Priority of quality attributes

| # | Attribute | Why it matters here | Requirements |
|---|---|---|---|
| 1 | Reliability | A ranking from missing or stale data is wrong and misleading. The Pi must keep collecting through outages and flag gaps | NFR2, NFR3, FR3, FR18 |
| 2 | Maintainability (modularity) | Six people build five components against each other's interfaces, and several interfaces were not fixed at the start. Clean interfaces let parts be built, mocked and swapped independently | NFR8, NFR9, NFR10 |
| 3 | Usability | The product is pitched to ordinary students and teachers. A ranking nobody understands or reaches in a few taps does not sell | NFR6, NFR7, FR10 |
| 4 | Security | Admin access and the optional token-protected API. The data is not personal (NFR5), so the stake is lower than in a system that holds accounts | NFR4, FR17 |

Not driving: **performance** (10 rooms and tens of users on a Pi is light; measured by NFR1, not designed for) and
**scalability** (one building). Dropping scalability buys a single Pi with one database and no message cluster.

| Conflict | Decision | Cost accepted |
|---|---|---|
| Reliability over performance | A reading counts as accepted only after the database commit; missing data is recorded as a gap, never hidden | One commit per value |
| Maintainability over simplicity | Layers and ports between components instead of one script | More files and mapping code |
| Usability over security (superseded by D24) | The user app and the ranking API were open; only the admin side required login | Anyone on the network could read rankings |
| Simplicity over delivery guarantees | The node publishes with MQTT QoS 0 and does not buffer | Messages sent while the Pi or broker is down are lost; the loss is visible, not recovered |

### Testable statements

| Attribute | Statement | Checked by |
|---|---|---|
| Reliability | After a sensor is unplugged for 5 minutes and plugged back in, readings resume and the gap is recorded with start and end | System test with the simulator, then with hardware |
| Reliability | A value the Pi rejected or could not store is never counted as accepted | Unit test with a failing database |
| Reliability | A room whose sensor is stale is flagged in the ranking and never scored as perfect | Unit test of the scoring engine |
| Maintainability | The Pi's logic runs unchanged with the simulator or the real node as the data source | Run both |
| Maintainability | Every interface (Comm. B to E, database schema) has a written contract before code depends on it | Review of the contract documents |
| Usability | A first-time user gets a ranking in at most 3 interactions | Test with 3 outsiders |
| Security | A call without a valid token gets 401 on every protected route | API test |

## 2. Architectural patterns

| Pattern | Where | Why | Watch out for |
|---|---|---|---|
| Client-server | Browsers and third-party apps call the Pi over REST (Comm. E); the Pi never calls a client | Shared data, many readers, one authority; matches the brief | Pi is the single point of failure; document and test recovery |
| Layered | Inside the Pi: API (controllers), services, repositories, database | Controllers hold no rules, repositories hide the database, the logic is testable alone | Pass-through layers; keep them thin |
| Pipe and filter | The scoring engine: filter rooms, map readings to compliance, derive weights, aggregate, rank | Each step is a pure function with one job, easy to test and to replace (AHP or TOPSIS) | Data shapes between steps must stay documented |
| Ports and adapters (hexagonal) | Data sources of the Pi: sensor node, calendar, facilities each come in through a port with a real adapter and a simulator adapter | The team works without the hardware; protocols can change without touching the logic | One more interface per source |
| MVC / component UI | UI1 and UI2 | Separate what the user sees from the data calls | Fat controllers |

Comm. B adds publish and subscribe (D17): the node publishes to a broker and does not know who consumes.

## 3. Architecture description: the 4+1 views

### 3.1 Scenarios

The use cases of [requirements.md](requirements.md) are the scenarios: UC1 Rank rooms (user path), UC8 Report
sensor data (data path), UC3 Monitor sensors (admin path). Section 3.6 walks UC1 through the views.

### 3.2 Logical view

![Domain model](assets/08-class-diagram.png)
*Domain model. Source: [08-class-diagram.puml](diagrams/08-class-diagram.puml).*

- A **Room** has facilities, sensors (one per measured quantity) and calendar events.
- A **Reading** belongs to a sensor; a **SensorGap** records the period without readings.
- A **Criterion** (temperature, humidity, sound, light, air quality; CO2 only with a CO2 sensor) has a **DesiredProfile**: the default from a standard, or a
  user override. The user's **Preference** is a Saaty pairwise matrix; the weights are derived from it.
- A **RankingRequest** produces a **RankingResult** of **RoomScores**, each with the contribution of each criterion.

Scoring rule (from the brief, figure 2):

1. Filter rooms by facilities, seats, accessibility and calendar (a slot of the requested length must be free).
2. Derive criterion weights from the Saaty matrix (priority vector). Comparisons the user does not give count as 1.
3. For each room and criterion, map the current reading to a compliance value in [0, 1] with the profile. The profile
   is a trapezoid (a, b, c, d): 0 below a and above d, 1 between b and c, linear in between. A user profile can be a
   one-sided ramp. A stale reading is flagged and never counted as compliant.
4. Aggregate compliance values and weights into one score per room (weighted sum). A criterion without any reading is
   left out and the other weights are rescaled.
5. Order best first; rooms with data for less than half of the total weight come after all others. Equal scores share
   a rank and are ordered by room id.

Pseudocode for the report (code: `pi/app/services/ranking_service.py`):

```
rank(request):
    window  = request window, start moved to now if past, at most 14 days ahead
    w       = priorityVector(saatyMatrix(request.comparisons))   # equal weights without comparisons
    result  = []
    for room in rooms:
        slot = first gap of request.slotLength in the calendar of room within window
        if room lacks a facility, seats or accessibility, or slot is none: count the reason, continue
        present = criteria that have a reading in room
        for criterion in present:
            r = latestReading(room, criterion)
            c[criterion] = 0 if r is stale else compliance(r.value, profile(criterion))
        score   = sum(w[x] * c[x] for x in present) / sum(w[x] for x in present)     # 0 if none present
        covered = sum(w[x] for x in present) >= 0.5
        result += (room, slot, score, covered, c)
    if result is empty: return the reason that removed the most rooms
    return result sorted by (covered first, score descending, room id), equal scores sharing a rank
```

**Slot search.** Walk the events of the room in start order, keeping the earliest moment still free; stop at the first
gap that is long enough. Events may overlap; one that only touches the slot does not block it.

### 3.3 Development view

Modules map one to one onto the repository folders and owners:

| Module | Folder | Responsibility | Depends on |
|---|---|---|---|
| Sensor node | `sensors/` | Read sensors, package and publish readings, serial fallback | nothing (talks Comm. B) |
| Web services | `webservices/` | Serve calendar and room facilities | nothing (talks Comm. C and D) |
| Pi core | `pi/` | Ingest, sync, database, scoring, REST API 1 and 2, sensor simulator | the contracts of the three above |
| Decision model | `ml/` | Criteria, profiles, decision tree / ML | provides data to `pi/` |
| User app | `frontend/user/` | UI1 | REST API 2, Swagger |
| Admin app | `frontend/admin/` | UI2 | REST API 1, authentication |

Dependency rules:

- Components talk only through the documented interfaces (Comm. A to E). No component reads another's storage.
- Inside the Pi: API layer calls services, services call repositories and the scoring engine, repositories own the
  database. Services never call the API layer; the scoring engine never touches the database.
- Contracts are written before the code that depends on them: OpenAPI for the REST APIs, a message schema for Comm. B,
  payload contracts for Comm. C and D, SQL migrations for the database.

### 3.4 Process view

| Concern | Design |
|---|---|
| Processes | One service process with **exactly one worker**: the MQTT subscriber and the periodic jobs live in it, so a second worker would store and scan everything twice |
| Concurrency | The MQTT thread writes while API requests read the same database |
| Background work | Gap scan (30 s), facilities and calendar sync (5 min), criteria reload when the file changes (60 s) |
| Failure | A failed sync keeps the last good data and `/health` reports `degraded`; a failed write is logged and the value is not accepted; the broker connection reconnects by itself |
| Time | All timestamps are UTC, ISO 8601. The Pi stamps sensor messages, so its clock must be correct (NTP) |

### 3.5 Physical view

![Deployment view](assets/07-deployment-view.png)
*Deployment view. Source: [07-deployment-view.puml](diagrams/07-deployment-view.puml).*

![Component view](assets/06-component-view.png)
*Component view with the communication links. Source: [06-component-view.puml](diagrams/06-component-view.puml).*

The Raspberry Pi 4 Model B (4 GB, Raspberry Pi OS Lite, headless) runs everything that is not a sensor, a university
service or a browser. Details and limits: [components/pi/hardware.md](components/pi/hardware.md).

### 3.6 Check: one scenario through the views

UC1 Rank rooms: the user enters needs in UI1 (development view: user app). UI1 calls REST API 2 on the Pi
(physical view: browser to Pi over Comm. E). The controller calls the ranking service, which reads rooms, events and
readings through repositories and calls the scoring engine (logical and development views, matching the sequence
diagram [03-seq-rank-rooms](assets/03-seq-rank-rooms.png)). The pipeline of section 3.2 produces the scores; a stale
reading is flagged (process view: failure handling). All four views give the same path.

## 4. Design decisions

### 4.1 Decision log

| ID | Decision | Rejected | Buys | Costs |
|---|---|---|---|---|
| D1 | The Raspberry Pi is the single central node for storage, logic and API | Cloud backend; logic in each client | Fits the brief and the hardware; one place to secure and monitor | Pi is a single point of failure |
| D2 | Comm. E is REST with JSON, documented with OpenAPI and Swagger | GraphQL, RPC | Required by the brief; widely supported | Clients poll |
| D3 | Two API sets: API 1 for input data, API 2 for results | One mixed API | Matches the brief; admin and third parties use API 1, end users API 2 | Two contracts to keep consistent |
| D4 | Layered structure inside the Pi | One script | Testable logic, replaceable storage | More files |
| D5 | The scoring engine is a pipeline of pure steps | One monolithic function | Replaceable aggregation method; each step unit-testable | Documented data shapes |
| D6 | Each data source sits behind a port with a real and a simulator adapter | Code against hardware directly | The team develops and tests without the hardware | One more interface per source |
| D7 | Compliance values come from a trapezoid profile per criterion; the default profile cites a standard | Raw thresholds | Matches figure 2; users can edit the shape | Needs sourced parameters (criteria issue) |
| D8 | Criteria weights come from a Saaty pairwise matrix | Direct slider weights only | Required by the brief | Harder for ordinary users; defaults and presets soften it |
| D9 | Stale data is flagged and never counted as compliant | Use last known value silently | Trustworthy ranking | One more state in the data model |
| D10 | Timestamps are UTC, ISO 8601, and the Pi runs NTP | Local time | No daylight-saving errors; correct calendar comparison | Convert for display |
| D11 (superseded by D24) | Rankings are public; admin features require login; JWT on the APIs is a bonus | Login for everyone | Simplest path for end users | Open read access |
| D12 | Interfaces are written down before code depends on them | Agree in chat | Six people can work in parallel | Up-front work |
| D13 | The Pi service is written in Python with FastAPI; pydantic models for every request and response | Spring Boot, Node.js | OpenAPI and Swagger generated from the code, light on a Pi 4, numpy for the AHP maths | Runtime typing; kept in check with strict models and a contract test |
| D14 | PostgreSQL stores readings (indexed by sensor and time), gaps, facilities and events | SQLite, InfluxDB, MongoDB | Relational plus good time-range queries, mature, readable by dashboards | A service to run; about the memory budget of the Pi |
| D15 | The Pi service, database and broker (if any) run with Docker Compose | systemd, scripts | One command to start, same on a laptop and the Pi | Needs a 64-bit OS image; some extra memory |
| D16 | Data moves by the rules of [data-flow.md](data-flow.md): the node pushes, the Pi pulls the web services, clients pull from the Pi, offline hand-offs go through the repository | Direct links between components | Clear ownership; no component needs another's code at runtime | The Pi is the hub of every flow |
| D17 | Comm. B is MQTT over Ethernet: the node publishes one JSON message per cycle to `confortroom/<roomId>/sensors`, a Mosquitto broker runs on the Pi, the Pi subscribes. A USB-serial bridge republishes into the same topics as a fallback. The node has no clock, so the Pi stamps each message with its UTC receive time | HTTP POST from the node, USB serial only, LoRa or BLE | Light, decouples the node from the consumers, the broker's Last Will reports a vanished node, one input path for both transports | QoS 0 gives the node no acknowledgement; losses show in the `seq` counter. The broker is anonymous on the closed lab network until the Pi set-up ([#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20)) |
| D18 | Sound is a relative loudness in % and light a raw 0 to 1023 value, as the hardware delivers; both are converted to dB and lux only if calibrated later. Air quality is a raw 0 to 1023 index, never CO2 | Claim dB and lux without calibration | Honest units; the report states what is measured | The criteria for sound, light and air quality are relative or placeholders, not regulation-based |
| D19 | Browsers may call the API only from listed origins (`CORS_ORIGINS`); demo mode allows the usual local dev servers; never a wildcard | Allow every origin | UIs on another port work without opening the API to every site | Production must set the list explicitly |
| D20 | The ranking scores the current readings with a weighted sum and AHP weights; missing criteria are rescaled away, and rooms measured for less than half the weight are listed last ([#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5), [#64](https://github.com/Lem0n3de8/IOT-Group-2/issues/64): a veto follows only if the criteria give a defensible limit; occupancy-based prediction is a Release I stretch). No room is called free while the bookings were never read | TOPSIS; predicted values per slot; counting missing data as 0; rescaling alone | Explainable, contributions add up to the score; a room with one good sensor cannot win | A bad value can be offset by good ones; a slot in two days is judged by today's air |
| D21 | The admin logs in and gets a JWT (PyJWT, HS256, secret from the environment, 1 h, no refresh); one admin account whose Argon2id hash comes from the environment; only routes marked `bearerAuth` require the token, the rest stays public; checks are off in simulator mode (`AUTH_ENABLED`) ([#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7), [security.md](components/frontend-admin/security.md)) | JWT for every client; HTTP basic auth; RS256 | Meets the JWT bonus without extra infrastructure; keeps D11; one secret to manage; third-party tokens can be added with the same mechanism | No server-side revocation; on plain HTTP the password and token are readable on the lab network |
| D22 | Comm. C and D are REST with JSON over HTTP, pulled by the Pi; the calendar service follows a subset of Google Calendar v3 ([#2](https://github.com/Lem0n3de8/IOT-Group-2/issues/2)) | MQTT, webhooks, CalDAV | Same stack as Comm. E; no inbound port on the Pi; the adapter could later point at a real agenda | The Pi polls; deleted rooms are not removed on the Pi |
| D24 | The whole system is closed: every user logs in, with a `user` or `admin` role, before reading rankings, readings or bookings; the admin login of D21 stays and is extended to user accounts. Booking, planned next, needs this identity. How accounts are created is proposed by Grégoire ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)); the Pi side is [#98](https://github.com/Lem0n3de8/IOT-Group-2/issues/98) | Keep rankings public (D11), login only for booking | Booking needs to know who books; the team wants the data visible to authorised users only; agreed in the team call of 29 Dec 2026 | Users need accounts to be created and managed; a third-party developer needs a token as well (open question in #93); until #98 is merged the Pi still answers public routes without a token |
| D23 | Raw readings are kept 30 days, then reduced to hourly minimum, mean and maximum ([#65](https://github.com/Lem0n3de8/IOT-Group-2/issues/65)) | Keep everything; delete old data | Bounded storage on the microSD card, long history stays plottable | A retention job and one more table |

### 4.2 Deviations and known risks we accept

| Risk | Effect | Mitigation or next step |
|---|---|---|
| The Pi is a single point of failure | No data and no rankings while it is down | Restart policy, runbook, simulator for development |
| MQTT QoS 0, no buffer in the node | Readings sent while the Pi or broker is down are lost | Message counter and sensor gaps make the loss visible |
| The broker accepts anonymous clients | Anyone on the same network can publish false readings and so change a ranking | Closed lab network only; broker authentication belongs to the Pi set-up ([#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20)) |
| Plain HTTP between browsers and the Pi (D21) | The admin password and token can be read on the lab network | Closed network, 1 h tokens; Tailscale encrypts remote access; HTTPS is a stretch goal, a change to the Caddy configuration ([security.md](components/frontend-admin/security.md)) |
| No server-side token revocation (D21) | A stolen token works until it expires | 1 h lifetime; changing the token secret revokes every token |
| Failed logins are counted per account, not per IP (D21) | Someone on the network can block the admin's login for a minute | Closed network; a valid token keeps working; behind Caddy the caller's address is not reliable |
| The Pi has no real-time clock | On a network without internet access the clock can be wrong after a power loss, and so are all timestamps | Demo network must reach an NTP server, or the clock is set by hand before the demo |
| Without the service addresses, facilities and calendar come from a built-in mock | Rankings would use invented rooms and lectures | Set both addresses for the demo; the Pi logs a warning otherwise |
| The calendar service is unreachable before the first successful sync | The ranking is empty (`calendar_unknown`) | `/health` reports `degraded`; the next sync recovers |
| The facilities data has no accessibility flag | The accessible-room filter returns nothing with real data | Asked of the web services owner ([#24](https://github.com/Lem0n3de8/IOT-Group-2/issues/24)) |
| One reading is one database connection and commit | Many small writes on a microSD card | Acceptable for the demo; batch per message if the measurements on the Pi require it |
| Every requested slot is scored with the current readings | The order for a slot tomorrow says how the rooms are now, not how they will be | Say so in the UI; history or prediction is decision [#64](https://github.com/Lem0n3de8/IOT-Group-2/issues/64) |
| Comparisons the user skips count as 1 | One strong comparison alone moves the weights less than its value suggests and can exceed the consistency limit | The UI collects every pair or offers presets, and warns above 0.1 |
| Cheap sensors | Temperature and humidity are coarse (DHT11 class), sound and light are uncalibrated | State accuracy in the report; do not present small score differences as meaningful |

### 4.3 Conway's law

The structure mirrors the team: one owner per component, with the boundary between two owners being a written
contract.

| Boundary | Owners | Contract |
|---|---|---|
| Comm. B | Misael and Erikas | Message schema and transport |
| Comm. C and D | Christopher and Erikas | Facilities and calendar payloads |
| REST API 1 | Erikas with Grégoire and Charis | OpenAPI document |
| REST API 2 | Erikas with Charis | OpenAPI document |
| Criteria and scoring | Daniel and Erikas | Criteria document and the scoring interface |

### 4.4 Open decisions

Tracked as `Decision:` issues. Not decided here: criteria and their sources, boundary between the decision tree and
the Pi logic, frontend stack.
