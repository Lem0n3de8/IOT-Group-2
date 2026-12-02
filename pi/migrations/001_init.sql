-- Initial schema (decision D14, docs/components/pi/database.md). All timestamps are UTC (NFR14).
-- Retention and aggregation of old readings: decision #65, add as a later migration.

CREATE TABLE room (
    id          text PRIMARY KEY,
    name        text NOT NULL,
    capacity    integer NOT NULL CHECK (capacity >= 0),
    accessible  boolean NOT NULL DEFAULT false
);

CREATE TABLE facility (
    room_id   text NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    type      text NOT NULL,
    quantity  integer NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    PRIMARY KEY (room_id, type)
);

-- One sensor per room and measured quantity. The expected interval is configuration (FR21).
CREATE TABLE sensor (
    id                   bigserial PRIMARY KEY,
    room_id              text NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    quantity             text NOT NULL,
    expected_interval_s  integer NOT NULL DEFAULT 60,
    UNIQUE (room_id, quantity)
);

CREATE TABLE reading (
    sensor_id  bigint NOT NULL REFERENCES sensor(id) ON DELETE CASCADE,
    ts         timestamptz NOT NULL,
    value      double precision NOT NULL,
    PRIMARY KEY (sensor_id, ts)
);
CREATE INDEX reading_ts_idx ON reading (ts);

CREATE TABLE sensor_gap (
    id         bigserial PRIMARY KEY,
    sensor_id  bigint NOT NULL REFERENCES sensor(id) ON DELETE CASCADE,
    from_ts    timestamptz NOT NULL,
    to_ts      timestamptz,            -- null while the sensor is still silent
    CHECK (to_ts IS NULL OR to_ts >= from_ts)
);
CREATE INDEX sensor_gap_sensor_idx ON sensor_gap (sensor_id, from_ts);

-- Time and room only: no titles, no names (NFR5).
CREATE TABLE calendar_event (
    room_id   text NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    start_ts  timestamptz NOT NULL,
    end_ts    timestamptz NOT NULL,
    CHECK (end_ts > start_ts),
    PRIMARY KEY (room_id, start_ts, end_ts)
);

-- Age of the last good sync per source, so a stale source is visible (F2, F3).
CREATE TABLE source_sync (
    source        text PRIMARY KEY,    -- 'facilities' | 'calendar'
    last_ok_at    timestamptz,
    last_error    text,
    last_error_at timestamptz
);
