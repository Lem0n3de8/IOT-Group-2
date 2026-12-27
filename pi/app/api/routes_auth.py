"""Admin login (decision D21, docs/components/frontend-admin/security.md)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import Container, container
from app.api.errors import ApiError
from app.api.schemas import LoginIn, LoginOut
from app.services.auth_service import LoginRefused, LoginUnavailable, TooManyAttempts

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, c: Container = Depends(container)):
    try:
        token, expires_at = c.auth.login(body.username, body.password)
    except LoginRefused as exc:
        raise ApiError(401, "login_failed", "wrong username or password") from exc
    except TooManyAttempts as exc:
        raise ApiError(
            429, "too_many_attempts", "too many failed logins, try again later", {"Retry-After": str(exc.retry_after_s)}
        ) from exc
    except LoginUnavailable as exc:
        raise ApiError(501, "login_unavailable", "no admin account is configured and authentication is off") from exc
    return LoginOut(token=token, expiresAt=expires_at)
