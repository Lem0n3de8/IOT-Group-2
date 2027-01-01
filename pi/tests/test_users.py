"""Accounts of the closed UI (decision D24, issue #98): creation, login, roles, deletion."""

import contextlib
from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from app.adapters.jwt_auth import JwtArgon2Auth
from app.config import Settings
from app.main import create_app
from app.repositories.memory import MemoryUserRepository
from app.services.auth_service import (
    MAX_FAILURES,
    AccountExists,
    AccountNotFound,
    AuthService,
    Forbidden,
    InvalidAccount,
    LoginRefused,
    TooManyAttempts,
)

SECRET = "test-only-secret-" + "0" * 32  # throwaway value for these tests
ADMIN_PASSWORD = "correct horse battery staple"
USER_PASSWORD = "a long enough password"
HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(ADMIN_PASSWORD)  # cheap: tests only
AUTH = {"admin_username": "admin", "admin_password_hash": HASH, "jwt_secret": SECRET}


@pytest.fixture
def client():
    return TestClient(create_app(Settings(simulator=True, auth_enabled=True, **AUTH)))


def token(client, username="admin", password=ADMIN_PASSWORD):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def make_user(client, name="alice", password=USER_PASSWORD, role="user"):
    admin = bearer(token(client))
    return client.post("/api/v1/users", json={"username": name, "password": password, "role": role}, headers=admin)


def test_an_admin_creates_a_user_who_can_read_but_not_administer(client):
    r = make_user(client)
    assert r.status_code == 201
    assert r.json()["username"] == "alice" and r.json()["role"] == "user"
    assert "password" not in r.text and "hash" not in r.text.lower()
    user = bearer(token(client, "alice", USER_PASSWORD))
    assert client.get("/api/v1/rooms", headers=user).status_code == 200
    assert client.get("/api/v1/ranking", headers=user).status_code == 200
    assert client.get("/api/v1/sensors/status", headers=user).status_code == 403  # admin-only (D21)
    assert client.get("/api/v1/users", headers=user).status_code == 403


def test_the_user_token_carries_the_user_role(client):
    make_user(client)
    claims = JwtArgon2Auth(SECRET).verify(token(client, "alice", USER_PASSWORD))
    assert claims.subject == "alice" and claims.roles == ("user",)


def test_a_second_admin_can_use_the_history_routes(client):
    assert make_user(client, "bob", role="admin").status_code == 201
    assert client.get("/api/v1/sensors/status", headers=bearer(token(client, "bob", USER_PASSWORD))).status_code == 200


def test_user_names_ignore_case_but_keep_theirs(client):
    make_user(client, "Alice")
    assert make_user(client, "alice").status_code == 409
    assert token(client, "ALICE", USER_PASSWORD)


def test_the_environment_admin_name_is_taken(client):
    assert make_user(client, "Admin").status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"username": "ab", "password": USER_PASSWORD},
        {"username": "has space", "password": USER_PASSWORD},
        {"username": "alice", "password": "short"},
        {"username": "alice", "password": USER_PASSWORD, "role": "root"},
    ],
)
def test_invalid_accounts_are_400(client, body):
    r = client.post("/api/v1/users", json=body, headers=bearer(token(client)))
    assert r.status_code == 400, r.text


def test_users_are_listed_without_secrets(client):
    make_user(client, "alice")
    make_user(client, "carol")
    r = client.get("/api/v1/users", headers=bearer(token(client)))
    assert [u["username"] for u in r.json()] == ["alice", "carol"]
    assert all(set(u) == {"username", "role", "createdAt"} for u in r.json())


def test_account_routes_are_closed_without_an_admin_token(client):
    body = {"username": "alice", "password": USER_PASSWORD}
    assert client.post("/api/v1/users", json=body).status_code == 401
    assert client.get("/api/v1/users").status_code == 401
    assert client.delete("/api/v1/users/alice").status_code == 401


def test_deleting_an_account_stops_new_logins(client):
    make_user(client)
    admin = bearer(token(client))
    assert client.delete("/api/v1/users/alice", headers=admin).status_code == 204
    assert client.delete("/api/v1/users/alice", headers=admin).status_code == 404
    assert client.post("/api/v1/auth/login", json={"username": "alice", "password": USER_PASSWORD}).status_code == 401


def test_unknown_user_and_wrong_password_look_the_same(client):
    make_user(client)
    wrong = client.post("/api/v1/auth/login", json={"username": "alice", "password": "nope"})
    unknown = client.post("/api/v1/auth/login", json={"username": "nobody", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()


def test_one_user_cannot_lock_out_the_others(client):
    make_user(client, "alice")
    make_user(client, "carol")
    for _ in range(MAX_FAILURES):
        client.post("/api/v1/auth/login", json={"username": "alice", "password": "nope"})
    blocked = client.post("/api/v1/auth/login", json={"username": "alice", "password": USER_PASSWORD})
    assert blocked.status_code == 429
    assert token(client, "carol", USER_PASSWORD)  # another account is not affected
    assert token(client)  # nor the administrator


def test_a_token_without_a_known_role_is_not_a_user_token():
    auth = AuthService(JwtArgon2Auth(SECRET), Settings(auth_enabled=True, **AUTH), MemoryUserRepository())
    other = JwtArgon2Auth(SECRET).issue("x", ("client",), datetime.now(UTC), datetime.now(UTC) + timedelta(hours=1))
    with pytest.raises(Forbidden):
        auth.authorize_user(other)


def test_service_rules():
    auth = AuthService(JwtArgon2Auth(SECRET), Settings(auth_enabled=True, **AUTH), MemoryUserRepository())
    user = auth.create_user("dave", USER_PASSWORD)
    assert user.password_hash.startswith("$argon2id$") and USER_PASSWORD not in repr(user)
    with pytest.raises(AccountExists):
        auth.create_user("DAVE", USER_PASSWORD)
    with pytest.raises(InvalidAccount):
        auth.create_user("erin", "short")
    with pytest.raises(AccountNotFound):
        auth.delete_user("nobody")
    with pytest.raises(LoginRefused):
        auth.login("dave", "wrong")
    done = auth.login("dave", USER_PASSWORD)
    assert done.expires_at > datetime.now(UTC) and done.role == "user"
    with pytest.raises(TooManyAttempts):
        for _ in range(MAX_FAILURES + 1):
            with contextlib.suppress(LoginRefused):
                auth.login("dave", "wrong")


NEW_PASSWORD = "another long password"


def change(client, headers, current=USER_PASSWORD, new=NEW_PASSWORD):
    body = {"currentPassword": current, "newPassword": new}
    return client.post("/api/v1/auth/password", json=body, headers=headers)


def test_a_user_changes_the_first_password(client):
    make_user(client)
    assert change(client, bearer(token(client, "alice", USER_PASSWORD))).status_code == 204
    old = client.post("/api/v1/auth/login", json={"username": "alice", "password": USER_PASSWORD})
    assert old.status_code == 401
    assert token(client, "alice", NEW_PASSWORD)


def test_a_refused_password_change_keeps_the_old_password(client):
    make_user(client)
    user = bearer(token(client, "alice", USER_PASSWORD))
    assert change(client, {}).status_code == 401
    assert change(client, user, new="short").json()["code"] == "invalid_account"
    wrong = change(client, user, current="not my password")
    assert wrong.status_code == 403 and wrong.json()["code"] == "wrong_password"
    assert token(client, "alice", USER_PASSWORD)


def test_guessing_the_current_password_is_limited_like_a_login(client):
    make_user(client)
    user = bearer(token(client, "alice", USER_PASSWORD))
    for _ in range(MAX_FAILURES):
        assert change(client, user, current="not my password").status_code == 403
    assert change(client, user).status_code == 429


def test_the_environment_admin_and_deleted_accounts_cannot_change_a_password(client):
    admin = bearer(token(client))
    assert change(client, admin, current=ADMIN_PASSWORD).json()["code"] == "fixed_account"
    make_user(client)
    user = bearer(token(client, "alice", USER_PASSWORD))
    client.delete("/api/v1/users/alice", headers=admin)
    assert change(client, user).status_code == 401


def test_memory_repository_contract():
    repo = MemoryUserRepository()
    now = datetime.now(UTC)
    from app.domain.models import User

    assert repo.add(User("Zed", "h", "user", now)) and repo.add(User("amy", "h", "admin", now))
    assert not repo.add(User("ZED", "h", "user", now))
    assert [u.username for u in repo.users()] == ["amy", "Zed"]
    assert repo.get("zed").username == "Zed" and repo.get("nobody") is None
    assert repo.set_password("ZED", "h2") and repo.get("Zed") == User("Zed", "h2", "user", now)
    assert not repo.set_password("nobody", "h2")
    assert repo.remove("ZED") and not repo.remove("zed")
