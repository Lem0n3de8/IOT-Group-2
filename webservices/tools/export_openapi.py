"""Write the Comm C / Comm D contract files to docs/contracts/ without starting a server:
  * the OpenAPI (Swagger) spec of each service;
  * a JSON Schema of each message the Pi consumes (Comm C room, Comm D event).

    python3 tools/export_openapi.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # webservices/
sys.path.insert(0, str(ROOT))

from calendar_service.app import create_app as calendar_app        # noqa: E402
from calendar_service.models import Event                          # noqa: E402
from calendar_service.store import CalendarStore                   # noqa: E402
from facilities_service.app import create_app as facilities_app    # noqa: E402
from facilities_service.models import Room                         # noqa: E402
from facilities_service.store import FacilitiesStore               # noqa: E402

OUT = ROOT.parent / "docs" / "contracts"


def _schema(model, schema_id: str, title: str) -> dict:
    schema = model.model_json_schema()
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": schema_id,
            **schema, "title": title}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "openapi-facilities.json": facilities_app(FacilitiesStore(":memory:")).openapi(),
        "openapi-calendar.json": calendar_app(CalendarStore(":memory:")).openapi(),
        "comm-c-room.schema.json": _schema(Room, "comm-c-room.schema.json", "Comm C room"),
        "comm-d-event.schema.json": _schema(Event, "comm-d-event.schema.json", "Comm D event"),
    }
    for name, content in files.items():
        (OUT / name).write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        print(f"wrote docs/contracts/{name}")


if __name__ == "__main__":
    main()
