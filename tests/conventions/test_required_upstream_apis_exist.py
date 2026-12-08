"""Every mltgnt name imported from ``src/marginalia`` must exist upstream (Issue #9147)."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src" / "marginalia"


def _is_mltgnt(module: str | None) -> bool:
    return module is not None and (module == "mltgnt" or module.startswith("mltgnt."))


def _resolve_from(module: str, name: str) -> object:
    mod = importlib.import_module(module)
    if hasattr(mod, name):
        return getattr(mod, name)
    return importlib.import_module(f"{module}.{name}")


def find_missing_upstream_names(src_root: Path) -> list[str]:
    """Return ``<rel>:<line>: <reference>`` for mltgnt imports that do not resolve."""
    violations: list[str] = []
    for path in sorted(src_root.rglob("*.py")):
        rel = path.relative_to(src_root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and _is_mltgnt(node.module):
                assert node.module is not None
                for alias in node.names:
                    try:
                        _resolve_from(node.module, alias.name)
                    except (ImportError, AttributeError):
                        violations.append(f"{rel}:{node.lineno}: from {node.module} import {alias.name}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if not _is_mltgnt(alias.name):
                        continue
                    try:
                        importlib.import_module(alias.name)
                    except ImportError:
                        violations.append(f"{rel}:{node.lineno}: import {alias.name}")
    return violations


def test_upstream_names_resolve() -> None:
    assert find_missing_upstream_names(SRC_ROOT) == []


def test_missing_upstream_name_is_reported(tmp_path: Path) -> None:
    (tmp_path / "mod.py").write_text(
        "from mltgnt.persona import no_such_name_for_test\n",
        encoding="utf-8",
    )
    assert find_missing_upstream_names(tmp_path) == [
        "mod.py:1: from mltgnt.persona import no_such_name_for_test",
    ]