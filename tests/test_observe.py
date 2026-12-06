"""Observe check/ack over note content (Issue #8839)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from marginalia.observe import Change, ack, check, digest

_WRITABLE = ("Review", "Observations")
_SETTLE = timedelta(minutes=5)
_TZ = UTC


def _touch(note: Path, when: datetime) -> None:
    ts = when.timestamp()
    Path(note).touch()
    import os

    os.utime(note, (ts, ts))


def test_check_waits_for_settle(tmp_path: Path) -> None:
    """mtime settle gate before reporting added lines (Issue #8839 AC 1)."""
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    note = tmp_path / "note.md"
    base = datetime(2026, 1, 1, 12, 0, tzinfo=_TZ)
    note.write_text("Line one.\n", encoding="utf-8")
    _touch(note, base)
    first = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=base + _SETTLE)
    assert first is not None
    assert ack(note, state_dir, first.digest, writable=_WRITABLE)

    note.write_text("Line one.\nLine two.\n", encoding="utf-8")
    edit_at = base + timedelta(minutes=10)
    _touch(note, edit_at)

    too_early = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=edit_at + timedelta(minutes=4))
    assert too_early is None

    ready = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=edit_at + _SETTLE)
    assert ready == Change(digest=ready.digest if ready else "", added="Line two.")


def test_check_ignores_writable_only_change(tmp_path: Path) -> None:
    """Writable section edits do not change the human-content digest (Issue #8839 AC 2)."""
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    note = tmp_path / "note.md"
    now = datetime(2026, 1, 2, 9, 0, tzinfo=_TZ)
    note.write_text("Body.\n\n## Observations\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    first = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert first is not None
    assert ack(note, state_dir, first.digest, writable=_WRITABLE)

    note.write_text("Body.\n\n## Observations\nChanged persona text.\n", encoding="utf-8")
    _touch(note, now)
    assert check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now + _SETTLE) is None


def test_digest_hashes_level_three_writable_spec_only() -> None:
    """Level-3 writable specs exclude only that section from digest (Issue #8898 AC 6)."""
    first = "## Day\nhuman\n### Observations\none\n"
    second = "## Day\nhuman\n### Observations\ntwo\n"
    assert digest(first, ["### Observations"]) == digest(second, ["### Observations"])


def test_ack_rejects_stale_digest(tmp_path: Path) -> None:
    """ack is a no-op when the note changed before ack (Issue #8839 AC 3)."""
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    note = tmp_path / "note.md"
    now = datetime(2026, 1, 3, 8, 0, tzinfo=_TZ)
    note.write_text("Original.\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    change = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None

    note.write_text("Edited before ack.\n", encoding="utf-8")
    assert ack(note, state_dir, change.digest, writable=_WRITABLE) is False
    assert not any(state_dir.glob("*.json"))