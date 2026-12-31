"""UC1 through the service, on in-memory repositories and a fixed clock. Expected numbers are computed by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.domain.criteria import Criterion
from app.domain.models import UNITS, CalendarEvent, Facility, Profile, Quantity, Reading, Room
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.monitoring_service import MonitoringService
from app.services.ranking_service import RankingError, RankingRequest, RankingService

NOW = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)  # a Monday
HOUR = timedelta(hours=1)
T, H, S, L = Quantity.TEMPERATURE, Quantity.HUMIDITY, Quantity.SOUND, Quantity.LIGHT
PROFILES = {
    T: Profile(18, 20, 24, 26),
    H: Profile(20, 30, 60, 70),
    S: Profile(c=20, d=40),
    L: Profile(100, 300),
}
GOOD = {T: 22.0, H: 45.0, S: 10.0, L: 500.0}


class Criteria:
    def __init__(self, quantities=tuple(PROFILES)):
        self._list = [Criterion(q, UNITS[q], PROFILES[q], "test", "placeholder") for q in quantities]

    def criteria(self):
        return list(self._list)


class World:
    def __init__(self, quantities=tuple(PROFILES)):
        self.readings, self.rooms = MemoryReadingRepository(), MemoryRoomRepository()
        self._rooms, self._facilities = {}, {}
        monitoring = MonitoringService(self.readings, Settings(), clock=lambda: NOW)
        self.calendar_read = True
        self.service = RankingService(
            self.rooms, monitoring, Criteria(quantities), clock=lambda: NOW, calendar_read=lambda: self.calendar_read
        )

    def room(self, room_id, values=None, *, capacity=20, accessible=False, facilities=(), age=timedelta(0)):
        self._rooms[room_id] = Room(room_id, room_id.title(), capacity, accessible)
        self._facilities[room_id] = list(facilities)
        self.rooms.replace_rooms(list(self._rooms.values()), self._facilities)
        for quantity, value in (GOOD if values is None else values).items():
            self.readings.add(Reading(room_id, quantity, NOW - age, value))

    def busy(self, room_id, start, end):
        self.rooms.replace_events([CalendarEvent(room_id, start, end)], start, end)

    def rank(self, **kwargs):
        return self.service.rank(RankingRequest(**kwargs))


def ids(ranking):
    return [r.room.id for r in ranking.rooms]


def test_hand_computed_ranking_with_equal_weights():
    world = World()
    world.room("a")  # all four fully compliant: 1.0
    world.room("b", {**GOOD, T: 19.0, S: 30.0})  # 0.5 + 1 + 0.5 + 1 over 4 = 0.75
    result = world.rank()
    assert ids(result) == ["a", "b"] and [r.rank for r in result.rooms] == [1, 2]
    assert [r.score for r in result.rooms] == pytest.approx([1.0, 0.75])
    assert result.weights == pytest.approx({q.value: 0.25 for q in PROFILES})
    assert result.consistency_ratio == pytest.approx(0.0, abs=1e-9)


def test_contributions_sum_to_the_score_and_carry_value_and_unit():
    world = World()
    world.room("b", {**GOOD, T: 19.0})
    room = world.rank().rooms[0]
    assert sum(c.compliance * c.weight for c in room.contributions) == pytest.approx(room.score)
    temperature = next(c for c in room.contributions if c.criterion == T)
    assert (temperature.value, temperature.unit, temperature.compliance) == (19.0, "°C", 0.5)


def test_comparisons_change_the_weights_and_the_order():
    world = World((T, S))
    world.room("quiet", {T: 19.0, S: 10.0})  # temperature 0.5, sound 1
    world.room("warm", {T: 22.0, S: 35.0})  # temperature 1, sound 0.25
    assert ids(world.rank()) == ["quiet", "warm"]
    result = world.rank(comparisons=(("temperature", "sound", 4.0),))
    assert result.weights == pytest.approx({"temperature": 0.8, "sound": 0.2})
    assert ids(result) == ["warm", "quiet"]


def test_inconsistent_comparisons_still_rank_and_report_the_ratio():
    world = World((T, H, S))
    world.room("a")
    result = world.rank(
        comparisons=(("temperature", "humidity", 9.0), ("humidity", "sound", 9.0), ("sound", "temperature", 9.0))
    )
    assert result.consistency_ratio > 0.1 and ids(result) == ["a"]


def test_a_profile_override_applies_to_this_request_only():
    world = World()
    world.room("a")
    strict = world.rank(profiles=((T, Profile(23, 24, 25, 26)),))
    assert strict.rooms[0].score == pytest.approx(0.75)
    assert world.rank().rooms[0].score == pytest.approx(1.0)


def test_a_stale_reading_counts_as_not_compliant_and_flags_the_room():
    world = World()
    world.room("old", age=timedelta(minutes=10))
    world.room("new", {**GOOD, T: 19.0})
    result = world.rank()
    assert ids(result) == ["new", "old"]
    old = result.rooms[1]
    assert old.stale and old.score == 0 and all(c.stale for c in old.contributions)
    assert result.rooms[0].stale is False


def test_a_missing_criterion_is_left_out_and_listed():
    world = World()
    world.room("a", {T: 19.0, H: 45.0, S: 10.0})  # no light: (0.5 + 1 + 1) / 3
    room = world.rank().rooms[0]
    assert room.score == pytest.approx(2.5 / 3) and room.missing == (L,)
    assert sum(c.weight for c in room.contributions) == pytest.approx(1.0)


def test_rooms_with_data_for_less_than_half_the_weight_go_last():
    world = World()
    world.room("one-sensor", {T: 22.0})  # 100 % on a quarter of the weight
    world.room("blind", {})
    world.room("full", {T: 19.0, H: 45.0, S: 30.0, L: 200.0})
    result = world.rank()
    assert ids(result) == ["full", "one-sensor", "blind"]
    assert [r.rank for r in result.rooms] == [1, 2, 3]
    assert result.rooms[2].score == 0 and result.rooms[2].contributions == ()


def test_exactly_half_the_weight_is_enough():
    world = World()
    world.room("half", {T: 22.0, H: 45.0})
    world.room("full", {**GOOD, T: 19.0})
    assert ids(world.rank()) == ["half", "full"]


def test_equal_scores_share_a_rank_and_are_ordered_by_room_id():
    world = World()
    world.room("c", {**GOOD, T: 19.0})
    world.room("b")
    world.room("a")
    result = world.rank()
    assert ids(result) == ["a", "b", "c"] and [r.rank for r in result.rooms] == [1, 1, 3]


def test_facility_seat_and_accessibility_filters():
    world = World()
    world.room("big", capacity=40, facilities=(Facility("projector", 1), Facility("chair", 40)))
    world.room("small", capacity=10, accessible=True, facilities=(Facility("chair", 10),))
    assert ids(world.rank(facilities=(Facility("Projector", 1),))) == ["big"]
    assert ids(world.rank(facilities=(Facility("chair", 11),))) == ["big"]
    assert ids(world.rank(min_seats=11)) == ["big"]
    assert ids(world.rank(accessible=True)) == ["small"]


def test_an_empty_result_names_the_filter_that_removed_most_rooms():
    world = World()
    assert world.rank().empty_reason == "no_rooms"
    world.room("a", capacity=10)
    world.room("b", capacity=10, facilities=(Facility("projector", 1),))
    result = world.rank(min_seats=30, facilities=(Facility("projector", 1),))
    assert result.rooms == () and result.empty_reason == "seats"
    assert world.rank().empty_reason is None


def test_excluded_rooms_name_every_filter_they_failed():
    world = World()
    world.room("c", capacity=10)
    world.room("b", capacity=10, accessible=True, facilities=(Facility("projector", 1),))
    world.room("a", capacity=40, accessible=True, facilities=(Facility("projector", 1),))
    world.busy("c", NOW, NOW + 2 * HOUR)
    result = world.rank(end=NOW + 2 * HOUR, min_seats=30, accessible=True, facilities=(Facility("projector", 1),))
    assert ids(result) == ["a"] and result.empty_reason is None
    assert [(x.room.id, x.reasons) for x in result.excluded] == [
        ("b", ("seats",)),
        ("c", ("facility", "seats", "accessible", "calendar")),
    ]
    assert world.rank().excluded == ()


def test_a_busy_room_is_offered_at_its_first_free_slot_or_dropped():
    world = World()
    world.room("a")
    world.busy("a", NOW, NOW + 2 * HOUR)
    assert world.rank().rooms[0].free_slot == (NOW + 2 * HOUR, NOW + 3 * HOUR)
    result = world.rank(end=NOW + 2 * HOUR)
    assert result.rooms == () and result.empty_reason == "calendar"


def test_default_window_is_48_hours_from_now():
    world = World()
    world.room("a")
    world.busy("a", NOW, NOW + timedelta(hours=47))
    assert world.rank().rooms[0].free_slot == (NOW + timedelta(hours=47), NOW + timedelta(hours=48))
    assert world.rank(slot_minutes=120).rooms == ()


def test_a_window_that_started_in_the_past_starts_now():
    world = World()
    world.room("a")
    result = world.rank(start=NOW - 5 * HOUR, end=NOW + 5 * HOUR)
    assert result.rooms[0].free_slot == (NOW, NOW + HOUR)


def test_a_client_clock_a_few_seconds_behind_does_not_lose_the_slot():
    world = World()
    world.room("a")
    start = NOW - timedelta(seconds=20)
    assert world.rank(start=start, end=start + HOUR).rooms[0].free_slot == (start, start + HOUR)


@pytest.mark.parametrize(
    ("request_args", "message"),
    [
        ({"start": NOW - 3 * HOUR, "end": NOW - HOUR}, "past"),
        ({"start": NOW + 2 * HOUR, "end": NOW + HOUR}, "after"),
        ({"start": NOW, "end": NOW + timedelta(minutes=30)}, "shorter"),
        ({"end": NOW + timedelta(days=15)}, "14 days"),
        ({"start": NOW + timedelta(days=14)}, "14 days"),
        ({"comparisons": (("temperature", "co2", 3.0),)}, "unknown criterion"),
        ({"profiles": ((Quantity.CO2, Profile(c=800, d=1000)),)}, "not a criterion"),
        ({"profiles": ((T, Profile(24, 20)),)}, "a <= b"),
        ({"profiles": ((T, Profile()),)}, "no values"),
        ({"profiles": ((T, Profile(c=float("nan"))),)}, "finite"),
        ({"profiles": ((T, Profile(c=20)), (T, Profile(c=25)))}, "twice"),
    ],
)
def test_requests_that_cannot_be_ranked(request_args, message):
    world = World()
    world.room("a")
    with pytest.raises(RankingError, match=message):
        world.rank(**request_args)


def test_a_default_window_near_the_calendar_horizon_is_shortened():
    world = World()
    world.room("a")
    start = NOW + timedelta(days=13)
    assert world.rank(start=start).rooms[0].free_slot == (start, start + HOUR)


def test_no_room_is_called_free_while_the_calendar_was_never_read():
    world = World()
    world.room("a")
    world.calendar_read = False
    result = world.rank()
    assert result.rooms == () and result.empty_reason == "calendar_unknown" and result.excluded == ()


def test_bookings_kept_from_before_a_restart_still_count():
    world = World()
    world.room("a")
    world.busy("a", NOW + HOUR, NOW + 2 * HOUR)  # stored by an earlier run
    world.calendar_read = False
    assert ids(world.rank()) == ["a"]
