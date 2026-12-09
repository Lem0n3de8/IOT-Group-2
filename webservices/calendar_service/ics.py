"""RFC 5545 (iCalendar) export of a room calendar, for interoperability with any
calendar client (Outlook, Thunderbird, Google Calendar "subscribe by URL")."""
from __future__ import annotations

from datetime import datetime

from common.timeutil import to_ics

from .store import CalendarRecord, EventRecord

PRODID = "-//IoT Room DSS//Comm D Shared Agenda//EN"


def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """Fold lines longer than 75 octets (RFC 5545 §3.1)."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, current = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        limit = 75 if not parts else 74          # continuation lines start with a space
        if len(current) + len(b) > limit:
            parts.append(current.decode("utf-8"))
            current = b""
        current += b
    parts.append(current.decode("utf-8"))
    return "\r\n ".join(parts)


def render_calendar(cal: CalendarRecord, events: list[EventRecord], stamp: datetime) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(cal.summary)}",
        "X-WR-TIMEZONE:UTC",
    ]
    for ev in events:
        if ev.status == "cancelled":
            continue
        lines += [
            "BEGIN:VEVENT",
            f"UID:{ev.id}@comm-d",
            f"DTSTAMP:{to_ics(stamp)}",
            f"DTSTART:{to_ics(ev.start)}",
            f"DTEND:{to_ics(ev.end)}",
            "SUMMARY:Busy",                      # no event titles (NFR5)
            f"LOCATION:{_escape(ev.calendar_id)}",
            f"STATUS:{'TENTATIVE' if ev.status == 'tentative' else 'CONFIRMED'}",
            f"SEQUENCE:{ev.seq}",
        ]
        if ev.updated:
            lines.append(f"LAST-MODIFIED:{to_ics(ev.updated)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
