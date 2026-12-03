"""Criteria and their desired profiles (brief task T3, decision #4).

A criterion couples one measured quantity with a default desired profile and the source that supports it
(NFR12: every threshold cites a source). The file that carries them is delivered by the decision-model work
(``ml/criteria.json``); this module defines what a valid one is.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import UNITS, Profile, Quantity

BASES = ("regulation", "relative", "placeholder")
# regulation:  thresholds come from a standard or regulation, cited in ``source``
# relative:    derived from the sensor's own baseline (for example the air-quality index); not regulation-based
# placeholder: not sourced yet, must be replaced before the report


class CriteriaError(ValueError):
    """The criteria file is not valid. The previous valid criteria stay in use."""


@dataclass(frozen=True)
class Criterion:
    name: Quantity
    unit: str
    profile: Profile
    source: str
    basis: str


def validate(criteria: list[Criterion]) -> list[Criterion]:
    """Return the criteria unchanged if valid, otherwise raise ``CriteriaError`` naming the first problem."""
    if not criteria:
        raise CriteriaError("no criteria")
    seen: set[Quantity] = set()
    for c in criteria:
        where = f"criterion {c.name.value!r}"
        if c.name in seen:
            raise CriteriaError(f"{where} is listed twice")
        seen.add(c.name)
        if c.unit != UNITS[c.name]:
            raise CriteriaError(f"{where}: unit {c.unit!r} does not match {UNITS[c.name]!r}")
        if not c.source.strip():
            raise CriteriaError(f"{where}: source is required (NFR12)")
        if c.basis not in BASES:
            raise CriteriaError(f"{where}: basis must be one of {BASES}")
        points = [p for p in (c.profile.a, c.profile.b, c.profile.c, c.profile.d) if p is not None]
        if len(points) < 1:
            raise CriteriaError(f"{where}: profile has no values")
        if points != sorted(points):
            raise CriteriaError(f"{where}: profile must satisfy a <= b <= c <= d")
    return criteria
