"""Review skill apply script (Issue #8836)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_apply(input_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "review", str(input_path)],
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
    version: int = 1,
    context: dict[str, str] | None = None,
) -> Path:
    ctx = {
        "note_path": str(note_path.resolve()),
        "review_heading": "Reviews",
        "persona_name": "critic",
    }
    if context is not None:
        ctx.update(context)
    payload: dict[str, object] = {"version": version, "body": body}
    data = {
        "name": "MARGINALIA_REVIEW",
        "payload": payload,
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


def test_creates_section_and_persona_heading_at_end(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("## Notes\nToday was fine.\n", encoding="utf-8")
    input_path = _declaration_path(tmp_path, note_path=note, body="Sharp observation.")

    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert out.get("artifacts") == []
    text = note.read_text(encoding="utf-8")
    assert text.startswith("## Notes\nToday was fine.\n")
    assert text.endswith(
        (
            "## Reviews\n### critic\nSharp observation.\n",
            "## Reviews\n### critic\nSharp observation.",
        ),
    )
    assert "### critic\nSharp observation." in text


def test_rerun_replaces_own_entry_and_keeps_others(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("## Notes\n", encoding="utf-8")

    first = _declaration_path(tmp_path / "a", note_path=note, body="First critic.", context={"persona_name": "critic"})
    second = _declaration_path(
        tmp_path / "b",
        note_path=note,
        body="Editor note.",
        context={"persona_name": "editor"},
    )
    third = _declaration_path(
        tmp_path / "c",
        note_path=note,
        body="Second critic.",
        context={"persona_name": "critic"},
    )

    assert _run_apply(first).returncode == 0
    assert _run_apply(second).returncode == 0
    result = _run_apply(third)
    assert result.returncode == 0

    content = note.read_text(encoding="utf-8")
    assert content.count("### critic\n") == 1
    assert content.count("### editor\n") == 1
    assert "Second critic." in content
    assert "Editor note." in content
    assert "First critic." not in content


def test_lines_outside_review_section_are_byte_identical(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    original = (
        "preamble\r\n"
        "### critic\r\n"
        "leave alone\r\n"
        "## Notes\r\n"
        "body\r\n"
        "## Reviews\r\n"
        "### editor\r\n"
        "editor body\r\n"
        "### critic\r\n"
        "old review body\r\n"
        "## After\r\n"
        "post tail\r\n"
    )
    note.write_bytes(original.encode("utf-8"))
    before = note.read_bytes()
    review_start = before.index(b"## Reviews\r\n")
    after_section = before[before.index(b"## After\r\n") :]

    input_path = _declaration_path(tmp_path, note_path=note, body="New margin text.", context={"persona_name": "critic"})
    result = _run_apply(input_path)
    assert result.returncode == 0

    after = note.read_bytes()
    assert before[:review_start] == after[:review_start]
    assert b"### critic\r\nleave alone\r\n" in after[:review_start]
    assert after.endswith(after_section)
    assert b"New margin text." in after
    assert b"old review body" not in after
    assert b"### editor\r\neditor body\r\n" in after


def test_rejects_without_writing(tmp_path: Path) -> None:
    missing = tmp_path / "missing.md"
    input_missing = _declaration_path(tmp_path / "m", note_path=missing, body="noop")
    result = _run_apply(input_missing)
    assert result.returncode == 0
    assert not missing.exists()
    assert _parse_stdout(result)["text"]

    blank = tmp_path / "blank.md"
    blank.write_text("   \n", encoding="utf-8")
    before_blank = blank.read_bytes()
    input_blank = _declaration_path(tmp_path / "b", note_path=blank, body="noop")
    result = _run_apply(input_blank)
    assert result.returncode == 0
    assert blank.read_bytes() == before_blank
    assert _parse_stdout(result)["text"]

    bad_version = tmp_path / "version.md"
    bad_version.write_text("## Notes\n", encoding="utf-8")
    before_version = bad_version.read_bytes()
    input_version = _declaration_path(tmp_path / "v", note_path=bad_version, body="x", version=2)
    result = _run_apply(input_version)
    assert result.returncode == 0
    assert bad_version.read_bytes() == before_version
    assert _parse_stdout(result)["text"]

    evil = tmp_path / "evil.md"
    evil.write_text("## Notes\n", encoding="utf-8")
    before_evil = evil.read_bytes()
    input_evil = _declaration_path(tmp_path / "e", note_path=evil, body="## Evil\nnope")
    result = _run_apply(input_evil)
    assert result.returncode == 0
    assert evil.read_bytes() == before_evil
    assert _parse_stdout(result)["text"]

    for index, bad_body in enumerate(("## Reviews\nhijack", "### editor\nimpersonate")):
        target = tmp_path / f"heading{index}.md"
        target.write_text("## Notes\n", encoding="utf-8")
        before_target = target.read_bytes()
        input_target = _declaration_path(tmp_path / f"h{index}", note_path=target, body=bad_body)
        result = _run_apply(input_target)
        assert result.returncode == 0, result.stderr
        assert target.read_bytes() == before_target
        assert _parse_stdout(result)["text"]


def test_nested_review_under_parent_preserves_siblings(tmp_path: Path) -> None:
    """Level-3 review under a day section leaves sibling bytes unchanged (Issue #8898 AC 1)."""
    note = tmp_path / "note.md"
    original = "## Day\nline one\nline two\n## Other\nfooter\n"
    note.write_text(original, encoding="utf-8")
    before = note.read_bytes()
    day_end = before.index(b"line two\n") + len(b"line two\n")

    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="Nested review.",
        context={
            "review_heading": "### Review",
            "review_parent": "## Day",
            "persona_name": "critic",
        },
    )
    result = _run_apply(input_path)
    assert result.returncode == 0

    after = note.read_bytes()
    assert after[:day_end] == before[:day_end]
    assert after[day_end:].startswith(b"### Review\n#### critic\nNested review.")
    assert after.endswith(b"## Other\nfooter\n")
    assert b"line one\nline two\n" in after[:day_end]


def test_level_six_review_heading_is_host_error(tmp_path: Path) -> None:
    """Review at heading level 6 is rejected without mutating the note (Issue #8898 AC 10)."""
    note = tmp_path / "note.md"
    note.write_text("## Day\nbody\n", encoding="utf-8")
    before = note.read_bytes()
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="too deep",
        context={"review_heading": "###### Review", "persona_name": "critic"},
    )
    result = _run_apply(input_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before


def test_host_errors_exit_two(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("## Notes\n", encoding="utf-8")
    before = note.read_bytes()
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="ignored",
        context={"persona_name": "critic", "review_heading": "Reviews"},
    )
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    del raw["context"]["persona_name"]
    input_path.write_text(json.dumps(raw), encoding="utf-8")

    result = _run_apply(input_path)

    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before

    blank_persona = _declaration_path(tmp_path / "p", note_path=note, body="ignored", context={"persona_name": "  "})
    result = _run_apply(blank_persona)
    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before

def test_parent_not_shallower_is_host_error(tmp_path: Path) -> None:
    """A parent at the review level or deeper is an input error (exit 2)."""
    note = tmp_path / "note.md"
    note.write_text("## Day\nbody\n", encoding="utf-8")
    before = note.read_bytes()
    input_path = _declaration_path(
        tmp_path,
        note_path=note,
        body="text",
        context={"review_heading": "## Review", "review_parent": "### Day", "persona_name": "critic"},
    )
    result = _run_apply(input_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before
