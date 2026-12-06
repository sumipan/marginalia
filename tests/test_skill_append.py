"""Append skill apply script (Issue #8840)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_apply(input_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "append", str(input_path)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )


def _declaration_path(
    tmp_path: Path,
    *,
    note_path: Path,
    entries: list[dict[str, str]],
    append_heading: str = "Log",
    version: int = 1,
    payload: object | None = None,
    context: dict[str, str] | None = None,
) -> Path:
    ctx = {
        "note_path": str(note_path.resolve()),
        "append_heading": append_heading,
    }
    if context is not None:
        ctx.update(context)
    body_payload: dict[str, object] = {"version": version, "entries": entries}
    if payload is not None:
        body_payload = payload  # type: ignore[assignment]
    data = {
        "name": "MARGINALIA_APPEND",
        "payload": body_payload,
        "context": ctx,
    }
    directory = tmp_path
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _parse_stdout(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    assert result.stdout.strip()
    parsed = json.loads(result.stdout)
    assert isinstance(parsed, dict)
    return parsed


def test_appends_to_end_of_existing_section(tmp_path: Path) -> None:
    """Two entries append inside Log without changing bytes outside that section (Issue #8840 AC 1)."""
    note = tmp_path / "note.md"
    note.write_text(
        "preamble\n## Log\nold line\n## After\nfooter\n",
        encoding="utf-8",
    )
    before = note.read_bytes()
    log_start = before.index(b"## Log\n")
    after_start = before.index(b"## After\n")

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[
            {"time": "09:15", "text": "Morning walk."},
            {"time": "12:30", "text": "Lunch with a friend."},
        ],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert "appended" in str(out.get("text"))
    after = note.read_bytes()
    assert before[:log_start] == after[:log_start]
    after_tail_start = after.index(b"## After\n")
    assert after[after_tail_start:] == before[after_start:]
    text = note.read_text(encoding="utf-8")
    assert "- 09:15 Morning walk." in text
    assert "- 12:30 Lunch with a friend." in text
    log_body = text.split("## Log\n", 1)[1].split("\n## After", 1)[0]
    assert log_body.rstrip("\n").endswith("- 12:30 Lunch with a friend.")


def test_creates_section_when_missing(tmp_path: Path) -> None:
    """Missing Log section is created at document end (Issue #8840 AC 2)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nBody only.\n", encoding="utf-8")

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[{"time": "18:00", "text": "Evening note."}],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    text = note.read_text(encoding="utf-8")
    assert text.endswith(
        (
            "## Notes\nBody only.\n## Log\n- 18:00 Evening note.\n",
            "## Notes\nBody only.\n## Log\n- 18:00 Evening note.",
        ),
    )


def test_line_without_time(tmp_path: Path) -> None:
    """Empty time omits the clock prefix on the bullet line (Issue #8840 AC 3)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nx\n", encoding="utf-8")

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[{"time": "", "text": "Something happened."}],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    text = note.read_text(encoding="utf-8")
    assert "- Something happened." in text
    assert "00:00" not in text


def test_same_line_twice_is_not_appended(tmp_path: Path) -> None:
    """A second identical apply does not change the note (Issue #8840 AC 4)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nx\n", encoding="utf-8")
    entries = [{"time": "10:00", "text": "Once."}]
    input_path = _declaration_path(tmp_path, note_path=note, entries=entries)

    first = _run_apply(input_path)
    assert first.returncode == 0
    after_first = note.read_text(encoding="utf-8")

    second = _run_apply(input_path)
    assert second.returncode == 0
    out = _parse_stdout(second)
    assert "nothing to append" in str(out.get("text"))
    assert note.read_text(encoding="utf-8") == after_first


@pytest.mark.parametrize(
    "payload",
    [
        {"version": 2, "entries": [{"time": "10:00", "text": "x"}]},
        {"version": 1, "entries": []},
        {
            "version": 1,
            "entries": [{"time": f"{h:02d}:00", "text": f"e{h}"} for h in range(8)],
        },
        {"version": 1, "entries": [{"time": "25:00", "text": "late"}]},
        {"version": 1, "entries": [{"time": "10:00", "text": "line one\nline two"}]},
    ],
)
def test_invalid_payload_writes_nothing(tmp_path: Path, payload: dict[str, object]) -> None:
    """Invalid declarations do not write the note and still exit 0 (Issue #8840 AC 5)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nsteady\n", encoding="utf-8")
    before = note.read_text(encoding="utf-8")
    input_path = _declaration_path(tmp_path, note_path=note, entries=[], payload=payload)

    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert str(out.get("text")).strip()
    assert note.read_text(encoding="utf-8") == before


def test_missing_note_is_not_created(tmp_path: Path) -> None:
    """Missing note file is not created (Issue #8840 AC 6)."""
    note = tmp_path / "missing.md"
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[{"time": "11:00", "text": "ghost"}],
    )

    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert "note not found" in str(out.get("text")).lower()
    assert not note.exists()


def test_missing_context_exits_2(tmp_path: Path) -> None:
    """Host context missing append_heading exits 2 with stderr mention (Issue #8840 AC 7)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nx\n", encoding="utf-8")
    data = {
        "name": "MARGINALIA_APPEND",
        "payload": {"version": 1, "entries": [{"time": "10:00", "text": "x"}]},
        "context": {"note_path": str(note.resolve())},
    }
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(data), encoding="utf-8")

    result = _run_apply(input_path)

    assert result.returncode == 2
    assert "append_heading" in result.stderr


def test_append_creates_log_under_parent(tmp_path: Path) -> None:
    """Append creates a nested log inside the parent section (Issue #8898 AC 13)."""
    note = tmp_path / "note.md"
    note.write_text("## Day\nhuman\n## Other\ntail\n", encoding="utf-8")
    before = note.read_bytes()
    day_end = before.index(b"human\n") + len(b"human\n")
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[{"time": "09:00", "text": "Logged."}],
        context={"append_heading": "### Log", "append_parent": "## Day"},
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    after = note.read_bytes()
    assert after[:day_end] == before[:day_end]
    assert b"### Log\n- 09:00 Logged." in after[day_end:]


def test_duplicate_heading_is_skipped(tmp_path: Path) -> None:
    """Duplicate Log headings skip without writing (Issue #8840 design step 6)."""
    note = tmp_path / "note.md"
    note.write_text("## Log\na\n## Log\nb\n", encoding="utf-8")
    before = note.read_text(encoding="utf-8")
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        entries=[{"time": "", "text": "new"}],
    )

    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert str(out.get("text")).startswith("skipped (")
    assert note.read_text(encoding="utf-8") == before
