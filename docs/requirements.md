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

### Scope: core, extensions, outlook

| Layer | Content | Rule |
|---|---|---|
| **Core** (the brief) | Sensor data, facilities and calendar in one database; ranking by needs, Saaty preferences and desired profile; both REST APIs with Swagger; UI1 and UI2 | Works before anything else is started on top of it |
| **Extensions** (our product) | Login for everyone (D24), booking from the ranking (D25), reasons for rooms left out, emergency alerts, saved preference sets, room editing and a week calendar for the administrator | Built for the pitch, in this order of value. If time runs out, the last ones are dropped, never the core |
| **Outlook** (report and pitch) | A central service on a VPS for many buildings with one Pi per building as gateway ([#95](https://github.com/Lem0n3de8/IOT-Group-2/issues/95)), university login, a real university agenda, forecast of room conditions, calibrated sound and light sensors, a CO2 sensor | Described, not promised |

The product in one sentence: *RoomRank tells you which free room suits you best right now, shows why, and lets you
book it.* A requirement that does not serve this sentence, the brief or safe operation is out of scope, for example a
native mobile app, exams and timetable planning, or room access control.

### Situation and assumptions

- One building with five rooms, `Room_1` to `Room_5`, from the provided data. `Room_1` has a real sensor node
  (Arduino); the other four are **simulated** through the same interface ([#88](https://github.com/Lem0n3de8/IOT-Group-2/issues/88)). Simulated values are for the
  demonstration and are never presented as measurements.
- A central Raspberry Pi collects, stores, ranks and serves everything.
- The university agenda and the room facilities are web services. The team provides them with the given room data and
  generated bookings, behind the interface a real agenda could offer.
- Every user logs in (D24, [#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)). The brief asks for APIs that are "public first" with tokens as a bonus: the
  Swagger documentation stays public, the data needs a token.
- Default comfort profiles come from European or national standards; users can adjust them.
- Booking is not in the brief. It is our extension, because a ranking without a way to act on it leaves the user
  halfway (D25, [#90](https://github.com/Lem0n3de8/IOT-Group-2/issues/90)).

### Deviation from the brief: no CO2 sensor

The brief names CO2 level among the room characteristics. The available hardware has **no CO2 sensor**: the
air-quality sensor gives a relative index (0 to 1023) that reacts to gases but does not measure CO2. The system
therefore reports the index as what it is, never as ppm. The data model and API keep a `co2` quantity, so a real CO2
sensor can be added without a design change. Sound is a relative loudness and light a raw sensor value, not dB or
lux, for the same reason ([architecture.md](architecture.md), D18).

## 2. Stakeholders

| Category | Stakeholder | Needs and concerns | Role in requirements |
|---|---|---|---|
| Primary | Student | Quickly find and take a free, comfortable room for individual or group study; simple, works on a phone | Requirement provider, validator |
| Primary | Teacher | A room with the right equipment, enough seats and healthy air for a lecture; a reliable result; the same needs every week without typing them again | Requirement provider, validator |
| Primary | System administrator (university IT) | See that sensors and services work, spot disconnected sensors fast, manage accounts, correct room data | Requirement provider, maintainer and operator |
| Secondary | Facility management | Know the condition of the rooms over time, spot poor ventilation; correct room and equipment data | Requirement provider |
| Secondary | Room scheduling office (calendar owner) | The calendar stays the single source of truth: no double bookings, no blocked rooms through careless or excessive booking, no load on their system | Constraint provider |
| Secondary | Building safety officer | People are warned when a room has a dangerous value and are not sent there; few false alarms; no false belief that this replaces a certified alarm system | Constraint provider |
| Secondary | Third-party developers | Documented, stable, JSON REST APIs to build their own apps | Requirement provider |
| External | Standards and regulators (EU, national) | Comfort criteria follow recognised indoor-environment standards; personal data follows the GDPR | Constraint provider |
| External | Course lecturer (acts as the client) | A complete, justified, working system; clear report and pitch | Decision maker, validator |
| Hidden | People with disabilities | Accessible UI; step-free or equipped rooms must be findable | Constraint provider |
| Hidden | Data protection officer | Accounts and bookings link a person to a place and a time: store as little as possible, for a limited time, and never show it to other users | Constraint provider |
| Hidden | People already in a room | Sensors measure conditions, not people: no sound recording, no camera, no presence tracking | Constraint provider |
| Hidden | Development team | Parts that can be built, tested and replaced independently by six people | Maintainer |

### Potential stakeholder conflicts

| Conflict | Resolution |
|---|---|
| Comfort vs availability: the healthiest room is occupied | Only free rooms in the requested time window are ranked; the best occupied room is not shown as a choice |
| User preference vs standard: a user wants 26 °C, the standard says 20 to 24 °C | The standard is the default profile; the user may override it for their own ranking only. The recommendation view states when a room is outside the standard |
| Open APIs vs privacy and security: third parties want data, the building wants to know who reads it | The documentation is public, the data needs a token. A developer gets a normal user account. Calendar events carry time and room only |
| Easy access vs identity: a login is one more step for the user, but a booking needs an owner | Everyone logs in once per session; the ranking works with defaults right after it (NFR6) |
| Booking freedom vs fair use: one person could block many rooms | Limits per account (BR6); users cancel their own bookings, an administrator can cancel any |
| Accountability vs privacy: someone must be able to clear up a wrong booking, but nobody should see who sits where | The calendar shows only "busy". The Pi alone knows which account booked, and forgets it 30 days after the event (NFR5) |
| Safety vs trust in cheap sensors: a warning helps, a false alarm annoys | An alert removes the room from the ranking and informs; it is presented as a hint, not as a certified alarm |
| Cheap sensors vs trusted data | Sensor readings carry a timestamp and a freshness check; a stale value is marked and counts as not compliant instead of silently giving a wrong score |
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
| US8 | As a user, I want presets such as "quiet study" or "lecture", so that I do not set every weight myself | Should | Final |
| US9 | As a user with a mobility need, I want to filter for accessible rooms, so that I do not waste a trip | Should | Final |
| US20 | As a user, I want to log in with my own account, so that my bookings and settings are mine | Must | Final |
| US21 | As a user, I want to book the recommended room for a free slot directly from the ranking, so that nobody else takes it on my way there | Should | Final |
| US22 | As a user, I want to see and cancel my own bookings, so that a room I no longer need becomes free again | Should | Final |
| US23 | As a user, I want to see which rooms were left out and why, so that I can relax a requirement that is not essential | Should | Final |
| US24 | As a teacher, I want to save my needs and preferences under a name, so that I do not enter them again for every lecture | Could | Final |
| US25 | As a user, I want to be warned when a room has a dangerous value, so that I do not go there | Should | Final |

### System administrator (A)

| ID | Story | Priority | Stage |
|---|---|---|---|
| US10 | As an administrator, I want plots of temperature, humidity, sound and air quality over time, so that I can check the system works and rooms stay healthy | Must | Release I |
| US11 | As an administrator, I want to see the periods when a sensor was disconnected, so that I can repair it and know which data is missing | Must | Release I |
| US12 | As an administrator, I want to see the facilities of a room and the calendar events of a period, so that I can verify the input data the ranking uses | Must | MVP |
| US13 | As an administrator, I want to log in, so that only authorised people see the monitoring dashboard | Must | Final |
| US14 | As an administrator, I want to see which sensor is stale right now, so that I fix it before the ranking becomes wrong | Should | Release I |
| US19 | As an administrator, I want to edit a room's capacity, accessibility and facilities, so that the ranking uses up-to-date room data ([#91](https://github.com/Lem0n3de8/IOT-Group-2/issues/91)) | Could | Final |
| US26 | As an administrator, I want to create and delete user accounts, so that only members of the university get in | Must | Final |
| US27 | As an administrator, I want a calendar view of the bookings of all rooms, so that I see at a glance how the rooms are used | Should | Release I |
| US28 | As an administrator, I want to see, acknowledge and look back at alerts, so that I can react and explain what happened | Should | Final |

### Third-party developer (D)

| ID | Story | Priority | Stage |
|---|---|---|---|
| US15 | As a developer, I want a documented REST API for the input data (sensors, facilities, calendar), so that I can build my own tools | Must | MVP |
| US16 | As a developer, I want a documented REST API for the ranking with preferences as parameters, so that I can embed room recommendations in my app | Must | Release I |
| US17 | As a developer, I want the API protected with tokens, so that the data is only used by authorised clients | Should | Final |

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
| Set preferences | | Time window (US3), Criteria importance (US4), Desired temperature (US5) | Presets (US8), Saved sets (US24) |
| Find a room | | Ranked list (US1), Facility filter (US2), Score breakdown (US6) | User login (US20), Accessible rooms (US9), Rooms left out (US23) |
| Use the room | Current readings (US7) | | Book (US21), My bookings (US22), Danger warning (US25) |
| Monitor the system | Verify input data (US12) | Sensor plots (US10), Disconnection periods (US11), Stale sensors (US14), Booking calendar (US27) | Room history (US18), Alerts (US28) |
| Administer | | | Admin login (US13), Accounts (US26), Edit rooms (US19) |
| Integrate (APIs) | Input data API (US15) | Ranking API (US16) | Secured API (US17) |

## 4. Functional requirements

| ID | Requirement | Stories | Brief |
|---|---|---|---|
| FR1 | The system collects the sensor quantities of each instrumented room (temperature, humidity, sound, light, pressure, an air-quality index) at a regular interval and stores them with a timestamp | US7, US10 | T1, T2 |
| FR2 | The system retrieves room facilities and calendar events from their web services and stores or caches them | US2, US3, US12 | T1, T2 |
| FR3 | The system detects that a sensor has stopped reporting and records the start and end of the gap | US11, US14 | T6 (UI2) |
| FR4 | The system maps each raw measurement to a compliance value in [0, 1] using a desired profile. The default profile comes from a European or national standard | US5 | T3, T4 |
| FR5 | The user can replace the default profile with their own (desired range per criterion) for one request | US5 | T4 |
| FR6 | The user states the relative importance of the criteria as pairwise comparisons on the Saaty scale (1 to 9); the system derives the weights | US4 | T4, T6 |
| FR7 | The system filters rooms by required facilities and minimum capacity | US2 | T4 |
| FR8 | The system filters rooms by calendar: only rooms free during the requested time window (any timeslot of the requested length) are ranked | US3 | T4 |
| FR9 | The system aggregates the compliance values with the weights (AHP weights and a weighted sum, D20) into one score per room and returns the rooms ordered best first | US1 | T4 |
| FR10 | The response includes the score per room and the contribution of each criterion | US6 | T4 |
| FR11 | REST API 1 returns sensor values over a period, the facilities of a room and calendar events over a period | US15 | T5 |
| FR12 | REST API 2 returns the ranking; needs, preferences and profile are request parameters | US16 | T5 |
| FR13 | Both APIs are documented with Swagger (OpenAPI) and return JSON | US15, US16 | T5 |
| FR14 | UI1 lets the user set needs, the time window, criteria importance (Saaty scale) and desired profile, and shows the ranking | US1 to US7 | T6 |
| FR15 | UI1 has a second tab with the Swagger documentation | US15, US16 | T6 |
| FR16 | UI2 shows plots of the sensor data over time, disconnection periods, room facilities and calendar events; long periods are shown as averages | US10 to US12, US14, US18 | T6 |
| FR17 | Every user and the administrator log in; UI1, UI2 and both APIs require a JWT, except the login, `/health` and the Swagger documentation (D21, D24) | US13, US17 | T5 (bonus) |
| FR18 | The ranking marks a room whose latest reading is stale, counts the stale value as not compliant, and does not treat missing data as a good value | US6, US14 | T4 |
| FR19 | The user can choose a preset that fills in weights and profile, and can change it for one request | US8 | extra |
| FR20 | The user can filter for accessible rooms | US9 | extra |
| FR21 | The expected reporting interval and the stale threshold are configuration per sensor type, not code | US11, US14 | T6 (UI2) |
| FR22 | An administrator creates, lists and deletes accounts with the role `user` or `admin`; users change their own password. There is no self-registration | US20, US26 | extra |
| FR23 | A logged-in user books a free slot of a room. The booking is an event in the calendar service, so every client sees the room as busy, and the next ranking respects it | US21 | extra |
| FR24 | A user lists and cancels their own bookings; an administrator can cancel any booking | US22 | extra |
| FR25 | The ranking response lists the rooms that were left out, each with every check it failed | US23 | extra |
| FR26 | A user stores named preference sets (needs, comparisons, profiles), visible only to them | US24 | extra |
| FR27 | The system raises an alert when a node reports danger or a reading crosses a critical limit, leaves the room out of the ranking while it lasts, shows it in UI1 and UI2, and keeps the history. An administrator can acknowledge it | US25, US28 | extra |
| FR28 | An administrator edits the capacity, accessibility and facilities of a room in UI2; the change goes to the facilities service | US19 | extra |
| FR29 | UI2 shows the bookings of all rooms in a day and week calendar | US27 | extra |
| FR30 | The start page explains the product and leads to the user login and the administration; it shows no room data | US20 | extra |

## 5. Non-functional requirements

| ID | Quality | Requirement | Check |
|---|---|---|---|
| NFR1 | Performance | REST API 2 answers a ranking request in under 2 s for 10 rooms on the Raspberry Pi 4 | Timed API test on the Pi |
| NFR2 | Reliability | The Pi keeps collecting after a sensor, web service or network outage and resumes without manual restart | Unplug a sensor for 5 min, check recovery and the recorded gap |
| NFR3 | Reliability | Sensor data is never silently lost: a reading counts only once committed, and missing data is detected (message counter, sensor gaps) and shown. Delivery itself is not guaranteed (MQTT QoS 0) | Integration test with a failing database; unplug test |
| NFR4 | Security | Both APIs answer 401 without a valid token and 403 for a valid token with the wrong role; no secret is committed to git | API test; secret scan |
| NFR5 | Privacy | Calendar events carry time and room only. An account is a free username, a password hash and a role: no real name, no email. Which account made a booking is known to the Pi only, never shown to other users, and deleted 30 days after the event | Contract test on the API response; review of the database schema |
| NFR6 | Usability | A first-time user obtains a ranking in at most 3 interactions after the login, with default settings | Usability test with 3 people outside the team |
| NFR7 | Usability | UI1 is usable on a phone screen and is keyboard accessible | Manual check at 360 px width |
| NFR8 | Maintainability | Each component (sensors, Pi, web services, frontends) is replaceable behind a documented interface; the interfaces are documented before they are implemented | Review of contract documents |
| NFR9 | Portability | The Pi software runs on Raspberry Pi OS Lite (4 GB RAM) and also on a developer laptop without hardware (simulator) | Run on both |
| NFR10 | Interoperability | All data payloads are JSON; timestamps are ISO 8601 in UTC | Schema validation |
| NFR11 | Resource limits | Whole system on the Pi uses under 2 GB RAM and limits writes to the microSD card | Measure on the Pi |
| NFR12 | Explainability | Criteria and thresholds cite their regulatory source in the documentation | Review of the criteria document |
| NFR13 | Storage | Database growth is bounded: a documented retention rule keeps raw readings for a limited time and older data aggregated, sized for the Pi's microSD card | Storage estimate in the database document; check after a week of simulated data |
| NFR14 | Time | Timestamps are stored in UTC; UIs display Europe/Luxembourg local time, and calendar comparison is done in UTC | Test across a daylight-saving change |
| NFR15 | Operability | The Pi service writes structured logs without personal data, exposes `/health`, and a documented runbook restarts it after a power loss | Pull the power, follow the runbook |
| NFR16 | Security | Passwords and tokens are encrypted on the way from the browser to the Pi (HTTPS), and only known nodes can publish to the broker | Connection test over HTTP and HTTPS; publish without credentials |
| NFR17 | Consistency | Two users can never book overlapping slots of a room, even when they ask at the same moment | Test with parallel requests |
| NFR18 | Honesty | Every figure or screenshot with simulated values says so; the documentation names the simulated rooms | Review of the report and the pitch |

### Business rules

- BR1. A room is ranked only if it meets every need (facilities, seats, accessibility), has a free slot in the time window and has no active alert. Stale or missing sensor data does not remove it, but is flagged and lowers its score or its place.
- BR2. A user's profile, preset or saved set changes only that user's requests; it never changes the default profile.
- BR3. The default profile is read-only except for the team through the criteria file.
- BR4. An event that ends exactly when a slot starts, or starts exactly when it ends, does not make the room busy.
- BR5. A quantity that a node does not deliver (failed read, air-quality sensor still warming up in the first two
  minutes) is missing data, not a value of zero.
- BR6. A booking starts at most 15 minutes ago (the ranking offers slots from now on), ends within the 14 days the Pi
  knows, lasts 15 minutes to 4 h, and an account has at most 5 bookings that are not over.
- BR7. The calendar service owns the bookings. A slot is free only if the calendar says so; if the calendar cannot be
  reached, nothing is booked.
- BR8. A room with an active alert is not ranked and cannot be booked. Existing bookings stay. Acknowledging an alert does
  not end it; it ends when the values are normal again.

## 6. Use cases

Actors: **End user** (student or teacher), **Administrator**, **Third-party developer**; secondary actors
**Sensor node**, **Calendar service**, **Facilities service**. Every use case of a person includes UC5 Log in.

![Use case diagram](assets/02-use-cases.png)
*Use case diagram. Source: [02-use-cases.puml](diagrams/02-use-cases.puml).*

| ID | Use case | Primary actor | Stories | Requirements |
|---|---|---|---|---|
| UC1 | Rank rooms | End user | US1 to US6, US8, US9, US23, US24 | FR4 to FR10, FR12, FR14, FR18 to FR20, FR25, FR26 |
| UC2 | Inspect a room | End user | US7 | FR1, FR11 |
| UC3 | Monitor sensors | Administrator | US10, US11, US14, US18 | FR1, FR3, FR16, FR21 |
| UC4 | Verify input data | Administrator | US12, US27 | FR2, FR16, FR29 |
| UC5 | Log in | End user, administrator, developer | US13, US17, US20 | FR17, FR30 |
| UC6 | Read input data through the API | Developer | US15 | FR11, FR13 |
| UC7 | Read the ranking through the API | Developer | US16 | FR12, FR13, FR15 |
| UC8 | Report sensor data | Sensor node | US7, US10 | FR1 |
| UC9 | Synchronise calendar and facilities | Calendar and facilities services | US2, US3 | FR2 |
| UC10 | Book a room | End user | US21, US22 | FR23, FR24 |
| UC11 | Manage accounts | Administrator | US26 | FR22 |
| UC12 | Handle an alert | Sensor node, administrator | US25, US28 | FR27 |
| UC13 | Edit a room | Administrator | US19 | FR28 |

### UC1 Rank rooms

| Field | Content |
|---|---|
| Actor | End user. Secondary: none (reads stored data) |
| Goal | Get the free rooms in a time window, ordered by suitability for the user |
| Preconditions | The user is logged in; sensor and calendar data exist for at least one room |
| Main flow | 1. User opens UI1.<br>2. User enters needs (facilities, minimum seats) and the time window.<br>3. User optionally sets the importance of the criteria and the desired profile.<br>4. System removes rooms that miss a need, have no free slot or have an active alert.<br>5. System maps each remaining room's latest readings to compliance values using the profile.<br>6. System aggregates them with the criteria weights into one score per room.<br>7. System shows the rooms best first, with scores and criterion contributions |
| Alternative flows | 3a. User skips preferences: system uses the default profile and equal weights.<br>4a. No room passes the filters: system says so and names the filter that removed the most rooms.<br>5a. A sensor is stale: system marks the room and counts that criterion as not compliant instead of using the old value as current |
| Postcondition | The user sees a ranking; the request itself is not stored |
| Requirements | FR4 to FR10, FR12, FR14, FR18, FR25 |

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

### UC10 Book a room

| Field | Content |
|---|---|
| Actor | End user. Secondary: calendar service |
| Goal | Reserve a recommended room for a free slot |
| Preconditions | The user is logged in and sees a ranking (UC1) |
| Main flow | 1. User chooses a room and confirms its free slot.<br>2. System checks the limits of the account and that the room has no active alert.<br>3. System creates the event in the calendar service, which refuses overlaps.<br>4. System stores which account made the booking and updates its copy of the calendar.<br>5. System confirms the room and the time |
| Alternative flows | 2a. A limit is reached: system names the limit and books nothing.<br>3a. Someone else took the slot: system says so and offers a new ranking.<br>3b. The calendar service does not answer: system reports that nothing is booked, and removes the event if it was created after all.<br>5a. User cancels later: system removes the event and the slot is free again |
| Postcondition | The slot is busy for everyone; only the user and administrators can cancel it |
| Requirements | FR23, FR24, NFR5, NFR17, BR6 to BR8 |

## 7. Behaviour: sequence diagrams

Participants follow the boundary, control, entity pattern of the course. Comm. B is MQTT (D17), Comm. C and D are REST
(D22). The login is left out of the diagrams: every request carries a token.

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

![Book a room](assets/14-seq-book-room.png)
*UC10 Book a room (planned). Source: [14-seq-book-room.puml](diagrams/14-seq-book-room.puml).*

## 8. Traceability and status

Owners and stories per component:

| Component | Owner | Stories |
|---|---|---|
| `sensors/` | Misael | US7, US10, US11, US25 (data side) |
| `webservices/` | Christopher | US2, US3, US9, US12, US19, US21, US22 (data side) |
| `pi/` | Erikas | All stories that need data, logic or an API: US1 to US28 except the screens |
| `ml/` | Daniel | US4, US5, US8, US25 (criteria, presets and critical limits) |
| `frontend/user/` | Charis | US1 to US9, US15 to US17 (Swagger tab), US20 to US25 |
| `frontend/admin/` | Grégoire | US10 to US14, US18, US19, US26 to US28; rules for US17 and US20 |

Implementation status of the requirements on **2026-12-30**. "Done" means implemented and covered by automated tests.
The stack runs on the Raspberry Pi. The real sensor node was tested there on 2026-12-20 and is switched on on request.

| Requirement | Status | What is missing |
|---|---|---|
| FR1 collect and store | Done | Verified on the Pi with the real node, including an unplug test ([#22](https://github.com/Lem0n3de8/IOT-Group-2/issues/22)) |
| FR2 facilities and calendar | Done | Runs on the Pi against the facilities and calendar services; the calendar holds seeded bookings only |
| FR3 gaps, FR18 stale flag | Done | |
| FR4, FR5 profiles | Partial | Compliance, default and per-request profiles work; thresholds for sound, light and air quality are placeholders, the others need a check against the standard ([#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)) |
| FR6 Saaty weights, FR7 to FR10, FR12 ranking | Done | Slots are scored with current readings (D20); a forecast is outlook |
| FR11 API 1, FR13 Swagger | Done | A developer uses a normal user account, which may read all input data, also over a period |
| FR14, FR15 user interface UI1 | Partial | Room cards with the latest readings only; ranking, preferences, profile editor and the Swagger tab are missing ([#37](https://github.com/Lem0n3de8/IOT-Group-2/issues/37), [#39](https://github.com/Lem0n3de8/IOT-Group-2/issues/39)) |
| FR16 admin interface UI2 | Done | Plots, disconnection periods, stale sensors, facilities and bookings ([#26](https://github.com/Lem0n3de8/IOT-Group-2/issues/26)); unit tests cover the logic, the screens are checked by hand; not yet run on the Pi |
| FR17 authentication | Partial | Login, roles and token checks work on the Pi (D21, D24). Missing: the UI1 login ([#99](https://github.com/Lem0n3de8/IOT-Group-2/issues/99)), so the Pi runs with `USER_LOGIN_REQUIRED=0` until then; a wrong role still answers 401 instead of 403 ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)) |
| FR19 presets | Not started | [#47](https://github.com/Lem0n3de8/IOT-Group-2/issues/47) |
| FR20 accessibility filter | Done | |
| FR21 interval configuration | Partial | One interval for all sensor types |
| FR22 accounts | Partial | API done, also to change one's own password; missing: UI2 screen ([#97](https://github.com/Lem0n3de8/IOT-Group-2/issues/97)) |
| FR23, FR24 booking, NFR17 | Partial | API done, tested with parallel requests and against the calendar service; missing: UI1 screens ([#94](https://github.com/Lem0n3de8/IOT-Group-2/issues/94)) |
| FR25 rooms left out | Partial | API done (`excluded` in the ranking); missing: UI1 screen ([#37](https://github.com/Lem0n3de8/IOT-Group-2/issues/37)) |
| FR26 saved sets | Partial | API done (`/api/v1/preferences`); missing: UI1 screen ([#37](https://github.com/Lem0n3de8/IOT-Group-2/issues/37)) |
| FR27 alerts | Partial | Pi done and tested with simulated messages; missing: the emergency sensor, the critical limits ([#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)) and both UIs ([#51](https://github.com/Lem0n3de8/IOT-Group-2/issues/51)) |
| FR28 room editing | Not started | [#91](https://github.com/Lem0n3de8/IOT-Group-2/issues/91) |
| FR29 booking calendar | Not started | [#89](https://github.com/Lem0n3de8/IOT-Group-2/issues/89) |
| FR30 start page | Not started | [#99](https://github.com/Lem0n3de8/IOT-Group-2/issues/99) |
| NFR1 ranking time | Done | 25 ms for the 5 rooms on the Pi, 95 % under 0.4 s with 10 requests at once (2026-12-31). The time grows with the number of rooms, so 10 rooms stay far below 2 s |
| NFR2 recovery | Done | Node unplugged for 2.5 min: gap recorded, recovery without a restart ([#22](https://github.com/Lem0n3de8/IOT-Group-2/issues/22)) |
| NFR3 no silent loss, NFR5 privacy, NFR8 interfaces, NFR9 portability, NFR10 formats | Done | Checked by the test suite and contract documents; for NFR5 a test checks that no answer about bookings names an account |
| NFR4 token checks | Partial | 401 is tested on every protected route; 403 for a wrong role is missing ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)) |
| NFR6, NFR7 usability of UI1 | Not started | Needs the ranking page ([#39](https://github.com/Lem0n3de8/IOT-Group-2/issues/39)) and three people outside the team |
| NFR11 memory | Done | On the Pi (2026-12-30, little load): 284 MiB for the six containers, 485 MiB for the whole system including the operating system and Docker |
| NFR12 cited sources | Partial | See FR4 ([#4](https://github.com/Lem0n3de8/IOT-Group-2/issues/4)) |
| NFR13 bounded storage | Done | Check on the Pi's card after a week of real data |
| NFR14 time zones | Partial | UTC storage done; UI2 shows Luxembourg time (tested across daylight-saving changes); UI1 to do |
| NFR15 operability | Partial | Logs, `/health` and the [runbook](components/pi/runbook.md) done; all services came back by themselves after a reboot (2026-12-30); a hard power cut is not tested |
| NFR16 encryption, broker accounts | Not started | [#100](https://github.com/Lem0n3de8/IOT-Group-2/issues/100) |
| NFR18 simulated data is named | Open until the report | Applies to every figure from `Room_2` to `Room_5` |
