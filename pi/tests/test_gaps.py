from datetime import datetime, timedelta, timezone

import pytest

from app.adapters.simulator import SimulatedFacilities
from app.config import Settings
from app.domain.models import UNITS, Quantity, Reading
from app.ports.sources import IncomingMessage
from app.repositories.memory import MemoryGapRepository, MemoryReadingRepository, MemoryRoomRepository
from app.services.gap_service import GapService
from app.services.ingest_service import IngestService

T0 = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
TEMP = Quantity.TEMPERATURE
LIMIT = timedelta(seconds=120)  # 60 s interval x factor 2


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def world():
    clock = Clock(T0)
    readings, gaps_repo, rooms = MemoryReadingRepository(), MemoryGapRepository(), MemoryRoomRepository()
    rooms.replace_rooms(*SimulatedFacilities().fetch())
    gaps = GapService(readings, gaps_repo, Settings(), clock=clock)
    ingest = IngestService(readings, rooms, Settings(), clock=clock, gaps=gaps)

    def push(at, value=21.0, quantity="temperature"):
        clock.now = max(clock.now, at)
        return ingest.accept(IncomingMessage("room-a", quantity, at, value, UNITS[Quantity(quantity)]))

    return clock, readings, gaps, push


def window():
    return T0 - timedelta(days=1), T0 + timedelta(days=1)


def test_a_silent_sensor_gets_one_open_gap_starting_at_its_last_reading(world):
    clock, _, gaps, push = world
    push(T0)
    clock.now = T0 + LIMIT + timedelta(seconds=1)
    assert gaps.scan() == 1 and gaps.scan() == 0  # idempotent
    (gap,) = gaps.gaps("room-a", *window())
    assert gap.start == T0 and gap.end is None


def test_a_sensor_within_its_interval_is_not_stale(world):
    clock, _, gaps, push = world
    push(T0)
    clock.now = T0 + LIMIT
    assert gaps.scan() == 0 and not gaps.status()[0].stale


def test_the_next_reading_closes_the_gap(world):
    clock, _, gaps, push = world
    push(T0)
    clock.now = T0 + timedelta(minutes=10)
    gaps.scan()
    push(T0 + timedelta(minutes=10))
    (gap,) = gaps.gaps("room-a", *window())
    assert gap.end == T0 + timedelta(minutes=10)
    assert not gaps.status()[0].stale


def test_an_outage_nobody_scanned_is_recorded_when_data_resumes(world):
    _, _, gaps, push = world  # the Pi was off: no scan ran between the two readings
    push(T0)
    push(T0 + timedelta(hours=2))
    (gap,) = gaps.gaps("room-a", *window())
    assert (gap.start, gap.end) == (T0, T0 + timedelta(hours=2))


def test_normal_cadence_and_late_readings_create_no_gaps(world):
    _, _, gaps, push = world
    for minute in range(0, 6):
        push(T0 + timedelta(minutes=minute))
    push(T0 + timedelta(minutes=2, seconds=30))  # a late reading that fills an old slot
    assert gaps.gaps("room-a", *window()) == []


def test_a_scan_closes_a_gap_whose_close_was_missed(world):
    clock, readings, gaps, push = world
    push(T0)
    clock.now = T0 + timedelta(minutes=10)
    gaps.scan()
    readings.add(Reading("room-a", TEMP, T0 + timedelta(minutes=10), 21.0))  # stored without the ingest hook
    gaps.scan()
    assert gaps.gaps("room-a", *window())[0].end == T0 + timedelta(minutes=10)


def test_status_marks_only_the_silent_quantity(world):
    clock, _, gaps, push = world
    push(T0, quantity="temperature")
    push(T0, quantity="co2", value=700.0)
    clock.now = T0 + timedelta(minutes=5)
    push(clock.now, quantity="temperature")
    state = {s.quantity: s.stale for s in gaps.status()}
    assert state == {Quantity.TEMPERATURE: False, Quantity.CO2: True}


def test_gap_bookkeeping_failure_does_not_undo_the_acknowledgement(world):
    clock, readings, gaps, push = world
    push(T0)

    class Broken(MemoryGapRepository):
        def close_gap(self, *a):
            raise OSError("db hiccup")

    broken = GapService(readings, Broken(), Settings(), clock=clock)
    rooms = MemoryRoomRepository()
    rooms.replace_rooms(*SimulatedFacilities().fetch())
    ingest = IngestService(readings, rooms, Settings(), clock=clock, gaps=broken)
    clock.now = T0 + timedelta(minutes=5)
    assert ingest.accept(IncomingMessage("room-a", "temperature", clock.now, 21.0, "°C")).accepted
