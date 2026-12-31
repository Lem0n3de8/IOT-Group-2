from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Quantity(StrEnum):
    TEMPERATURE = "temperature"
    CO2 = "co2"  # only if a real CO2 sensor is obtained; the current air-quality sensor is an index (see AIR_QUALITY)
    HUMIDITY = "humidity"
    SOUND = "sound"
    LIGHT = "light"
    PRESSURE = "pressure"
    AIR_QUALITY = "airQuality"


UNITS: dict[Quantity, str] = {
    Quantity.TEMPERATURE: "°C",
    Quantity.CO2: "ppm",
    Quantity.HUMIDITY: "%",
    Quantity.SOUND: "% (relative loudness)",  # 0 = start-up background, 100 = shouting at the microphone; not dB
    Quantity.LIGHT: "raw (0-1023)",  # photoresistor ADC value, higher is brighter; not lux until calibrated
    Quantity.PRESSURE: "hPa",
    Quantity.AIR_QUALITY: "index (0-1023)",  # raw analog index, relative to the sensor; not CO2 and not ppm
}


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    capacity: int
    accessible: bool = False


@dataclass(frozen=True)
class Facility:
    type: str
    quantity: int = 1


@dataclass(frozen=True)
class Reading:
    room_id: str
    quantity: Quantity
    timestamp: datetime  # timezone-aware, UTC (NFR14)
    value: float


@dataclass(frozen=True)
class CalendarEvent:
    room_id: str
    start: datetime  # UTC
    end: datetime  # UTC; time and room only, never names (NFR5)


@dataclass(frozen=True)
class Profile:
    """Desired profile of one criterion: a trapezoid (a, b, c, d).

    0 below a and above d, 1 between b and c, linear in between. ``None`` leaves that side open:
    a or b missing means no lower limit, c or d missing means no upper limit.
    """

    a: float | None = None
    b: float | None = None
    c: float | None = None
    d: float | None = None


@dataclass(frozen=True)
class SensorGap:
    """A period without readings from one sensor. ``end`` is None while the sensor is still silent."""

    room_id: str
    quantity: Quantity
    start: datetime
    end: datetime | None


@dataclass(frozen=True)
class SensorSeen:
    room_id: str
    quantity: Quantity
    last_seen: datetime


@dataclass(frozen=True)
class Alert:
    """A danger in a room (issue #51). Active until ``ended_at`` is set; acknowledging does not end it."""

    id: int
    room_id: str
    source: str  # "node": the emergency sensor of the node; "reading": a normal value over its critical limit
    type: str
    started_at: datetime
    acknowledged_at: datetime | None = None
    ended_at: datetime | None = None
    closed_by_admin: bool = False


@dataclass(frozen=True)
class Booking:
    """An event in the calendar service that an account made through the Pi (D25)."""

    event_id: str
    room_id: str
    account: str | None = field(repr=False)  # None once the account was deleted; never shown to other users (NFR5)
    start: datetime
    end: datetime
    created_at: datetime


class SlotTaken(Exception):
    """The calendar refused the event: the room is booked during (part of) that time."""


class CalendarUnavailable(Exception):
    """The calendar did not answer or refused the Pi. Nothing is booked or cancelled."""


@dataclass(frozen=True)
class PreferenceSet:
    """Needs, comparisons and profiles a user saved under a name (US24). The fields mean the same as in a ranking."""

    name: str
    is_default: bool = False
    facilities: tuple[Facility, ...] = ()
    min_seats: int | None = None
    accessible: bool = False
    slot_minutes: int = 60
    comparisons: tuple[tuple[str, str, float], ...] = ()
    profiles: tuple[tuple[Quantity, Profile], ...] = ()
    id: int = 0  # given by the repository


@dataclass(frozen=True)
class User:
    """A person who may log in (decision D24). ``password_hash`` is an Argon2id hash, never the password."""

    username: str
    password_hash: str = field(repr=False)
    role: str
    created_at: datetime
