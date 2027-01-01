# Pi database

PostgreSQL (decision D14). The schema is built by the files in `pi/migrations/`; this page explains it.

![ER diagram](../../assets/12-er-diagram.png)
*Entity-relationship diagram. Source: [12-er-diagram.puml](../../diagrams/12-er-diagram.puml).*

## Why this shape

| Choice | Reason |
|---|---|
| One `sensor` row per room and quantity | Gaps and staleness belong to a sensor. The column `expected_interval_s` is reserved: the service still uses one configured interval for all sensors (FR21) |
| `reading` keyed by (sensor, timestamp) | Duplicate retries of the same message are idempotent; time-range queries are indexed |
| `sensor_gap` with a nullable end | An open gap means the sensor is silent now (state diagram 09) |
| `calendar_event` holds time and room only | No names in the database at all (NFR5) |
| `source_sync` | Reserved for the age of the last good facilities and calendar data. **Not written yet**: the last sync time lives in memory and is lost on restart |
| `app_user` with a role and an Argon2id hash | Accounts for the closed UI (D24); the administrator from the environment (D21) is not stored. Names are unique ignoring case. No personal data beyond the name |
| `booking` with the event id as key | Only says which account made an event of the calendar service (D25). The account becomes null when it is deleted; the row goes 30 days after the event (NFR5) |
| `preference_set` with a JSON column | Named sets of an account (US24). Needs, comparisons and profiles are only read and written as a whole, so they are not split into tables. No foreign key to `app_user`, because the administrator of the environment has sets but no row; the service deletes the sets with the account |
| `alert` with a nullable end | An open row means danger now; ended alerts stay as history. At most one open alert per room and cause (#51) |
| `timestamptz` everywhere, stored as UTC | NFR14 |

## Storage budget (NFR13)

One node publishes every 5 s with 6 quantities: about **104,000 rows per room and day**. Measured with PostgreSQL 16
on a laptop, a row costs about **122 bytes** including indexes, so:

| Rooms with a node | Per day | Per 8 weeks |
|---|---|---|
| 1 | about 13 MB | about 0.7 GB |
| 3 | about 38 MB | about 2.1 GB |

Retention (decision D23): raw readings are kept for `RETENTION_DAYS` (30), then an hourly job replaces them with one
row per sensor and hour (minimum, mean, maximum, sample count) in `reading_hourly`, so storage levels off:

| Part | Size per room with a node |
|---|---|
| 30 days of raw readings | about 0.4 GB, constant |
| Hourly values | 144 rows per day, under 10 MB per year |

The newest reading of each sensor stays raw, so a long-silent sensor is still listed. PostgreSQL reuses the freed
space but does not shrink the files. On a laptop with 35 days of one node: the first run reduced 515,000 rows in
0.6 s, a normal hourly run takes under 0.1 s. Every value is still its own commit.

Query rule: never sort or aggregate a room's whole history for "the latest value". The latest-reading queries do one
index lookup per sensor (about 10 ms with one week of data, against about 390 ms for the first version).

## Migrations

Versioned files in `pi/migrations/`, applied in order by the service on start (`app/repositories/migrate.py`),
each once, under an advisory lock so two starting processes cannot migrate at the same time. The applied files and
their checksums are recorded in `schema_migration`: an edited, already-applied file is refused. A schema change is
a new file, never an edit.

## Repository behaviour (PostgreSQL and in-memory)

Both implementations pass the same tests (`pi/tests/test_repositories.py`):

- a reading is committed before it counts as accepted; a repeated reading (same sensor and time) is stored once
- timestamps are stored and returned in UTC
- the facilities sync updates rooms and their facilities but never deletes a room, because deleting would cascade
  to its sensors and readings
- the calendar sync replaces only the synced window and ignores events of unknown rooms
