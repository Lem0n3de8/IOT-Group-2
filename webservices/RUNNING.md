# Web services: setup and run

The two services behind Comm. C and D. Design: [docs/comm-c-d-protocols.md](../docs/comm-c-d-protocols.md).
Contract with the Pi: [docs/comm-c-d-contract.md](../docs/comm-c-d-contract.md).

| Service | Link | Code | Base path | Dev port |
|---|---|---|---|---|
| Facilities | Comm. C | `facilities_service/` | `/api/v1` | 8001 |
| Calendar (Google Calendar v3 subset) | Comm. D | `calendar_service/` | `/calendar/v3` | 8002 |

Stack: Python 3.10+, FastAPI, uvicorn, Pydantic, SQLite, PyJWT.

## Layout

```
common/              configuration, JWT, UTC time helpers, ETag helpers
facilities_service/  Comm. C service: app, SQLite store, tolerant seed loader, models
calendar_service/    Comm. D service: app, SQLite store, demo agenda seed, iCalendar export, models
data/                room_facilities_data.json (provided data); *.db created at run time
tools/               export_openapi.py: writes docs/contracts/
tests/               pytest, in process, no network
```

## Setup

All commands run from this folder (`webservices/`).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export COMM_CD_JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
```

Without `COMM_CD_JWT_SECRET` the services still start, but use a random secret, so every write is refused.
See `.env.example` for all variables.

## Test

```bash
.venv/bin/pytest
```

## Run

```bash
.venv/bin/uvicorn facilities_service.main:app --port 8001
.venv/bin/uvicorn calendar_service.main:app   --port 8002
```

- Swagger UI: http://127.0.0.1:8001/docs and http://127.0.0.1:8002/docs
- On first start, `data/facilities.db` is seeded from `data/room_facilities_data.json` and `data/calendar.db` with
  demo bookings. Delete the `.db` files to reseed.

## Write with a token

```bash
TOKEN=$(.venv/bin/python -m common.auth --sub admin --role facility_admin --role calendar_editor)
curl -X PUT http://127.0.0.1:8001/api/v1/rooms/Room_1 \
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"capacity": 64, "accessible": true, "facilities": [{"type": "videoprojector", "quantity": 1}]}'
curl -X POST http://127.0.0.1:8002/calendar/v3/calendars/Room_1/events \
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"start": {"dateTime": "2026-12-07T09:00:00Z"}, "end": {"dateTime": "2026-12-07T10:00:00Z"}}'
```

The token must be issued with the same `COMM_CD_JWT_SECRET` as the running services.

## Regenerate the contracts

```bash
.venv/bin/python tools/export_openapi.py     # writes ../docs/contracts/*.json
```

Run it after any change to an endpoint or payload, and commit the result with the code.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `COMM_CD_JWT_SECRET` | random per process | HS256 secret for write tokens |
| `COMM_CD_SEED_TZ` | `Europe/Luxembourg` | Building time zone, used only to place demo bookings |
| `COMM_C_DB`, `COMM_D_DB` | `data/facilities.db`, `data/calendar.db` | SQLite paths |
| `COMM_C_SEED_FILE` | `data/room_facilities_data.json` | Seed file; its room names also define the calendars |
| `COMM_C_MAX_AGE` | `900` | `Cache-Control: max-age` of facilities responses, in seconds |
| `COMM_D_FUTURE_DAYS` | `14` | Days of demo bookings generated from today |

## Deployment notes

Run each service under systemd (or a container) behind a TLS reverse proxy, with a real `COMM_CD_JWT_SECRET`
kept out of git.
