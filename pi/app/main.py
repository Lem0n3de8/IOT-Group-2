"""Composition root: the only place that wires adapters, repositories, services and routes together."""
from __future__ import annotations

import logging

from fastapi import FastAPI

from app.adapters.simulator import SimulatedCalendar, SimulatedFacilities, sensor_messages
from app.api import errors, routes_auth, routes_input, routes_ranking
from app.api.deps import Container
from app.config import Settings
from app.repositories.memory import MemoryReadingRepository, MemoryRoomRepository
from app.services.catalog_service import CatalogService
from app.services.ingest_service import IngestService
from app.services.monitoring_service import MonitoringService
from app.services.ranking_service import RankingService
from app.services.sync_service import SyncService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Run with ``uvicorn app.main:create_app --factory`` (nothing happens at import time)."""
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # TODO issue #15: choose PostgreSQL repositories here when ``settings.database_url`` is set.
    if settings.database_url is None:
        logging.getLogger(__name__).warning("no DATABASE_URL: using in-memory storage, data is lost on restart")
    readings, rooms = MemoryReadingRepository(), MemoryRoomRepository()
    sync = SyncService(rooms, SimulatedFacilities(), SimulatedCalendar())
    ingest = IngestService(readings, rooms, settings)
    container = Container(CatalogService(rooms), MonitoringService(readings, settings), RankingService(), ingest, sync)

    if settings.simulator:  # demo data without hardware (decision D6)
        sync.sync()
        for message in sensor_messages():
            ingest.accept(message)

    app = FastAPI(title="RoomRank API", version="0.1.0",
                  description="Draft implementation. The contract is pi/openapi.yaml.")
    app.state.container = container
    errors.install(app)
    for router in (routes_input.router, routes_ranking.router, routes_auth.router):
        app.include_router(router)

    @app.get("/health", tags=["System"])
    def health():
        latest = [r.timestamp for room in rooms.rooms() for r in readings.latest(room.id).values()]
        return {"status": "degraded" if sync.last_error else "ok",
                "lastReadingAt": max(latest).isoformat() if latest else None,
                "lastSyncAt": None}  # TODO issue #19: record the sync time

    return app

