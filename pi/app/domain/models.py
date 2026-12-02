from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Quantity(str, Enum):
    TEMPERATURE = "temperature"
    CO2 = "co2"  # pending: does the air-quality sensor report CO2? (issues #1, #4)
    HUMIDITY = "humidity"
    SOUND = "sound"
    LIGHT = "light"
    PRESSURE = "pressure"
    AIR_QUALITY = "airQuality"


UNITS: dict[Quantity, str] = {
    Quantity.TEMPERATURE: "°C",
    Quantity.CO2: "ppm",
    Quantity.HUMIDITY: "%",
    Quantity.SOUND: "dB(A)",
    Quantity.LIGHT: "lux",
    Quantity.PRESSURE: "hPa",
    Quantity.AIR_QUALITY: "index",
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
