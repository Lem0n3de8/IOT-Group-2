"""ASGI entry point:  uvicorn facilities_service.main:app --port 8001

Environment:
  COMM_C_DB         SQLite path (default webservices/data/facilities.db)
  COMM_C_SEED_FILE  facilities JSON used to seed an empty store
  COMM_C_MAX_AGE    Cache-Control max-age in seconds (default 900)
  COMM_CD_JWT_SECRET shared HS256 secret
"""
from __future__ import annotations

from common import config

from .app import create_app
from .seed import load_facilities_file
from .store import FacilitiesStore


def build_default_app():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    store = FacilitiesStore(config.env("COMM_C_DB", str(config.DATA_DIR / "facilities.db")))
    if store.is_empty():
        store.seed(load_facilities_file(config.facilities_file()))
    return create_app(store)


app = build_default_app()
