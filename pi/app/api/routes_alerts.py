"""Alerts of the emergency module (FR27, issue #51)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import Container, container, require_admin, require_user
from app.api.errors import ApiError
from app.api.routes_input import check_window
from app.api.schemas import AlertOut, UtcDatetime
from app.services.alert_service import AlertEnded, AlertNotFound

router = APIRouter(prefix="/api/v1", tags=["Alerts"])
AlertId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get("/alerts", response_model=list[AlertOut], dependencies=[Depends(require_user)])
def list_active_alerts(c: Container = Depends(container)):
    return [AlertOut.of(a) for a in c.alerts.active()]


@router.get("/alerts/history", response_model=list[AlertOut], dependencies=[Depends(require_admin)])
def get_alert_history(
    start: Annotated[UtcDatetime, Query(alias="from")],
    end: Annotated[UtcDatetime, Query(alias="to")],
    c: Container = Depends(container),
):
    check_window(start, end)
    return [AlertOut.of(a) for a in c.alerts.history(start, end)]


@router.post("/alerts/{alertId}/acknowledge", response_model=AlertOut, dependencies=[Depends(require_admin)])
def acknowledge_alert(alertId: AlertId, c: Container = Depends(container)):
    return _change(c.alerts.acknowledge, alertId)


@router.post("/alerts/{alertId}/close", response_model=AlertOut, dependencies=[Depends(require_admin)])
def close_alert(alertId: AlertId, c: Container = Depends(container)):
    return _change(c.alerts.close, alertId)


def _change(action, alert_id: int) -> AlertOut:
    try:
        return AlertOut.of(action(alert_id))
    except AlertNotFound as exc:
        raise ApiError(404, "not_found", "no such alert") from exc
    except AlertEnded as exc:
        raise ApiError(409, "alert_ended", "the alert has already ended") from exc
