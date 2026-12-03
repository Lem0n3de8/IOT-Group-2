from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from app.services.catalog_service import CatalogService
from app.services.criteria_service import CriteriaService
from app.services.gap_service import GapService
from app.services.ingest_service import IngestService
from app.services.monitoring_service import MonitoringService
from app.services.ranking_service import RankingService
from app.services.sync_service import SyncService


@dataclass
class Container:
    """The services a route may use. Built once in ``main.py``."""

    catalog: CatalogService
    monitoring: MonitoringService
    ranking: RankingService
    ingest: IngestService
    sync: SyncService
    gaps: GapService
    criteria: CriteriaService


def container(request: Request) -> Container:
    return request.app.state.container


def require_admin() -> None:
    """Single place that decides access to admin routes (docs/data-flow.md section 5).

    TODO issue #45, rules from Grégoire's security document (decision #7): verify the bearer JWT here and raise
    ``ApiError(401, ...)``. Until then every caller is allowed, so route code never changes when this does.
    """
    return None
