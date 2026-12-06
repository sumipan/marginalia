"""Top CHANGELOG release heading tracks pyproject version (Issue #8900)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_VERSION_HEADING_RE = re.compile(r"^## \[([\d.]+)\]", re.MULTILINE)


def _project_version() -> str:
    pyproject = _REPO_ROOT / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _top_changelog_version() -> str:
    changelog = _REPO_ROOT / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8")
    match = _VERSION_HEADING_RE.search(text)
    assert match is not None, "CHANGELOG.md must contain at least one ## [x.y.z] heading"
    return match.group(1)


def test_top_changelog_entry_matches_project_version() -> None:
    assert _top_changelog_version() == _project_version()