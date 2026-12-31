# Comm. C and D: protocols and design

How the Raspberry Pi gets room facilities (Comm. C) and the shared university agenda (Comm. D) from the web
services in `webservices/`, and why. The endpoint and payload contract is in
[comm-c-d-contract.md](comm-c-d-contract.md); machine-readable contracts are in [contracts/](contracts/).

Owner: web services (Christopher). Boundary partner: Pi core (Erikas), see [architecture.md](architecture.md)
section 4.3.

This design is the web-service side's answer to the `Decision:` issue on the transport of Comm. C and D
(architecture section 4.4). It is binding for `webservices/` and becomes the team decision when that issue is
closed.

## 1. The data on the two links

| Link | Data | Size | Change rate | Typical question |
|---|---|---|---|---|
| Comm. C | Rooms: name, seats, facilities (`{type, quantity}`) | about 1.5 KB for 5 rooms | a few times a year | "Which rooms have a projector and 10 seats?" |
| Comm. D | Bookings per room: period and status | a few events per room and day | a few times a day | "Is Room_2 free for 1 h in the next two days?" |

Neither is telemetry. Both are business data held by university systems on the university network and read by
the Pi ([deployment view](assets/07-deployment-view.png)).

## 2. Decision: HTTPS + REST/JSON, pulled by the Pi

| Property | Comm. C (facilities) | Comm. D (agenda) |
|---|---|---|
| Transport | HTTPS (TLS at a reverse proxy), HTTP/1.1 keep-alive | same |
| Style | REST, JSON, OpenAPI | REST, JSON, OpenAPI; subset of Google Calendar API v3 |
| Initiator | Pi (pull) | Pi (pull) |
| Freshness | `Cache-Control: max-age=900`, `ETag`, `If-None-Match` → `304`, delta `GET /changes?since=` | `syncToken` incremental sync, `410 Gone` → full resync |
| Poll period | 15 min | 1 to 2 min |
| Extra | — | `POST /freeBusy`; RFC 5545 `.ics` export |

### Why

| Reason | Quality attribute |
|---|---|
| The Pi opens every connection, so no inbound port on the Pi and nothing to change in the university firewall | Reliability, security |
| HTTP is the course's protocol for back-end data sharing (RFC 7452 models, lecture slide 130); C and D move data from back-end systems to a gateway | Fit to the course |
| The data is queried by time window and changes slowly; request/response fits, publish/subscribe does not | Simplicity |
| Conditional GET and incremental sync make an idle poll a few hundred bytes (section 4) | Resource limits (NFR11) |
| The services keep a change log (version and tombstones for C, sequence and tombstones for D). After an outage one request returns everything the Pi missed: the offline tolerance of a queue without a broker | Reliability (NFR2) |
| Same stack as Comm. E (REST, JSON, OpenAPI with Swagger), so one toolset and one documentation style | Maintainability (NFR8), interoperability (NFR10) |
| Comm. D mirrors Google Calendar v3 (one resource calendar per room, `timeMin`/`timeMax`, `syncToken`, `freeBusy`). The Pi adapter can later point at the real university agenda without changing its algorithm | Maintainability (D6: replaceable adapter) |

### Alternatives rejected

| Alternative | Why not for C and D |
|---|---|
| MQTT | Built for telemetry. A retained message holds only the last value; there is no "events between t1 and t2" query; a broker must be run; university systems do not speak it. A candidate for Comm. B instead |
| CoAP | For constrained nodes over UDP; our servers are not constrained, UDP is often filtered, poor OpenAPI tooling. Its caching ideas (ETag validation, Max-Age freshness) are kept in HTTP form |
| AMQP | Enterprise broker; heavy for two low-rate, query-style links |
| O-MI / O-DF | Good semantic interoperability, but little tooling and not spoken by real agenda systems |
| Webhooks / WebSocket push | Needs the Pi reachable from outside or a persistent connection; a 90 s poll is fast enough for room selection |
| CalDAV | Verbose XML/WebDAV; the `.ics` export covers calendar-client interoperability |
| SOAP / WS-* | Heavier envelope and tooling than REST, and Comm. E is REST already |

## 3. Synchronisation

The services support the incremental algorithm in [comm-c-d-contract.md](comm-c-d-contract.md) section 4. The Pi
currently uses the simpler full read described there. The incremental algorithm in short:

Sequence diagram of UC9 Synchronise calendar and facilities:
[13-seq-sync-facilities-calendar.puml](diagrams/13-seq-sync-facilities-calendar.puml).

![Incremental sync](assets/13-seq-sync-facilities-calendar.png)

- **Comm. C.** First run `GET /api/v1/rooms`, keep `version` and `ETag`. Then every 15 min
  `GET /api/v1/changes?since=<version>` with `If-None-Match`: `304` nothing changed, `200` apply changed and
  deleted rooms, `410` the service was reset: full sync again.
- **Comm. D.** Per room calendar: first a windowed full sync (paged), keep `nextSyncToken`. Then every 1 to 2 min
  `GET events?syncToken=`: apply changed events, delete `cancelled` ones. `410` means the token is too old: drop it
  and do a full sync. A daily full sync moves the window forward in time.
- **Failure.** The Pi keeps the last good data, marks it with its age and retries with backoff
  ([architecture.md](architecture.md) section 3.4, process view).

Paging uses a keyset plus a snapshot sequence number, so concurrent writes never make a page skip or repeat an
event.

## 4. Bandwidth

For the incremental algorithm:

| Link | Polls per day | Idle exchange | Per day |
|---|---|---|---|
| Comm. C | 96 (every 900 s) | `304`, about 0.5 KB | about 50 KB, plus about 2 KB per real change |
| Comm. D | 960 (every 90 s) | calendar list about 0.8 KB, plus 5 empty incremental queries of about 0.5 KB | about 3.2 MB, plus about 150 KB for the daily full sync |

Total well under 5 MB per day for 5 rooms.

## 5. Time and privacy

| Rule | Source | How the services apply it |
|---|---|---|
| All timestamps UTC, ISO 8601 | D10, NFR10 | Every response timestamp is `YYYY-MM-DDTHH:MM:SSZ`; calendars report `timeZone: "UTC"`; databases store UTC. An input `dateTime` without offset is read in the `timeZone` given with it, else UTC |
| Calendar events: time and room only | NFR5 | An event is `{id, status, location (room), start, end, created, updated}`. Titles, descriptions, organizers and attendees are not accepted, stored or returned; the `.ics` export says `SUMMARY:Busy` |

The building time zone (`COMM_CD_SEED_TZ`, default Europe/Luxembourg) is used only by the demo seeder, to place
bookings at local office hours.

## 6. Security

| Item | Decision |
|---|---|
| Transport | TLS in deployment, terminated by a reverse proxy in front of uvicorn |
| Read endpoints | Public, as the brief asks ("APIs are public first"). D24 closes the Pi's API for users; these two services only hold room facilities and anonymous bookings |
| Write endpoints | JWT (HS256) bearer token. Facilities `PUT`/`DELETE` need role `facility_admin`; agenda `POST`/`PATCH`/`DELETE` need `calendar_editor`. Missing or invalid token: `401`; wrong role: `403` |
| Pi client | May send a token with role `pi_client`, so reads can be made private later without changing the Pi |
| Secrets | No secret in git (NFR4). The secret comes from `COMM_CD_JWT_SECRET`; without it the services use a random per-process secret, so no external token is accepted |

## 7. Data quality of the provided inputs

| Finding | Handling |
|---|---|
| `room_facilities_data.json` is not valid JSON (trailing commas) | The seeder removes commas that precede `}` or `]` outside strings, then parses strictly. A test checks both |
| Optional facilities (`computers`, `robots_for_training`) are missing for some rooms | Missing or zero means the facility is absent from the room's list |
| `videoprojector` is a boolean | `true` becomes `{type: "videoprojector", quantity: 1}`; `false` is left out |
| `seating_capacity` is a facility key in the file | Mapped to the room's `capacity` (class diagram: `Room.capacity`) |
| The provided file had no accessibility data (FR20, US9) | Room_1 to Room_4 now carry `"accessible": true` in the data file; Room_5 has no key and is seeded as `accessible: false`. The optional `"accessible": true` key in a room's `facilities` object is read as the room flag, not as a facility; a `facility_admin` sets it with `PUT /rooms/{room_id}` |
| Sensor files cover 2024-10-29 06:48 to 2024-11-05 06:47 | The demo agenda has bookings for these dates (to correlate occupancy with CO2) and for the next 14 days |
