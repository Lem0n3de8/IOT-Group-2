"""Composition root: the only place that wires adapters, repositories, services and routes together."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.calendar_bookings import HttpBookingCalendar
from app.adapters.criteria_file import CriteriaFile
from app.adapters.jwt_auth import JwtArgon2Auth
from app.adapters.mqtt_ingest import MqttIngest
from app.adapters.simulator import SimulatedCalendar, SimulatedFacilities, sensor_messages
from app.adapters.web_sources import HttpCalendar, HttpFacilities
from app.api import (
    errors,
    routes_alerts,
    routes_auth,
    routes_bookings,
    routes_input,
    routes_preferences,
    routes_ranking,
)
from app.api.deps import Container
from app.config import Settings
from app.repositories.memory import (
    MemoryAlertRepository,
    MemoryBookingRepository,
    MemoryGapRepository,
    MemoryPreferenceRepository,
    MemoryReadingRepository,
    MemoryRoomRepository,
    MemoryUserRepository,
)
from app.repositories.migrate import migrate
from app.repositories.postgres import (
    Database,
    PostgresAlertRepository,
    PostgresBookingRepository,
    PostgresGapRepository,
    PostgresPreferenceRepository,
    PostgresReadingRepository,
    PostgresRoomRepository,
    PostgresUserRepository,
)
from app.scheduler import every
from app.services.alert_service import AlertService
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.catalog_service import CatalogService
from app.services.criteria_service import CriteriaService
from app.services.gap_service import GapService
from app.services.ingest_service import IngestService
from app.services.monitoring_service import MonitoringService
from app.services.preference_service import PreferenceService
from app.services.ranking_service import RankingService
from app.services.retention_service import RetentionService
from app.services.sync_service import SyncService


def sources(settings: Settings):
    """Facilities and calendar: the web service where an address is set, the built-in demo data otherwise."""
    facilities = HttpFacilities(settings.facilities_url) if settings.facilities_url else SimulatedFacilities()
    calendar = HttpCalendar(settings.calendar_url) if settings.calendar_url else SimulatedCalendar()
    if not settings.simulator and not (settings.facilities_url and settings.calendar_url):
        logging.getLogger(__name__).warning("FACILITIES_URL or CALENDAR_URL not set: rooms or bookings are invented")
    return facilities, calendar


def booking_calendar(settings: Settings, calendar):
    """Where bookings are written (D25): the web service, the demo calendar, or nowhere without a write secret."""
    if not settings.calendar_url:
        return calendar
    if not settings.calendar_write_secret:
        logging.getLogger(__name__).warning("COMM_CD_JWT_SECRET not set: booking is off")
        return None
    return HttpBookingCalendar(settings.calendar_url, settings.calendar_write_secret)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Run with ``uvicorn app.main:create_app --factory`` (nothing happens at import time)."""
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    database = None
    if settings.database_url:
        database = Database(settings.database_url)
        migrate(database)  # fails fast if the database is unreachable or a migration was edited
        readings, rooms, gap_repo, user_repo, alert_repo, preference_repo, booking_repo = (
            PostgresReadingRepository(database),
            PostgresRoomRepository(database),
            PostgresGapRepository(database),
            PostgresUserRepository(database),
            PostgresAlertRepository(database),
            PostgresPreferenceRepository(database),
            PostgresBookingRepository(database),
        )
    else:
        logging.getLogger(__name__).warning("no DATABASE_URL: using in-memory storage, data is lost on restart")
        readings, rooms, gap_repo = MemoryReadingRepository(), MemoryRoomRepository(), MemoryGapRepository()
        user_repo, alert_repo, preference_repo, booking_repo = (
            MemoryUserRepository(),
            MemoryAlertRepository(),
            MemoryPreferenceRepository(),
            MemoryBookingRepository(),
        )
    # One day more than the ranking may ask for, so the far end is already known between two syncs.
    facilities, calendar = sources(settings)
    sync = SyncService(rooms, facilities, calendar, window_days=settings.calendar_days + 1)
    gaps = GapService(readings, gap_repo, settings)
    alerts = AlertService(alert_repo, settings)
    ingest = IngestService(readings, rooms, settings, gaps=gaps, alerts=alerts)
    retention = RetentionService(readings, settings.retention_days)
    criteria = CriteriaService(CriteriaFile(settings.criteria_file))  # fails fast on an invalid delivery
    monitoring = MonitoringService(readings, settings)

    def rooms_in_alert() -> set[str]:
        return {a.room_id for a in alerts.active()}

    ranking = RankingService(
        rooms,
        monitoring,
        criteria,
        calendar_days=settings.calendar_days,
        calendar_read=lambda: sync.calendar_ok_at is not None,
        rooms_in_alert=rooms_in_alert,
    )
    preferences = PreferenceService(preference_repo, ranking)
    bookings = BookingService(
        booking_repo,
        rooms,
        booking_calendar(settings, calendar),
        rooms_in_alert=rooms_in_alert,
        refresh=sync.refresh_calendar,
        calendar_days=settings.calendar_days,
    )

    def forget(account: str) -> None:
        """Nothing of a deleted account stays."""
        preferences.forget(account)
        bookings.forget(account)

    # Fails fast on a half or invalid configuration (decision D21).
    auth = AuthService(
        JwtArgon2Auth(settings.jwt_secret) if settings.jwt_secret else None,
        settings,
        user_repo,
        on_delete=forget,
    )
    container = Container(
        CatalogService(rooms), monitoring, ranking, ingest, sync, gaps, criteria, auth, alerts, preferences, bookings
    )

    if settings.simulator:  # demo data without hardware (decision D6)
        sync.sync()
        for message in sensor_messages(room_ids=[r.id for r in rooms.rooms()]):
            ingest.accept(message)

    mqtt = (
        MqttIngest(
            ingest,
            settings.mqtt_host,
            settings.mqtt_port,
            settings.mqtt_topic_prefix,
            settings.mqtt_username,
            settings.mqtt_password,
        )
        if settings.mqtt_host
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if mqtt:
            mqtt.start()  # connects in the background and keeps reconnecting
        jobs = [
            asyncio.create_task(every(settings.gap_scan_interval_s, gaps.scan, "gap-scan")),
            asyncio.create_task(every(settings.sync_interval_s, sync.sync, "sync")),
            asyncio.create_task(every(3600, retention.run, "retention")),
            asyncio.create_task(every(3600, bookings.purge, "booking-retention")),
            asyncio.create_task(every(settings.criteria_reload_interval_s, criteria.reload_if_changed, "criteria")),
        ]
        if settings.simulator:  # keep the demo alive: a simulated node pushes a round every interval

            def push_round():
                for message in sensor_messages(room_ids=[r.id for r in rooms.rooms()]):
                    ingest.accept(message)

            jobs.append(asyncio.create_task(every(settings.simulator_interval_s, push_round, "simulator")))
        yield
        for job in jobs:
            job.cancel()
        if mqtt:
            mqtt.stop()
        if database:
            database.close()

    app = FastAPI(
        title="RoomRank API",
        version="0.1.0",
        lifespan=lifespan,
        description="Draft implementation. The contract is pi/openapi.yaml.",
    )
    app.state.container = container
    if settings.cors_origins:  # browsers may call the API only from the listed origins
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            allow_credentials=False,  # tokens travel in a header, not in cookies
            max_age=600,
        )
    errors.install(app)
    for router in (
        routes_input.router,
        routes_ranking.router,
        routes_alerts.router,
        routes_preferences.router,
        routes_bookings.router,
        routes_auth.router,
    ):
        app.include_router(router)

    @app.get("/health", tags=["System"])
    def health():
        degraded, latest = bool(sync.last_error), []
        try:
            latest = [r.timestamp for room in rooms.rooms() for r in readings.latest(room.id).values()]
            degraded = degraded or (database is not None and not database.ping())
            degraded = degraded or (mqtt is not None and not mqtt.connected)
        except Exception:  # a database outage must degrade the answer, not break it
            logging.getLogger(__name__).exception("health check could not read the database")
            degraded = True
        return {
            "status": "degraded" if degraded else "ok",
            "lastReadingAt": max(latest).isoformat() if latest else None,
            "lastSyncAt": sync.last_ok_at.isoformat() if sync.last_ok_at else None,
            "mqtt": None if mqtt is None else ("connected" if mqtt.connected else "disconnected"),
        }

    return app
