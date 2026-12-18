"""Comm C – Room Facilities service (university network side), FastAPI application factory.

Protocol: HTTPS + REST/JSON, pulled by the Raspberry Pi.
  * GET /api/v1/rooms           full list, ETag + Cache-Control, 304 on If-None-Match
  * GET /api/v1/changes?since=N delta since store version N (also conditional)
  * PUT/DELETE                  JWT role "facility_admin"
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Response, status

from common import config
from common.auth import ROLE_FACILITY_ADMIN, require_role
from common.httputil import etag_matches, make_etag
from common.timeutil import to_http_date, to_rfc3339

from .models import Changes, Facility, Health, Room, RoomInput, RoomLinks, RoomList
from .store import FacilitiesStore, RoomRecord

API_PREFIX = "/api/v1"
CALENDAR_PREFIX = "/calendar/v3"


def _room_out(rec: RoomRecord) -> Room:
    base = f"{API_PREFIX}/rooms/{rec.room_id}"
    return Room(
        id=rec.room_id,
        name=rec.data.name or rec.room_id,
        capacity=rec.data.capacity,
        accessible=rec.data.accessible,
        facilities=rec.data.facilities,
        version=rec.version,
        updated=to_rfc3339(rec.updated),
        links=RoomLinks(self=base, facilities=f"{base}/facilities",
                        calendar=f"{CALENDAR_PREFIX}/calendars/{rec.room_id}/events"),
    )


def create_app(store: FacilitiesStore, max_age: int | None = None) -> FastAPI:
    """Build the app around a store. `max_age` is the Cache-Control freshness lifetime
    in seconds, normally equal to the Pi's polling interval."""
    max_age = config.env_int("COMM_C_MAX_AGE", 900) if max_age is None else max_age
    cache_control = f"public, max-age={max_age}"

    app = FastAPI(
        title="Comm C – Room Facilities API",
        version="1.0.0",
        description=(
            "Web service publishing each room (name, seating capacity, accessibility) and its facilities as "
            "a list of {type, quantity} (video projector, computers, robots...). All timestamps "
            "are ISO 8601 UTC. Consumed by the Raspberry Pi with conditional "
            "GET (ETag/If-None-Match) and delta sync (`/changes?since=`). Read endpoints are "
            "public; write endpoints need a JWT bearer token with role `facility_admin`."
        ),
    )
    app.state.store = store
    router = APIRouter(prefix=API_PREFIX, tags=["facilities"])

    def _not_found(room_id: str) -> HTTPException:
        return HTTPException(status.HTTP_404_NOT_FOUND, f"Room '{room_id}' not found")

    @router.get("/rooms", response_model=RoomList,
                responses={304: {"description": "Not modified since the given ETag"}})
    def list_rooms(response: Response,
                   accessible: bool | None = Query(
                       None, description="Only rooms whose `accessible` flag equals this value"),
                   if_none_match: str | None = Header(None, alias="If-None-Match")):
        """All rooms with their facilities, optionally only the (not) accessible ones."""
        version = store.version()
        etag = make_etag(version)
        headers = {"ETag": etag, "Cache-Control": cache_control,
                   "Last-Modified": to_http_date(store.last_modified())}
        if etag_matches(if_none_match, etag):
            return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
        response.headers.update(headers)
        records = [r for r in store.list_rooms()
                   if accessible is None or r.data.accessible == accessible]
        return RoomList(version=version, rooms=[_room_out(r) for r in records])

    @router.get("/rooms/{room_id}", response_model=Room,
                responses={304: {"description": "Not modified"}, 404: {"description": "Unknown room"}})
    def get_room(room_id: str, response: Response,
                 if_none_match: str | None = Header(None, alias="If-None-Match")):
        """One room with its facilities."""
        rec = store.get_room(room_id)
        if rec is None:
            raise _not_found(room_id)
        etag = make_etag(rec.version, prefix=f"{room_id}-v")
        headers = {"ETag": etag, "Cache-Control": cache_control,
                   "Last-Modified": to_http_date(rec.updated)}
        if etag_matches(if_none_match, etag):
            return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
        response.headers.update(headers)
        return _room_out(rec)

    @router.get("/rooms/{room_id}/facilities", response_model=list[Facility],
                responses={404: {"description": "Unknown room"}})
    def get_facilities(room_id: str, response: Response):
        """Only the facility list of one room."""
        rec = store.get_room(room_id)
        if rec is None:
            raise _not_found(room_id)
        response.headers["Cache-Control"] = cache_control
        return rec.data.facilities

    @router.get("/changes", response_model=Changes,
                responses={304: {"description": "Nothing changed since that version"},
                           410: {"description": "`since` is newer than the store: resync with GET /rooms"}})
    def changes(response: Response,
                since: int = Query(0, ge=0, description="Version returned by your last sync"),
                if_none_match: str | None = Header(None, alias="If-None-Match")):
        """Rooms changed or deleted after version `since`."""
        current = store.version()
        if since > current:
            raise HTTPException(status.HTTP_410_GONE,
                                "Unknown version (store was reset); do a full GET /rooms")
        etag = make_etag(current)
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if etag_matches(if_none_match, etag):
            return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
        version, changed, deleted = store.changes_since(since)
        response.headers.update(headers)
        return Changes(version=version, changed=[_room_out(r) for r in changed], deleted=deleted)

    @router.put("/rooms/{room_id}", response_model=Room,
                responses={201: {"description": "Room created"}, 401: {}, 403: {}})
    def put_room(room_id: str, body: RoomInput, response: Response,
                 _claims: dict = Depends(require_role(ROLE_FACILITY_ADMIN))):
        """Create a room or replace its name, capacity, accessibility and facilities (role `facility_admin`)."""
        rec, created = store.upsert(room_id, body)
        if created:
            response.status_code = status.HTTP_201_CREATED
        return _room_out(rec)

    @router.delete("/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT,
                   responses={404: {"description": "Unknown room"}, 401: {}, 403: {}})
    def delete_room(room_id: str, _claims: dict = Depends(require_role(ROLE_FACILITY_ADMIN))):
        """Remove a room (role `facility_admin`)."""
        if not store.delete(room_id):
            raise _not_found(room_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/health", response_model=Health, tags=["ops"])
    def health():
        return Health(status="ok", service="facilities", version=store.version())

    app.include_router(router)
    return app
