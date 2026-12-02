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

With containers: `cp .env.example .env`, set a password, `docker compose up --build`.

## Layout and rules

```
app/
  domain/        plain types (Room, Reading, Profile)                 depends on nothing
  scoring/       pure functions: compliance, AHP, aggregate           stdlib + numpy only
  ports/         interfaces to the outside (sensor messages, sources) domain only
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

## State of the scaffold

| Done and tested | Stub with a TODO (issue) |
|---|---|
| scoring: compliance, AHP, aggregate | ranking service and `/ranking` (#29, #33) |
| ingest with validation and ack-after-commit | PostgreSQL repositories (#15) |
| sync service, simulator, rooms, facilities, events, latest, history | sensor gaps and status (#34) |
| contract test against `openapi.yaml` | `/criteria` (#4), auth (#45), scheduler and `last_sync_at` (#19) |
