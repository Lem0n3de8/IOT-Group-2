# Raspberry Pi (core)

**Owner:** Erikas | Design, contracts and decisions: [docs/components/pi/](../docs/components/pi/README.md)

Central node: ingest, storage, scoring and ranking (MCDM), REST API 1 and 2. Python 3.11, FastAPI, PostgreSQL,
Docker Compose (decisions D13 to D15). The API contract is [openapi.yaml](openapi.yaml).

## Run

```bash
cd pi
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
PI_SIMULATOR=1 uvicorn app.main:create_app --factory --reload   # http://localhost:8000/docs, demo data, no hardware
python -m pytest                                  # unit, API, contract and architecture tests
```

With containers: `cp .env.example .env`, set a password, `docker compose up --build`. The service applies the SQL
migrations itself on start (`app/repositories/migrate.py`); without `DATABASE_URL` it stores in memory. The stack
also starts the sensor broker on port 1883 (`mosquitto.conf`, anonymous for now) and connects the service to it.

### Smoke test of the whole stack

With the containers up and `PI_SIMULATOR=0` in `.env`, `./tools/smoke_test.sh` publishes one sensor message to the
broker and checks that the room is ranked. CI runs it on every change.

### Tests against PostgreSQL

The repository and database tests run on a throwaway database whose name must end in `_test` (the schema is
dropped and recreated, so never point this at real data):

```bash
podman run -d --name roomrank-test-db -e POSTGRES_USER=roomrank -e POSTGRES_PASSWORD=testonly \
  -e POSTGRES_DB=roomrank_test -p 127.0.0.1:54329:5432 docker.io/library/postgres:16-alpine
TEST_DATABASE_URL=postgresql://roomrank:testonly@127.0.0.1:54329/roomrank_test python -m pytest
```

Without `TEST_DATABASE_URL` those tests are skipped and everything else still runs.

### MQTT and CORS

Docker Compose sets this up by itself. Otherwise set `MQTT_HOST` (for example `localhost`, see `sensors/README.md`) and the Pi subscribes to
`confortroom/+/sensors` and `/status`; without it, nothing connects. Optional: `MQTT_PORT`, `MQTT_TOPIC_PREFIX`,
`MQTT_USERNAME` and `MQTT_PASSWORD` (environment only, never in git). `/health` shows `mqtt: connected | disconnected`.

A browser UI on another origin needs it listed: `CORS_ORIGINS=http://localhost:5173,https://rooms.example`. In demo
mode (`PI_SIMULATOR=1`) the usual local dev servers (ports 3000, 4173, 5173, 8080) are allowed by default. There is
never a wildcard.

### Login

Decisions D21 and D24, rules in [`docs/components/frontend-admin/security.md`](../docs/components/frontend-admin/security.md).
Every route except the login, `/health` and Swagger needs `Authorization: Bearer <token>`, from
`POST /api/v1/auth/login`; sensor-status, alert-handling and account routes need the `admin` role (`403` otherwise). The admin comes from
the environment, other users from the `app_user` table (`POST /api/v1/users`, admin only). Settings, environment only:

| Variable | Meaning |
|---|---|
| `AUTH_ENABLED` | `1` or `0`. Default: on, except with `PI_SIMULATOR=1` |
| `ADMIN_USERNAME` | The one admin account |
| `ADMIN_PASSWORD_HASH` | Argon2id hash from `python tools/hash_password.py`, never the password |
| `JWT_SECRET` | At least 32 random bytes, e.g. `openssl rand -hex 32` |
| `USER_LOGIN_REQUIRED` | `1` (default) or `0`: `0` leaves the user routes open while a front end has no login; admin routes stay protected |

With auth on, the service refuses to start if one is missing or invalid. In simulator mode without them, login
answers `501` and UI2 opens a demo session.

### Saved preference sets (#105)

A logged-in account saves up to 20 named sets of needs, comparisons and profiles under `/api/v1/preferences`; one can be
the default. Other accounts, also administrators, get `404`. A set is checked with the rules of a ranking request when it
is saved; to use it, the UI sends its values as ranking parameters. Deleting an account deletes its sets. These routes
need a login also with `USER_LOGIN_REQUIRED=0`; in the simulator without login everyone shares one demo account.

### Booking (#94, D25)

`POST /api/v1/rooms/{id}/bookings` with a `start` and an `end`, for example the `freeSlot` of the ranking, books a room for
the logged-in account; `GET /api/v1/bookings` lists the own bookings and `DELETE /api/v1/bookings/{id}` cancels one.
Administrators may list (`?all=true`) and cancel all of them, but do not see who made them. The event is created in the
calendar service, which refuses overlaps; the Pi stores which account made it until 30 days after the event.

Set `COMM_CD_JWT_SECRET` in `.env` (at least 32 bytes, `openssl rand -hex 32`). Compose gives it to the web services too.
Without it, booking answers `501`. Without `CALENDAR_URL`, for example in the simulator, bookings go to the demo calendar.

### Alerts (#51)

A node message with `"kind":"alert"` starts an alert, the next message without it ends it. `CRITICAL_LIMITS`, for example
`temperature:60,airQuality:900`, also raises an alert when a normal reading reaches its limit; it ends below 95 % of the
limit. Without the variable this second source is off. To try it on the Pi, from `pi/`:

```bash
sed 's/{/{"kind":"alert","alertType":"gas",/' ../sensors/message-example.json |
  docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s
```

The alert stays until the next normal message of Room_1, or until an administrator closes it.

To test against a real broker: `podman run -d -p 127.0.0.1:18830:1883 docker.io/library/eclipse-mosquitto:2 mosquitto -c /mosquitto-no-auth.conf`,
then `MQTT_TEST_HOST=127.0.0.1 MQTT_TEST_PORT=18830 python -m pytest tests/test_mqtt_ingest.py`.

### Checks that CI also runs

```bash
ruff check . && ruff format --check .    # lint (including security rules) and formatting
bandit -q -r app                         # common security mistakes
pip-audit .                              # known vulnerabilities in dependencies
```

## Things that surprise

- Run **one worker** only (no `--workers 2`): the MQTT subscriber and the periodic jobs run inside the service.
- Set `FACILITIES_URL` and `CALENDAR_URL` to use the web services (`webservices/`). Without them, rooms and bookings
  are **invented, even without `PI_SIMULATOR=1`**. The Compose stack sets both. `PI_SIMULATOR` only controls the fake sensor values.
- Rooms are never deleted by a sync: after switching from demo rooms to the real service, use an empty database.
- The calendar is read from 7 days back to 15 days ahead, every `SYNC_INTERVAL_S`; facilities every 15 minutes.
- A sensor message for a room the Pi does not know is rejected.
- Only one service may use the broker at a time: both would connect as `roomrank-pi` and disconnect each other.

## Try the ranking

With the demo server running (`PI_SIMULATOR=1`, which switches the login off; otherwise add `-H "Authorization: Bearer $TOKEN"`):

```
curl 'http://localhost:8000/api/v1/ranking'
curl 'http://localhost:8000/api/v1/ranking?facility=videoprojector&minSeats=20&slotMinutes=90'
curl 'http://localhost:8000/api/v1/ranking?compare=temperature:airQuality:3&profile=temperature:18,19,21,23'
```

All parameters, the scoring rules and the error cases are in [`openapi.yaml`](openapi.yaml) (`/api/v1/ranking`).

## Layout and rules

```
app/
  domain/        plain types (Room, Reading, Profile)                 depends on nothing
  scoring/       pure functions: compliance, AHP, aggregate, slots    stdlib + numpy only
  ports/         interfaces to the outside (messages, sources, auth)  domain only
  adapters/      simulator now; real transports after decisions #1, #2   ports, domain
  repositories/  storage interfaces, in-memory, PostgreSQL            domain only
  services/      use cases: ingest, sync, monitoring, ranking         ports, scoring, repositories
  api/           FastAPI routes, error mapping, auth hook             services, domain
  main.py        the only place that wires everything
migrations/      versioned SQL
tests/           test_architecture.py enforces the dependency rules above
```

Each package's `__init__.py` says what belongs there and what must not. Add a feature by following the arrows;
if a change needs an arrow that is not in the list, change the design first, not the test.

## State of the service

| Done and tested | Still to do (issue) |
|---|---|
| scoring: compliance, AHP, aggregate, free-slot search | measure the ranking on the Pi (#20, NFR1) |
| ingest with validation and ack-after-commit | broker accounts (#20) |
| PostgreSQL repositories, migration runner | real values in `ml/criteria.json` (Daniel, #4) |
| MQTT subscriber for Misael's node messages, tested with a real broker (#1) | |
| admin login, user accounts and token checks on all routes (D21, D24, #45, #98) | |
| sync service and scheduler, adapters for both web services, simulator that keeps pushing | end-to-end run on the Pi (`docs/components/pi/hardware-test.md`) |
| reasons for rooms left out of the ranking, saved preference sets (#105) | |
| booking through the calendar service (#94, D25) | |
| emergency alerts from the node and from critical limits (#51) | test with the real emergency sensor; limits (#4) |
| CORS for the UIs | use the broker's online/offline status to open gaps at once (#34) |
| sensor gaps and status: scan, ingest hook, API routes (#34) | Pi setup and runbook (#20) |
| API 1 routes, contract test, OpenAPI validity, CI workflow | frontend CI and end-to-end smoke test (#36) |
| ranking service and `/api/v1/ranking` (#33) | confirm method and future slots (#5, #64) |

Background jobs run in the app's lifespan (`app/scheduler.py`): gap scan every 30 s, facilities and calendar sync every
5 min, criteria reload when the file changes (every minute), and, with `PI_SIMULATOR=1`, a simulated sensor round every minute. Intervals are environment settings
(`.env.example`).
