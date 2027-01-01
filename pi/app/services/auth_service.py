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
from typing import NamedTuple

from app.config import Settings
from app.domain.models import User
from app.ports.auth import AuthPort, InvalidToken, TokenClaims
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
    """Missing or invalid token: the person has to log in (again)."""


class Forbidden(Exception):
    """A valid token whose role may not do this. Logging in again would not help."""


class WrongPassword(Exception):
    """The current password given for a password change is wrong."""


class FixedAccount(Exception):
    """The administrator of the environment: its password is changed on the Pi, not through the API."""


class InvalidAccount(Exception):
    """The username, password or role of a new account breaks the rules. The message says which."""


class AccountExists(Exception):
    """The username is taken (also by the administrator of the environment)."""


class AccountNotFound(Exception):
    pass


class Identity(NamedTuple):
    account: str  # lower-case username: the owner of what this person stores
    is_admin: bool


DEMO = Identity("demo", True)  # the only person while the checks are off (simulator)


class Login(NamedTuple):
    token: str
    expires_at: datetime
    role: str


class AuthService:
    def __init__(
        self,
        port: AuthPort | None,
        settings: Settings,
        users: UserRepository | None = None,
        on_delete: Callable[[str], None] = lambda account: None,  # remove what belongs to a deleted account
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.enabled = settings.auth_enabled
        self._user_login_required = settings.user_login_required
        self._port = port
        self._users = users
        self._on_delete = on_delete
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

    def login(self, username: str, password: str) -> Login:
        """A token for the administrator of the environment or a stored account."""
        subject, role, now = self._check_password(username, password)
        expires_at = now + self._ttl
        return Login(self._port.issue(subject, (role,), now, expires_at), expires_at, role)

    def _check_password(self, username: str, password: str) -> tuple[str, str, datetime]:
        """Name, role and time of the check. Every wrong password counts towards the limit, wherever it is asked."""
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
        return subject, role, now

    def _claims(self, token: str | None) -> TokenClaims:
        if not token or self._port is None:
            raise NotAuthorized
        try:
            return self._port.verify(token)
        except InvalidToken as exc:
            raise NotAuthorized from exc

    def authorize_admin(self, token: str | None) -> None:
        """Pass only a valid admin token (``NotAuthorized``, ``Forbidden``). Everyone passes while checks are off."""
        if self.enabled and ADMIN_ROLE not in self._claims(token).roles:
            raise Forbidden

    def authorize_user(self, token: str | None) -> None:
        """Pass only a valid token of a user or an admin (decision D24), unless the user login is switched off."""
        if self._user_login_required:
            self.authorize_login(token)

    def authorize_login(self, token: str | None) -> None:
        """Like ``authorize_user``, but also while ``USER_LOGIN_REQUIRED=0``: for data no page shows without login."""
        if self.enabled and not set(self._claims(token).roles) & set(ROLES):
            raise Forbidden

    def identify(self, token: str | None) -> Identity:
        """Who is asking, for routes that store something for a person. A deleted account is refused at once."""
        if not self.enabled:
            return DEMO
        claims = self._claims(token)
        if not set(claims.roles) & set(ROLES):
            raise Forbidden
        if not self._is_env_admin(claims.subject) and (self._users is None or self._users.get(claims.subject) is None):
            raise NotAuthorized
        return Identity(claims.subject.lower(), ADMIN_ROLE in claims.roles)

    # Account management, called by the admin routes only.

    def create_user(self, username: str, password: str, role: str = USER_ROLE) -> User:
        if self._users is None or self._port is None or not self.configured:
            raise LoginUnavailable
        if not USERNAME.fullmatch(username):
            raise InvalidAccount("username must be 3 to 64 letters, digits or . _ @ -")
        if role not in ROLES:
            raise InvalidAccount("role must be user or admin")
        self._check_new_password(password)
        if self._is_env_admin(username):
            raise AccountExists
        user = User(username, self._port.hash_password(password), role, self._clock())
        if not self._users.add(user):
            raise AccountExists
        _log.info("account created with role %s", role)  # not the name: it may be a person's name
        return user

    @staticmethod
    def _check_new_password(password: str) -> None:
        if len(password) < MIN_PASSWORD_CHARS:
            raise InvalidAccount(f"password must have at least {MIN_PASSWORD_CHARS} characters")

    def change_password(self, token: str | None, current: str, new: str) -> None:
        """A person changes their own password. Tokens already issued stay valid until they expire (D21)."""
        if self._users is None or self._port is None or not self.configured:
            raise LoginUnavailable
        username = self._claims(token).subject
        if self._is_env_admin(username):
            raise FixedAccount
        if self._users.get(username) is None:  # deleted after the login
            raise NotAuthorized
        self._check_new_password(new)
        try:
            self._check_password(username, current)
        except LoginRefused as exc:
            raise WrongPassword from exc
        if not self._users.set_password(username, self._port.hash_password(new)):
            raise NotAuthorized
        _log.info("password changed")

    def list_users(self) -> list[User]:
        return self._users.users() if self._users else []

    def delete_user(self, username: str) -> None:
        if self._users is None or not self._users.remove(username):
            raise AccountNotFound
        self._on_delete(username.lower())  # after the account: from now on ``identify`` refuses its tokens
        _log.info("account deleted")
