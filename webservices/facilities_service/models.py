"""Pydantic models of the Facilities API (Comm C).

The payload follows the domain model in docs/diagrams/08-class-diagram.puml:
    Room {id, name, capacity}  1 --- 0..*  Facility {type, quantity}
plus `accessible` (step-free access, for the accessible-room filter FR20 / US9).
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

# Keys of the provided room_facilities_data.json that are not facility types.
CAPACITY_KEY = "seating_capacity"
ACCESSIBLE_KEY = "accessible"
ACCESSIBLE_DESCRIPTION = ("Whether the room is accessible (step-free access, usable by "
                          "people with a mobility need); false when unknown")


class Facility(BaseModel):
    type: str = Field(..., min_length=1, examples=["videoprojector"],
                      description="Facility type, lower-case identifier (videoprojector, computers, ...)")
    quantity: int = Field(..., ge=0, examples=[1],
                          description="How many of this facility the room has (1 for a single installed item)")


class RoomInput(BaseModel):
    """Body of PUT /rooms/{room_id}: the full description of one room."""
    name: Optional[str] = Field(None, description="Display name; defaults to the room id")
    capacity: int = Field(..., ge=0, description="Number of seats")
    accessible: bool = Field(False, description=ACCESSIBLE_DESCRIPTION)
    facilities: list[Facility] = Field(default_factory=list)

    @field_validator("facilities")
    @classmethod
    def _unique_types(cls, value: list[Facility]) -> list[Facility]:
        types = [f.type for f in value]
        if len(types) != len(set(types)):
            raise ValueError("each facility type may appear only once")
        return sorted(value, key=lambda f: f.type)

    @classmethod
    def from_raw(cls, raw: dict) -> "RoomInput":
        """Build from one `facilities` object of the provided data file, e.g.
        {"videoprojector": true, "seating_capacity": 62, "computers": 20}.
        Booleans become quantity 1 (true) or are left out (false). An optional
        "accessible" key is a room attribute, not a facility; missing means false."""
        facilities = []
        for key, value in raw.items():
            if key in (CAPACITY_KEY, ACCESSIBLE_KEY):
                continue
            if isinstance(value, bool):
                if value:
                    facilities.append(Facility(type=key, quantity=1))
            elif isinstance(value, int) and value > 0:
                facilities.append(Facility(type=key, quantity=value))
        return cls(capacity=int(raw.get(CAPACITY_KEY, 0)),
                   accessible=bool(raw.get(ACCESSIBLE_KEY, False)), facilities=facilities)


class RoomLinks(BaseModel):
    self: str
    facilities: str
    calendar: str = Field(..., description="Room calendar on the Comm D service (Google Calendar v3 path)")


class Room(BaseModel):
    id: str = Field(..., examples=["Room_1"])
    name: str = Field(..., examples=["Room_1"])
    capacity: int = Field(..., ge=0, description="Number of seats")
    accessible: bool = Field(..., description=ACCESSIBLE_DESCRIPTION)
    facilities: list[Facility]
    version: int = Field(..., description="Store version at which this room last changed")
    updated: str = Field(..., description="Time of the last change, ISO 8601 UTC")
    links: RoomLinks


class RoomList(BaseModel):
    version: int
    rooms: list[Room]


class Changes(BaseModel):
    version: int = Field(..., description="Current store version; pass it as `since` next time")
    changed: list[Room]
    deleted: list[str]


class Health(BaseModel):
    status: str
    service: str
    version: int
