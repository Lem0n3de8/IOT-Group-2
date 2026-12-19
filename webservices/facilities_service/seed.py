"""Tolerant loader for the provided room_facilities_data.json.

The provided file is not strict JSON: it contains trailing commas, e.g.
    "seating_capacity": 62,
}
This loader removes commas that directly precede a closing } or ] (outside of string
literals) and then parses the result with the standard json module.
"""
from __future__ import annotations

import json
from pathlib import Path

from .models import RoomInput


def strip_trailing_commas(text: str) -> str:
    out: list[str] = []
    in_string = False
    escaped = False
    pending_comma: list[str] | None = None   # a comma plus following whitespace, held back
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if pending_comma is not None:
            if ch.isspace():
                pending_comma.append(ch)
                continue
            if ch in "}]":
                out.extend(pending_comma[1:])     # drop the comma, keep the whitespace
            else:
                out.extend(pending_comma)
            pending_comma = None
        if ch == ",":
            pending_comma = [ch]
            continue
        if ch == '"':
            in_string = True
        out.append(ch)
    if pending_comma is not None:
        out.extend(pending_comma)
    return "".join(out)


def load_lenient_json(path: Path) -> object:
    text = Path(path).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return json.loads(strip_trailing_commas(text))


def load_facilities_file(path: Path) -> dict[str, RoomInput]:
    """Return {room_id: RoomInput} from the provided file format:
    {"rooms": [{"name": "Room_1", "facilities": {...}}, ...]}"""
    data = load_lenient_json(path)
    rooms: dict[str, Facilities] = {}
    for entry in data.get("rooms", []):
        name = entry["name"]
        rooms[name] = RoomInput.from_raw(entry.get("facilities", {}))
    return rooms
