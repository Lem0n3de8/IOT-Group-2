from __future__ import annotations

from app.domain.models import Profile


def compliance(value: float, profile: Profile, stale: bool = False) -> float:
    """Map a raw reading to a compliance value in [0, 1] (brief, figure 2).

    A stale reading is never compliant (FR18, decision D9).
    """
    if stale:
        return 0.0
    return min(_rising(value, profile), _falling(value, profile))


def _rising(v: float, p: Profile) -> float:
    if p.b is None:  # open on the left
        return 1.0
    if v >= p.b:
        return 1.0
    if p.a is None:  # step at b
        return 0.0
    if v <= p.a:
        return 0.0
    return (v - p.a) / (p.b - p.a)


def _falling(v: float, p: Profile) -> float:
    if p.c is None:  # open on the right
        return 1.0
    if v <= p.c:
        return 1.0
    if p.d is None:  # step at c
        return 0.0
    if v >= p.d:
        return 0.0
    return (p.d - v) / (p.d - p.c)
