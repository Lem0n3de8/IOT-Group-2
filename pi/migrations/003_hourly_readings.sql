-- Decision D23: readings older than the retention period are kept as one row per sensor and hour (NFR13).
CREATE TABLE reading_hourly (
    sensor_id  bigint NOT NULL REFERENCES sensor(id) ON DELETE CASCADE,
    hour       timestamptz NOT NULL,
    min_value  double precision NOT NULL,
    mean_value double precision NOT NULL,
    max_value  double precision NOT NULL,
    samples    integer NOT NULL CHECK (samples > 0),
    PRIMARY KEY (sensor_id, hour)
);
