"""PyJWT (HS256) and Argon2id behind the auth port (decision D21, docs/components/frontend-admin/security.md)."""

from __future__ import annotations

from datetime import UTC, datetime

import jwt
from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import InvalidHashError, VerificationError

from app.ports.auth import InvalidToken, TokenClaims

ALGORITHM = "HS256"
ISSUER = "roomrank-pi"
AUDIENCE = "roomrank-api"
LEEWAY_S = 30  # agreed in #7; the Pi issues and checks its own tokens, so this only absorbs rounding
MIN_SECRET_BYTES = 32


class JwtArgon2Auth:
    def __init__(self, secret: str) -> None:
        if len(secret.encode()) < MIN_SECRET_BYTES:
            raise ValueError(f"JWT_SECRET must be at least {MIN_SECRET_BYTES} bytes")
        self._secret = secret
        self._hasher = PasswordHasher()

    def is_password_hash(self, value: str) -> bool:
        try:
            return extract_parameters(value).type is Type.ID  # Argon2id only, as D21 says
        except InvalidHashError:
            return False

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def password_matches(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):  # wrong password, or a hash that is not Argon2
            return False

    def issue(self, subject: str, roles: tuple[str, ...], issued_at: datetime, expires_at: datetime) -> str:
        claims = {
            "sub": subject,
            "roles": list(roles),
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "iss": ISSUER,
            "aud": AUDIENCE,
        }
        return jwt.encode(claims, self._secret, algorithm=ALGORITHM)

    def verify(self, token: str) -> TokenClaims:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],  # never the algorithm named in the token, never "none"
                audience=AUDIENCE,
                issuer=ISSUER,
                leeway=LEEWAY_S,
                options={"require": ["sub", "roles", "iat", "exp", "iss", "aud"]},
            )
        except jwt.InvalidTokenError as exc:
            raise InvalidToken from exc
        roles = claims["roles"]
        if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
            raise InvalidToken
        return TokenClaims(str(claims["sub"]), tuple(roles), datetime.fromtimestamp(claims["exp"], UTC))
