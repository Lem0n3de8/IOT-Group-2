-- Emergency module (#51): one row per alert, kept as history after its end.
CREATE TABLE alert (
    id               bigserial PRIMARY KEY,
    room_id          text NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    source           text NOT NULL CHECK (source IN ('node', 'reading')),
    type             text NOT NULL,           -- gas, smoke, flame ... from a node; the quantity for a reading
    started_at       timestamptz NOT NULL,
    acknowledged_at  timestamptz,
    ended_at         timestamptz,             -- null while the alert is active
    closed_by_admin  boolean NOT NULL DEFAULT false,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);
-- The node repeats its alert every few seconds: only the first message opens one.
CREATE UNIQUE INDEX one_active_alert_per_cause ON alert (room_id, source, type) WHERE ended_at IS NULL;
CREATE INDEX alert_started_idx ON alert (started_at);
