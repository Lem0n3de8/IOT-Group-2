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
migrations itself on start (`app/repositories/migrate.py`); without `DATABASE_URL` it stores in memory.

### Tests against PostgreSQL

The repository and database tests run on a throwaway database whose name must end in `_test` (the schema is
dropped and recreated, so never point this at real data):

```bash
podman run -d --name roomrank-test-db -e POSTGRES_USER=roomrank -e POSTGRES_PASSWORD=testonly \
  -e POSTGRES_DB=roomrank_test -p 127.0.0.1:54329:5432 docker.io/library/postgres:16-alpine
TEST_DATABASE_URL=postgresql://roomrank:testonly@127.0.0.1:54329/roomrank_test python -m pytest
```

Without `TEST_DATABASE_URL` those tests are skipped and everything else still runs.

### Checks that CI also runs

```bash
ruff check . && ruff format --check .    # lint (including security rules) and formatting
bandit -q -r app                         # common security mistakes
pip-audit .                              # known vulnerabilities in dependencies
```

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

## State of the service

| Done and tested | Still to do (issue) |
|---|---|
| scoring: compliance, AHP, aggregate | ranking service and `/ranking` (#29, #33) |
| ingest with validation and ack-after-commit | real ingest transport adapter (after #1) |
| PostgreSQL repositories, migration runner | real values in `ml/criteria.json` (Daniel, #4) |
| sync service and scheduler, simulator that keeps pushing | auth (#45) |
| sensor gaps and status: scan, ingest hook, API routes (#34) | Pi setup and runbook (#20) |
| API 1 routes, contract test, OpenAPI validity, CI workflow | CI run verified on GitHub (#36) |

Background jobs run in the app's lifespan (`app/scheduler.py`): gap scan every 30 s, facilities and calendar sync every
5 min, criteria reload when the file changes (every minute), and, with `PI_SIMULATOR=1`, a simulated sensor round every minute. Intervals are environment settings
(`.env.example`).
