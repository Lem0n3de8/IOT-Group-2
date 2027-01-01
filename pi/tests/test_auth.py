"""Admin login and token checks (decision D21, issue #45, docs/components/frontend-admin/security.md)."""

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
import yaml
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from app.adapters.jwt_auth import AUDIENCE, ISSUER, JwtArgon2Auth
from app.config import Settings
from app.main import create_app
from app.services.auth_service import (
    MAX_FAILURES,
    AuthService,
    LoginRefused,
    LoginUnavailable,
    NotAuthorized,
    TooManyAttempts,
)

SECRET = "test-only-secret-" + "0" * 32  # throwaway value for these tests, used nowhere else
PASSWORD = "correct horse battery staple"
HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)  # cheap parameters: tests only
AUTH = {"admin_username": "admin", "admin_password_hash": HASH, "jwt_secret": SECRET}

CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "openapi.yaml").read_text())
NOW = datetime.now(UTC)
HISTORY = ("/api/v1/rooms/Room_1/readings", "/api/v1/rooms/Room_1/gaps")  # always needs a login
PERSONAL = ("/api/v1/preferences", "/api/v1/bookings")  # so do routes about the caller
WINDOW = {"from": (NOW - timedelta(hours=1)).isoformat(), "to": NOW.isoformat()}


def routes_for(roles):
    """The GET operations of the contract whose ``x-roles`` are exactly ``roles``, with a room filled in."""
    return [
        (method.upper(), path.replace("{roomId}", "Room_1"))
        for path, item in CONTRACT["paths"].items()
        for method, op in item.items()
        if isinstance(op, dict)
        and method == "get"
        and op.get("x-roles") == roles
        and any("bearerAuth" in s for s in op.get("security", []))
    ]


def protected_routes():
    """Admin-only reads (decision D21)."""
    return routes_for(["admin"])


def user_routes():
    """Reads for every logged-in person (decision D24)."""
    return routes_for(["user", "admin"])


def call(client, method, url, token=None, header=None):
    headers = {"Authorization": header or f"Bearer {token}"} if (token or header) else {}
    window = WINDOW if "events" in url or url.endswith(("readings", "gaps", "history")) else None
    return client.request(method, url, params=window, headers=headers)


@pytest.fixture
def client():
    return TestClient(create_app(Settings(simulator=True, auth_enabled=True, **AUTH)))


def login(client, username="admin", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def token_with(**changes):
    """A token signed with the right secret, with some claims changed or removed (value None)."""
    claims = {
        "sub": "admin",
        "roles": ["admin"],
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(hours=1)).timestamp()),
        "iss": ISSUER,
        "aud": AUDIENCE,
        **changes,
    }
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, SECRET, algorithm="HS256")


def test_the_contract_keeps_the_sensor_status_and_the_account_list_for_admins():
    assert {path for _, path in protected_routes()} == {
        "/api/v1/users",
        "/api/v1/sensors/status",
        "/api/v1/alerts/history",
    }


# --- API: the checks of issue #45 ---


@pytest.mark.parametrize(("method", "url"), protected_routes())
def test_admin_routes_answer_401_without_a_token(client, method, url):
    r = call(client, method, url)
    assert r.status_code == 401
    assert r.json() == {"code": "unauthorized", "message": "missing or invalid token"}
    assert r.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(("method", "url"), protected_routes())
def test_admin_routes_answer_200_with_a_valid_token(client, method, url):
    token = login(client).json()["token"]
    assert call(client, method, url, token).status_code == 200


expired = token_with(iat=int((NOW - timedelta(hours=2)).timestamp()), exp=int((NOW - timedelta(minutes=5)).timestamp()))
BAD_TOKENS = {
    "expired": expired,
    "wrong signature": jwt.encode(jwt.decode(token_with(), options={"verify_signature": False}), "x" * 32),
    "algorithm none": jwt.encode(jwt.decode(token_with(), options={"verify_signature": False}), None, algorithm="none"),
    "other audience": token_with(aud="comm-cd"),
    "other issuer": token_with(iss="comm-cd"),
    "roles not a list": token_with(roles="admin"),
    "no expiry": token_with(exp=None),
    "not a JWT": "not-a-token",
}


@pytest.mark.parametrize("token", BAD_TOKENS.values(), ids=BAD_TOKENS.keys())
def test_every_bad_token_gets_the_same_401(client, token):
    for method, url in protected_routes() + user_routes():
        r = call(client, method, url, token)
        assert r.status_code == 401 and r.json()["code"] == "unauthorized"


def test_a_valid_token_with_the_wrong_role_is_403(client):
    """Not 401: the UIs end the session on 401, although logging in again would not help."""
    cases = [("user", protected_routes()), ("client", protected_routes() + user_routes())]
    for role, routes in cases:
        for method, url in routes:
            r = call(client, method, url, token_with(roles=[role]))
            assert r.status_code == 403 and r.json()["code"] == "forbidden", (role, url)
            assert "WWW-Authenticate" not in r.headers


@pytest.mark.parametrize(("method", "url"), user_routes())
def test_user_routes_answer_401_without_a_token(client, method, url):
    r = call(client, method, url)
    assert r.status_code == 401 and r.json()["code"] == "unauthorized"


@pytest.mark.parametrize("role", ["user", "admin"])
@pytest.mark.parametrize(("method", "url"), user_routes())
def test_user_routes_answer_200_for_both_roles(client, method, url, role):
    assert call(client, method, url, token_with(roles=[role])).status_code == 200


def test_the_contract_lists_the_user_routes():
    assert {path for _, path in user_routes()} == {
        "/api/v1/rooms",
        *HISTORY,
        "/api/v1/rooms/Room_1/readings/latest",
        "/api/v1/rooms/Room_1/facilities",
        "/api/v1/rooms/Room_1/events",
        "/api/v1/ranking",
        "/api/v1/criteria",
        "/api/v1/alerts",
        *PERSONAL,
    }


def test_a_token_within_the_leeway_still_works(client):
    almost = token_with(exp=int((NOW - timedelta(seconds=5)).timestamp()))
    assert call(client, "GET", "/api/v1/sensors/status", almost).status_code == 200


def test_a_non_bearer_header_is_401(client):
    assert call(client, "GET", "/api/v1/sensors/status", header="Basic YWRtaW46eA==").status_code == 401


def test_only_health_and_the_documentation_need_no_token(client):
    for url in ("/health", "/openapi.json", "/docs"):
        assert client.get(url).status_code == 200, url


def test_user_routes_are_open_while_the_user_login_is_not_required():
    relaxed = TestClient(create_app(Settings(simulator=True, auth_enabled=True, user_login_required=False, **AUTH)))
    for method, url in user_routes():
        assert call(relaxed, method, url).status_code == (401 if url in HISTORY + PERSONAL else 200), url
    for method, url in protected_routes():
        assert call(relaxed, method, url).status_code == 401, url  # admin routes stay closed


def test_routes_are_open_while_checks_are_off():
    open_client = TestClient(create_app(Settings(simulator=True, auth_enabled=False, **AUTH)))
    for method, url in protected_routes() + user_routes():
        assert call(open_client, method, url).status_code == 200


# --- API: login ---


def test_login_returns_a_one_hour_admin_token(client):
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    expires = datetime.fromisoformat(body["expiresAt"])
    assert timedelta(minutes=59) < expires - datetime.now(UTC) <= timedelta(hours=1)
    claims = JwtArgon2Auth(SECRET).verify(body["token"])
    assert claims.subject == "admin" and claims.roles == ("admin",) and body["role"] == "admin"


def test_wrong_password_and_unknown_user_get_the_same_answer(client):
    wrong_password, unknown_user = login(client, password="nope"), login(client, username="root")
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert (
        wrong_password.json()
        == unknown_user.json()
        == {"code": "login_failed", "message": "wrong username or password"}
    )
    assert "WWW-Authenticate" not in wrong_password.headers  # a failed login is not a missing token


def test_the_sixth_failure_in_a_minute_is_429_even_with_the_right_password(client):
    for _ in range(MAX_FAILURES):
        assert login(client, password="nope").status_code == 401
    r = login(client)
    assert r.status_code == 429 and r.json()["code"] == "too_many_attempts"
    assert 1 <= int(r.headers["Retry-After"]) <= 60


def test_an_invalid_login_body_is_400(client):
    assert client.post("/api/v1/auth/login", json={"username": "admin"}).status_code == 400
    assert login(client, password="x" * 2000).status_code == 400


def test_the_password_is_never_in_an_answer_or_the_settings(client):
    assert PASSWORD not in login(client, password=PASSWORD + "!").text
    shown = repr(Settings(**AUTH))
    assert SECRET not in shown and HASH not in shown


# --- Start-up: a real set-up cannot be left open or half configured ---


@pytest.mark.parametrize(
    ("settings", "problem"),
    [
        ({"auth_enabled": True}, "JWT_SECRET is not set"),
        ({**AUTH, "auth_enabled": True, "jwt_secret": None}, "JWT_SECRET is not set"),
        ({**AUTH, "auth_enabled": True, "admin_username": None}, "ADMIN_USERNAME is not set"),
        ({**AUTH, "auth_enabled": True, "admin_password_hash": None}, "ADMIN_PASSWORD_HASH is not set"),
        ({**AUTH, "admin_password_hash": PASSWORD}, "not an Argon2id hash"),  # the password pasted by mistake
        ({**AUTH, "admin_username": None}, "ADMIN_USERNAME is not set"),  # half a set-up, even with checks off
        ({"jwt_secret": SECRET}, "ADMIN_USERNAME is not set"),  # only the secret, checks off
    ],
)
def test_service_refuses_to_start_with_an_incomplete_configuration(settings, problem):
    with pytest.raises(ValueError, match=problem):
        create_app(Settings(simulator=True, **settings))


def test_service_refuses_a_short_secret():
    with pytest.raises(ValueError, match="at least 32 bytes"):
        create_app(Settings(simulator=True, **{**AUTH, "jwt_secret": "short"}))


@pytest.mark.parametrize(
    ("env", "enabled"),
    [
        ({"PI_SIMULATOR": "1"}, False),
        ({}, True),
        ({"PI_SIMULATOR": "1", "AUTH_ENABLED": "1"}, True),
        ({"AUTH_ENABLED": "0"}, False),
    ],
)
def test_checks_are_on_unless_in_simulator_mode(monkeypatch, env, enabled):
    for name in ("PI_SIMULATOR", "AUTH_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert Settings.from_env().auth_enabled is enabled


def test_an_unclear_auth_enabled_value_is_refused(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    with pytest.raises(ValueError, match="AUTH_ENABLED"):
        Settings.from_env()


# --- Service: the rate limit over time ---


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


def service(clock):
    return AuthService(JwtArgon2Auth(SECRET), Settings(auth_enabled=True, **AUTH), clock=clock)


def test_failures_expire_after_one_minute():
    clock = Clock()
    clock.now = NOW - timedelta(minutes=1)  # ends at real time: PyJWT checks "iat" against its own clock
    auth = service(clock)
    for _ in range(MAX_FAILURES):
        with pytest.raises(LoginRefused):
            auth.login("admin", "nope")
    clock.now += timedelta(seconds=30)
    with pytest.raises(TooManyAttempts) as blocked:
        auth.login("admin", PASSWORD)
    assert blocked.value.retry_after_s == 30
    clock.now += timedelta(seconds=30)
    token = auth.login("admin", PASSWORD).token
    auth.authorize_admin(token)


def test_a_token_from_the_service_expires_after_its_lifetime():
    clock = Clock()
    clock.now = NOW - timedelta(hours=2)  # issued two hours ago, so expired by now (real time)
    token = service(clock).login("admin", PASSWORD).token
    with pytest.raises(NotAuthorized):
        service(Clock()).authorize_admin(token)


def test_login_is_unavailable_without_any_configuration():
    with pytest.raises(LoginUnavailable):
        AuthService(None, Settings()).login("admin", PASSWORD)


def test_swagger_protects_the_same_routes_as_the_contract():
    spec = create_app(Settings()).openapi()
    assert spec["components"]["securitySchemes"]["bearerAuth"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
    }
    in_app = {(m.upper(), p) for p, item in spec["paths"].items() for m, op in item.items() if op.get("security")}
    in_contract = {
        (m.upper(), p)
        for p, item in CONTRACT["paths"].items()
        for m, op in item.items()
        if isinstance(op, dict) and op.get("security")
    }
    assert in_app == in_contract


def test_parallel_wrong_logins_cannot_get_past_the_limit():
    """Attempts that are still being checked count already: ten at once, only five reach the password check."""

    release, checking = threading.Event(), []

    class SlowPort(JwtArgon2Auth):
        def password_matches(self, password_hash, password):
            checking.append(password)
            release.wait(5)
            return False

    auth = AuthService(SlowPort(SECRET), Settings(auth_enabled=True, **AUTH))
    results = []

    def attempt():
        try:
            auth.login("admin", "nope")
        except (LoginRefused, TooManyAttempts) as exc:
            results.append(type(exc))

    threads = [threading.Thread(target=attempt) for _ in range(10)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + 2
    while len(results) < 10 - MAX_FAILURES and time.monotonic() < deadline:  # the blocked ones return at once
        time.sleep(0.01)
    release.set()
    for thread in threads:
        thread.join()
    assert len(checking) == MAX_FAILURES
    assert results.count(LoginRefused) == MAX_FAILURES and results.count(TooManyAttempts) == 10 - MAX_FAILURES


def test_expires_at_is_the_expiry_in_the_token(client):
    body = login(client).json()
    claims = JwtArgon2Auth(SECRET).verify(body["token"])
    assert datetime.fromisoformat(body["expiresAt"]) == claims.expires_at
