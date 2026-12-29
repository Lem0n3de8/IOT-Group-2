"""Admin login and the token check of admin routes (decision D21, docs/components/frontend-admin/security.md)."""

from __future__ import annotations

import hmac
import logging
import math
import threading
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.ports.auth import AuthPort, InvalidToken

_log = logging.getLogger(__name__)

ADMIN_ROLE = "admin"
MAX_FAILURES = 5  # failed logins allowed per window, for the one admin account (not per IP: behind Caddy every
FAILURE_WINDOW = timedelta(minutes=1)  # request comes from the same address)


class LoginUnavailable(Exception):
    """No admin account is configured and authentication is off (simulator mode)."""


class LoginRefused(Exception):
    """Wrong username or password. Deliberately does not say which."""


class TooManyAttempts(Exception):
    def __init__(self, retry_after_s: int) -> None:
        super().__init__(f"too many failed logins, retry in {retry_after_s} s")
        self.retry_after_s = retry_after_s


class NotAuthorized(Exception):
    """Missing or invalid token, or a token without the admin role."""


class AuthService:
    def __init__(
        self, port: AuthPort | None, settings: Settings, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self.enabled = settings.auth_enabled
        self._port = port
        self._username = settings.admin_username
        self._hash = settings.admin_password_hash
        self._ttl = timedelta(seconds=settings.token_ttl_s)
        self._clock = clock
        self._failures: deque[datetime] = deque()
        self._lock = threading.Lock()  # sync routes run in a thread pool
        problems = self._configuration_problems()
        if problems and (self.enabled or self._port is not None or self._username or self._hash):
            # Half a configuration is a mistake, also with the checks off: fail at start-up, not at the demo.
            raise ValueError("authentication is misconfigured: " + "; ".join(problems))
        self.configured = not problems

    def _configuration_problems(self) -> list[str]:
        problems = []
        if self._port is None:
            problems.append("JWT_SECRET is not set")
        if not self._username:
            problems.append("ADMIN_USERNAME is not set")
        if not self._hash:
            problems.append("ADMIN_PASSWORD_HASH is not set")
        elif self._port is not None and not self._port.is_password_hash(self._hash):
            problems.append("ADMIN_PASSWORD_HASH is not an Argon2id hash (make one with tools/hash_password.py)")
        return problems

    def login(self, username: str, password: str) -> tuple[str, datetime]:
        """A token for the admin and its expiry time."""
        if not self.configured or self._port is None or not self._username or not self._hash:
            raise LoginUnavailable
        now = self._clock().replace(microsecond=0)  # whole seconds, like "exp" in the token
        with self._lock:
            while self._failures and self._failures[0] <= now - FAILURE_WINDOW:
                self._failures.popleft()
            if len(self._failures) >= MAX_FAILURES:
                wait = (self._failures[0] + FAILURE_WINDOW - now).total_seconds()
                _log.warning("admin login blocked: %d failed logins in the last minute", len(self._failures))
                raise TooManyAttempts(max(1, math.ceil(wait)))
            # Counted as a failure until it succeeds, so parallel attempts cannot get past the limit.
            self._failures.append(now)
        # Always check the password, also for an unknown username, so both take the same time.
        password_ok = self._port.password_matches(self._hash, password)
        username_ok = hmac.compare_digest(username.encode(), self._username.encode())
        if not (password_ok and username_ok):
            _log.warning("failed admin login")  # never the username: people type their password there by mistake
            raise LoginRefused
        with self._lock:
            if now in self._failures:  # pruned already if the check took longer than the window
                self._failures.remove(now)
        expires_at = now + self._ttl
        return self._port.issue(self._username, (ADMIN_ROLE,), now, expires_at), expires_at

    def authorize_admin(self, token: str | None) -> None:
        """Raise ``NotAuthorized`` unless the token is a valid admin token. Everyone passes while checks are off."""
        if not self.enabled:
            return
        if not token or self._port is None:
            raise NotAuthorized
        try:
            claims = self._port.verify(token)
        except InvalidToken as exc:
            raise NotAuthorized from exc
        if ADMIN_ROLE not in claims.roles:
            raise NotAuthorized
