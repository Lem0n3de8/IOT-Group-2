"""What the service needs from a password hasher and a token library (decision D21)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class InvalidToken(Exception):
    """The token is malformed, expired, wrongly signed or issued for something else. One case for all (D21)."""


@dataclass(frozen=True)
class TokenClaims:
    subject: str
    roles: tuple[str, ...]
    expires_at: datetime


class AuthPort(Protocol):
    def is_password_hash(self, value: str) -> bool:
        """True if ``value`` is a hash this port can check passwords against."""
        ...

    def password_matches(self, password_hash: str, password: str) -> bool: ...

    def hash_password(self, password: str) -> str:
        """An Argon2id hash with a fresh salt, for a new account."""
        ...

    def issue(self, subject: str, roles: tuple[str, ...], issued_at: datetime, expires_at: datetime) -> str: ...

    def verify(self, token: str) -> TokenClaims:
        """The claims of a valid token. Raises ``InvalidToken`` otherwise."""
        ...
