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
| `timestamptz` everywhere, stored as UTC | NFR14 |

## Storage budget (NFR13)

One node publishes every 5 s with 6 quantities: about **104,000 rows per room and day**. Measured with PostgreSQL 16
on a laptop, a row costs about **122 bytes** including indexes, so:

| Rooms with a node | Per day | Per 8 weeks |
|---|---|---|
| 1 | about 13 MB | about 0.7 GB |
| 3 | about 38 MB | about 2.1 GB |

This fits a microSD card for the length of the project, but it grows without bound and every value is its own commit.
Retention (decision D23, [#65](https://github.com/Lem0n3de8/IOT-Group-2/issues/65)): raw readings for 30 days, then hourly minimum, mean and
maximum. **Not implemented yet.**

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
