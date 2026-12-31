"""Flow F10: writes bookings to the calendar service (docs/comm-c-d-contract.md, decision D25)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

import jwt

from app.domain.models import CalendarUnavailable, SlotTaken

log = logging.getLogger(__name__)
MIN_SECRET_BYTES = 32
TOKEN_TTL = timedelta(minutes=1)
TIMEOUT_S = 5.0
MAX_BYTES = 1_000_000
# method, url, token, body -> status and JSON answer; raises OSError or ValueError if there is no usable answer
Send = Callable[[str, str, str, dict | None], tuple[int, dict]]


def send_json(method: str, url: str, token: str, body: dict | None) -> tuple[int, dict]:
    request = Request(  # noqa: S310 - the scheme is checked in HttpBookingCalendar
        url,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310  # nosec B310
            text = response.read(MAX_BYTES)
            return response.status, json.loads(text) if text else {}
    except HTTPError as exc:
        with exc:
            return exc.code, {}


class HttpBookingCalendar:
    def __init__(
        self,
        base_url: str,
        secret: str,
        send: Send = send_json,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if urlsplit(base_url).scheme not in ("http", "https"):
            raise ValueError(f"only http(s) addresses are allowed, got {base_url!r}")
        if len(secret.encode()) < MIN_SECRET_BYTES:
            raise ValueError(f"COMM_CD_JWT_SECRET must be at least {MIN_SECRET_BYTES} bytes")
        self._url, self._secret = f"{base_url.rstrip('/')}/calendar/v3/calendars", secret
        self._send, self._clock = send, clock

    def _token(self) -> str:
        now = self._clock()
        claims = {
            "sub": "roomrank-pi",  # the Pi, never the user
            "roles": ["calendar_editor"],
            "iss": "comm-cd",
            "iat": int(now.timestamp()),
            "exp": int((now + TOKEN_TTL).timestamp()),
        }
        return jwt.encode(claims, self._secret, algorithm="HS256")

    def _events(self, room_id: str) -> str:
        return f"{self._url}/{quote(room_id, safe='')}/events"

    def book(self, room_id: str, start: datetime, end: datetime) -> str:
        asked_at = self._clock()
        body = {"start": {"dateTime": _stamp(start)}, "end": {"dateTime": _stamp(end)}}
        try:
            status, answer = self._send("POST", self._events(room_id), self._token(), body)
            if status == 200:
                return str(answer["id"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("no usable answer to a booking: %s", type(exc).__name__)
            self._undo(room_id, start, end, asked_at)
            raise CalendarUnavailable from exc
        if status == 409:
            raise SlotTaken
        log.warning("the calendar refused a booking with status %d", status)
        if status >= 500:
            self._undo(room_id, start, end, asked_at)
        raise CalendarUnavailable

    def _undo(self, room_id: str, start: datetime, end: datetime, asked_at: datetime) -> None:
        """The event may exist although the answer got lost: remove it, or nobody could cancel it."""
        query = urlencode({"timeMin": _stamp(start), "timeMax": _stamp(end)})
        try:
            _, page = self._send("GET", f"{self._events(room_id)}?{query}", self._token(), None)
            for item in page.get("items", []):
                same = _time(item["start"]["dateTime"]) == start and _time(item["end"]["dateTime"]) == end
                # Overlaps are refused, so an event with this time that is new must be ours. The margin covers the
                # whole seconds of the service, which runs on the same machine and clock.
                if same and _time(item["created"]) >= asked_at - timedelta(seconds=1):
                    self.cancel(room_id, str(item["id"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, CalendarUnavailable):
            log.warning("could not check whether an unanswered booking of %s exists", room_id)

    def cancel(self, room_id: str, event_id: str) -> None:
        try:
            status, _ = self._send("DELETE", f"{self._events(room_id)}/{quote(event_id, safe='')}", self._token(), None)
        except (OSError, ValueError) as exc:
            raise CalendarUnavailable from exc
        if status not in (200, 204, 404, 410):  # 404 and 410: already gone
            log.warning("the calendar refused a cancellation with status %d", status)
            raise CalendarUnavailable


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)
