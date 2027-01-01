"""Saved preference sets of the logged-in account (#105, US24)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app.api.deps import Container, container, current_user
from app.api.errors import ApiError
from app.api.schemas import PreferenceSetIn, PreferenceSetOut
from app.services.auth_service import Identity
from app.services.preference_service import NameTaken, SetNotFound, TooManySets

router = APIRouter(prefix="/api/v1/preferences", tags=["Preferences"])
SetId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@contextmanager
def _as_answers():
    try:
        yield
    except SetNotFound as exc:
        raise ApiError(404, "not_found", "no such preference set") from exc
    except NameTaken as exc:
        raise ApiError(409, "name_taken", "you already have a set with that name") from exc
    except TooManySets as exc:
        raise ApiError(409, "limit_reached", str(exc)) from exc


@router.get("", response_model=list[PreferenceSetOut])
def list_sets(who: Identity = Depends(current_user), c: Container = Depends(container)):
    return [PreferenceSetOut.of(s) for s in c.preferences.sets(who.account)]


@router.post("", response_model=PreferenceSetOut, status_code=201)
def create_set(body: PreferenceSetIn, who: Identity = Depends(current_user), c: Container = Depends(container)):
    with _as_answers():
        return PreferenceSetOut.of(c.preferences.create(who.account, body.to_domain()))


@router.put("/{setId}", response_model=PreferenceSetOut)
def change_set(
    setId: SetId, body: PreferenceSetIn, who: Identity = Depends(current_user), c: Container = Depends(container)
):
    with _as_answers():
        return PreferenceSetOut.of(c.preferences.change(who.account, setId, body.to_domain()))


@router.delete("/{setId}", status_code=204)
def delete_set(setId: SetId, who: Identity = Depends(current_user), c: Container = Depends(container)):
    with _as_answers():
        c.preferences.delete(who.account, setId)
    return Response(status_code=204)
