from datetime import UTC, datetime, timedelta, timezone

from app.adapters.simulator import SimulatedFacilities
from app.config import Settings
from app.ports.sources import IncomingMessage
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.ingest_service import IngestService

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


def make(readings=None):
    rooms = MemoryRoomRepository()
    rooms.replace_rooms(*SimulatedFacilities().fetch())
    readings = readings or MemoryReadingRepository()
    return IngestService(readings, rooms, Settings(), clock=lambda: NOW), readings


def msg(**kw):
    base = dict(room_id="room-a", quantity="temperature", timestamp=NOW, value=21.0, unit="°C")
    return IncomingMessage(**{**base, **kw})


def test_valid_message_is_stored_and_acknowledged():
    svc, repo = make()
    assert svc.accept(msg()).accepted
    assert repo.latest("room-a")


def test_invalid_messages_are_rejected_and_not_stored():
    svc, repo = make()
    for bad in (
        msg(quantity="radon"),
        msg(room_id="nope"),
        msg(value=500.0),
        msg(timestamp=NOW + timedelta(hours=1)),
        msg(timestamp=NOW.replace(tzinfo=None)),
        msg(kind="alert"),
        msg(unit="°F"),
        msg(unit=None),
        msg(quantity="co2", value=700.0, unit="ppm", room_id="nope"),
    ):
        ack = svc.accept(bad)
        assert not ack.accepted and ack.reason
    assert repo.latest("room-a") == {}


def test_storage_failure_is_never_acknowledged():
    class Broken(MemoryReadingRepository):
        def add(self, reading):
            raise OSError("disk full")

    svc, _ = make(Broken())
    ack = svc.accept(msg())
    assert not ack.accepted and "storage" in ack.reason


def test_timestamps_are_normalised_to_utc():
    svc, repo = make()
    plus1 = timezone(timedelta(hours=1))
    svc.accept(msg(timestamp=datetime(2026, 12, 10, 10, 0, tzinfo=UTC).astimezone(plus1)))
    assert next(iter(repo.latest("room-a").values())).timestamp.utcoffset() == timedelta(0)


def test_a_retried_message_is_stored_once():
    svc, repo = make()
    assert svc.accept(msg()).accepted and svc.accept(msg()).accepted
    assert len(repo.between("room-a", None, NOW - timedelta(hours=1), NOW + timedelta(hours=1))) == 1


def test_the_unit_must_match_the_quantity():
    svc, repo = make()
    ack = svc.accept(msg(unit="%"))
    assert not ack.accepted and "unit" in ack.reason
    assert repo.latest("room-a") == {}


def test_air_quality_is_an_index_up_to_1023_not_ppm():
    svc, _ = make()
    assert svc.accept(msg(quantity="airQuality", value=312.0, unit="index (0-1023)")).accepted
    assert not svc.accept(
        msg(quantity="airQuality", value=1024.0, unit="index (0-1023)", timestamp=NOW - timedelta(minutes=1))
    ).accepted
    assert not svc.accept(
        msg(quantity="airQuality", value=312.0, unit="ppm", timestamp=NOW - timedelta(minutes=2))
    ).accepted


def test_the_optional_raw_reading_is_accepted_and_ignored_for_now():
    svc, _ = make()
    assert svc.accept(msg(quantity="sound", value=3.0, unit="% (relative loudness)", raw=12.0)).accepted
