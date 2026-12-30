"""Login and accounts (decisions D21 and D24, docs/components/frontend-admin/security.md)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.api.deps import Container, container, require_admin
from app.api.errors import ApiError
from app.api.schemas import LoginIn, LoginOut, UserIn, UserOut
from app.services.auth_service import (
    AccountExists,
    AccountNotFound,
    InvalidAccount,
    LoginRefused,
    LoginUnavailable,
    TooManyAttempts,
)

router = APIRouter(prefix="/api/v1", tags=["Auth"])


@router.post("/auth/login", response_model=LoginOut)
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


@router.get("/users", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_users(c: Container = Depends(container)):
    return [UserOut.of(u) for u in c.auth.list_users()]


@router.post("/users", response_model=UserOut, status_code=201, dependencies=[Depends(require_admin)])
def create_user(body: UserIn, c: Container = Depends(container)):
    try:
        return UserOut.of(c.auth.create_user(body.username, body.password, body.role))
    except InvalidAccount as exc:
        raise ApiError(400, "invalid_account", str(exc)) from exc
    except AccountExists as exc:
        raise ApiError(409, "account_exists", "that username is taken") from exc
    except LoginUnavailable as exc:
        raise ApiError(501, "login_unavailable", "accounts need a configured authentication") from exc


@router.delete("/users/{username}", status_code=204, dependencies=[Depends(require_admin)])
def delete_user(username: str, c: Container = Depends(container)):
    try:
        c.auth.delete_user(username)
    except AccountNotFound as exc:
        raise ApiError(404, "not_found", "no such account") from exc
    return Response(status_code=204)
