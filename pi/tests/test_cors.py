from fastapi.testclient import TestClient

from app.config import DEV_ORIGINS, Settings
from app.main import create_app

ORIGIN = "http://localhost:5173"
PREFLIGHT = {
    "Origin": ORIGIN,
    "Access-Control-Request-Method": "GET",
    "Access-Control-Request-Headers": "authorization",
}


def preflight(settings, origin=ORIGIN):
    client = TestClient(create_app(settings))
    return client.options("/api/v1/rooms", headers={**PREFLIGHT, "Origin": origin})


def test_a_listed_origin_may_call_the_api():
    r = preflight(Settings(cors_origins=(ORIGIN,)))
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in r.headers  # tokens go in a header, not cookies


def test_an_unlisted_origin_is_not_allowed():
    r = preflight(Settings(cors_origins=(ORIGIN,)), origin="https://evil.example")
    assert "access-control-allow-origin" not in r.headers


def test_by_default_no_browser_origin_is_allowed():
    assert "access-control-allow-origin" not in preflight(Settings()).headers


def test_never_a_wildcard():
    r = preflight(Settings(cors_origins=(ORIGIN,)), origin="http://localhost:9999")
    assert r.headers.get("access-control-allow-origin") != "*"


def test_the_actual_response_carries_the_header_too():
    client = TestClient(create_app(Settings(cors_origins=(ORIGIN,))))
    assert client.get("/health", headers={"Origin": ORIGIN}).headers["access-control-allow-origin"] == ORIGIN


def test_demo_mode_allows_the_usual_dev_servers_and_production_nothing(monkeypatch):
    for key in ("CORS_ORIGINS", "PI_SIMULATOR"):
        monkeypatch.delenv(key, raising=False)
    assert Settings.from_env().cors_origins == ()
    monkeypatch.setenv("PI_SIMULATOR", "1")
    assert Settings.from_env().cors_origins == DEV_ORIGINS and ORIGIN in DEV_ORIGINS
    monkeypatch.setenv("CORS_ORIGINS", "https://rooms.example, https://admin.example")
    assert Settings.from_env().cors_origins == ("https://rooms.example", "https://admin.example")
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert Settings.from_env().cors_origins == ()  # an explicit empty list switches it off, even in demo mode


def test_health_reports_the_broker_connection():
    off = TestClient(create_app(Settings()))
    assert off.get("/health").json()["mqtt"] is None
    configured = TestClient(create_app(Settings(mqtt_host="127.0.0.1", mqtt_port=1)))  # nothing listens, never started
    body = configured.get("/health").json()
    assert body["mqtt"] == "disconnected" and body["status"] == "degraded"
