import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.criteria_file import CriteriaFile
from app.config import Settings
from app.domain.criteria import CriteriaError, Criterion, validate
from app.domain.models import Profile, Quantity
from app.main import create_app
from app.services.criteria_service import CriteriaService

REPO = Path(__file__).resolve().parents[2]
GOOD = {
    "version": 1,
    "criteria": [
        {
            "name": "temperature",
            "unit": "°C",
            "profile": {"a": 18, "b": 19, "c": 21, "d": 23},
            "source": "EN 16798-1 (example)",
            "basis": "regulation",
        },
        {
            "name": "sound",
            "unit": "% (relative loudness)",
            "profile": {"c": 35, "d": 55},
            "source": "WHO (example)",
            "basis": "regulation",
        },
    ],
}


def write(tmp_path, data, name="criteria.json"):
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def mutated(**changes):
    first = {**GOOD["criteria"][0], **changes}
    return {**GOOD, "criteria": [first, GOOD["criteria"][1]]}


def test_the_delivered_file_in_the_repository_is_valid():
    criteria = CriteriaFile(REPO / "ml" / "criteria.json").load()
    assert {c.name for c in criteria} >= {Quantity.TEMPERATURE, Quantity.SOUND, Quantity.LIGHT}


def test_the_delivered_file_matches_its_json_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((REPO / "ml" / "criteria.schema.json").read_text())
    jsonschema.validate(json.loads((REPO / "ml" / "criteria.json").read_text()), schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(mutated(basis="guess"), schema)


def test_a_valid_file_loads(tmp_path):
    temp, sound = CriteriaFile(write(tmp_path, GOOD)).load()
    assert temp.profile == Profile(18, 19, 21, 23) and sound.profile == Profile(None, None, 35, 55)


@pytest.mark.parametrize(
    "data,message",
    [
        (mutated(unit="°F"), "unit"),
        (mutated(source="  "), "source"),
        (mutated(basis="guess"), "basis"),
        (mutated(profile={"a": 20, "b": 19, "c": 21, "d": 23}), "a <= b <= c <= d"),
        (mutated(profile={}), "no values"),
        (mutated(profile={"a": 1, "z": 2}), "profile may only"),
        (mutated(name="radon"), "invalid criterion"),
        ({"version": 2, "criteria": GOOD["criteria"]}, "version"),
        ({"version": 1, "criteria": []}, "no criteria"),
        ({"version": 1, "criteria": [GOOD["criteria"][0], GOOD["criteria"][0]]}, "twice"),
        ({"criteria": GOOD["criteria"]}, "version"),
        ([], "object"),
        ("{not json", "valid JSON"),
    ],
)
def test_an_invalid_file_is_refused_with_a_reason(tmp_path, data, message):
    with pytest.raises(CriteriaError, match=message):
        CriteriaFile(write(tmp_path, data)).load()


def test_a_missing_file_is_a_clear_error(tmp_path):
    with pytest.raises(CriteriaError, match="cannot read"):
        CriteriaFile(tmp_path / "nope.json").load()


def test_validate_rejects_a_unit_that_does_not_match():
    with pytest.raises(CriteriaError):
        validate([Criterion(Quantity.CO2, "%", Profile(c=1000), "s", "regulation")])


def test_the_service_refuses_to_start_without_valid_criteria(tmp_path):
    with pytest.raises(CriteriaError):
        CriteriaService(CriteriaFile(write(tmp_path, "{broken")))


def test_a_changed_file_is_reloaded_and_a_broken_one_is_refused(tmp_path, caplog):
    path = write(tmp_path, GOOD)
    service = CriteriaService(CriteriaFile(path))
    assert service.reload_if_changed() is False  # nothing changed

    changed = mutated(profile={"a": 17, "b": 18, "c": 22, "d": 24})
    path.write_text(json.dumps(changed))
    assert service.reload_if_changed() is True
    assert service.criteria()[0].profile.a == 17

    path.write_text("{broken")
    with caplog.at_level(logging.ERROR):
        assert service.reload_if_changed() is False  # refused ...
    assert service.criteria()[0].profile.a == 17  # ... the previous criteria stay in use
    assert "keeping the previous criteria" in caplog.text
    assert service.reload_if_changed() is False and caplog.text.count("keeping the previous") == 1  # no log spam


def test_the_api_lists_criteria_with_their_sources():
    """Checks the shape, never Daniel's numbers: editing ml/criteria.json must not require editing Pi tests."""
    client = TestClient(create_app(Settings()))
    body = client.get("/api/v1/criteria").json()
    delivered = json.loads((REPO / "ml" / "criteria.json").read_text(encoding="utf-8"))["criteria"]
    assert [c["name"] for c in body] == [c["name"] for c in delivered]
    for served, source in zip(body, delivered, strict=True):
        assert set(served) == {"name", "unit", "profile", "source", "basis"} and served["source"]
        assert {k: v for k, v in served["profile"].items() if v is not None} == source["profile"]


def test_the_app_does_not_start_with_an_invalid_criteria_file(tmp_path):
    with pytest.raises(CriteriaError):
        create_app(Settings(criteria_file=write(tmp_path, "{broken")))
