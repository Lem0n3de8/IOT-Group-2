from __future__ import annotations

import json
from pathlib import Path

from app.domain.criteria import CriteriaError, Criterion, validate
from app.domain.models import Profile, Quantity


class CriteriaFile:
    """Reads ``criteria.json`` (format: ``ml/criteria.schema.json``). Pure parsing; all rules live in the domain."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def fingerprint(self) -> str:
        try:
            stat = self._path.stat()
        except OSError:
            return "missing"
        return f"{stat.st_mtime_ns}:{stat.st_size}"

    def load(self) -> list[Criterion]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise CriteriaError(f"cannot read {self._path}: {exc.strerror}") from exc
        except json.JSONDecodeError as exc:
            raise CriteriaError(f"{self._path.name} is not valid JSON: {exc.msg} (line {exc.lineno})") from exc
        if not isinstance(data, dict) or not isinstance(data.get("criteria"), list):
            raise CriteriaError("expected an object with a 'criteria' list")
        if data.get("version") != 1:
            raise CriteriaError(f"unsupported version {data.get('version')!r}, expected 1")
        return validate([self._parse(item) for item in data["criteria"]])

    @staticmethod
    def _parse(item: object) -> Criterion:
        if not isinstance(item, dict):
            raise CriteriaError("each criterion must be an object")
        try:
            name = Quantity(item["name"])
            profile = item["profile"]
            if not isinstance(profile, dict) or not set(profile) <= {"a", "b", "c", "d"}:
                raise CriteriaError(f"criterion {item['name']!r}: profile may only have a, b, c, d")
            numbers = {k: (None if v is None else float(v)) for k, v in profile.items()}
            return Criterion(name, str(item["unit"]), Profile(**numbers), str(item["source"]), str(item["basis"]))
        except KeyError as exc:
            raise CriteriaError(f"criterion is missing {exc.args[0]!r}") from exc
        except (ValueError, TypeError) as exc:
            if isinstance(exc, CriteriaError):
                raise
            raise CriteriaError(f"invalid criterion {item.get('name')!r}: {exc}") from exc
