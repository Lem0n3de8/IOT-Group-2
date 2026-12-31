-- Bookings made through the Pi (#94, D25). The calendar service owns the event; this table only says which account made
-- it. The calendar never learns the account. Rows are deleted 30 days after the event (NFR5).
CREATE TABLE booking (
    event_id    text PRIMARY KEY,           -- id of the event in the calendar service
    room_id     text NOT NULL REFERENCES room(id) ON DELETE CASCADE,
    account     text,                       -- lower-case username; null once the account was deleted
    start_ts    timestamptz NOT NULL,
    end_ts      timestamptz NOT NULL,
    created_at  timestamptz NOT NULL,
    CHECK (end_ts > start_ts)
);
CREATE INDEX booking_account_idx ON booking (account, end_ts);
