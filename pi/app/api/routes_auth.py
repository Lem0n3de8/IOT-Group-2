"""Admin login (bonus). TODO issue #45, after decision #7."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.errors import not_implemented

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


@router.post("/login")
def login():
    raise not_implemented("#45")
