"""ASGI entry point:  uvicorn calendar_service.main:app --port 8002

Environment:
  COMM_D_DB          SQLite path (default webservices/data/calendar.db)
  COMM_C_SEED_FILE   facilities JSON; its room names define the room calendars
  COMM_D_FUTURE_DAYS days of demo bookings generated from today (default 14)
  COMM_CD_JWT_SECRET shared HS256 secret
  COMM_CD_SEED_TZ    building time zone used only to place demo bookings at office hours
"""
from __future__ import annotations

from common import config
from facilities_service.seed import load_facilities_file

from .app import create_app
from .seed import seed_calendars
from .store import CalendarStore


def build_default_app():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    store = CalendarStore(config.env("COMM_D_DB", str(config.DATA_DIR / "calendar.db")))
    if store.is_empty():
        rooms = sorted(load_facilities_file(config.facilities_file()))
        seed_calendars(store, rooms, future_days=config.env_int("COMM_D_FUTURE_DAYS", 14))
    return create_app(store)


app = build_default_app()
