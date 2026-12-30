# Requirements

Scenario, stakeholders, user stories, requirements and use cases of the room selection decision support system
(working name: **RoomRank**). Technical scope comes from the [project brief](project-brief.md); the stakeholders and
context below are realistic but fictional, as the course allows.

## 1. Scenario

### Problem

Finding a suitable room in a university building is guesswork. The timetable says which rooms are free, but not
whether a free room is stuffy, too warm, noisy, or has the projector and seats a group needs. Students and teachers
walk from door to door, or settle for a room that makes them tired and unfocused. Poor indoor air is
measurably linked to lower concentration, and sensors can tell which rooms have it.

### Solution

RoomRank measures each room (temperature, humidity, sound, light, an air-quality index), knows its facilities and its calendar, and ranks
the rooms for **this** person: a user states needs ("a projector, at least 10 chairs, any 1 h slot in the next two
days") and preferences ("not too warm, around 19 °C; air quality matters more than noise"), and gets an ordered list
with a score for each room and the reasons behind it.

### Situation and assumptions

- One building with a few instrumented rooms (the provided data has 5 rooms, `Room_1` to `Room_5`; only `Room_1` has a real sensor node, the others are simulated).
- Each room has one sensor node (Arduino) reporting to a central Raspberry Pi.
- The shared university agenda and the room facilities already exist as web services; the team provides or mocks them.
- Every user logs in before reading rankings or booking (decision D24, [#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)); the brief's "publicly available first" applies to the Swagger documentation and is kept in mind for third-party tokens.
- Default comfort profiles come from European or national standards; users can adjust them.
- The brief asks for a recommendation, not for booking. Booking is an extension: whether and where it is built is open in [#90](https://github.com/Lem0n3de8/IOT-Group-2/issues/90). Until it is decided and built, the system only advises.

### Deviation from the brief: no CO2 sensor

The brief names CO2 level among the room characteristics. The available hardware has **no CO2 sensor**: the
air-quality sensor gives a relative index (0 to 1023) that reacts to gases but does not measure CO2. The system
therefore reports the index as what it is, never as ppm. The data model and API keep a `co2` quantity, so a real CO2
sensor can be added without a design change. Sound is a relative loudness and light a raw sensor value, not dB or
lux, for the same reason ([architecture.md](architecture.md), D18).

## 2. Stakeholders

| Category | Stakeholder | Needs and concerns | Role in requirements |
|---|---|---|---|
| Primary | Student | Quickly find a free, comfortable room for individual or group study; simple, mobile-friendly | Requirement provider, validator |
| Primary | Teacher | A room with the right equipment, enough seats and healthy air for a lecture; reliable result | Requirement provider, validator |
| Primary | System administrator (university IT) | See that sensors and services work; spot disconnected sensors fast; secure access | Requirement provider, maintainer and operator |
| Secondary | Facility management | Know which rooms are used and in what condition; no extra workload; data on poor ventilation | Requirement provider |
| Secondary | Room scheduling office (calendar owner) | Calendar data used correctly, read-only, no load on their system | Constraint provider |
| Secondary | Third-party developers | Documented, stable, JSON REST APIs to build their own apps | Requirement provider |
| External | Standards and regulators (EU, national) | Comfort criteria follow recognised indoor-environment standards | Constraint provider |
| External | Course lecturer (acts as the client) | A complete, justified, working system; clear report and pitch | Decision maker, validator |
| Hidden | People with disabilities | Accessible UI; step-free or equipped rooms must be findable | Constraint provider |
| Hidden | Data protection officer | Calendar events may name people; no personal data beyond what is needed | Constraint provider |
| Hidden | Development team | Parts that can be built, tested and replaced independently by six people | Maintainer |

### Potential stakeholder conflicts

| Conflict | Resolution |
|---|---|
| Comfort vs availability: the healthiest room is occupied | Only free rooms in the requested time window are ranked; the best occupied room is not shown as a choice |
| User preference vs standard: a user wants 26 °C, the standard says 20 to 24 °C | The standard is the default profile; the user may override it for their own ranking only. The recommendation view states when a room is outside the standard |
| Open APIs vs privacy and security: third parties want data, calendar events name people | Public API exposes only what the brief requires; calendar event details are limited to time and room; JWT protects the API if time permits |
| Cheap sensors vs trusted data | Sensor readings carry a timestamp and a freshness check; a stale or disconnected sensor lowers confidence instead of silently giving a wrong score |
| Simplicity for users vs power for experts (Saaty scale) | Defaults and presets for ordinary users; the Saaty scale and profile editor are an advanced section |

## 3. User stories

Priority uses MoSCoW. Stage is the milestone the story targets ([workflow.md](workflow.md)): **MVP**, **Release I**, **Final**.

### Student (S) and teacher (T), the end users

| ID | Story | Priority | Stage |
|---|---|---|---|
| US1 | As a student, I want to see all free rooms ranked best first, so that I can pick a room without checking each one | Must | Release I |
| US2 | As a teacher, I want to require facilities (projector, minimum seats), so that I only see rooms that fit my lecture | Must | Release I |
| US3 | As a user, I want to give a time window (for example the next two days, any 1 h slot), so that the ranking covers when I am available | Must | Release I |
| US4 | As a user, I want to say which criteria matter more to me (for example air quality 5 times more than noise), so that the ranking fits my priorities | Must | Release I |
| US5 | As a user, I want to adjust my desired temperature (for example around 19 °C), so that rooms I find too warm rank lower | Must | Release I |
| US6 | As a user, I want to see the score of each room and how each criterion contributed, so that I trust the ranking and can learn why a room was chosen | Should | Release I |
| US7 | As a user, I want to see the current temperature, humidity, sound, light and air quality of a room, so that I can judge it myself | Should | MVP |
| US8 | As a user, I want presets such as "quiet study" or "lecture", so that I do not set every weight myself | Could | Final |
| US9 | As a user with a mobility need, I want to filter for accessible rooms, so that I do not waste a trip | Could | Final |

### System administrator (A)

| ID | Story | Priority | Stage |
|---|---|---|---|
| US10 | As an administrator, I want plots of temperature, humidity, sound and air quality over time, so that I can check the system works and rooms stay healthy | Must | Release I |
| US11 | As an administrator, I want to see the periods when a sensor was disconnected, so that I can repair it and know which data is missing | Must | Release I |
| US12 | As an administrator, I want to see the facilities of a room and the calendar events of a period, so that I can verify the input data the ranking uses | Must | MVP |
| US13 | As an administrator, I want to log in, so that only authorised people see the monitoring dashboard | Must | Final |
| US14 | As an administrator, I want to see which sensor is stale right now, so that I fix it before the ranking becomes wrong | Should | Release I |

### Third-party developer (D)

| ID | Story | Priority | Stage |
|---|---|---|---|
| US15 | As a developer, I want a documented REST API for the input data (sensors, facilities, calendar), so that I can build my own tools | Must | MVP |
| US16 | As a developer, I want a documented REST API for the ranking with preferences as parameters, so that I can embed room recommendations in my app | Must | Release I |
| US17 | As a developer, I want the API protected with tokens, so that the data is only used by authorised clients | Could | Final |

### Facility management (F)

| ID | Story | Priority | Stage |
|---|---|---|---|
| US18 | As facility management, I want a history of air quality and temperature per room, so that I can see rooms with chronic ventilation problems | Should | Final |

### Story map

![User story map](assets/01-story-map.png)
*User story map: activities across, stage (priority) down. Source: [story_map.py](diagrams/story_map.py).*

MVP is the end-to-end data slice (sensor, Pi, database, API). Its stories are delivered at API level and with a
minimal page; the full UIs arrive in Release I.

| Activity | MVP | Release I | Final |
|---|---|---|---|
| Set preferences | | Time window (US3), Criteria importance (US4), Desired temperature (US5) | Presets (US8) |
| Find a room | | Ranked list (US1), Facility filter (US2), Score breakdown (US6) | Accessible rooms (US9) |
| Inspect a room | Current readings (US7) | | |
| Monitor the system | Verify input data (US12) | Sensor plots (US10), Disconnection periods (US11), Stale sensors (US14) | Admin login (US13), Room history (US18) |
| Integrate (APIs) | Input data API (US15) | Ranking API (US16) | Secured API (US17) |

Out of scope: a native mobile app. Under decision in [#90](https://github.com/Lem0n3de8/IOT-Group-2/issues/90): room booking.

## 4. Functional requirements

| ID | Requirement | Stories | Brief |
|---|---|---|---|
| FR1 | The system collects the sensor quantities of each instrumented room (temperature, humidity, sound, light, pressure, an air-quality index; CO2 if a CO2 sensor is added) at a regular interval and stores them with a timestamp | US7, US10 | T1, T2 |
| FR2 | The system retrieves room facilities and calendar events from their web services and stores or caches them | US2, US3, US12 | T1, T2 |
| FR3 | The system detects that a sensor has stopped reporting and records the start and end of the gap | US11, US14 | T6 (UI2) |
| FR4 | The system maps each raw measurement to a compliance value in [0, 1] using a desired profile. The default profile comes from a European or national standard | US5 | T3, T4 |
| FR5 | The user can replace the default profile with their own (desired range per criterion) for one request | US5 | T4 |
| FR6 | The user states the relative importance of the criteria as pairwise comparisons on the Saaty scale (1 to 9); the system derives the weights | US4 | T4, T6 |
| FR7 | The system filters rooms by required facilities and minimum capacity | US2 | T4 |
| FR8 | The system filters rooms by calendar: only rooms free during the requested time window (any timeslot of the requested length) are ranked | US3 | T4 |
| FR9 | The system aggregates the compliance values with the weights (multi-criteria method, for example AHP or TOPSIS) into one score per room and returns the rooms ordered best first | US1 | T4 |
| FR10 | The response includes the score per room and the contribution of each criterion | US6 | T4 |
| FR11 | REST API 1 returns sensor values over a period, the facilities of a room and calendar events over a period | US15 | T5 |
| FR12 | REST API 2 returns the ranking; needs, preferences and profile are request parameters | US16 | T5 |
| FR13 | Both APIs are documented with Swagger (OpenAPI) and return JSON | US15, US16 | T5 |
| FR14 | UI1 lets the user set needs, the time window, criteria importance (Saaty scale) and desired profile, and shows the ranking | US1 to US7 | T6 |
| FR15 | UI1 has a second tab with the Swagger documentation | US15, US16 | T6 |
| FR16 | UI2 shows plots of the sensor data over time, disconnection periods, room facilities and calendar events | US10 to US12 | T6 |
| FR17 | Every user and the administrator log in; UI1, UI2 and both APIs require a JWT, except the login, `/health` and the Swagger documentation (D21, D24) | US13, US17 | T5 (bonus) |
| FR18 | The ranking marks a room whose latest reading is stale and does not treat missing data as a good value | US14 | T4 |
| FR19 | The user can choose a preset that fills in weights and profile | US8 | extra |
| FR20 | The user can filter for accessible rooms | US9 | extra |
| FR21 | The expected reporting interval and the stale threshold are configuration per sensor type, not code | US11, US14 | T6 (UI2) |

## 5. Non-functional requirements

| ID | Quality | Requirement | Check |
|---|---|---|---|
| NFR1 | Performance | REST API 2 answers a ranking request in under 2 s for 10 rooms on the Raspberry Pi 4 | Timed API test on the Pi |
| NFR2 | Reliability | The Pi keeps collecting after a sensor, web service or network outage and resumes without manual restart | Unplug a sensor for 5 min, check recovery and the recorded gap |
| NFR3 | Reliability | Sensor data is never silently lost: a reading counts only once committed, and missing data is detected (message counter, sensor gaps) and shown. Delivery itself is not guaranteed (MQTT QoS 0) | Integration test with a failing database; unplug test |
| NFR4 | Security | Both APIs reject calls without a valid token with 401 and admin routes reject a user token; no secret is committed to git | API test; secret scan |
| NFR5 | Privacy | Calendar events are exposed with time and room only, no personal names | Contract test on the API response |
| NFR6 | Usability | A first-time user obtains a ranking in at most 3 interactions with default settings | Usability test with 3 people outside the team |
| NFR7 | Usability | UI1 is usable on a phone screen and is keyboard accessible | Manual check at 360 px width |
| NFR8 | Maintainability | Each component (sensors, Pi, web services, frontends) is replaceable behind a documented interface; the interfaces are documented before they are implemented | Review of contract documents |
| NFR9 | Portability | The Pi software runs on Raspberry Pi OS Lite (4 GB RAM) and also on a developer laptop without hardware (simulator) | Run on both |
| NFR10 | Interoperability | All data payloads are JSON; timestamps are ISO 8601 in UTC | Schema validation |
| NFR11 | Resource limits | Whole system on the Pi uses under 2 GB RAM and limits writes to the microSD card | Measure on the Pi |
| NFR12 | Explainability | Criteria and thresholds cite their regulatory source in the documentation | Review of the criteria document |
| NFR13 | Storage | Database growth is bounded: a documented retention rule keeps raw readings for a limited time and older data aggregated, sized for the Pi's microSD card | Storage estimate in the database document; check after a week of simulated data |
| NFR14 | Time | Timestamps are stored in UTC; UIs display Europe/Luxembourg local time, and calendar comparison is done in UTC | Test across a daylight-saving change |
| NFR15 | Operability | The Pi service writes structured logs without personal data, exposes `/health`, and a documented runbook restarts it after a power loss | Pull the power, follow the runbook |

### Business rules

- BR1. A room is ranked only if it meets every required facility, is free in the time window and has fresh sensor data or a flagged stale value.
- BR2. A user profile changes only that user's request; it never changes the default profile.
- BR3. The default profile is read-only except for the team through the criteria file.
- BR4. An event that ends exactly when a slot starts, or starts exactly when it ends, does not make the room busy.
- BR5. A quantity that a node does not deliver (failed read, air-quality sensor still warming up in the first two
  minutes) is missing data, not a value of zero.

## 6. Use cases

Actors: **End user** (student or teacher), **Administrator**, **Third-party developer**; secondary actors
**Sensor node**, **Calendar service**, **Facilities service**.

![Use case diagram](assets/02-use-cases.png)
*Use case diagram. Source: [02-use-cases.puml](diagrams/02-use-cases.puml).*

| ID | Use case | Primary actor | Stories | Requirements |
|---|---|---|---|---|
| UC1 | Rank rooms | End user | US1 to US6 | FR4 to FR10, FR12, FR14, FR18 |
| UC2 | Inspect a room | End user | US7 | FR1, FR11 |
| UC3 | Monitor sensors | Administrator | US10, US11, US14 | FR1, FR3, FR16 |
| UC4 | Verify input data | Administrator | US12 | FR2, FR16 |
| UC5 | Log in | Administrator | US13 | FR17 |
| UC6 | Read input data through the API | Developer | US15 | FR11, FR13 |
| UC7 | Read the ranking through the API | Developer | US16 | FR12, FR13 |
| UC8 | Report sensor data | Sensor node | US7, US10 | FR1 |
| UC9 | Synchronise calendar and facilities | Calendar and facilities services | US2, US3 | FR2 |

### UC1 Rank rooms

| Field | Content |
|---|---|
| Actor | End user. Secondary: none (reads stored data) |
| Goal | Get the free rooms in a time window, ordered by suitability for the user |
| Preconditions | Sensor and calendar data exist for at least one room |
| Main flow | 1. User opens UI1.<br>2. User enters needs (facilities, minimum seats) and the time window.<br>3. User optionally sets the importance of the criteria and the desired profile.<br>4. System removes rooms that miss a facility, are occupied or are too small.<br>5. System maps each remaining room's latest readings to compliance values using the profile.<br>6. System aggregates them with the criteria weights into one score per room.<br>7. System shows the rooms best first, with scores and criterion contributions |
| Alternative flows | 3a. User skips preferences: system uses the default profile and equal weights.<br>4a. No room passes the filters: system says so and names the filter that removed the most rooms.<br>5a. A sensor is stale: system marks the room and lowers its confidence instead of using the old value as current |
| Postcondition | The user sees a ranking; nothing is stored about the user |
| Requirements | FR4 to FR10, FR12, FR14, FR18 |

### UC3 Monitor sensors

| Field | Content |
|---|---|
| Actor | Administrator |
| Goal | Check that all sensors work and see the history of the measurements |
| Preconditions | Administrator is logged in |
| Main flow | 1. Administrator opens UI2 and selects a room and a period.<br>2. System plots temperature, humidity, sound and air quality over the period.<br>3. System marks the periods when the sensor was disconnected.<br>4. Administrator reads which sensors are currently stale |
| Alternative flows | 2a. No data in the period: system shows an empty plot and the gap.<br>3a. Sensor disconnected now: system highlights it on the overview |
| Postcondition | None (read-only) |
| Requirements | FR1, FR3, FR16 |

### UC8 Report sensor data

| Field | Content |
|---|---|
| Actor | Sensor node (Arduino) |
| Goal | Deliver the latest readings of a room to the Raspberry Pi |
| Preconditions | Node is powered and connected to the broker; the Pi knows the room |
| Main flow | 1. Node reads its sensors.<br>2. Node publishes one message with room id, message counter and values (no timestamp: it has no clock).<br>3. Pi stamps the receive time, validates each value and stores it.<br>4. Pi closes an open sensor gap for the quantities that arrived |
| Alternative flows | 2a. Node or network fails: the broker publishes `offline`, the Pi records a gap when the sensor becomes stale; messages in between are lost.<br>2b. Pi or broker down: messages are lost and show as a gap; the node does not buffer.<br>3a. Invalid message or value, or unknown room: rejected and logged.<br>3b. Storage fails: the value is not counted as stored and the failure is logged |
| Postcondition | The accepted readings are stored with their receive time |
| Requirements | FR1, NFR2, NFR3 |

## 7. Behaviour: sequence diagrams

Participants follow the boundary, control, entity pattern of the course. Comm. B is MQTT; the transport of Comm. C
and D is still open, so UC9 is protocol-neutral.

![Rank rooms](assets/03-seq-rank-rooms.png)
*UC1 Rank rooms. Source: [03-seq-rank-rooms.puml](diagrams/03-seq-rank-rooms.puml).*

![Report sensor data](assets/04-seq-report-sensor-data.png)
*UC8 Report sensor data. Source: [04-seq-report-sensor-data.puml](diagrams/04-seq-report-sensor-data.puml).*

![Monitor sensors](assets/05-seq-monitor-sensors.png)
*UC3 Monitor sensors. Source: [05-seq-monitor-sensors.puml](diagrams/05-seq-monitor-sensors.puml).*

![Synchronise calendar and facilities](assets/10-seq-sync-external-data.png)
*UC9 Synchronise calendar and facilities. Source: [10-seq-sync-external-data.puml](diagrams/10-seq-sync-external-data.puml).*

![Sensor status lifecycle](assets/09-state-sensor-status.png)
*Sensor status lifecycle (FR3, FR18, FR21). Source: [09-state-sensor-status.puml](diagrams/09-state-sensor-status.puml).*

## 8. Traceability and status

Owners and stories per component:

| Component | Owner | Stories |
|---|---|---|
| `sensors/` | Misael | US7, US10, US11 (data side) |
| `webservices/` | Christopher | US2, US3, US12 (data side) |
| `pi/` | Erikas | US1 to US7, US10 to US12, US14 to US16 (data, logic and API) |
| `ml/` | Daniel | US4, US5, US8 (criteria and model) |
| `frontend/user/` | Charis | US1 to US9, US15, US16 |
| `frontend/admin/` | Grégoire | US10 to US14, US17 |

Implementation status of the requirements on **2026-12-30**. "Done" means implemented and covered by automated tests.
The Pi runs the stack; the real sensor node has been off since 2026-12-20.

| Requirement | Status | What is missing |
|---|---|---|
| FR1 collect and store | Done | Ran on the Pi with the real node until 2026-12-20; repeat once the node is back ([#22](https://github.com/Lem0n3de8/IOT-Group-2/issues/22)) |
| FR2 facilities and calendar | Done | Runs on the Pi against the facilities and calendar services; the calendar holds seeded bookings only |
| FR3 gaps, FR18 stale flag | Done | |
| FR4, FR5 profiles | Partial | Compliance, default and per-request profiles work; default thresholds are not yet verified |
| FR6 Saaty weights, FR7 to FR10, FR12 ranking | Done | Slots are scored with current readings; method to be confirmed ([#5](https://github.com/Lem0n3de8/IOT-Group-2/issues/5), [#64](https://github.com/Lem0n3de8/IOT-Group-2/issues/64)) |
| FR11 API 1, FR13 Swagger | Done | |
| FR14, FR15 user interface UI1 | Partial | Room cards with the latest readings only; ranking, preferences, profile editor and the Swagger tab are missing ([#37](https://github.com/Lem0n3de8/IOT-Group-2/issues/37), [#39](https://github.com/Lem0n3de8/IOT-Group-2/issues/39)) |
| FR16 admin interface UI2 | Done | Plots, disconnection periods, stale sensors, facilities and bookings ([#26](https://github.com/Lem0n3de8/IOT-Group-2/issues/26)); unit tests cover the logic, the screens are checked by hand; not yet run on the Pi |
| FR17 authentication | Done on the Pi | Admin and user accounts, roles and token checks (D21, D24, [security.md](components/frontend-admin/security.md)); login screen in UI1 ([#99](https://github.com/Lem0n3de8/IOT-Group-2/issues/99)) not built, so the Pi runs with `USER_LOGIN_REQUIRED=0` until then; tokens for third parties are a stretch goal |
| FR19 presets | Not started | |
| FR20 accessibility filter | Done | |
| FR21 interval configuration | Partial | One interval for all sensor types |
| NFR1, NFR11 performance and memory | Not measured on the Pi | A ranking of 10 rooms took about 260 ms on a development laptop |
| NFR13 bounded storage | Done | Check on the Pi's card after a week of real data |
| NFR14 time zones | Partial | UTC storage done; UI2 shows Luxembourg time (tested across daylight-saving changes); UI1 to do |
| NFR15 operability | Partial | Logs, `/health` and the [runbook](components/pi/runbook.md) done; the power-loss test is not recorded |
