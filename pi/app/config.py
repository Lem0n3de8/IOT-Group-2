"""Configuration from the environment (NFR15). No secrets in code, none in git: use ``.env`` (ignored)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.models import Quantity

# Expected reporting interval per quantity, in seconds (FR21). A sensor is stale after
# ``stale_factor`` x its interval (docs/diagrams/09-state-sensor-status.puml).
DEFAULT_INTERVALS: dict[Quantity, int] = {q: 60 for q in Quantity}

# Plausible ranges used to reject nonsense messages at ingest.
PLAUSIBLE_RANGE: dict[Quantity, tuple[float, float]] = {
    Quantity.TEMPERATURE: (-30.0, 60.0),
    Quantity.CO2: (250.0, 10000.0),
    Quantity.HUMIDITY: (0.0, 100.0),
    Quantity.SOUND: (20.0, 140.0),
    Quantity.LIGHT: (0.0, 120000.0),
    Quantity.PRESSURE: (800.0, 1100.0),
    Quantity.AIR_QUALITY: (0.0, 1023.0),  # 10-bit analog reading
}


@dataclass(frozen=True)
class Settings:
    database_url: str | None = None  # from DATABASE_URL; never a default credential in code
    simulator: bool = False  # PI_SIMULATOR=1 seeds demo data and runs without hardware (decision D6)
    stale_factor: float = 2.0
    intervals: dict[Quantity, int] = field(default_factory=lambda: dict(DEFAULT_INTERVALS))
    max_future_skew_s: int = 300  # reject readings stamped more than this in the future
    max_raw_window_h: int = 24  # API: longer history needs bucketMinutes
    criteria_file: Path = Path(__file__).resolve().parents[2] / "ml" / "criteria.json"  # delivered by Daniel (F8)
    criteria_reload_interval_s: int = 60
    gap_scan_interval_s: int = 30  # how often silent sensors are looked for
    sync_interval_s: int = 300  # how often facilities and calendar are pulled
    simulator_interval_s: int = 60  # how often the simulated node pushes a round (PI_SIMULATOR=1 only)

    @staticmethod
    def from_env() -> Settings:
        interval = int(os.environ.get("SENSOR_INTERVAL_S", "60"))
        return Settings(
            database_url=os.environ.get("DATABASE_URL"),
            simulator=os.environ.get("PI_SIMULATOR", "0") == "1",
            stale_factor=float(os.environ.get("STALE_FACTOR", "2")),
            intervals={q: interval for q in Quantity},  # FR21: one knob here; per-sensor values come later
            criteria_file=Path(os.environ.get("CRITERIA_FILE", str(Settings.criteria_file))),
            gap_scan_interval_s=int(os.environ.get("GAP_SCAN_INTERVAL_S", "30")),
            sync_interval_s=int(os.environ.get("SYNC_INTERVAL_S", "300")),
            simulator_interval_s=int(os.environ.get("SIMULATOR_INTERVAL_S", "60")),
        )
