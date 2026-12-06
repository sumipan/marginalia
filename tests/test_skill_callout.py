"""Callout skill apply script (Issue #8841)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_apply(input_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "callout", str(input_path)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )


def _input_path(
    tmp_path: Path,
    *,
    note_path: Path,
    text: str,
    at: str = "2026-12-06 21:00",
    heading: str = "Callout",
    context: dict[str, str] | None = None,
) -> Path:
    ctx = {
        "note_path": str(note_path.resolve()),
        "callout_heading": heading,
    }
    if context is not None:
        ctx.update(context)
    data = {
        "name": "MARGINALIA_CALLOUT",
        "payload": {"version": 1, "text": text, "at": at},
        "context": ctx,
    }
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_text_is_appended_verbatim(tmp_path: Path) -> None:
    """Reply text is copied verbatim into the callout section (Issue #8841 AC 5)."""
    note = tmp_path / "note.md"
    note.write_text("preamble\n## Callout\nold\n## After\nfooter\n", encoding="utf-8")
    before = note.read_bytes()
    callout_start = before.index(b"## Callout\n")

    text = "  line one\n- line *two*\n\nline three  \n"
    result = _run_apply(_input_path(tmp_path, note_path=note, text=text))

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["text"] == "Copied to Callout."

    after = note.read_bytes()
    assert after[:callout_start] == before[:callout_start]
    assert after.split(b"## After\n", 1)[1] == before.split(b"## After\n", 1)[1]
    section = after.split(b"## After\n", 1)[0][callout_start:].decode("utf-8")
    assert section.startswith("## Callout\nold\n2026-12-06 21:00\n")
    assert section.endswith(text + "\n")


def test_callout_creates_block_under_parent(tmp_path: Path) -> None:
    """Callout inserts nested callout content inside the parent (Issue #8898 AC 14)."""
    note = tmp_path / "note.md"
    note.write_text("## Day\nhuman\n## After\ntail\n", encoding="utf-8")
    before = note.read_bytes()
    day_end = before.index(b"human\n") + len(b"human\n")
    result = _run_apply(
        _input_path(
            tmp_path,
            note_path=note,
            text="reply text",
            context={"callout_heading": "### Callout", "callout_parent": "## Day"},
        ),
    )
    assert result.returncode == 0
    after = note.read_bytes()
    assert after[:day_end] == before[:day_end]
    assert b"### Callout\n" in after[day_end:]


def test_missing_note_is_skipped(tmp_path: Path) -> None:
    """Missing note file is skipped without creating it (Issue #8841 AC 6)."""
    missing = tmp_path / "missing.md"
    result = _run_apply(_input_path(tmp_path, note_path=missing, text="hello"))

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["text"] == "skipped (note not found)"
    assert not missing.is_file()