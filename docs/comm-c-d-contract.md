# Comm. C and D: interface contract

The interface between the web services (`webservices/`, owner Christopher) and the Raspberry Pi (`pi/`, owner
Erikas): endpoints, payloads, the sync algorithm the Pi follows, and what each side relies on. The reasons
behind the design are in [comm-c-d-protocols.md](comm-c-d-protocols.md).

Machine-readable contracts, generated from the code with `python3 webservices/tools/export_openapi.py`:

| File | Content |
|---|---|
| [contracts/openapi-facilities.json](contracts/openapi-facilities.json) | OpenAPI of the Facilities service (Comm. C) |
| [contracts/openapi-calendar.json](contracts/openapi-calendar.json) | OpenAPI of the Calendar service (Comm. D) |
| [contracts/comm-c-room.schema.json](contracts/comm-c-room.schema.json) | JSON Schema of one room message |
| [contracts/comm-d-event.schema.json](contracts/comm-d-event.schema.json) | JSON Schema of one event message |

A running service also serves Swagger UI at `/docs` and the spec at `/openapi.json`.

## 1. Common rules

| Rule | Value |
|---|---|
| Format | JSON, UTF-8 |
| Timestamps | ISO 8601 UTC, `YYYY-MM-DDTHH:MM:SSZ` (D10, NFR10). Inputs accept any RFC 3339 offset |
| Room identifier | `Room_1` .. `Room_5` in the provided data. The same id is the facilities room id, the calendar id and the event `location` |
| Authentication | Reads public. Writes need `Authorization: Bearer <JWT>` with the role named per endpoint. `401` without a valid token, `403` with the wrong role |
| Errors | Facilities: FastAPI `{"detail": ...}`. Calendar: Google style `{"error": {"code", "message", "errors": [{"reason"}]}}` |
| Health | `GET /health` on each service |

Default ports in development: Facilities `8001`, Calendar `8002` ([webservices/RUNNING.md](../webservices/RUNNING.md)).

## 2. Comm. C: Facilities service, base path `/api/v1`

### Room message

Matches `Room` and `Facility` of the [class diagram](diagrams/08-class-diagram.puml).

```json
{
  "id": "Room_2",
  "name": "Room_2",
  "capacity": 23,
  "accessible": true,
  "facilities": [
    {"type": "computers", "quantity": 20},
    {"type": "robots_for_training", "quantity": 10},
    {"type": "videoprojector", "quantity": 1}
  ],
  "version": 2,
  "updated": "2026-12-02T13:45:08Z",
  "links": {
    "self": "/api/v1/rooms/Room_2",
    "facilities": "/api/v1/rooms/Room_2/facilities",
    "calendar": "/calendar/v3/calendars/Room_2/events"
  }
}
```

- `accessible` is `true` when the room has step-free access (FR20, US9); `false` also means unknown.
- `facilities` is sorted by `type`; each `type` appears at most once. A facility the room does not have is absent.
- Known types in the data: `videoprojector`, `computers`, `robots_for_training`. New types may appear; the Pi
  must store unknown types rather than reject them.

### Endpoints

| Method and path | Auth | Response |
|---|---|---|
| `GET /rooms[?accessible=true\|false]` | public | `200 {version, rooms: [Room]}`, only rooms with that `accessible` value when the parameter is given, with `ETag: "v<version>"`, `Cache-Control: public, max-age=900`, `Last-Modified`. `304` if `If-None-Match` matches |
| `GET /rooms/{room_id}` | public | `200 Room` (`ETag: "<room_id>-v<version>"`), `304`, `404` |
| `GET /rooms/{room_id}/facilities` | public | `200 [Facility]`, `404` |
| `GET /changes?since={version}` | public | `200 {version, changed: [Room], deleted: [room_id]}`; `304` if `If-None-Match` matches the current ETag; `410` if `since` is newer than the store (store reset) |
| `PUT /rooms/{room_id}` | `facility_admin` | Body `{name?, capacity, accessible?, facilities: [Facility]}`; `accessible` defaults to `false`. `200 Room` (replaced) or `201 Room` (created); `422` on duplicate types |
| `DELETE /rooms/{room_id}` | `facility_admin` | `204`, `404` |

Every write increments the store `version`; the changed room carries the new `version`.

## 3. Comm. D: Calendar service, base path `/calendar/v3`

A subset of Google Calendar API v3: one resource calendar per room, `calendarId` = room id.

### Event message

```json
{
  "kind": "calendar#event",
  "id": "f4c2890afcfb0720327233155c",
  "status": "confirmed",
  "location": "Room_1",
  "start": {"dateTime": "2024-10-29T07:00:00Z", "timeZone": "UTC"},
  "end":   {"dateTime": "2024-10-29T08:00:00Z", "timeZone": "UTC"},
  "created": "2026-12-02T13:45:08Z",
  "updated": "2026-12-02T13:45:08Z"
}
```

- `status` is `confirmed`, `tentative` (both make the room busy) or `cancelled` (seen only with `showDeleted` or
  in incremental sync).
- No `summary`, `description`, `organizer` or attendee field exists (NFR5). Such fields sent by a client are
  ignored.
- There are no recurring events; every booking is a single event.

### Endpoints

| Method and path | Auth | Response |
|---|---|---|
| `GET /calendars` | public | `200 {kind, items: [{id, summary, timeZone: "UTC", description}]}` |
| `GET /calendars/{id}/events` | public | `200 {kind, summary, timeZone, updated, items: [Event], nextPageToken?, nextSyncToken?}`. See parameters below |
| `GET /calendars/{id}/events/{eventId}` | public | `200 Event` (also when cancelled), `404` |
| `GET /calendars/{id}/events.ics` | public | RFC 5545 iCalendar; optional `timeMin`, `timeMax`; `SUMMARY:Busy` |
| `POST /freeBusy` | public | Body `{timeMin, timeMax, items: [{id}]}`. `200 {timeMin, timeMax, calendars: {id: {busy: [{start, end}]}}}`; overlapping and adjacent bookings merged, clipped to the window; unknown id gives `errors: [{reason: "notFound"}]` |
| `POST /calendars/{id}/events` | `calendar_editor` | Body `{start: {dateTime, timeZone?}, end: {...}, status?}`. `200 Event`; `409` overlap; `400` end not after start |
| `PATCH /calendars/{id}/events/{eventId}` | `calendar_editor` | Body with any of `start`, `end`, `status`. `200 Event`; `404`; `409` |
| `DELETE /calendars/{id}/events/{eventId}` | `calendar_editor` | `204`; the event stays as `cancelled` for incremental sync; `410` if already cancelled |

Parameters of `GET /calendars/{id}/events`:

| Parameter | Meaning |
|---|---|
| `timeMin`, `timeMax` | Window: events with `end > timeMin` and `start < timeMax` |
| `syncToken` | Return only events changed since the token, cancelled ones included. Cannot be combined with `timeMin`, `timeMax` or `orderBy` (`400`). Invalid or too old: `410` reason `fullSyncRequired` |
| `pageToken`, `maxResults` (1 to 2500, default 250) | Paging. Only the last page carries `nextSyncToken` |
| `showDeleted` | Include cancelled events in a window query |
| `orderBy` | `startTime` (default order) or `updated` |

## 4. Sync algorithm

**What the Pi does today** is simpler: it reads all rooms at most every 15 min and the whole calendar window (7 days back,
15 days ahead) every 5 min, and replaces its copy. With five rooms this is enough and leaves no sync state that can go
wrong. The incremental algorithm below is what the services support for more rooms.

The consumer in [webservices/tests/test_consumer_contract.py](../webservices/tests/test_consumer_contract.py) is a
minimal reference implementation of these steps and is run by the test suite.

### Comm. C, every 15 min

| Step | Request | On response |
|---|---|---|
| First run | `GET /api/v1/rooms` | Store all rooms, `version` and `ETag` |
| Later runs | `GET /api/v1/changes?since=<version>`, `If-None-Match: <ETag>` | `304`: nothing to do. `200`: upsert `changed`, delete `deleted`, store the new `version` and `ETag`, in one transaction. `410`: do the first-run step again |

### Comm. D, every 1 to 2 min, per calendar from `GET /calendars`

| Step | Request | On response |
|---|---|---|
| First run, and once a day | `GET events?timeMin=now-7d&timeMax=now+30d`, follow `nextPageToken` | Replace the room's events in that window; store `nextSyncToken` |
| Later runs | `GET events?syncToken=<token>`, follow `nextPageToken` | Upsert `confirmed`/`tentative`, delete `cancelled`; store the new `nextSyncToken` |
| `410` | — | Drop the token and do the first-run step |

### Both links

- Network error, timeout or `5xx`: keep the last good data, record the failure time so the data's age can be
  shown, and retry with exponential backoff capped at 15 min (process view, architecture section 3.4). The
  first success ends the outage period.
- Store only what the ranking and REST API 1 need: room, capacity, accessibility and facilities; event id, room, start, end and
  status.

## 5. What the web services guarantee

| ID | Guarantee |
|---|---|
| G1 | Room ids are stable and equal to calendar ids and event `location` |
| G2 | Every timestamp in a response is UTC with a `Z` suffix |
| G3 | No personal data in any response |
| G4 | A change made through the API is visible to the next `/changes` or `syncToken` request |
| G5 | Deletions are reported (facilities tombstones, cancelled events) until the service is reset or tombstones are purged; after that, old versions and tokens get `410`, never silently incomplete data |
| G6 | Read endpoints need no token |
| G7 | The services start from the provided data with no manual step: an empty database is seeded from `webservices/data/room_facilities_data.json` and the demo agenda generator |

## 6. What the web services rely on from the Pi and the rest of the system

| ID | Expectation | From |
|---|---|---|
| R1 | Outbound HTTP(S) from the Pi to both services; nothing reaches into the Pi | Pi, network |
| R2 | The Pi clock is synchronised with NTP (windows and data age depend on it) | Pi ([hardware.md](components/pi/hardware.md)) |
| R3 | The Pi polls no faster than the periods in section 4 | Pi sync |
| R4 | The Pi follows `410` by a full sync and does not retry the same token or version | Pi sync |
| R5 | Write tokens are issued with the shared secret `COMM_CD_JWT_SECRET` (later by an identity provider), roles `facility_admin` and `calendar_editor` | Security (UI2 owner) |
| R6 | In deployment, a reverse proxy terminates TLS in front of both services | Deployment |
| R7 | The Pi's REST API 1 re-exposes facilities and events of a period, keeping events to time and room (NFR5) | Pi REST API 1 |

## 7. Demo data

| Item | Value |
|---|---|
| Rooms | 5, from `webservices/data/room_facilities_data.json` (one with a real sensor node, see requirements.md) |
| Bookings | Deterministic per room and day, weekdays only, between 08:00 and 20:00 building time (`COMM_CD_SEED_TZ`). They cover the sensor period 2024-10-29 to 2024-11-05 and the next 14 days from the service's first start |
