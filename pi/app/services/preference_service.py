"""Saved preference sets (#105, US24): each account keeps its own, checked by the rules of a ranking request."""

from __future__ import annotations

import threading
from dataclasses import replace

from app.domain.models import PreferenceSet
from app.repositories.base import PreferenceRepository
from app.services.ranking_service import RankingRequest, RankingService

MAX_SETS = 20  # per account


class SetNotFound(Exception):
    """No such set, or it belongs to someone else. The caller cannot tell which."""


class NameTaken(Exception):
    """The account already has a set with that name (compared without case)."""


class TooManySets(Exception):
    def __init__(self) -> None:
        super().__init__(f"an account can save at most {MAX_SETS} sets")


class PreferenceService:
    def __init__(self, sets: PreferenceRepository, ranking: RankingService) -> None:
        self._sets, self._ranking = sets, ranking
        self._lock = threading.Lock()  # check and write in one step; the service runs with one worker

    def sets(self, owner: str) -> list[PreferenceSet]:
        return self._sets.sets(owner)

    def create(self, owner: str, new: PreferenceSet) -> PreferenceSet:
        self._check(new)
        with self._lock:
            existing = self._sets.sets(owner)
            if len(existing) >= MAX_SETS:
                raise TooManySets
            self._check_name(new, existing)
            return self._sets.add(owner, new)

    def change(self, owner: str, set_id: int, changed: PreferenceSet) -> PreferenceSet:
        self._check(changed)
        changed = replace(changed, id=set_id)
        with self._lock:
            existing = self._sets.sets(owner)
            if all(s.id != set_id for s in existing):
                raise SetNotFound
            self._check_name(changed, existing)
            if not self._sets.replace(owner, changed):
                raise SetNotFound
        return changed

    def delete(self, owner: str, set_id: int) -> None:
        if not self._sets.remove(owner, set_id):
            raise SetNotFound

    def forget(self, owner: str) -> None:
        """The account was deleted: nothing of it stays, and a later account of that name starts empty."""
        with self._lock:
            self._sets.remove_all(owner)

    def _check(self, s: PreferenceSet) -> None:
        self._ranking.check(
            RankingRequest(
                slot_minutes=s.slot_minutes,
                facilities=s.facilities,
                min_seats=s.min_seats,
                accessible=s.accessible,
                comparisons=s.comparisons,
                profiles=s.profiles,
            )
        )

    @staticmethod
    def _check_name(new: PreferenceSet, existing: list[PreferenceSet]) -> None:
        if any(s.name.lower() == new.name.lower() and s.id != new.id for s in existing):
            raise NameTaken
