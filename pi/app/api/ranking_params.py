"""Text formats of the ranking's repeatable query parameters (pi/openapi.yaml). Syntax only: whether a criterion
exists or a value makes sense is decided by ``RankingService``."""

from __future__ import annotations

from app.api.errors import ApiError
from app.domain.models import Facility, Profile, Quantity


def _bad(name: str, text: str, expected: str) -> ApiError:
    return ApiError(400, "invalid_parameter", f"{name}={text[:80]!r}: expected {expected}")


def facility(text: str) -> Facility:
    """``type`` or ``type:minQuantity``."""
    kind, separator, quantity = text.partition(":")
    try:
        minimum = int(quantity) if separator else 1
    except ValueError:
        minimum = 0
    if not kind.strip() or minimum < 1:
        raise _bad("facility", text, "type or type:minQuantity")
    return Facility(kind.strip(), minimum)


def comparison(text: str) -> tuple[str, str, float]:
    """``criterionA:criterionB:value``, the value a number (``3``) or a fraction (``1/5``)."""
    try:
        first, second, value = text.split(":")
        top, separator, bottom = value.partition("/")
        number = float(top) / float(bottom) if separator else float(top)
    except (ValueError, ZeroDivisionError) as exc:
        raise _bad("compare", text, "criterionA:criterionB:value") from exc
    return first.strip(), second.strip(), number


def profile(text: str) -> tuple[Quantity, Profile]:
    """``criterion:a,b,c,d``; an empty value leaves that side open."""
    name, _, values = text.partition(":")
    parts = values.split(",")
    try:
        if len(parts) != 4:
            raise ValueError
        return Quantity(name.strip()), Profile(*(float(p) if p.strip() else None for p in parts))
    except ValueError as exc:
        raise _bad("profile", text, "criterion:a,b,c,d") from exc
