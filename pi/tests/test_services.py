from datetime import UTC, datetime, timedelta

from app.adapters.simulator import SimulatedCalendar, SimulatedFacilities
from app.config import Settings
from app.domain.models import Quantity, Reading
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.monitoring_service import MonitoringService
from app.services.sync_service import SyncService

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_reading_older_than_twice_the_interval_is_stale():
    repo = MemoryReadingRepository()
    repo.add(Reading("Room_1", Quantity.TEMPERATURE, NOW - timedelta(seconds=119), 21.0))
    repo.add(Reading("Room_1", Quantity.CO2, NOW - timedelta(seconds=121), 800.0))
    latest = {
        x.reading.quantity: x.stale for x in MonitoringService(repo, Settings(), clock=lambda: NOW).latest("Room_1")
    }
    assert latest == {Quantity.TEMPERATURE: False, Quantity.CO2: True}


def test_stale_threshold_is_configuration():
    repo = MemoryReadingRepository()
    repo.add(Reading("Room_1", Quantity.TEMPERATURE, NOW - timedelta(seconds=200), 21.0))
    slow = Settings(intervals={**Settings().intervals, Quantity.TEMPERATURE: 300})
    assert not MonitoringService(repo, slow, clock=lambda: NOW).latest("Room_1")[0].stale


def test_buckets_average_the_values():
    repo = MemoryReadingRepository()
    start = NOW - timedelta(hours=1)
    for minute, value in ((1, 20.0), (2, 22.0), (31, 30.0)):
        repo.add(Reading("Room_1", Quantity.TEMPERATURE, start + timedelta(minutes=minute), value))
    out = MonitoringService(repo, Settings()).bucketed("Room_1", Quantity.TEMPERATURE, start, NOW, 30)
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
    assert len(rooms.rooms()) == 3 and rooms.events("Room_3", NOW, NOW + timedelta(days=3))
    assert "facilities" in broken.last_error and "calendar" in broken.last_error


def test_the_sources_come_from_the_settings():
    from app.adapters.simulator import SimulatedCalendar, SimulatedFacilities
    from app.adapters.web_sources import HttpCalendar, HttpFacilities
    from app.config import Settings
    from app.main import sources

    assert [type(s) for s in sources(Settings())] == [SimulatedFacilities, SimulatedCalendar]
    real = Settings(facilities_url="http://ws:8001", calendar_url="http://ws:8002")
    assert [type(s) for s in sources(real)] == [HttpFacilities, HttpCalendar]


def test_the_sync_also_reads_the_last_week_for_api_1():
    from datetime import UTC, datetime, timedelta

    from app.adapters.simulator import SimulatedFacilities
    from app.repositories.memory import MemoryRoomRepository
    from app.services.sync_service import SyncService

    now, asked = datetime(2026, 12, 16, 12, tzinfo=UTC), []

    class Calendar:
        def fetch(self, start, end):
            asked.append((start, end))
            return []

    SyncService(MemoryRoomRepository(), SimulatedFacilities(), Calendar(), clock=lambda: now, window_days=15).sync()
    assert asked == [(now - timedelta(days=7), now + timedelta(days=15))]


def test_retention_cuts_at_a_whole_hour_and_can_be_switched_off():
    from datetime import UTC, datetime

    from app.services.retention_service import RetentionService

    asked = []

    class Readings:
        def compact(self, before):
            asked.append(before)
            return 3

    now = datetime(2026, 12, 16, 12, 34, 56, tzinfo=UTC)
    assert RetentionService(Readings(), days=30, clock=lambda: now).run() == 3
    assert asked == [datetime(2026, 11, 16, 12, tzinfo=UTC)]
    assert RetentionService(Readings(), days=0, clock=lambda: now).run() == 0 and len(asked) == 1
