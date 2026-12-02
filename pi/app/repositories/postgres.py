"""PostgreSQL repositories (decision D14). TODO issue #15.

Implement ``ReadingRepository`` and ``RoomRepository`` from ``base.py`` against the schema in
``migrations/001_init.sql``. Rules:

* ``ReadingRepository.add`` commits before returning: the Pi acknowledges a message only after the commit
  (reliability, NFR3). Batch only where the acknowledgement still follows the commit.
* All timestamps are timestamptz in UTC (NFR14).
* No business rules here. Staleness, ranges and filters belong to services.
* Retention and aggregation of old readings: decision #65.
"""
