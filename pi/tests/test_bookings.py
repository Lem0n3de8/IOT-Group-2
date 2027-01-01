"""Booking a free slot (#94, UC10): limits, ownership, privacy, and the calendar's last word."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from test_users import AUTH, USER_PASSWORD, bearer, make_user, token

from app.adapters.calendar_bookings import HttpBookingCalendar
from app.adapters.simulator import SimulatedCalendar
from app.config import Settings
from app.domain.models import Booking, CalendarUnavailable, Room, SlotTaken
from app.main import create_app
from app.repositories.memory import MemoryBookingRepository, MemoryRoomRepository
from app.services.booking_service import (
    MAX_BOOKINGS,
    BookingNotFound,
    BookingService,
    InvalidBooking,
    RoomInAlert,
    TooManyBookings,
)

URL = os.environ.get("TEST_DATABASE_URL")
NOW = datetime(2027, 1, 4, 10, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
BOOKINGS = "/api/v1/bookings"


def database():
    from app.repositories.postgres import Database

    assert URL.rstrip("/").rsplit("/", 1)[-1].endswith("_test")
    db = Database(URL)
    with db.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    return db


KINDS = ["memory", pytest.param("postgres", marks=pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set"))]


# --- repository ---


@pytest.fixture(params=KINDS)
def repo(request):
    if request.param == "memory":
        yield MemoryBookingRepository()
        return
    from app.repositories.migrate import migrate
    from app.repositories.postgres import PostgresBookingRepository, PostgresRoomRepository

    db = database()
    migrate(db)
    PostgresRoomRepository(db).replace_rooms([Room("Room_1", "A", 10)], {})
    yield PostgresBookingRepository(db)
    db.close()


def booking(event_id, start, account="alice"):
    return Booking(event_id, "Room_1", account, start, start + HOUR, NOW)


def test_the_repository_keeps_finds_and_forgets(repo):
    old, soon, later = booking("o", NOW - 5 * HOUR), booking("s", NOW + HOUR), booking("l", NOW + 3 * HOUR, "bob")
    for b in (later, old, soon):
        repo.add(b)
    assert repo.get("s") == soon and repo.get("nothing") is None
    assert repo.ending_after(NOW) == [soon, later]
    assert repo.ending_after(NOW, "alice") == [soon]
    repo.disown("alice")
    assert repo.get("s").account is None and repo.get("l").account == "bob"
    assert repo.ending_after(NOW, "alice") == [] and len(repo.ending_after(NOW)) == 2
    assert repo.purge(NOW) == 1 and repo.get("o") is None
    repo.remove("s")
    repo.remove("s")
    assert repo.ending_after(NOW) == [later]


# --- service ---


class World:
    def __init__(self):
        self.now, self.alerts, self.refreshed = NOW, set(), 0
        self.calendar, self.repo, rooms = SimulatedCalendar(), MemoryBookingRepository(), MemoryRoomRepository()
        rooms.replace_rooms([Room("Room_1", "A", 10), Room("Room_2", "B", 10)], {})
        self.service = BookingService(
            self.repo, rooms, self.calendar, lambda: self.alerts, self._refresh, clock=lambda: self.now
        )

    def _refresh(self):
        self.refreshed += 1

    def book(self, start=NOW + HOUR, end=None, account="alice", room="Room_1"):
        return self.service.book(account, room, start, end or start + HOUR)

    def events(self):
        return [e for e in self.calendar.fetch(NOW - 24 * HOUR, NOW + 400 * HOUR) if e.room_id != "Room_3"]


@pytest.fixture
def world():
    return World()


def test_a_booking_is_an_event_in_the_calendar(world):
    made = world.book()
    assert [(e.room_id, e.start, e.end) for e in world.events()] == [("Room_1", NOW + HOUR, NOW + 2 * HOUR)]
    assert world.service.bookings("alice") == [made] and world.refreshed == 1


def test_overlaps_are_refused_and_touching_slots_are_not(world):
    world.book()
    with pytest.raises(SlotTaken):
        world.book(NOW + 1.5 * HOUR, account="bob")
    assert world.service.bookings("bob") == []
    world.book(NOW + 2 * HOUR, account="bob")  # BR4
    world.book(account="bob", room="Room_2")


def test_two_people_asking_at_the_same_moment_get_one_booking(world):  # NFR17
    def attempt(i):
        try:
            return world.book(account=f"user{i}")
        except SlotTaken:
            return None

    with ThreadPoolExecutor(16) as pool:
        made = [b for b in pool.map(attempt, range(40)) if b]
    assert len(made) == 1 and len(world.events()) == 1


@pytest.mark.parametrize(
    ("start", "length"),
    [
        (NOW + HOUR, timedelta(minutes=14)),
        (NOW + HOUR, 4 * HOUR + timedelta(minutes=1)),
        (NOW + HOUR, -HOUR),
        (NOW - timedelta(minutes=16), HOUR),
        (NOW - timedelta(minutes=15), timedelta(minutes=15)),  # over already
        (NOW + timedelta(days=14), HOUR),
    ],
)
def test_the_time_has_limits(world, start, length):  # BR6
    with pytest.raises(InvalidBooking):
        world.book(start, start + length)
    assert world.events() == []


def test_the_slot_of_a_ranking_can_be_booked_a_moment_later(world):
    """The ranking offers a slot from now on, with seconds; the user looks at it for a while."""
    slot = NOW - timedelta(minutes=5) + timedelta(seconds=42, microseconds=7)
    made = world.book(slot)
    assert made.start == NOW - timedelta(minutes=5) and made.end - made.start == HOUR


def test_the_number_of_bookings_is_limited_until_they_are_over(world):  # BR6
    for i in range(MAX_BOOKINGS):
        world.book(NOW + i * HOUR)
    with pytest.raises(TooManyBookings):
        world.book(NOW + 20 * HOUR)
    world.book(NOW + 20 * HOUR, account="bob")
    world.now = NOW + HOUR  # the first one ends now
    world.book(NOW + 21 * HOUR)


def test_a_room_in_alert_cannot_be_booked(world):  # BR8
    kept = world.book()
    world.alerts = {"Room_1"}
    with pytest.raises(RoomInAlert):
        world.book(NOW + 5 * HOUR)
    assert world.service.bookings("alice") == [kept]
    world.service.cancel(kept.event_id, "alice")


def test_only_the_owner_or_an_admin_cancels(world):
    first, second = world.book(), world.book(NOW + 3 * HOUR)
    with pytest.raises(BookingNotFound):
        world.service.cancel(first.event_id, "bob")
    world.service.cancel(first.event_id, "alice")
    world.service.cancel(second.event_id, "admin", is_admin=True)
    assert world.events() == [] and world.service.bookings(None) == []
    with pytest.raises(BookingNotFound):
        world.service.cancel(first.event_id, "alice")


def test_a_past_booking_cannot_be_cancelled(world):
    made = world.book()
    world.now = NOW + 2 * HOUR
    with pytest.raises(BookingNotFound):
        world.service.cancel(made.event_id, "alice")


def test_without_the_calendar_nothing_is_booked_or_cancelled(world, monkeypatch):  # BR7
    made = world.book()

    def down(*_):
        raise CalendarUnavailable

    monkeypatch.setattr(world.calendar, "book", down)
    monkeypatch.setattr(world.calendar, "cancel", down)
    with pytest.raises(CalendarUnavailable):
        world.book(NOW + 5 * HOUR)
    with pytest.raises(CalendarUnavailable):
        world.service.cancel(made.event_id, "alice")
    assert world.service.bookings("alice") == [made]


def test_an_event_that_cannot_be_recorded_is_removed_again(world, monkeypatch):
    def full(_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(world.repo, "add", full)
    with pytest.raises(RuntimeError):
        world.book()
    assert world.events() == []


def test_deleting_an_account_frees_its_rooms_and_forgets_it(world, monkeypatch):
    past = world.book()
    world.now = NOW + 3 * HOUR
    world.book(NOW + 5 * HOUR)
    other = world.book(NOW + 7 * HOUR, account="bob")
    world.service.forget("alice")
    assert world.service.bookings(None) == [other]
    assert world.repo.get(past.event_id).account is None
    monkeypatch.setattr(world.calendar, "cancel", lambda *_: (_ for _ in ()).throw(CalendarUnavailable))
    world.service.forget("bob")  # the calendar is down: the booking stays, without a name, for an admin to cancel
    assert [b.account for b in world.service.bookings(None)] == [None]


def test_who_booked_is_deleted_30_days_after_the_event(world):  # NFR5
    made = world.book()
    world.now = made.end + timedelta(days=30)
    assert world.service.purge() == 0
    world.now += timedelta(seconds=1)
    assert world.service.purge() == 1 and world.repo.get(made.event_id) is None


# --- writing to the calendar service ---

SECRET = "calendar-test-secret-" + "0" * 32


class Service:
    """A calendar service that records requests and answers from a list."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, method, url, token, body):
        self.asked.append((method, url, token, body))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def client_for(*answers):
    service = Service(*answers)
    return service, HttpBookingCalendar("http://cal:8002/", SECRET, service, clock=lambda: datetime.now(UTC))


def event(event_id, start, end, created):
    return {
        "id": event_id,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        "created": created.isoformat(),
    }


def test_the_event_carries_room_and_time_only():
    service, calendar = client_for((200, {"id": "e1"}))
    assert calendar.book("Room 1", NOW, NOW + HOUR) == "e1"
    method, url, sent, body = service.asked[0]
    assert (method, url) == ("POST", "http://cal:8002/calendar/v3/calendars/Room%201/events")
    assert body == {"start": {"dateTime": "2027-01-04T10:00:00Z"}, "end": {"dateTime": "2027-01-04T11:00:00Z"}}
    claims = jwt.decode(sent, SECRET, algorithms=["HS256"], issuer="comm-cd")
    assert claims["roles"] == ["calendar_editor"] and claims["sub"] == "roomrank-pi"
    assert claims["exp"] - claims["iat"] == 60


def test_a_conflict_is_a_taken_slot():
    with pytest.raises(SlotTaken):
        client_for((409, {}))[1].book("Room_1", NOW, NOW + HOUR)


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_refusal_is_unavailable(status):
    with pytest.raises(CalendarUnavailable):
        client_for((status, {}))[1].book("Room_1", NOW, NOW + HOUR)


@pytest.mark.parametrize("lost", [TimeoutError(), (200, {}), (502, {})])
def test_an_event_whose_answer_was_lost_is_removed(lost):
    created = datetime.now(UTC)
    items = [
        event("before", NOW, NOW + HOUR, created - timedelta(minutes=5)),
        event("other", NOW, NOW + 2 * HOUR, created),
        event("ours", NOW, NOW + HOUR, created),
    ]
    service, calendar = client_for(lost, (200, {"items": items}), (204, {}))
    with pytest.raises(CalendarUnavailable):
        calendar.book("Room_1", NOW, NOW + HOUR)
    assert [(m, u.rsplit("/", 1)[-1]) for m, u, _, _ in service.asked if m == "DELETE"] == [("DELETE", "ours")]


def test_a_calendar_that_stays_down_is_only_unavailable():
    with pytest.raises(CalendarUnavailable):
        client_for(ConnectionRefusedError(), ConnectionRefusedError())[1].book("Room_1", NOW, NOW + HOUR)


@pytest.mark.parametrize("status", [204, 404, 410])
def test_cancelling_an_event_that_is_gone_is_fine(status):
    client_for((status, {}))[1].cancel("Room_1", "e1")


@pytest.mark.parametrize("answer", [(500, {}), (401, {}), TimeoutError()])
def test_a_failed_cancellation_is_reported(answer):
    with pytest.raises(CalendarUnavailable):
        client_for(answer)[1].cancel("Room_1", "e1")


def test_a_weak_secret_stops_the_start():
    with pytest.raises(ValueError, match="COMM_CD_JWT_SECRET"):
        HttpBookingCalendar("http://cal:8002", "short")


# --- API ---


@pytest.fixture(params=KINDS)
def client(request):
    if request.param == "postgres":
        database().close()
    url = URL if request.param == "postgres" else None
    return TestClient(create_app(Settings(simulator=True, auth_enabled=True, database_url=url, **AUTH)))


@pytest.fixture
def alice(client):
    make_user(client, "Alice")
    return bearer(token(client, "alice", USER_PASSWORD))


@pytest.fixture
def bob(client):
    make_user(client, "bob")
    return bearer(token(client, "bob", USER_PASSWORD))


def free_slot(client, who, room="Room_1"):
    ranking = client.get("/api/v1/ranking", headers=who).json()
    return next(r["freeSlot"] for r in ranking["rooms"] if r["room"]["id"] == room)


def book(client, who, slot, room="Room_1"):
    return client.post(f"/api/v1/rooms/{room}/bookings", json=slot, headers=who)


def test_booking_the_slot_of_the_ranking(client, alice, bob):
    slot = free_slot(client, alice)
    r = book(client, alice, slot)
    assert r.status_code == 201 and r.json()["mine"] and r.json()["roomId"] == "Room_1"
    assert set(r.json()) == {"id", "roomId", "start", "end", "mine"}  # nobody's name (NFR5)
    assert free_slot(client, bob)["start"] >= r.json()["end"]  # the next ranking knows
    taken = book(client, bob, slot)
    assert (taken.status_code, taken.json()["code"]) == (409, "slot_taken")
    assert client.get(BOOKINGS, headers=alice).json() == [r.json()]
    assert client.get(BOOKINGS, headers=bob).json() == []


def test_cancelling_frees_the_slot_at_once(client, alice, bob):
    slot = free_slot(client, alice)
    mine = f"{BOOKINGS}/{book(client, alice, slot).json()['id']}"
    assert client.delete(mine, headers=bob).status_code == 404
    assert client.delete(mine, headers=alice).status_code == 204
    assert client.delete(mine, headers=alice).status_code == 404
    assert book(client, bob, slot).status_code == 201


def test_an_admin_sees_and_cancels_every_booking_but_not_who_made_it(client, alice):
    made = book(client, alice, free_slot(client, alice)).json()
    admin = bearer(token(client))
    assert client.get(BOOKINGS, headers=admin).json() == []
    everyone = client.get(BOOKINGS, params={"all": True}, headers=admin)
    assert everyone.json() == [{**made, "mine": False}] and "alice" not in everyone.text.lower()
    assert client.get(BOOKINGS, params={"all": True}, headers=alice).status_code == 403
    assert client.delete(f"{BOOKINGS}/{made['id']}", headers=admin).status_code == 204


def test_wrong_requests(client, alice):
    slot = free_slot(client, alice)
    assert book(client, alice, slot, "Room_99").json()["code"] == "room_not_found"
    assert book(client, alice, {"start": slot["start"]}).status_code == 400
    assert book(client, alice, {"start": slot["end"], "end": slot["start"]}).status_code == 400
    assert book(client, alice, {"start": "0001-01-01T00:00:00Z", "end": "9999-12-31T00:00:00Z"}).status_code == 400
    assert book(client, {}, slot).status_code == 401


def test_deleting_an_account_frees_its_slots(client, alice):
    slot = free_slot(client, alice)
    book(client, alice, slot)
    admin = bearer(token(client))
    client.delete("/api/v1/users/alice", headers=admin)
    assert client.get(BOOKINGS, params={"all": True}, headers=admin).json() == []
    assert book(client, alice, slot).status_code == 401  # the token of a deleted account
    assert book(client, admin, slot).status_code == 201


def test_without_a_secret_booking_is_off():
    """The calendar service is real, but the Pi may not write to it."""
    app = create_app(Settings(simulator=False, auth_enabled=False, calendar_url="http://127.0.0.1:9"))
    r = TestClient(app).post(
        "/api/v1/rooms/Room_1/bookings", json={"start": NOW.isoformat(), "end": (NOW + HOUR).isoformat()}
    )
    assert (r.status_code, r.json()["code"]) == (501, "booking_unavailable")
