"""Dependency rules of docs/architecture.md section 3.3, checked on the imports (coupling)."""

import ast
from pathlib import Path

APP = Path(__file__).parents[1] / "app"
# package -> app packages it may import (stdlib and third-party are checked separately)
ALLOWED = {
    "domain": set(),
    "scoring": {"domain"},
    "ports": {"domain"},
    "adapters": {"domain", "ports"},
    "repositories": {"domain"},
    "services": {"domain", "scoring", "ports", "repositories", "config"},
    "api": {"services", "domain"},
}
THIRD_PARTY = {
    "domain": set(),
    "scoring": {"numpy"},
    "ports": set(),
    "adapters": {"paho", "jwt", "argon2"},
    "repositories": {"psycopg"},
    "services": set(),
    "api": {"fastapi", "pydantic", "starlette"},
}


def imports(path: Path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module


def test_layers_respect_the_dependency_direction():
    problems = []
    for package, allowed in ALLOWED.items():
        for file in (APP / package).glob("*.py"):
            for mod in imports(file):
                top = mod.split(".")
                if top[0] == "app":
                    target = top[1] if len(top) > 1 else ""
                    if target not in allowed and target != package:
                        problems.append(f"{file.name}: {package} must not import app.{target}")
                elif top[0] not in THIRD_PARTY[package] and top[0] not in __import__("sys").stdlib_module_names:
                    problems.append(f"{file.name}: {package} must not import {top[0]}")
    assert not problems, "\n".join(problems)
