"""Callout conversation state (Issue #8841)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from marginalia.callout import Target, complete, register, resolve

_TZ = UTC
_T0 = datetime(2026, 12, 6, 12, 0, tzinfo=_TZ)


def test_resolve_returns_target_before_expiry(tmp_path: Path) -> None:
    """Registered callout resolves before expiry (Issue #8841 AC 1)."""
    state = tmp_path / "state"
    note = tmp_path / "note.md"
    note.write_text("# Note\n", encoding="utf-8")
    target = Target(note_path=note, heading="Callout")
    register(state, "a:1", target, _T0 + timedelta(hours=1))

    got = resolve(state, "a:1", _T0)

    assert got == target


def test_resolve_unknown_conversation_is_none(tmp_path: Path) -> None:
    """Unknown conversation id yields no target (Issue #8841 AC 2)."""
    state = tmp_path / "state"
    assert resolve(state, "a:2", _T0) is None


def test_resolve_after_expiry_is_none(tmp_path: Path) -> None:
    """Expired registration does not resolve (Issue #8841 AC 3)."""
    state = tmp_path / "state"
    note = tmp_path / "note.md"
    note.write_text("# Note\n", encoding="utf-8")
    register(state, "a:1", Target(note_path=note, heading="Callout"), _T0 + timedelta(hours=1))

    assert resolve(state, "a:1", _T0 + timedelta(hours=1)) is None


def test_resolve_after_complete_is_none(tmp_path: Path) -> None:
    """Complete removes the registration (Issue #8841 AC 4)."""
    state = tmp_path / "state"
    note = tmp_path / "note.md"
    note.write_text("# Note\n", encoding="utf-8")
    register(state, "a:1", Target(note_path=note, heading="Callout"), _T0 + timedelta(hours=1))
    complete(state, "a:1")

    assert resolve(state, "a:1", _T0) is None