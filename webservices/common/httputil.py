"""Small HTTP caching helpers (ETag / If-None-Match)."""
from __future__ import annotations


def make_etag(version: int, prefix: str = "v") -> str:
    return f'"{prefix}{version}"'


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """RFC 9110 weak comparison of an If-None-Match header against our ETag."""
    if not if_none_match:
        return False
    if if_none_match.strip() == "*":
        return True
    bare = etag.removeprefix("W/")
    for candidate in if_none_match.split(","):
        if candidate.strip().removeprefix("W/") == bare:
            return True
    return False
