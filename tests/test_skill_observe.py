"""Observe skill apply script (Issue #8839)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from marginalia.observe import ack, check, digest

REPO_ROOT = Path(__file__).resolve().parent.parent
_WRITABLE = ("Reviews", "Observations")
_SETTLE = timedelta(minutes=5)
_TZ = UTC


def _run_apply(input_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "observe", str(input_path)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )


def _declaration_path(
    tmp_path: Path,
    *,
    note_path: Path,
    body: str,
    digest_hex: str,
    state_dir: Path,
    context: dict[str, object] | None = None,
) -> Path:
    ctx = {
        "note_path": str(note_path.resolve()),
        "review_heading": "Reviews",
        "observe_heading": "Observations",
        "observe_state_dir": str(state_dir),
        "persona_name": "reader",
    }
    if context is not None:
        ctx.update(context)
    data = {
        "name": "MARGINALIA_OBSERVE",
        "payload": {"version": 1, "digest": digest_hex, "body": body},
        "context": ctx,
    }
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _touch(note: Path, when: datetime) -> None:
    import os

    os.utime(note, (when.timestamp(), when.timestamp()))


def _seed_seen(note: Path, state_dir: Path, *, now: datetime) -> str:
    state_dir.mkdir(parents=True, exist_ok=True)
    _touch(note, now - _SETTLE)
    change = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None
    assert ack(note, state_dir, change.digest, writable=_WRITABLE)
    return change.digest


def test_observe_appends_under_parent_when_digest_matches(tmp_path: Path) -> None:
    """Observe writes nested observations when digest still matches (Issue #8898 AC 12)."""
    state_dir = tmp_path / "observe" / "reader"
    note = tmp_path / "note.md"
    now = datetime(2026, 2, 3, 10, 0, tzinfo=_TZ)
    note.write_text("## Day\nBody.\n", encoding="utf-8")
    _seed_seen(note, state_dir, now=now - timedelta(hours=1))
    note.write_text("## Day\nBody.\nMore.\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    writable = ("Reviews", "### Observations")
    change = check(note, state_dir, writable=writable, settle=_SETTLE, now=now)
    assert change is not None

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Saw the addition.",
        digest_hex=change.digest,
        state_dir=state_dir,
        context={
            "observe_heading": "### Observations",
            "observe_parent": "## Day",
        },
    )
    before = note.read_bytes()
    day_end = before.index(b"More.\n") + len(b"More.\n")
    result = _run_apply(input_path)
    assert result.returncode == 0
    after = note.read_bytes()
    assert after[:day_end] == before[:day_end]
    assert b"### Observations\nSaw the addition." in after[day_end:]


def test_written_reaction_advances_seen(tmp_path: Path) -> None:
    """Successful apply appends to Observations and advances seen (Issue #8839 AC 4)."""
    state_dir = tmp_path / "observe" / "reader"
    note = tmp_path / "note.md"
    now = datetime(2026, 2, 1, 10, 0, tzinfo=_TZ)
    note.write_text("## Notes\nHello.\n", encoding="utf-8")
    _seed_seen(note, state_dir, now=now - timedelta(hours=1))
    note.write_text("## Notes\nHello.\nMore.\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    change = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Noted the addition.",
        digest_hex=change.digest,
        state_dir=state_dir,
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    text = note.read_text(encoding="utf-8")
    assert "## Observations" in text
    assert "Noted the addition." in text
    # Use a clock past the note mtime so the settle gate cannot mask a missed ack.
    _touch(note, now)
    later = now + timedelta(hours=1)
    assert check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=later) is None
    state = json.loads(next(state_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert state["digest"] == change.digest


def test_violation_keeps_seen(tmp_path: Path) -> None:
    """Duplicate observe heading blocks write and keeps pending change (Issue #8839 AC 5)."""
    state_dir = tmp_path / "observe" / "reader"
    note = tmp_path / "note.md"
    now = datetime(2026, 2, 2, 10, 0, tzinfo=_TZ)
    note.write_text("## Notes\nBody.\n", encoding="utf-8")
    _seed_seen(note, state_dir, now=now - timedelta(hours=1))
    note.write_text("## Notes\nBody.\nMore.\n\n## Observations\nA\n\n## Observations\nB\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    change = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None

    before = note.read_text(encoding="utf-8")
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Should not land.",
        digest_hex=change.digest,
        state_dir=state_dir,
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    assert note.read_text(encoding="utf-8") == before
    again = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now + _SETTLE)
    assert again is not None
    assert again.added == change.added


def test_digest_mismatch_not_written(tmp_path: Path) -> None:
    """Stale payload digest does not write or ack (Issue #8839 AC 6)."""
    state_dir = tmp_path / "observe" / "reader"
    note = tmp_path / "note.md"
    now = datetime(2026, 2, 3, 10, 0, tzinfo=_TZ)
    note.write_text("## Notes\nStart.\n", encoding="utf-8")
    _seed_seen(note, state_dir, now=now - timedelta(hours=1))
    note.write_text("## Notes\nStart.\nChanged.\n", encoding="utf-8")
    _touch(note, now - _SETTLE)
    change = check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None
    wrong = hashlib.sha256(b"not-the-note").hexdigest()

    before = note.read_text(encoding="utf-8")
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Nope.",
        digest_hex=wrong,
        state_dir=state_dir,
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    assert note.read_text(encoding="utf-8") == before
    assert digest(before, _WRITABLE) != wrong
    assert check(note, state_dir, writable=_WRITABLE, settle=_SETTLE, now=now + _SETTLE) == change


_REQUIRED_CONTEXT_KEYS = (
    "note_path",
    "review_heading",
    "observe_heading",
    "observe_state_dir",
    "persona_name",
)


@pytest.mark.parametrize("key", _REQUIRED_CONTEXT_KEYS)
@pytest.mark.parametrize("bad_value", [None, 7])
def test_rejects_non_string_context_values(tmp_path: Path, key: str, bad_value: object) -> None:
    """Non-string required context values exit 2 without side effects (Issue #9913 AC1)."""
    state_dir = tmp_path / "observe" / "state"
    note = tmp_path / "note.md"
    note.write_text("## Notes\nHello.\n", encoding="utf-8")
    digest_hex = digest(note.read_text(encoding="utf-8"), _WRITABLE)
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Observation text.",
        digest_hex=digest_hex,
        state_dir=state_dir,
        context={key: bad_value},
    )
    before = note.read_bytes()
    result = _run_apply(input_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert key in result.stderr
    assert note.read_bytes() == before
    assert not state_dir.exists()