"""The AI layer only reads. Nothing outside ``app/ai`` may import it."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# The only other places that may name it: they plug in the route, the table and the weekly run.
WIRING = {
    "backend/app/api/v1/router.py",
    "backend/app/models/__init__.py",
    "scheduler/scripts/review_picks.py",
}


def _imports_ai(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            modules = [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            continue
        if any(m == "app.ai" or m.startswith("app.ai.") for m in modules):
            return True
    return False


def test_nothing_else_imports_the_ai_layer():
    offenders = []
    for folder in ("backend/app", "scheduler/scripts", "alpha/app"):
        for path in (ROOT / folder).rglob("*.py"):
            name = path.relative_to(ROOT).as_posix()
            if not name.startswith("backend/app/ai/") and name not in WIRING and _imports_ai(path):
                offenders.append(name)
    assert offenders == []


def test_wiring_is_still_in_place():
    assert all(_imports_ai(ROOT / name) for name in WIRING)
