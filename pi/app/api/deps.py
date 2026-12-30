from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.errors import ApiError
from app.services.alert_service import AlertService
from app.services.auth_service import AuthService, NotAuthorized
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
    auth: AuthService
    alerts: AlertService


def container(request: Request) -> Container:
    return request.app.state.container


# Named as in pi/openapi.yaml, so Swagger shows the same scheme. A missing or non-Bearer header gives None, not 403.
_bearer = HTTPBearer(scheme_name="bearerAuth", bearerFormat="JWT", auto_error=False)


def _check(check, credentials: HTTPAuthorizationCredentials | None) -> None:
    try:
        check(credentials.credentials if credentials else None)
    except NotAuthorized as exc:
        # One answer for every reason (missing, malformed, expired, wrongly signed), as D21 says.
        raise ApiError(401, "unauthorized", "missing or invalid token", {"WWW-Authenticate": "Bearer"}) from exc


def require_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> None:
    """Routes for every logged-in person, user or admin (decision D24)."""
    _check(c.auth.authorize_user, credentials)


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> None:
    """Single place that decides access to admin routes (docs/data-flow.md section 5, decision D21)."""
    _check(c.auth.authorize_admin, credentials)
