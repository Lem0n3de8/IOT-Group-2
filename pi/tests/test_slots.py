from datetime import UTC, datetime, timedelta

from app.domain.models import CalendarEvent
from app.scoring.slots import first_free_slot

DAY = datetime(2026, 12, 14, tzinfo=UTC)
HOUR = timedelta(hours=1)


def at(hour: float) -> datetime:
    return DAY + timedelta(hours=hour)


def busy(*spans):
    return [CalendarEvent("room-a", at(a), at(b)) for a, b in spans]


def test_empty_calendar_is_free_from_the_start_of_the_window():
    assert first_free_slot([], at(8), at(18), HOUR) == (at(8), at(9))


def test_events_touching_the_slot_do_not_block_it():
    assert first_free_slot(busy((9, 10)), at(8), at(18), HOUR) == (at(8), at(9))
    assert first_free_slot(busy((8, 9)), at(8), at(18), HOUR) == (at(9), at(10))


def test_a_gap_shorter_than_the_slot_is_skipped():
    assert first_free_slot(busy((8, 9), (9.5, 11)), at(8), at(18), HOUR) == (at(11), at(12))


def test_overlapping_nested_and_unsorted_events():
    events = busy((10, 11), (8, 12), (11.5, 13))
    assert first_free_slot(events, at(8), at(18), HOUR) == (at(13), at(14))


def test_repeated_daily_events():
    events = busy((9, 11), (33, 35))
    assert first_free_slot(events, at(9), at(48), timedelta(hours=22)) == (at(11), at(33))
    assert first_free_slot(events, at(9), at(48), timedelta(hours=23)) is None


def test_the_slot_must_end_inside_the_window():
    assert first_free_slot(busy((8, 17.5)), at(8), at(18), HOUR) is None
    assert first_free_slot(busy((8, 17)), at(8), at(18), HOUR) == (at(17), at(18))
