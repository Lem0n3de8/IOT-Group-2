"""Saved preference sets (#105, US24): private to the account, checked like a ranking request."""

import os

import pytest
from fastapi.testclient import TestClient
from test_users import AUTH, USER_PASSWORD, bearer, make_user, token

from app.config import Settings
from app.main import create_app
from app.services.preference_service import MAX_SETS

URL = os.environ.get("TEST_DATABASE_URL")
SETS = "/api/v1/preferences"
FULL = {
    "name": "Quiet study",
    "isDefault": True,
    "facilities": [{"type": "videoprojector", "minQuantity": 2}],
    "minSeats": 10,
    "accessible": True,
    "slotMinutes": 90,
    "comparisons": [{"criterionA": "temperature", "criterionB": "humidity", "value": 3.0}],
    "profiles": [{"criterion": "temperature", "a": None, "b": None, "c": 21.5, "d": 24.0}],
}


@pytest.fixture(
    params=["memory", pytest.param("postgres", marks=pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set"))]
)
def client(request):
    if request.param == "postgres":
        from app.repositories.postgres import Database

        assert URL.rstrip("/").rsplit("/", 1)[-1].endswith("_test")
        db = Database(URL)
        with db.connect() as conn:
            conn.execute("DROP SCHEMA public CASCADE")
            conn.execute("CREATE SCHEMA public")
        db.close()
    url = URL if request.param == "postgres" else None
    return TestClient(create_app(Settings(simulator=True, auth_enabled=True, database_url=url, **AUTH)))


@pytest.fixture
def alice(client):
    make_user(client, "Alice")
    return bearer(token(client, "alice", USER_PASSWORD))


@pytest.fixture
def bob(client):
    make_user(client, "bob")
    return bearer(token(client, "bob", USER_PASSWORD))


def save(client, who, **values):
    r = client.post(SETS, json=values, headers=who)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_set_comes_back_as_it_was_saved(client, alice):
    saved = save(client, alice, **FULL)
    assert saved == {**FULL, "id": saved["id"]}
    assert client.get(SETS, headers=alice).json() == [saved]


def test_only_a_name_is_needed(client, alice):
    saved = save(client, alice, name="  Any room ")
    assert saved["name"] == "Any room" and saved["slotMinutes"] == 60
    assert saved["minSeats"] is None and saved["profiles"] == [] and not saved["isDefault"]


def test_another_account_sees_nothing_and_gets_404(client, alice, bob):
    mine = f"{SETS}/{save(client, alice, **FULL)['id']}"
    assert client.get(SETS, headers=bob).json() == []
    assert client.put(mine, json={"name": "x"}, headers=bob).status_code == 404
    assert client.delete(mine, headers=bob).status_code == 404
    admin = bearer(token(client))
    assert client.delete(mine, headers=admin).status_code == 404  # private to the account, also for the admin
    assert client.get(SETS, headers=alice).json()[0]["name"] == "Quiet study"


def test_two_accounts_may_use_the_same_name(client, alice, bob):
    save(client, alice, **FULL)
    save(client, bob, **FULL)


def test_a_set_is_replaced_and_deleted(client, alice):
    mine = f"{SETS}/{save(client, alice, **FULL)['id']}"
    changed = client.put(mine, json={"name": "quiet STUDY", "minSeats": 4}, headers=alice)
    assert changed.status_code == 200 and changed.json()["profiles"] == [] and changed.json()["minSeats"] == 4
    assert client.get(SETS, headers=alice).json() == [changed.json()]
    assert client.delete(mine, headers=alice).status_code == 204
    assert client.delete(mine, headers=alice).status_code == 404
    assert client.put(mine, json={"name": "x"}, headers=alice).status_code == 404


def test_only_one_set_is_the_default(client, alice, bob):
    first = save(client, alice, name="A", isDefault=True)
    other = save(client, bob, name="A", isDefault=True)
    second = save(client, alice, name="B", isDefault=True)
    assert [s["isDefault"] for s in client.get(SETS, headers=alice).json()] == [False, True]
    client.put(f"{SETS}/{first['id']}", json={"name": "A", "isDefault": True}, headers=alice)
    assert [s["isDefault"] for s in client.get(SETS, headers=alice).json()] == [True, False]
    assert client.get(SETS, headers=bob).json() == [other]
    assert second["id"] != first["id"]


def test_a_name_is_used_once_without_case(client, alice):
    save(client, alice, name="Lecture")
    other = save(client, alice, name="Study")
    r = client.post(SETS, json={"name": "lecture"}, headers=alice)
    assert (r.status_code, r.json()["code"]) == (409, "name_taken")
    r = client.put(f"{SETS}/{other['id']}", json={"name": "LECTURE"}, headers=alice)
    assert (r.status_code, r.json()["code"]) == (409, "name_taken")


def test_the_number_of_sets_is_limited(client, alice):
    for i in range(MAX_SETS):
        save(client, alice, name=f"Set {i}")
    r = client.post(SETS, json={"name": "one more"}, headers=alice)
    assert (r.status_code, r.json()["code"]) == (409, "limit_reached")


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": "  "},
        {"name": "x" * 61},
        {"minSeats": 0},
        {"slotMinutes": 5},
        {"facilities": [{"type": "", "minQuantity": 1}]},
        {"facilities": [{"type": "computers", "minQuantity": 0}]},
        {"comparisons": [{"criterionA": "temperature", "criterionB": "humidity", "value": 12}]},
        {"comparisons": [{"criterionA": "temperature", "criterionB": "temperature", "value": 3}]},
        {"comparisons": [{"criterionA": "temperature", "criterionB": "nonsense", "value": 3}]},
        {"profiles": [{"criterion": "pressure", "a": 1}]},  # measured, but not a criterion
        {"profiles": [{"criterion": "temperature", "a": 24, "b": 20, "c": 21, "d": 22}]},
        {"profiles": [{"criterion": "temperature", "c": 21, "d": 22}, {"criterion": "temperature", "c": 20, "d": 22}]},
    ],
)
def test_a_set_the_ranking_would_refuse_is_refused(client, alice, wrong):
    r = client.post(SETS, json={"name": "ok", **wrong}, headers=alice)
    assert (r.status_code, r.json()["code"]) == (400, "invalid_parameter"), r.text
    assert client.get(SETS, headers=alice).json() == []


def test_nan_is_refused(client, alice):
    body = '{"name":"x","profiles":[{"criterion":"temperature","c":NaN,"d":22}]}'
    r = client.post(SETS, content=body, headers={**alice, "Content-Type": "application/json"})
    assert r.status_code == 400


def test_sets_need_a_login_also_while_the_ui_is_open():
    client = TestClient(create_app(Settings(simulator=True, auth_enabled=True, user_login_required=False, **AUTH)))
    assert client.get("/api/v1/rooms").status_code == 200
    assert client.get(SETS).status_code == 401
    assert client.post(SETS, json={"name": "x"}).status_code == 401


def test_deleting_an_account_deletes_its_sets(client, alice):
    save(client, alice, **FULL)
    admin = bearer(token(client))
    assert client.delete("/api/v1/users/ALICE", headers=admin).status_code == 204
    assert client.get(SETS, headers=alice).status_code == 401  # the old token stores nothing any more
    make_user(client, "alice")
    assert client.get(SETS, headers=bearer(token(client, "alice", USER_PASSWORD))).json() == []


def test_the_admin_of_the_environment_has_sets_too(client):
    admin = bearer(token(client))
    save(client, admin, **FULL)
    assert len(client.get(SETS, headers=admin).json()) == 1


def test_the_simulator_works_without_a_login():
    client = TestClient(create_app(Settings(simulator=True)))
    save(client, {}, **FULL)
    assert len(client.get(SETS).json()) == 1
