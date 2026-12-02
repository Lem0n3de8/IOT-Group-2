"""The committed pi/openapi.yaml is the contract: the app must expose exactly its paths and methods."""
from pathlib import Path

import yaml

from app.config import Settings
from app.main import create_app

CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "openapi.yaml").read_text())
METHODS = {"get", "post", "put", "patch", "delete"}


def pairs(spec):
    return {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops if m in METHODS}


def test_app_routes_match_the_contract():
    actual = pairs(create_app(Settings(simulator=False)).openapi())
    expected = pairs(CONTRACT)
    assert actual == expected, f"missing: {sorted(expected - actual)}, extra: {sorted(actual - expected)}"
