"""Behaviour that exists only with a real database: migrations, durability, failure. Skipped without TEST_DATABASE_URL."""

import os
from datetime import UTC, datetime

import psycopg
import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

T0 = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


@pytest.fixture
def db():
    from app.repositories.postgres import Database

    assert URL.rstrip("/").rsplit("/", 1)[-1].endswith("_test")
    database = Database(URL)
    with database.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    yield database
    database.close()


def test_migrations_apply_once_and_are_idempotent(db):
    from app.repositories.migrate import migrate

    assert migrate(db) == [
        "001_init.sql",
        "002_one_open_gap_per_sensor.sql",
        "003_hourly_readings.sql",
        "004_app_user.sql",
        "005_alert.sql",
        "006_preference_set.sql",
        "007_booking.sql",
    ]
    assert migrate(db) == []


def test_an_edited_applied_migration_is_refused(db, tmp_path):
    from app.repositories.migrate import MigrationError, migrate

    (tmp_path / "001_x.sql").write_text("CREATE TABLE x (a int);")
    migrate(db, tmp_path)
    (tmp_path / "001_x.sql").write_text("CREATE TABLE x (a int, b int);")
    with pytest.raises(MigrationError):
        migrate(db, tmp_path)


def test_a_failing_migration_leaves_nothing_behind(db, tmp_path):
    from app.repositories.migrate import migrate

    (tmp_path / "001_bad.sql").write_text("CREATE TABLE y (a int); SELECT nonsense_function();")
    with pytest.raises(psycopg.errors.UndefinedFunction):
        migrate(db, tmp_path)
    with db.connect() as conn:
        assert conn.execute("SELECT to_regclass('y')").fetchone()[0] is None


def test_a_committed_reading_is_visible_from_a_new_connection(db):
    from app.domain.models import Quantity, Reading, Room
    from app.repositories.migrate import migrate
    from app.repositories.postgres import Database, PostgresReadingRepository, PostgresRoomRepository

    migrate(db)
    PostgresRoomRepository(db).replace_rooms([Room("room-a", "A", 10)], {})
    PostgresReadingRepository(db).add(Reading("room-a", Quantity.CO2, T0, 650.0))
    other = PostgresReadingRepository(Database(URL))  # a fresh object and connection: the data is committed
    assert other.latest("room-a")[Quantity.CO2].value == 650.0


def test_a_reading_for_an_unknown_room_is_refused_by_the_database(db):
    import psycopg

    from app.domain.models import Quantity, Reading
    from app.repositories.migrate import migrate
    from app.repositories.postgres import PostgresReadingRepository

    migrate(db)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        PostgresReadingRepository(db).add(Reading("ghost", Quantity.CO2, T0, 650.0))


def test_unreachable_database_is_reported_by_ping():
    from app.repositories.postgres import Database

    assert Database("postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=1").ping() is False


def test_the_api_runs_on_postgres_end_to_end(db):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    client = TestClient(create_app(Settings(simulator=True, database_url=URL)))
    assert client.get("/health").json()["status"] == "ok"
    assert {r["id"] for r in client.get("/api/v1/rooms").json()} == {"Room_1", "Room_2", "Room_3"}
    latest = client.get("/api/v1/rooms/Room_1/readings/latest").json()
    assert any(x["quantity"] == "temperature" for x in latest)


def test_user_accounts_are_stored_once_per_name_without_case(db):
    from app.domain.models import User
    from app.repositories.migrate import migrate
    from app.repositories.postgres import PostgresUserRepository

    migrate(db)
    repo = PostgresUserRepository(db)
    assert repo.add(User("Alice", "hash", "user", T0))
    assert not repo.add(User("alice", "other", "admin", T0))
    assert repo.get("ALICE") == User("Alice", "hash", "user", T0)
    assert [u.username for u in repo.users()] == ["Alice"]
    assert repo.set_password("alice", "new") and repo.get("Alice").password_hash == "new"
    assert not repo.set_password("nobody", "new")
    assert repo.remove("alice") and not repo.remove("alice")


def backend(conn):
    return conn.execute("SELECT pg_backend_pid()").fetchone()[0]


def test_a_connection_is_used_again(db):
    with db.connect() as conn:
        first = backend(conn)
    with db.connect() as conn:
        assert backend(conn) == first


def test_two_users_at_once_never_share_a_connection(db):
    with db.connect() as one, db.connect() as two:
        assert backend(one) != backend(two)


def test_an_error_rolls_back_and_the_connection_stays_usable(db):
    with db.connect() as conn:
        conn.execute("CREATE TABLE t (a int PRIMARY KEY)")
    with pytest.raises(psycopg.errors.UniqueViolation), db.connect() as conn:
        conn.execute("INSERT INTO t VALUES (1)")
        conn.execute("INSERT INTO t VALUES (1)")
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM t").fetchone()[0] == 0


def test_a_dropped_connection_is_replaced(db):
    """The database container restarts while the service keeps running (NFR2)."""
    with db.connect() as conn:
        old = backend(conn)
    with psycopg.connect(URL) as other:
        other.execute("SELECT pg_terminate_backend(%s)", (old,))
    with db.connect() as conn:
        assert backend(conn) != old


def test_only_a_few_idle_connections_are_kept(db):
    from contextlib import ExitStack

    with ExitStack() as stack:
        for _ in range(db.MAX_IDLE + 3):
            stack.enter_context(db.connect())
    assert len(db._idle) == db.MAX_IDLE
