-- A sensor has at most one open (still silent) gap. Makes open_gap race-free and idempotent.
CREATE UNIQUE INDEX one_open_gap_per_sensor ON sensor_gap (sensor_id) WHERE to_ts IS NULL;
