"""JWT (HS256) issuing / verification and a FastAPI role-check dependency.

Read endpoints are public (as required by the project brief for v1); write endpoints
require a bearer token carrying the needed role in its "roles" claim.

Issue a token from the command line:
    python -m common.auth --sub alice --role facility_admin --hours 8
"""
from __future__ import annotations

import argparse
import os
from datetime import timedelta
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config
from .timeutil import now_utc

ALGORITHM = "HS256"
ISSUER = "comm-cd"

ROLE_FACILITY_ADMIN = "facility_admin"
ROLE_CALENDAR_EDITOR = "calendar_editor"
ROLE_PI_CLIENT = "pi_client"


def issue_token(subject: str, roles: list[str], ttl: timedelta = timedelta(hours=8),
                secret: str | None = None) -> str:
    now = now_utc()
    payload = {
        "sub": subject,
        "roles": roles,
        "iss": ISSUER,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
    }
    return jwt.encode(payload, secret or config.jwt_secret(), algorithm=ALGORITHM)


def verify_token(token: str, secret: str | None = None) -> dict:
    """Return the claims, or raise jwt.InvalidTokenError."""
    return jwt.decode(token, secret or config.jwt_secret(), algorithms=[ALGORITHM],
                      issuer=ISSUER, options={"require": ["exp", "sub"]})


_bearer = HTTPBearer(auto_error=False, description="JWT issued by `python -m common.auth`")


def require_role(role: str) -> Callable[..., dict]:
    """FastAPI dependency: 401 without a valid token, 403 if the role is missing."""

    def dependency(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
        if creds is None or creds.scheme.lower() != "bearer":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token",
                                headers={"WWW-Authenticate": "Bearer"})
        try:
            claims = verify_token(creds.credentials)
        except jwt.InvalidTokenError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {exc}",
                                headers={"WWW-Authenticate": "Bearer"}) from exc
        if role not in claims.get("roles", []):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{role}' required")
        return claims

    return dependency


def _main() -> None:
    parser = argparse.ArgumentParser(description="Issue a JWT for the Comm C/D services")
    parser.add_argument("--sub", required=True, help="subject (user or client id)")
    parser.add_argument("--role", action="append", required=True,
                        help=f"role, repeatable ({ROLE_FACILITY_ADMIN}, {ROLE_CALENDAR_EDITOR}, {ROLE_PI_CLIENT})")
    parser.add_argument("--hours", type=float, default=8.0)
    args = parser.parse_args()
    if not os.environ.get("COMM_CD_JWT_SECRET"):
        parser.error("set COMM_CD_JWT_SECRET to the secret used by the running services")
    print(issue_token(args.sub, args.role, timedelta(hours=args.hours)))


if __name__ == "__main__":
    _main()
