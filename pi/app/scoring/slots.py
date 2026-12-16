from __future__ import annotations

from datetime import datetime, timedelta

from app.domain.models import CalendarEvent


def first_free_slot(
    events: list[CalendarEvent], start: datetime, end: datetime, length: timedelta
) -> tuple[datetime, datetime] | None:
    """The earliest slot of ``length`` inside [start, end] that no event overlaps, or None (FR8).

    Events may overlap each other and come in any order. An event that ends when the slot starts, or starts when the
    slot ends, does not block it.
    """
    free_from = start
    for event in sorted(events, key=lambda e: e.start):
        if event.start - free_from >= length:
            break  # the gap before this event is long enough
        free_from = max(free_from, event.end)
    return (free_from, free_from + length) if end - free_from >= length else None
