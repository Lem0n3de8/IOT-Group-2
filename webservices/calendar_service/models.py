"""Pydantic models mirroring the subset of Google Calendar API v3 we implement.

Field names and shapes follow https://developers.google.com/calendar/api/v3/reference
so that the Pi client could later be pointed at the real Google API (one resource
calendar per room) with an OAuth token instead of our JWT.

Project rules applied on top of Google's shapes:
  * all timestamps in responses are ISO 8601 UTC ("Z"), and timeZone is always "UTC" (D10, NFR10);
  * an event carries only its room, period and status: no summary, description,
    organizer, attendees or extended properties (NFR5, data minimisation).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class EventDateTime(BaseModel):
    dateTime: str = Field(..., description="RFC 3339 date-time. Responses always use UTC",
                          examples=["2024-10-29T09:00:00Z"])
    timeZone: Optional[str] = Field(None, examples=["UTC"],
                                    description="Input only: IANA zone used to read a dateTime without "
                                                "offset (default UTC). Responses always say \"UTC\"")


class Event(BaseModel):
    kind: Literal["calendar#event"] = "calendar#event"
    id: str
    status: Literal["confirmed", "tentative", "cancelled"] = "confirmed"
    location: Optional[str] = Field(None, description="Room id (= calendar id)")
    start: Optional[EventDateTime] = None
    end: Optional[EventDateTime] = None
    created: Optional[str] = Field(None, description="ISO 8601 UTC")
    updated: Optional[str] = Field(None, description="ISO 8601 UTC")


class EventInput(BaseModel):
    """Body of POST .../events (insert). Unknown fields such as summary are ignored."""
    start: EventDateTime
    end: EventDateTime
    status: Literal["confirmed", "tentative"] = "confirmed"


class EventPatch(BaseModel):
    """Body of PATCH .../events/{eventId}: only the provided fields change."""
    start: Optional[EventDateTime] = None
    end: Optional[EventDateTime] = None
    status: Optional[Literal["confirmed", "tentative", "cancelled"]] = None


class Events(BaseModel):
    kind: Literal["calendar#events"] = "calendar#events"
    summary: str
    timeZone: str
    updated: str
    items: list[Event]
    nextPageToken: Optional[str] = None
    nextSyncToken: Optional[str] = None


class CalendarListEntry(BaseModel):
    kind: Literal["calendar#calendarListEntry"] = "calendar#calendarListEntry"
    id: str
    summary: str
    timeZone: str
    description: Optional[str] = None


class CalendarList(BaseModel):
    kind: Literal["calendar#calendarList"] = "calendar#calendarList"
    items: list[CalendarListEntry]


class FreeBusyItem(BaseModel):
    id: str


class FreeBusyRequest(BaseModel):
    timeMin: str
    timeMax: str
    items: list[FreeBusyItem]


class TimePeriod(BaseModel):
    start: str
    end: str


class FreeBusyError(BaseModel):
    domain: str = "global"
    reason: str


class FreeBusyCalendar(BaseModel):
    busy: list[TimePeriod] = Field(default_factory=list)
    errors: Optional[list[FreeBusyError]] = None


class FreeBusyResponse(BaseModel):
    kind: Literal["calendar#freeBusy"] = "calendar#freeBusy"
    timeMin: str
    timeMax: str
    calendars: dict[str, FreeBusyCalendar]


class Health(BaseModel):
    status: str
    service: str
    seq: int
