from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.errors import ApiError
from app.services.alert_service import AlertService
from app.services.auth_service import AuthService, Forbidden, Identity, NotAuthorized
from app.services.booking_service import BookingService
from app.services.catalog_service import CatalogService
from app.services.criteria_service import CriteriaService
from app.services.gap_service import GapService
from app.services.ingest_service import IngestService
from app.services.monitoring_service import MonitoringService
from app.services.preference_service import PreferenceService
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
    preferences: PreferenceService
    bookings: BookingService


def container(request: Request) -> Container:
    return request.app.state.container


# Named as in pi/openapi.yaml, so Swagger shows the same scheme. A missing or non-Bearer header gives None, not 403.
_bearer = HTTPBearer(scheme_name="bearerAuth", bearerFormat="JWT", auto_error=False)


def _check(check, credentials: HTTPAuthorizationCredentials | None):
    try:
        return check(credentials.credentials if credentials else None)
    except NotAuthorized as exc:
        # One answer for every reason (missing, malformed, expired, wrongly signed), as D21 says.
        raise ApiError(401, "unauthorized", "missing or invalid token", {"WWW-Authenticate": "Bearer"}) from exc
    except Forbidden as exc:  # not 401: the UIs end the session on 401, and this token is fine
        raise ApiError(403, "forbidden", "your account may not use this route") from exc


def require_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> None:
    """Routes for every logged-in person, user or admin (decision D24)."""
    _check(c.auth.authorize_user, credentials)


def require_login(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> None:
    """As ``require_user``, but ``USER_LOGIN_REQUIRED=0`` does not open it: sensor history (US15)."""
    _check(c.auth.authorize_login, credentials)


def bearer_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str | None:
    """For a route that acts on the caller's own account; the service checks the token."""
    return credentials.credentials if credentials else None


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> Identity:
    """For routes that store something for the caller. Needs a login also with ``USER_LOGIN_REQUIRED=0``."""
    return _check(c.auth.identify, credentials)


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), c: Container = Depends(container)
) -> None:
    """Single place that decides access to admin routes (docs/data-flow.md section 5, decision D21)."""
    _check(c.auth.authorize_admin, credentials)
