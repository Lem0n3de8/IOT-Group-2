"""API 2: the ranking (tag ``API 2 - Ranking``). TODO issue #33."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.errors import not_implemented

router = APIRouter(prefix="/api/v1", tags=["API 2 - Ranking"])


@router.get("/ranking")
def get_ranking():
    """Parse facility, minSeats, from, to, slotMinutes, compare, profile, accessible; call ``RankingService.rank``.

    ``compare`` and ``profile`` are text formats (see pi/openapi.yaml); parse them here, then pass typed values on.
    """
    raise not_implemented("#33")


@router.get("/criteria")
def list_criteria():
    raise not_implemented("#4")
