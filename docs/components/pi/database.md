# Pi database

PostgreSQL (decision D14). The schema is `pi/migrations/001_init.sql`; this page explains it.

![ER diagram](../../assets/12-er-diagram.png)
*Entity-relationship diagram. Source: [12-er-diagram.puml](../../diagrams/12-er-diagram.puml).*

## Why this shape

| Choice | Reason |
|---|---|
| One `sensor` row per room and quantity | Expected interval is configuration per sensor (FR21); gaps and staleness belong to a sensor |
| `reading` keyed by (sensor, timestamp) | Duplicate retries of the same message are idempotent; time-range queries are indexed |
| `sensor_gap` with a nullable end | An open gap means the sensor is silent now (state diagram 09) |
| `calendar_event` holds time and room only | No names in the database at all (NFR5) |
| `source_sync` | The age of the last good facilities and calendar data is visible, so a stale source is never hidden (data-flow F2, F3) |
| `timestamptz` everywhere, stored as UTC | NFR14 |

## Storage budget (NFR13)

About 3 rooms x 5 quantities x 1 reading a minute is roughly 21,600 rows a day, so a few MB a day including
indexes. Even a year of raw data is well within a Pi's card, but writes wear the card, so ingest commits in
small batches and a retention rule is pending in decision [#65](https://github.com/Lem0n3de8/IOT-Group-2/issues/65).

## Migrations

Versioned files in `pi/migrations/`, applied in order on first start (Compose mounts the folder into the database
image). A schema change is a new file, never an edit of an applied one.
