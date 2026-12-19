import os
from datetime import date, timedelta

os.environ.setdefault("COMM_CD_JWT_SECRET", "test-secret-for-pytest-only-0123456789")
os.environ.setdefault("COMM_CD_SEED_TZ", "Europe/Luxembourg")

import pytest
from fastapi.testclient import TestClient

from common import config
from common.auth import ROLE_CALENDAR_EDITOR, ROLE_FACILITY_ADMIN, issue_token
from calendar_service.app import create_app as create_calendar_app
from calendar_service.seed import seed_calendars
from calendar_service.store import CalendarStore
from facilities_service.app import create_app as create_facilities_app
from facilities_service.seed import load_facilities_file
from facilities_service.store import FacilitiesStore

ROOMS = ["Room_1", "Room_2", "Room_3", "Room_4", "Room_5"]
SEED_DAY = date(2024, 10, 30)   # a Wednesday inside the sensor window


@pytest.fixture
def fac_store():
    store = FacilitiesStore(":memory:")
    store.seed(load_facilities_file(config.FACILITIES_FILE))
    return store


@pytest.fixture
def fac_app(fac_store):
    return create_facilities_app(fac_store, max_age=900)


@pytest.fixture
def fac_client(fac_app):
    return TestClient(fac_app)


@pytest.fixture
def cal_store():
    store = CalendarStore(":memory:")
    seed_calendars(store, ROOMS)          # sensor window + 14 days from real today
    return store


@pytest.fixture
def cal_app(cal_store):
    return create_calendar_app(cal_store)


@pytest.fixture
def cal_client(cal_app):
    return TestClient(cal_app)


@pytest.fixture
def admin_headers():
    return {"Authorization": f"Bearer {issue_token('admin', [ROLE_FACILITY_ADMIN])}"}


@pytest.fixture
def editor_headers():
    return {"Authorization": f"Bearer {issue_token('editor', [ROLE_CALENDAR_EDITOR])}"}
