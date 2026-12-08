"""The committed pi/openapi.yaml is the contract: the app must expose its paths, methods and parameters."""

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from openapi_schema_validator import OAS30Validator

from app.config import Settings
from app.main import create_app

CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "openapi.yaml").read_text())
METHODS = {"get", "post", "put", "patch", "delete"}


def _param_names(spec, operation, path_item):
    out = set()
    for p in list(path_item.get("parameters", [])) + list(operation.get("parameters", [])):
        if "$ref" in p:  # resolve '#/components/parameters/X'
            p = spec["components"]["parameters"][p["$ref"].rsplit("/", 1)[1]]
        out.add((p["in"], p["name"]))
    return out


def operations(spec):
    return {
        (m.upper(), path): _param_names(spec, op, item)
        for path, item in spec["paths"].items()
        for m, op in item.items()
        if m in METHODS
    }


def test_app_routes_match_the_contract():
    actual = operations(create_app(Settings()).openapi())
    expected = operations(CONTRACT)
    assert set(actual) == set(expected), (
        f"missing: {sorted(set(expected) - set(actual))}, extra: {sorted(set(actual) - set(expected))}"
    )


def test_app_parameters_match_the_contract():
    actual = operations(create_app(Settings()).openapi())
    expected = operations(CONTRACT)
    diffs = {k: (sorted(expected[k]), sorted(actual[k])) for k in expected if expected[k] != actual[k]}
    assert not diffs, f"parameter mismatch (contract, app): {diffs}"


def test_the_contract_is_valid_openapi():
    from openapi_spec_validator import validate

    validate(CONTRACT)


@pytest.mark.parametrize(
    ("url", "schema"),
    [
        ("/api/v1/ranking", "Ranking"),
        ("/api/v1/ranking?facility=telescope", "Ranking"),
        ("/health", None),
    ],
)
def test_real_answers_match_the_documented_schema(url, schema):
    client = TestClient(create_app(Settings(simulator=True)))
    body = client.get(url).json()
    documented = (
        {"$ref": f"#/components/schemas/{schema}"}
        if schema
        else CONTRACT["paths"]["/health"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    )
    OAS30Validator({**documented, "components": CONTRACT["components"]}).validate(body)
