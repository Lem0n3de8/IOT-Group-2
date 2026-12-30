"""API 2: the ranking (tag ``API 2 - Ranking``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api import ranking_params
from app.api.deps import Container, container, require_user
from app.api.schemas import CriterionOut, RankingOut, UtcDatetime
from app.services.ranking_service import RankingRequest

router = APIRouter(prefix="/api/v1", tags=["API 2 - Ranking"])


@router.get("/ranking", response_model=RankingOut, dependencies=[Depends(require_user)])
def get_ranking(
    facility: list[str] | None = Query(None, description="Required facility type, or type:minQuantity; repeatable"),
    minSeats: int | None = Query(None, ge=1),
    start: Annotated[UtcDatetime | None, Query(alias="from")] = None,
    end: Annotated[UtcDatetime | None, Query(alias="to")] = None,
    slotMinutes: int = Query(60, ge=15, le=480),
    compare: list[str] | None = Query(None, description="Saaty comparison criterionA:criterionB:value; repeatable"),
    profile: list[str] | None = Query(None, description="Profile override criterion:a,b,c,d; repeatable"),
    accessible: bool | None = None,
    c: Container = Depends(container),
):
    """The free rooms, best first (UC1). The route only translates; the rules live in ``RankingService``."""
    request = RankingRequest(
        start=start,
        end=end,
        slot_minutes=slotMinutes,
        facilities=tuple(ranking_params.facility(t) for t in facility or ()),
        min_seats=minSeats,
        accessible=bool(accessible),
        comparisons=tuple(ranking_params.comparison(t) for t in compare or ()),
        profiles=tuple(ranking_params.profile(t) for t in profile or ()),
    )
    return RankingOut.of(c.ranking.rank(request))


@router.get("/criteria", response_model=list[CriterionOut], dependencies=[Depends(require_user)])
def list_criteria(c: Container = Depends(container)):
    """The criteria in use with their default profiles and the source of every threshold (NFR12)."""
    return [CriterionOut.of(x) for x in c.criteria.criteria()]
