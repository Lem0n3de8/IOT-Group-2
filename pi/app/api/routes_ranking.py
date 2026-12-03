"""API 2: the ranking (tag ``API 2 - Ranking``). TODO issue #33."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Container, container
from app.api.errors import not_implemented
from app.api.schemas import CriterionOut, UtcDatetime

router = APIRouter(prefix="/api/v1", tags=["API 2 - Ranking"])


@router.get("/ranking")
def get_ranking(
    facility: list[str] | None = Query(None, description="Required facility type, or type:minQuantity; repeatable"),
    minSeats: int | None = Query(None, ge=1),
    start: Annotated[UtcDatetime | None, Query(alias="from")] = None,
    end: Annotated[UtcDatetime | None, Query(alias="to")] = None,
    slotMinutes: int = Query(60, ge=15, le=480),
    compare: list[str] | None = Query(None, description="Saaty comparison criterionA:criterionB:value; repeatable"),
    profile: list[str] | None = Query(None, description="Profile override criterion:a,b,c,d; repeatable"),
    accessible: bool | None = None,
):
    """Parse ``compare`` and ``profile`` (text formats, see pi/openapi.yaml) here, then call ``RankingService.rank``
    with typed values. The route holds no ranking rules."""
    raise not_implemented("#33")


@router.get("/criteria", response_model=list[CriterionOut])
def list_criteria(c: Container = Depends(container)):
    """The criteria in use with their default profiles and the source of every threshold (NFR12)."""
    return [CriterionOut.of(x) for x in c.criteria.criteria()]
