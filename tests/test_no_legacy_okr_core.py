"""Legacy package tree and in-scope name references must be gone (Issue #8833)."""

from __future__ import annotations

import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SELF = Path(__file__).resolve()

_LEGACY_PATHS = [
    ".github/workflows/test.yml",
    "src/okr_core/__init__.py",
    "src/okr_core/__main__.py",
    "src/okr_core/_paths.py",
    "src/okr_core/api.py",
    "src/okr_core/cli.py",
    "src/okr_core/importer.py",
    "src/okr_core/models.py",
    "src/okr_core/scoring.py",
    "tests/test_api.py",
    "tests/test_importer.py",
    "tests/test_integration.py",
    "tests/test_models.py",
    "tests/test_scoring.py",
]

_LEGACY_REFERENCE = re.compile(r"okr[_-]core", re.IGNORECASE)

_SCAN_ROOTS = (
    _REPO_ROOT / "src",
    _REPO_ROOT / "tests",
)
_SCAN_FILES = (
    _REPO_ROOT / "pyproject.toml",
)


def _reference_hits_in_text(rel: str, text: str) -> list[str]:
    hits: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if _LEGACY_REFERENCE.search(line):
            hits.append(f"{rel}:{lineno}")
    return hits


def test_legacy_package_and_references_are_absent() -> None:
    missing: list[str] = []
    for rel in _LEGACY_PATHS:
        if (_REPO_ROOT / rel).exists():
            missing.append(rel)
    assert not missing, "Legacy paths still exist:\n" + "\n".join(missing)

    violations: list[str] = []
    github_root = _REPO_ROOT / ".github"
    if github_root.is_dir():
        for path in sorted(github_root.rglob("*")):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            rel = path.relative_to(_REPO_ROOT).as_posix()
            violations.extend(_reference_hits_in_text(rel, text))

    for root in _SCAN_ROOTS:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.resolve() == _SELF:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            rel = path.relative_to(_REPO_ROOT).as_posix()
            violations.extend(_reference_hits_in_text(rel, text))

    for path in _SCAN_FILES:
        if not path.is_file():
            continue
        rel = path.relative_to(_REPO_ROOT).as_posix()
        violations.extend(_reference_hits_in_text(rel, path.read_text(encoding="utf-8")))

    assert not violations, "Legacy name references found:\n" + "\n".join(violations[:80])