"""Comm. C and D adapters against canned answers shaped like docs/comm-c-d-contract.md."""

from datetime import UTC, datetime

import pytest

from app.adapters.web_sources import HttpCalendar, HttpFacilities, get_json
from app.domain.models import CalendarEvent, Facility, Room

ROOMS = {
    "version": 2,
    "rooms": [
        {"id": "Room_1", "name": "Room_1", "capacity": 62, "facilities": [{"type": "videoprojector", "quantity": 1}]},
        {"id": "Room_2", "name": "Lab", "capacity": 23, "accessible": True, "facilities": []},
    ],
}
START, END = datetime(2026, 12, 16, tzinfo=UTC), datetime(2026, 12, 19, tzinfo=UTC)


def event(start, end, status="confirmed"):
    return {"status": status, "start": {"dateTime": start}, "end": {"dateTime": end}}


class Web:
    """Answers by URL fragment and records what was asked."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, url):
        self.asked.append(url)
        for fragment, answer in self.answers:
            if fragment in url:
                return answer
        raise OSError(f"unreachable: {url}")


def test_rooms_and_facilities_are_translated():
    rooms, facilities = HttpFacilities("http://ws:8001/", Web([("/api/v1/rooms", ROOMS)])).fetch()
    assert rooms == [Room("Room_1", "Room_1", 62), Room("Room_2", "Lab", 23, accessible=True)]
    assert facilities == {"Room_1": [Facility("videoprojector", 1)], "Room_2": []}


def test_facilities_are_not_asked_again_within_their_cache_time():
    web, now = Web([("/api/v1/rooms", ROOMS)]), [1000.0]
    source = HttpFacilities("http://ws:8001", web, max_age_s=900, clock=lambda: now[0])
    first = source.fetch()
    now[0] += 899
    assert source.fetch() == first and len(web.asked) == 1
    now[0] += 2
    source.fetch()
    assert len(web.asked) == 2


@pytest.mark.parametrize("answer", [{}, {"rooms": [{"id": "Room_1"}]}, {"rooms": []}, []])
def test_an_unusable_facilities_answer_is_an_error(answer):
    with pytest.raises(ValueError):
        HttpFacilities("http://ws:8001", Web([("/rooms", answer)])).fetch()


def test_events_follow_pages_and_keep_only_bookings():
    pages = [
        {
            "items": [event("2026-12-16T09:00:00Z", "2026-12-16T11:00:00Z")],
            "nextPageToken": "p2",
        },
        {
            "items": [
                event("2026-12-16T14:00:00+01:00", "2026-12-16T15:00:00+01:00", "tentative"),
                event("2026-12-17T09:00:00Z", "2026-12-17T10:00:00Z", "cancelled"),
            ]
        },
    ]

    asked = []

    def get(url):
        asked.append(url)
        if "/events?" not in url:
            return {"items": [{"id": "Room_1"}]}
        return pages[1] if "pageToken=p2" in url else pages[0]

    events = HttpCalendar("http://ws:8002", get).fetch(START, END)
    assert events == [
        CalendarEvent("Room_1", datetime(2026, 12, 16, 9, tzinfo=UTC), datetime(2026, 12, 16, 11, tzinfo=UTC)),
        CalendarEvent("Room_1", datetime(2026, 12, 16, 13, tzinfo=UTC), datetime(2026, 12, 16, 14, tzinfo=UTC)),
    ]
    assert "timeMin=2026-12-16T00%3A00%3A00Z" in asked[1] and "timeMax=2026-12-19T00%3A00%3A00Z" in asked[1]


def test_one_unreachable_calendar_fails_the_whole_fetch():
    """A partial answer would make the missing room look free."""

    def get(url):
        if url.endswith("/v3/calendars"):
            return {"items": [{"id": "Room_1"}, {"id": "Room_2"}]}
        if "Room_2" in url:
            raise OSError("unreachable")
        return {"items": []}

    with pytest.raises(OSError):
        HttpCalendar("http://ws:8002", get).fetch(START, END)


@pytest.mark.parametrize(
    "answer", [{}, {"items": [{"status": "confirmed"}]}, {"items": [event("2026-12-16T09:00:00", "soon")]}]
)
def test_an_unusable_calendar_answer_is_an_error(answer):
    web = Web([("/events", answer), ("/calendars", {"items": [{"id": "Room_1"}]})])
    with pytest.raises(ValueError):
        HttpCalendar("http://ws:8002", web).fetch(START, END)


def test_only_http_addresses_are_opened():
    with pytest.raises(ValueError, match="http"):
        get_json("file:///etc/passwd")
