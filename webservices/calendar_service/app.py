"""Comm D – Shared (university) agenda, a Google Calendar API v3 compatible subset.

All timestamps are UTC ("Z"). Events carry room, period and status only (NFR5).

Base path /calendar/v3, one calendar per room (calendarId == room id):
  GET    /calendars                              list room calendars
  GET    /calendars/{id}/events                  window query or incremental sync (syncToken)
  GET    /calendars/{id}/events/{eventId}
  POST   /calendars/{id}/events                  JWT role calendar_editor
  PATCH  /calendars/{id}/events/{eventId}        JWT role calendar_editor
  DELETE /calendars/{id}/events/{eventId}        JWT role calendar_editor (soft delete)
  POST   /freeBusy
  GET    /calendars/{id}/events.ics              RFC 5545 export
"""
from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common.auth import ROLE_CALENDAR_EDITOR, require_role
from common.timeutil import now_utc, parse_rfc3339, to_rfc3339, to_storage

from . import ics
from .models import (CalendarList, CalendarListEntry, Event, EventDateTime, EventInput,
                     EventPatch, Events, FreeBusyCalendar, FreeBusyError,
                     FreeBusyRequest, FreeBusyResponse, Health, TimePeriod)
from .store import CalendarStore, Conflict, EventRecord, Gone, NotFound

PREFIX = "/calendar/v3"
DEFAULT_MAX_RESULTS = 250
MAX_MAX_RESULTS = 2500


# -- opaque tokens -------------------------------------------------------------
def _encode(obj: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).decode().rstrip("=")


def _decode(token: str) -> dict:
    padded = token + "=" * (-len(token) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode()))


def _error(code: int, message: str, reason: str) -> HTTPException:
    # Google-style error body is produced by the exception handler below
    return HTTPException(code, {"message": message, "reason": reason})


def _tz(name: str | None) -> ZoneInfo:
    """Zone used to read an input dateTime that has no offset (default UTC)."""
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        raise _error(400, f"Unknown timeZone '{name}'", "invalid")


def _parse_time(value: str, field: str) -> datetime:
    try:
        return parse_rfc3339(value)
    except ValueError:
        raise _error(400, f"Invalid RFC 3339 value for {field}: '{value}'", "invalid")


def create_app(store: CalendarStore) -> FastAPI:
    app = FastAPI(
        title="Comm D – Shared Agenda API (Google Calendar v3 subset)",
        version="1.0.0",
        description=(
            "Self-hosted university agenda with one resource calendar per room. Paths, "
            "parameters and JSON shapes follow Google Calendar API v3 (events.list with "
            "timeMin/timeMax, pageToken, syncToken incremental sync and 410 Gone; freeBusy). "
            "All timestamps are ISO 8601 UTC. Events expose only room, period and status "
            "(no titles or personal data). "
            "Read endpoints are public; writes need a JWT with role `calendar_editor`."
        ),
    )
    app.state.store = store
    router = APIRouter(prefix=PREFIX, tags=["calendar"])

    @app.exception_handler(HTTPException)
    async def google_style_errors(_request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail), "reason": "error"}
        body = {"error": {"code": exc.status_code, "message": detail["message"],
                          "errors": [{"domain": "global", "reason": detail["reason"],
                                      "message": detail["message"]}]}}
        return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    def _calendar(cal_id: str):
        cal = store.get_calendar(cal_id)
        if cal is None:
            raise _error(404, f"Calendar '{cal_id}' not found", "notFound")
        return cal

    def _event_out(rec: EventRecord) -> Event:
        return Event(
            id=rec.id, status=rec.status, location=rec.calendar_id,
            start=EventDateTime(dateTime=to_rfc3339(rec.start), timeZone="UTC"),
            end=EventDateTime(dateTime=to_rfc3339(rec.end), timeZone="UTC"),
            created=to_rfc3339(rec.created) if rec.created else None,
            updated=to_rfc3339(rec.updated) if rec.updated else None,
        )

    # -- calendars -----------------------------------------------------------
    @router.get("/users/me/calendarList", response_model=CalendarList, include_in_schema=False)
    @router.get("/calendars", response_model=CalendarList)
    def list_calendars():
        """All room calendars (Google: calendarList.list)."""
        return CalendarList(items=[CalendarListEntry(id=c.id, summary=c.summary, timeZone=c.timezone,
                                                     description=c.description)
                                   for c in store.list_calendars()])

    # -- events.list -----------------------------------------------------------
    @router.get("/calendars/{calendarId}/events", response_model=Events, response_model_exclude_none=True,
                responses={400: {"description": "Invalid parameters (e.g. syncToken with timeMin)"},
                           404: {"description": "Unknown calendar"},
                           410: {"description": "syncToken no longer valid: clear it and do a full sync"}})
    def list_events(
        calendarId: str,
        timeMin: str | None = Query(None, description="Lower bound (exclusive) for an event's end time, RFC 3339"),
        timeMax: str | None = Query(None, description="Upper bound (exclusive) for an event's start time, RFC 3339"),
        syncToken: str | None = Query(None, description="nextSyncToken of a previous response: return only changes since then"),
        pageToken: str | None = Query(None),
        maxResults: int = Query(DEFAULT_MAX_RESULTS, ge=1, le=MAX_MAX_RESULTS),
        showDeleted: bool = Query(False, description="Include cancelled events (always true with syncToken)"),
        orderBy: str | None = Query(None, pattern="^(startTime|updated)$"),
        singleEvents: bool = Query(True, description="Accepted for compatibility; there are no recurring events"),
    ):
        """Events of one room calendar (Google: events.list)."""
        cal = _calendar(calendarId)
        page = None
        if pageToken:
            try:
                page = _decode(pageToken)
            except (ValueError, binascii.Error):
                raise _error(400, "Invalid pageToken", "invalid")

        if syncToken:
            if timeMin or timeMax or orderBy:
                raise _error(400, "syncToken cannot be combined with timeMin, timeMax or orderBy",
                             "invalid")
            try:
                tok = _decode(syncToken)
                since, tok_cal = int(tok["s"]), tok["c"]
            except (ValueError, KeyError, TypeError, binascii.Error):
                raise _error(410, "Sync token is no longer valid, a full sync is required.",
                             "fullSyncRequired")
            if tok_cal != calendarId or since < store.min_sync_seq() or since > store.current_seq():
                raise _error(410, "Sync token is no longer valid, a full sync is required.",
                             "fullSyncRequired")
            snapshot = int(page["snap"]) if page else store.current_seq()
            after = int(page["seq"]) if page else since
            rows = store.list_changes(calendarId, after, snapshot, maxResults + 1)
            more = len(rows) > maxResults
            rows = rows[:maxResults]
            next_page = _encode({"snap": snapshot, "seq": rows[-1].seq}) if more else None
        else:
            tmin = _parse_time(timeMin, "timeMin") if timeMin else None
            tmax = _parse_time(timeMax, "timeMax") if timeMax else None
            if tmin and tmax and tmax <= tmin:
                raise _error(400, "timeMax must be greater than timeMin", "timeRangeEmpty")
            snapshot = int(page["snap"]) if page else store.current_seq()
            after = (page["start"], page["id"]) if page else None
            rows = store.list_window(calendarId, tmin, tmax, showDeleted, after, maxResults + 1)
            more = len(rows) > maxResults
            rows = rows[:maxResults]
            if more:
                last = rows[-1]
                next_page = _encode({"snap": snapshot, "start": to_storage(last.start), "id": last.id})
            else:
                next_page = None
            if orderBy == "updated":
                rows.sort(key=lambda r: r.seq)

        updated = store.last_updated(calendarId) or now_utc()
        return Events(
            summary=cal.summary, timeZone=cal.timezone,
            updated=to_rfc3339(updated),
            items=[_event_out(r) for r in rows],
            nextPageToken=next_page,
            nextSyncToken=None if next_page else _encode({"c": calendarId, "s": snapshot}),
        )

    @router.get("/calendars/{calendarId}/events.ics", response_class=Response,
                responses={200: {"content": {"text/calendar": {}}}})
    def export_ics(calendarId: str,
                   timeMin: str | None = Query(None), timeMax: str | None = Query(None)):
        """RFC 5545 iCalendar export of a room calendar."""
        cal = _calendar(calendarId)
        tmin = _parse_time(timeMin, "timeMin") if timeMin else None
        tmax = _parse_time(timeMax, "timeMax") if timeMax else None
        rows = store.list_window(calendarId, tmin, tmax, False, None, 100_000)
        body = ics.render_calendar(cal, rows, now_utc())
        return Response(body, media_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f'inline; filename="{calendarId}.ics"'})

    @router.get("/calendars/{calendarId}/events/{eventId}", response_model=Event,
                response_model_exclude_none=True)
    def get_event(calendarId: str, eventId: str):
        """One event (Google: events.get). Cancelled events are still returned."""
        cal = _calendar(calendarId)
        rec = store.get_event(calendarId, eventId)
        if rec is None:
            raise _error(404, "Event not found", "notFound")
        return _event_out(rec)

    # -- writes ----------------------------------------------------------------
    def _times(start: EventDateTime, end: EventDateTime) -> dict:
        s = parse_rfc3339(start.dateTime, _tz(start.timeZone))
        e = parse_rfc3339(end.dateTime, _tz(end.timeZone))
        return {"start": s, "end": e}

    def _write_errors(fn):
        try:
            return fn()
        except Conflict as exc:
            raise _error(409, f"Room already booked during this period (event {exc})", "conflict")
        except ValueError as exc:
            raise _error(400, str(exc), "timeRangeEmpty")
        except Gone:
            raise _error(410, "Resource has been deleted", "deleted")
        except NotFound:
            raise _error(404, "Event not found", "notFound")

    @router.post("/calendars/{calendarId}/events", response_model=Event, status_code=200,
                 response_model_exclude_none=True,
                 responses={401: {}, 403: {}, 409: {"description": "Overlaps an existing booking"}})
    def insert_event(calendarId: str, body: EventInput,
                     _claims: dict = Depends(require_role(ROLE_CALENDAR_EDITOR))):
        """Book a room (Google: events.insert)."""
        _calendar(calendarId)
        try:
            t = _times(body.start, body.end)
        except ValueError:
            raise _error(400, "Invalid start/end dateTime", "invalid")
        rec = EventRecord(id="", calendar_id=calendarId, status=body.status, **t)
        saved = _write_errors(lambda: store.insert(rec))
        return _event_out(saved)

    @router.patch("/calendars/{calendarId}/events/{eventId}", response_model=Event,
                  response_model_exclude_none=True,
                  responses={401: {}, 403: {}, 404: {}, 409: {}})
    def patch_event(calendarId: str, eventId: str, body: EventPatch,
                    _claims: dict = Depends(require_role(ROLE_CALENDAR_EDITOR))):
        """Partially update an event (Google: events.patch)."""
        _calendar(calendarId)
        if store.get_event(calendarId, eventId) is None:
            raise _error(404, "Event not found", "notFound")
        changes: dict = {}
        if body.status is not None:
            changes["status"] = body.status
        try:
            if body.start is not None:
                changes["start"] = parse_rfc3339(body.start.dateTime, _tz(body.start.timeZone))
            if body.end is not None:
                changes["end"] = parse_rfc3339(body.end.dateTime, _tz(body.end.timeZone))
        except ValueError:
            raise _error(400, "Invalid start/end dateTime", "invalid")
        saved = _write_errors(lambda: store.patch(calendarId, eventId, changes))
        return _event_out(saved)

    @router.delete("/calendars/{calendarId}/events/{eventId}", status_code=204,
                   responses={401: {}, 403: {}, 404: {}, 410: {"description": "Already deleted"}})
    def delete_event(calendarId: str, eventId: str,
                     _claims: dict = Depends(require_role(ROLE_CALENDAR_EDITOR))):
        """Cancel a booking (Google: events.delete). The event stays visible to
        incremental sync with status "cancelled"."""
        _calendar(calendarId)
        _write_errors(lambda: store.cancel(calendarId, eventId))
        return Response(status_code=204)

    # -- freeBusy --------------------------------------------------------------
    @router.post("/freeBusy", response_model=FreeBusyResponse, response_model_exclude_none=True)
    def free_busy(body: FreeBusyRequest):
        """Busy periods of several rooms (Google: freebusy.query). Overlapping and
        adjacent bookings are merged; periods are clipped to [timeMin, timeMax]."""
        tmin, tmax = _parse_time(body.timeMin, "timeMin"), _parse_time(body.timeMax, "timeMax")
        if tmax <= tmin:
            raise _error(400, "timeMax must be greater than timeMin", "timeRangeEmpty")
        calendars: dict[str, FreeBusyCalendar] = {}
        for item in body.items:
            if store.get_calendar(item.id) is None:
                calendars[item.id] = FreeBusyCalendar(errors=[FreeBusyError(reason="notFound")])
                continue
            merged: list[list[datetime]] = []
            for s, e in store.busy(item.id, tmin, tmax):
                s, e = max(s, tmin), min(e, tmax)
                if merged and s <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], e)
                else:
                    merged.append([s, e])
            calendars[item.id] = FreeBusyCalendar(
                busy=[TimePeriod(start=to_rfc3339(s), end=to_rfc3339(e)) for s, e in merged])
        return FreeBusyResponse(timeMin=to_rfc3339(tmin), timeMax=to_rfc3339(tmax),
                                calendars=calendars)

    @app.get("/health", response_model=Health, tags=["ops"])
    def health():
        return Health(status="ok", service="calendar", seq=store.current_seq())

    app.include_router(router)
    return app
