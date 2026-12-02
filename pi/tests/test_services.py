from datetime import datetime, timedelta, timezone

from app.adapters.simulator import SimulatedCalendar, SimulatedFacilities
from app.config import Settings
from app.domain.models import Quantity, Reading
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.monitoring_service import MonitoringService
from app.services.sync_service import SyncService

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def test_reading_older_than_twice_the_interval_is_stale():
    repo = MemoryReadingRepository()
    repo.add(Reading("room-a", Quantity.TEMPERATURE, NOW - timedelta(seconds=119), 21.0))
    repo.add(Reading("room-a", Quantity.CO2, NOW - timedelta(seconds=121), 800.0))
    latest = {x.reading.quantity: x.stale for x in MonitoringService(repo, Settings(), clock=lambda: NOW).latest("room-a")}
    assert latest == {Quantity.TEMPERATURE: False, Quantity.CO2: True}


def test_stale_threshold_is_configuration():
    repo = MemoryReadingRepository()
    repo.add(Reading("room-a", Quantity.TEMPERATURE, NOW - timedelta(seconds=200), 21.0))
    slow = Settings(intervals={**Settings().intervals, Quantity.TEMPERATURE: 300})
    assert not MonitoringService(repo, slow, clock=lambda: NOW).latest("room-a")[0].stale


def test_buckets_average_the_values():
    repo = MemoryReadingRepository()
    start = NOW - timedelta(hours=1)
    for minute, value in ((1, 20.0), (2, 22.0), (31, 30.0)):
        repo.add(Reading("room-a", Quantity.TEMPERATURE, start + timedelta(minutes=minute), value))
    out = MonitoringService(repo, Settings()).bucketed("room-a", Quantity.TEMPERATURE, start, NOW, 30)
    assert [r.value for r in out] == [21.0, 30.0]


def test_failed_sync_keeps_the_last_good_data():
    rooms = MemoryRoomRepository()
    sync = SyncService(rooms, SimulatedFacilities(), SimulatedCalendar(), clock=lambda: NOW)
    assert sync.sync() and len(rooms.rooms()) == 3

    class Down:
        def fetch(self, *a):
            raise ConnectionError("service unreachable")

    broken = SyncService(rooms, Down(), Down(), clock=lambda: NOW)
    assert not broken.sync()
    assert len(rooms.rooms()) == 3 and rooms.events("room-c", NOW, NOW + timedelta(days=3))
    assert "facilities" in broken.last_error and "calendar" in broken.last_error
