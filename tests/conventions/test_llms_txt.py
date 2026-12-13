"""Convention: llms.txt Public API names match marginalia.__all__ (#9914)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

import marginalia

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PUBLIC_API_HEADING = "## Public API"
_NEXT_SECTION = re.compile(r"^## ")
_PUBLIC_API_ITEM = re.compile(r"^- `([^`]+)`")


def public_api_mismatch(text: str, public_names: Iterable[str]) -> tuple[list[str], list[str]]:
    """Return ``(missing, extra)`` names of the Public API list in *text*."""
    listed = _public_api_names(text)
    expected = set(public_names)
    found = set(listed)
    missing = sorted(expected - found)
    extra = sorted(found - expected)
    return missing, extra


def _public_api_names(text: str) -> list[str]:
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == _PUBLIC_API_HEADING)
    except StopIteration:
        return []
    names: list[str] = []
    for line in lines[start + 1 :]:
        if _NEXT_SECTION.match(line):
            break
        match = _PUBLIC_API_ITEM.match(line)
        if match:
            names.append(match.group(1))
    return names


def test_public_api_list_matches_all() -> None:
    llms = (_REPO_ROOT / "llms.txt").read_text(encoding="utf-8")
    missing, extra = public_api_mismatch(llms, marginalia.__all__)
    assert missing == [], f"missing from llms.txt Public API: {missing!r}"
    assert extra == [], f"extra in llms.txt Public API: {extra!r}"


def test_missing_and_extra_names_are_reported() -> None:
    sample = """\
# doc

## Public API

Uses `inline` and `MarginaliaError` in prose.

- `kept` — still public
- `stale` — removed from the package

## CLI

- `ghostwrite` — not part of Public API list
"""
    missing, extra = public_api_mismatch(sample, ["kept", "added"])
    assert missing == ["added"]
    assert extra == ["stale"]