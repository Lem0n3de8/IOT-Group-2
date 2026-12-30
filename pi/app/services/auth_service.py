"""Login, accounts and token checks (decisions D21 and D24, docs/components/frontend-admin/security.md)."""

from __future__ import annotations

import hmac
import logging
import math
import re
import threading
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.config import Settings
from app.domain.models import User
from app.ports.auth import AuthPort, InvalidToken
from app.repositories.base import UserRepository

_log = logging.getLogger(__name__)

ADMIN_ROLE = "admin"
USER_ROLE = "user"
ROLES = (USER_ROLE, ADMIN_ROLE)
MAX_FAILURES = 5  # failed logins allowed per window and username (not per IP: behind Caddy every
FAILURE_WINDOW = timedelta(minutes=1)  # request comes from the same address)
MAX_FAILURES_ALL = 100  # and in total, so guessing many usernames cannot keep the Argon2 checks busy
MAX_TRACKED_NAMES = 1000
MIN_PASSWORD_CHARS = 12  # same rule as tools/hash_password.py
USERNAME = re.compile(r"[A-Za-z0-9._@-]{3,64}")


class LoginUnavailable(Exception):
    """No admin account is configured and authentication is off (simulator mode)."""


class LoginRefused(Exception):
    """Wrong username or password. Deliberately does not say which."""


class TooManyAttempts(Exception):
    def __init__(self, retry_after_s: int) -> None:
        super().__init__(f"too many failed logins, retry in {retry_after_s} s")
        self.retry_after_s = retry_after_s


class NotAuthorized(Exception):
    """Missing or invalid token, or a token without the needed role."""


class InvalidAccount(Exception):
    """The username, password or role of a new account breaks the rules. The message says which."""


class AccountExists(Exception):
    """The username is taken (also by the administrator of the environment)."""


class AccountNotFound(Exception):
    pass


class AuthService:
    def __init__(
        self,
        port: AuthPort | None,
        settings: Settings,
        users: UserRepository | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.enabled = settings.auth_enabled
        self._user_login_required = settings.user_login_required
        self._port = port
        self._users = users
        self._username = settings.admin_username
        self._hash = settings.admin_password_hash
        self._ttl = timedelta(seconds=settings.token_ttl_s)
        self._clock = clock
        self._failures: dict[str, deque[datetime]] = {}
        self._lock = threading.Lock()  # sync routes run in a thread pool
        problems = self._configuration_problems()
        if problems and (self.enabled or self._port is not None or self._username or self._hash):
            # Half a configuration is a mistake, also with the checks off: fail at start-up, not at the demo.
            raise ValueError("authentication is misconfigured: " + "; ".join(problems))
        self.configured = not problems
        # Checked for names that have no account, so unknown and known names take the same time.
        self._dummy_hash = self._port.hash_password("not-a-password") if self.configured and self._port else None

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

    def _is_env_admin(self, username: str) -> bool:
        return bool(self._username) and hmac.compare_digest(username.lower().encode(), self._username.lower().encode())

    def _prune(self, now: datetime) -> int:
        """Forget old failures; the number still counted overall."""
        total = 0
        for name in list(self._failures):
            window = self._failures[name]
            while window and window[0] <= now - FAILURE_WINDOW:
                window.popleft()
            if not window:
                del self._failures[name]
            else:
                total += len(window)
        return total

    def login(self, username: str, password: str) -> tuple[str, datetime]:
        """A token and its expiry time for the administrator of the environment or a stored account."""
        if not self.configured or self._port is None or not self._username or not self._hash:
            raise LoginUnavailable
        now = self._clock().replace(microsecond=0)  # whole seconds, like "exp" in the token
        key = username.lower()[:64]
        with self._lock:
            total = self._prune(now)
            window = self._failures.get(key)
            if (window is not None and len(window) >= MAX_FAILURES) or total >= MAX_FAILURES_ALL:
                oldest = window[0] if window else min(w[0] for w in self._failures.values())
                wait = (oldest + FAILURE_WINDOW - now).total_seconds()
                _log.warning("login blocked: too many failed logins in the last minute")
                raise TooManyAttempts(max(1, math.ceil(wait)))
            if window is None:
                if len(self._failures) >= MAX_TRACKED_NAMES:  # bounded memory, whatever names an attacker tries
                    self._failures.pop(next(iter(self._failures)))
                window = self._failures[key] = deque()
            # Counted as a failure until it succeeds, so parallel attempts cannot get past the limit.
            window.append(now)
        # Always check a password, also for an unknown username, so every answer takes the same time.
        stored = None if self._is_env_admin(username) or self._users is None else self._users.get(username)
        if self._is_env_admin(username):
            subject, role, password_hash = self._username, ADMIN_ROLE, self._hash
        elif stored is not None:
            subject, role, password_hash = stored.username, stored.role, stored.password_hash
        else:
            subject, role, password_hash = "", "", self._dummy_hash or self._hash
        password_ok = self._port.password_matches(password_hash, password)
        if not (password_ok and role):
            _log.warning("failed login")  # never the username: people type their password there by mistake
            raise LoginRefused
        with self._lock:
            window = self._failures.get(key)
            if window and now in window:  # pruned already if the check took longer than the window
                window.remove(now)
        expires_at = now + self._ttl
        return self._port.issue(subject, (role,), now, expires_at), expires_at

    def _claims_roles(self, token: str | None) -> tuple[str, ...]:
        if not token or self._port is None:
            raise NotAuthorized
        try:
            return self._port.verify(token).roles
        except InvalidToken as exc:
            raise NotAuthorized from exc

    def authorize_admin(self, token: str | None) -> None:
        """Raise ``NotAuthorized`` unless the token is a valid admin token. Everyone passes while checks are off."""
        if not self.enabled:
            return
        if ADMIN_ROLE not in self._claims_roles(token):
            raise NotAuthorized

    def authorize_user(self, token: str | None) -> None:
        """Raise ``NotAuthorized`` unless the token belongs to a user or an admin (decision D24)."""
        if not self.enabled or not self._user_login_required:
            return
        if not set(self._claims_roles(token)) & set(ROLES):
            raise NotAuthorized

    # Account management, called by the admin routes only.

    def create_user(self, username: str, password: str, role: str = USER_ROLE) -> User:
        if self._users is None or self._port is None or not self.configured:
            raise LoginUnavailable
        if not USERNAME.fullmatch(username):
            raise InvalidAccount("username must be 3 to 64 letters, digits or . _ @ -")
        if role not in ROLES:
            raise InvalidAccount("role must be user or admin")
        if len(password) < MIN_PASSWORD_CHARS:
            raise InvalidAccount(f"password must have at least {MIN_PASSWORD_CHARS} characters")
        if self._is_env_admin(username):
            raise AccountExists
        user = User(username, self._port.hash_password(password), role, self._clock())
        if not self._users.add(user):
            raise AccountExists
        _log.info("account created with role %s", role)  # not the name: it may be a person's name
        return user

    def list_users(self) -> list[User]:
        return self._users.users() if self._users else []

    def delete_user(self, username: str) -> None:
        if self._users is None or not self._users.remove(username):
            raise AccountNotFound
        _log.info("account deleted")
