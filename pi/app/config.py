"""Configuration from the environment (NFR15). No secrets in code, none in git: use ``.env`` (ignored)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.models import Quantity

# Expected reporting interval per quantity, in seconds (FR21). A sensor is stale after
# ``stale_factor`` x its interval (docs/diagrams/09-state-sensor-status.puml).
DEFAULT_INTERVALS: dict[Quantity, int] = {q: 60 for q in Quantity}

# Origins of the usual local frontend dev servers (Vite, Create React App, Vue CLI, preview), for demo mode only.
DEV_ORIGINS = tuple(f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (3000, 4173, 5173, 8080))

# Plausible ranges used to reject nonsense messages at ingest.
PLAUSIBLE_RANGE: dict[Quantity, tuple[float, float]] = {
    Quantity.TEMPERATURE: (-30.0, 60.0),
    Quantity.CO2: (250.0, 10000.0),
    Quantity.HUMIDITY: (0.0, 100.0),
    Quantity.SOUND: (0.0, 100.0),
    Quantity.LIGHT: (0.0, 1023.0),
    Quantity.PRESSURE: (800.0, 1100.0),
    Quantity.AIR_QUALITY: (0.0, 1023.0),  # 10-bit analog reading
}


def _critical_limits(text: str) -> dict[Quantity, float]:
    """``quantity:value,...``. Fails at start-up: a mistyped limit would silently never raise an alert."""
    limits = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        name, _, value = part.partition(":")
        try:
            quantity, limit = Quantity(name.strip()), float(value)
        except ValueError as exc:
            raise ValueError(f"CRITICAL_LIMITS: {part!r} is not quantity:value") from exc
        low, high = PLAUSIBLE_RANGE[quantity]
        if not max(low, 0) < limit <= high:  # above the range the reading itself would be rejected
            raise ValueError(f"CRITICAL_LIMITS: {part!r} is outside the plausible range up to {high:g}")
        limits[quantity] = limit
    return limits


@dataclass(frozen=True)
class Settings:
    database_url: str | None = None  # from DATABASE_URL; never a default credential in code
    simulator: bool = False  # PI_SIMULATOR=1 seeds demo data and runs without hardware (decision D6)
    stale_factor: float = 2.0
    intervals: dict[Quantity, int] = field(default_factory=lambda: dict(DEFAULT_INTERVALS))
    max_future_skew_s: int = 300  # reject readings stamped more than this in the future
    retention_days: int = 30  # RETENTION_DAYS: raw readings older than this become hourly values; 0 keeps all
    max_raw_window_h: int = 24  # API: longer history needs bucketMinutes
    calendar_days: int = 14  # how far ahead a ranking may ask (the calendar is synced one day further)
    mqtt_host: str | None = None  # MQTT_HOST: set to enable the Comm. B subscriber (Mosquitto on the Pi: localhost)
    mqtt_port: int = 1883
    facilities_url: str | None = None  # FACILITIES_URL: Comm. C service; unset: built-in demo rooms
    calendar_url: str | None = None  # CALENDAR_URL: Comm. D service; unset: built-in demo bookings
    # COMM_CD_JWT_SECRET, shared with the calendar service: signs the write token of a booking (D25). Unset: no booking.
    calendar_write_secret: str | None = field(default=None, repr=False)
    mqtt_topic_prefix: str = "confortroom"
    mqtt_username: str | None = None  # from the environment only, never in code or git
    mqtt_password: str | None = None
    cors_origins: tuple[str, ...] = ()  # browsers may call the API from these origins only
    # Admin login (decision D21). From the environment only, never in code or git; kept out of repr() and logs.
    auth_enabled: bool = False  # AUTH_ENABLED; from_env() turns it on unless PI_SIMULATOR=1
    admin_username: str | None = None
    admin_password_hash: str | None = field(default=None, repr=False)  # Argon2id, from tools/hash_password.py
    jwt_secret: str | None = field(default=None, repr=False)  # at least 32 random bytes
    token_ttl_s: int = 3600
    # Decision D24: every route except /health, login and the documentation needs a user or admin token. Off only
    # while a front end without login is still in use (USER_LOGIN_REQUIRED=0); has no effect while auth is off.
    user_login_required: bool = True
    # CRITICAL_LIMITS, for example "temperature:60,airQuality:900": a reading at or above it raises an alert (#51).
    # Empty by default: the values belong to the decision model (#4), the Pi does not invent them.
    critical_limits: dict[Quantity, float] = field(default_factory=dict)
    criteria_file: Path = Path(__file__).resolve().parents[2] / "ml" / "criteria.json"  # delivered by Daniel (F8)
    criteria_reload_interval_s: int = 60
    gap_scan_interval_s: int = 30  # how often silent sensors are looked for
    sync_interval_s: int = 300  # how often facilities and calendar are pulled
    simulator_interval_s: int = 60  # how often the simulated node pushes a round (PI_SIMULATOR=1 only)

    @staticmethod
    def from_env() -> Settings:
        interval = int(os.environ.get("SENSOR_INTERVAL_S", "60"))
        simulator = os.environ.get("PI_SIMULATOR", "0") == "1"
        origins = os.environ.get("CORS_ORIGINS")
        # Demo mode lets the usual local dev servers call the API; anything else must be listed explicitly.
        if origins is not None:
            cors = tuple(o.strip() for o in origins.split(",") if o.strip())
        else:
            cors = DEV_ORIGINS if simulator else ()
        auth = os.environ.get("AUTH_ENABLED")
        if auth not in (None, "0", "1"):
            raise ValueError("AUTH_ENABLED must be 0 or 1")
        return Settings(
            database_url=os.environ.get("DATABASE_URL"),
            simulator=simulator,
            mqtt_host=os.environ.get("MQTT_HOST") or None,
            mqtt_port=int(os.environ.get("MQTT_PORT", "1883")),
            facilities_url=os.environ.get("FACILITIES_URL") or None,
            calendar_url=os.environ.get("CALENDAR_URL") or None,
            calendar_write_secret=os.environ.get("COMM_CD_JWT_SECRET") or None,
            mqtt_topic_prefix=os.environ.get("MQTT_TOPIC_PREFIX", "confortroom"),
            mqtt_username=os.environ.get("MQTT_USERNAME") or None,
            mqtt_password=os.environ.get("MQTT_PASSWORD") or None,
            cors_origins=cors,
            # Off by default only in simulator mode, so a real set-up cannot be left open by forgetting a variable.
            auth_enabled=not simulator if auth is None else auth == "1",
            admin_username=os.environ.get("ADMIN_USERNAME") or None,
            admin_password_hash=os.environ.get("ADMIN_PASSWORD_HASH") or None,
            jwt_secret=os.environ.get("JWT_SECRET") or None,
            user_login_required=os.environ.get("USER_LOGIN_REQUIRED", "1") != "0",
            critical_limits=_critical_limits(os.environ.get("CRITICAL_LIMITS", "")),
            stale_factor=float(os.environ.get("STALE_FACTOR", "2")),
            intervals={q: interval for q in Quantity},  # FR21: one knob here; per-sensor values come later
            criteria_file=Path(os.environ.get("CRITERIA_FILE", str(Settings.criteria_file))),
            gap_scan_interval_s=int(os.environ.get("GAP_SCAN_INTERVAL_S", "30")),
            retention_days=int(os.environ.get("RETENTION_DAYS", "30")),
            sync_interval_s=int(os.environ.get("SYNC_INTERVAL_S", "300")),
            simulator_interval_s=int(os.environ.get("SIMULATOR_INTERVAL_S", "60")),
        )
