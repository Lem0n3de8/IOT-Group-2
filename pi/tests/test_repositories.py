"""Repository contract: the same behaviour from the in-memory and the PostgreSQL implementation.

The PostgreSQL variants run when TEST_DATABASE_URL points at a database whose name ends in ``_test`` (the schema
is dropped and recreated). Without it they are skipped, so the suite also runs on a laptop without a database.
"""
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.models import CalendarEvent, Facility, Quantity, Reading, Room
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository

T0 = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
ROOMS = [Room("room-a", "Room A", 24, True), Room("room-b", "Room B", 12)]
FAC = {"room-a": [Facility("projector", 1), Facility("chair", 24)], "room-b": [Facility("chair", 12)]}
URL = os.environ.get("TEST_DATABASE_URL")


def _postgres():
    from urllib.parse import urlparse

    from app.repositories.migrate import migrate
    from app.repositories.postgres import Database, PostgresReadingRepository, PostgresRoomRepository

    assert urlparse(URL).path.lstrip("/").endswith("_test"), "refusing to wipe a database not named *_test"
    db = Database(URL)
    with db.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    migrate(db)
    return PostgresReadingRepository(db), PostgresRoomRepository(db)


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set"))])
def repos(request):
    readings, rooms = (MemoryReadingRepository(), MemoryRoomRepository()) if request.param == "memory" else _postgres()
    rooms.replace_rooms(ROOMS, FAC)
    return readings, rooms


def test_latest_is_the_newest_reading_per_quantity(repos):
    readings, _ = repos
    for minutes, value in ((0, 20.0), (5, 21.0), (3, 99.0)):
        readings.add(Reading("room-a", Quantity.TEMPERATURE, T0 + timedelta(minutes=minutes), value))
    readings.add(Reading("room-a", Quantity.CO2, T0, 700.0))
    latest = readings.latest("room-a")
    assert latest[Quantity.TEMPERATURE].value == 21.0 and latest[Quantity.CO2].value == 700.0
    assert readings.latest("room-b") == {}


def test_a_retried_reading_is_stored_once(repos):
    readings, _ = repos
    for _ in range(3):
        readings.add(Reading("room-a", Quantity.HUMIDITY, T0, 44.0))
    assert len(readings.between("room-a", None, T0 - timedelta(hours=1), T0 + timedelta(hours=1))) == 1


def test_between_filters_by_time_and_quantity_and_sorts(repos):
    readings, _ = repos
    for minutes in (30, 10, 20):
        readings.add(Reading("room-a", Quantity.SOUND, T0 + timedelta(minutes=minutes), float(minutes)))
    readings.add(Reading("room-a", Quantity.LIGHT, T0 + timedelta(minutes=15), 300.0))
    got = readings.between("room-a", Quantity.SOUND, T0 + timedelta(minutes=10), T0 + timedelta(minutes=20))
    assert [r.value for r in got] == [10.0, 20.0]
    assert {r.quantity for r in readings.between("room-a", None, T0, T0 + timedelta(hours=1))} == {Quantity.SOUND, Quantity.LIGHT}


def test_timestamps_come_back_as_utc(repos):
    readings, _ = repos
    local = T0.astimezone(timezone(timedelta(hours=1)))
    readings.add(Reading("room-a", Quantity.TEMPERATURE, local, 20.0))
    got = readings.latest("room-a")[Quantity.TEMPERATURE].timestamp
    assert got == T0 and got.utcoffset() == timedelta(0)


def test_rooms_and_facilities_round_trip(repos):
    _, rooms = repos
    assert rooms.room("room-a") == ROOMS[0] and rooms.room("nope") is None
    assert {r.id for r in rooms.rooms()} == {"room-a", "room-b"}
    assert {f.type for f in rooms.facilities("room-a")} == {"projector", "chair"}


def test_sync_updates_facilities_and_never_removes_a_room(repos):
    _, rooms = repos
    rooms.replace_rooms([Room("room-a", "Room A renamed", 30, True)], {"room-a": [Facility("whiteboard", 2)]})
    assert rooms.room("room-a").name == "Room A renamed"
    assert [(f.type, f.quantity) for f in rooms.facilities("room-a")] == [("whiteboard", 2)]
    assert rooms.room("room-b") is not None and rooms.facilities("room-b")


def test_a_room_sync_keeps_its_readings(repos):
    readings, rooms = repos
    readings.add(Reading("room-a", Quantity.TEMPERATURE, T0, 20.0))
    rooms.replace_rooms([Room("room-b", "Room B", 12)], {})
    assert readings.latest("room-a")


def test_event_sync_replaces_only_its_window_and_ignores_unknown_rooms(repos):
    _, rooms = repos
    day = timedelta(days=1)
    rooms.replace_events([CalendarEvent("room-a", T0, T0 + timedelta(hours=1)),
                          CalendarEvent("room-a", T0 + 5 * day, T0 + 5 * day + timedelta(hours=1))], T0 - day, T0 + 10 * day)
    rooms.replace_events([CalendarEvent("room-a", T0 + 2 * day, T0 + 2 * day + timedelta(hours=1)),
                          CalendarEvent("ghost", T0, T0 + timedelta(hours=1))], T0 - day, T0 + 3 * day)
    starts = [e.start for e in rooms.events("room-a", T0 - day, T0 + 10 * day)]
    assert starts == [T0 + 2 * day, T0 + 5 * day]  # the first window was replaced, the later event kept
    assert rooms.events("ghost", T0 - day, T0 + 10 * day) == []


def test_event_overlap_boundaries(repos):
    _, rooms = repos
    rooms.replace_events([CalendarEvent("room-a", T0, T0 + timedelta(hours=1))], T0 - timedelta(days=1), T0 + timedelta(days=1))
    assert rooms.events("room-a", T0 + timedelta(hours=1), T0 + timedelta(hours=2)) == []  # ends exactly at the start
    assert rooms.events("room-a", T0 - timedelta(hours=1), T0) == []  # starts exactly at the end
    assert len(rooms.events("room-a", T0 + timedelta(minutes=30), T0 + timedelta(hours=2))) == 1
