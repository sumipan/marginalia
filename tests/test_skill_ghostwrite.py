"""Ghostwrite skill apply script (Issue #8837)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_apply(input_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "ghostwrite", str(input_path)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )


def _declaration_path(
    tmp_path: Path,
    *,
    items: list[dict[str, str]],
    notes_dir: Path,
    ghostwrite_heading: str = "Ghostwritten",
    version: int = 1,
    payload: object | None = None,
    context: dict[str, object] | None = None,
) -> Path:
    ctx = {
        "notes_dir": str(notes_dir.resolve()),
        "ghostwrite_heading": ghostwrite_heading,
    }
    if context is not None:
        ctx.update(context)
    body_payload: dict[str, object] = {"version": version, "items": items}
    if payload is not None:
        body_payload = payload  # type: ignore[assignment]
    data = {
        "name": "MARGINALIA_GHOSTWRITE",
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


def test_replaces_section_for_each_day(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    day_one = notes_dir / "2026-06-01.md"
    day_two = notes_dir / "2026-06-02.md"
    day_one.write_text(
        "preamble\n## Notes\nhuman day one\n## Ghostwritten\nold one\n## After\nfooter one\n",
        encoding="utf-8",
    )
    day_two.write_bytes(
        b"preamble\r\n## Notes\r\nhuman day two\r\n## Ghostwritten\r\nold two\r\n## After\r\nfooter two\r\n",
    )
    before_one = day_one.read_bytes()
    before_two = day_two.read_bytes()
    ghost_start_one = before_one.index(b"## Ghostwritten\n")
    ghost_start_two = before_two.index(b"## Ghostwritten\r\n")

    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=[
            {"date": "2026-06-01", "body": "Voice for day one."},
            {"date": "2026-06-02", "body": "Voice for day two."},
        ],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    assert out.get("artifacts") == []
    after_one = day_one.read_bytes()
    after_two = day_two.read_bytes()
    assert before_one[:ghost_start_one] == after_one[:ghost_start_one]
    assert before_two[:ghost_start_two] == after_two[:ghost_start_two]
    tail_one = before_one[before_one.index(b"## After\n") :]
    tail_two = before_two[before_two.index(b"## After\r\n") :]
    assert after_one == (before_one[:ghost_start_one] + b"## Ghostwritten\nVoice for day one.\n" + tail_one)
    assert after_two == (before_two[:ghost_start_two] + b"## Ghostwritten\r\nVoice for day two.\r\n" + tail_two)


def test_ghostwrite_creates_section_under_parent(tmp_path: Path) -> None:
    """Ghostwrite creates a nested section inside the parent body (Issue #8898 AC 11)."""
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    day = notes_dir / "2026-06-01.md"
    day.write_text("## Day\nhuman\n## After\nfooter\n", encoding="utf-8")
    before = day.read_bytes()
    day_end = before.index(b"human\n") + len(b"human\n")

    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=[{"date": "2026-06-01", "body": "Draft voice."}],
        context={
            "ghostwrite_heading": "### Draft",
            "ghostwrite_parent": "## Day",
        },
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    after = day.read_bytes()
    assert after[:day_end] == before[:day_end]
    assert after[day_end:].startswith(b"### Draft\nDraft voice.\n")
    assert after.endswith(b"## After\nfooter\n")


def test_skips_day_without_note(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    present = notes_dir / "2026-06-01.md"
    present.write_text("## Notes\nok\n", encoding="utf-8")

    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=[
            {"date": "2026-06-01", "body": "Written."},
            {"date": "2026-06-02", "body": "Missing note."},
        ],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    text = str(out.get("text"))
    assert "2026-06-02" in text
    assert "skipped" in text
    assert "note not found" in text
    assert b"Written." in present.read_bytes()
    assert not (notes_dir / "2026-06-02.md").exists()


def test_invalid_payload_writes_nothing(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    note = notes_dir / "2026-06-01.md"
    note.write_text("## Notes\nkeep\n", encoding="utf-8")

    cases: list[object] = [
        [{"date": "2026-06-01", "body": "x"}],
        {"version": 2, "items": [{"date": "2026-06-01", "body": "x"}]},
        {
            "version": 1,
            "items": [
                {"date": "2026-06-01", "body": "x"},
                {"date": "2026-13-01", "body": "y"},
            ],
        },
        {
            "version": 1,
            "items": [
                {"date": "2026-06-01", "body": "a"},
                {"date": "2026-06-01", "body": "b"},
            ],
        },
    ]

    for index, bad_payload in enumerate(cases):
        before = note.read_bytes()
        input_path = _declaration_path(
            tmp_path / f"case{index}",
            notes_dir=notes_dir,
            items=[],
            payload=bad_payload,
        )
        result = _run_apply(input_path)
        assert result.returncode == 0, result.stdout
        assert note.read_bytes() == before
        out = _parse_stdout(result)
        assert out.get("text")


def test_guard_violation_skips_only_that_day(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    good = notes_dir / "2026-06-01.md"
    bad = notes_dir / "2026-06-02.md"
    good.write_text("## Notes\n", encoding="utf-8")
    bad.write_text("## Notes\n", encoding="utf-8")
    before_bad = bad.read_bytes()

    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=[
            {"date": "2026-06-01", "body": "Clean prose."},
            {"date": "2026-06-02", "body": "## Evil\nnope"},
        ],
    )
    result = _run_apply(input_path)

    assert result.returncode == 0
    out = _parse_stdout(result)
    text = str(out.get("text"))
    assert "2026-06-02" in text
    assert "skipped" in text
    assert bad.read_bytes() == before_bad
    assert "Clean prose." in good.read_text(encoding="utf-8")


def test_host_errors_exit_two(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    note = notes_dir / "2026-06-01.md"
    note.write_text("## Notes\n", encoding="utf-8")
    before = note.read_bytes()

    missing_heading = _declaration_path(
        tmp_path / "a",
        notes_dir=notes_dir,
        items=[{"date": "2026-06-01", "body": "x"}],
    )
    raw = json.loads(missing_heading.read_text(encoding="utf-8"))
    del raw["context"]["ghostwrite_heading"]
    missing_heading.write_text(json.dumps(raw), encoding="utf-8")
    result = _run_apply(missing_heading)
    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before

    relative_dir = _declaration_path(
        tmp_path / "b",
        notes_dir=notes_dir,
        items=[{"date": "2026-06-01", "body": "x"}],
        context={"notes_dir": "notes", "ghostwrite_heading": "Ghostwritten"},
    )
    result = _run_apply(relative_dir)
    assert result.returncode == 2
    assert result.stdout == ""
    assert note.read_bytes() == before


def _two_notes(tmp_path: Path) -> tuple[Path, list[Path]]:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    paths = []
    for day in ("2026-06-01", "2026-06-02"):
        path = notes_dir / f"{day}.md"
        path.write_text(f"## Notes\nhuman {day}\n## Ghostwritten\nold\n", encoding="utf-8")
        paths.append(path)
    return notes_dir, paths


def _items(*days: str) -> list[dict[str, str]]:
    return [{"date": day, "body": f"Voice {day}."} for day in days]


def test_ghostwrite_dates_extra_date_rejected(tmp_path: Path) -> None:
    notes_dir, paths = _two_notes(tmp_path)
    before = [p.read_bytes() for p in paths]
    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=_items("2026-06-01", "2026-06-02"),
        context={"ghostwrite_dates": ["2026-06-01"]},
    )
    result = _run_apply(input_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "2026-06-02" in result.stderr
    assert [p.read_bytes() for p in paths] == before


def test_ghostwrite_dates_missing_date_rejected(tmp_path: Path) -> None:
    notes_dir, paths = _two_notes(tmp_path)
    before = [p.read_bytes() for p in paths]
    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=_items("2026-06-01"),
        context={"ghostwrite_dates": ["2026-06-01", "2026-06-02"]},
    )
    result = _run_apply(input_path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "2026-06-02" in result.stderr
    assert [p.read_bytes() for p in paths] == before


def test_ghostwrite_dates_order_does_not_matter(tmp_path: Path) -> None:
    notes_dir, paths = _two_notes(tmp_path)
    input_path = _declaration_path(
        tmp_path,
        notes_dir=notes_dir,
        items=_items("2026-06-01", "2026-06-02"),
        context={"ghostwrite_dates": ["2026-06-02", "2026-06-01"]},
    )
    result = _run_apply(input_path)
    assert result.returncode == 0
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert f"## Ghostwritten\nVoice {path.stem}.\n" in text


def test_ghostwrite_dates_malformed_rejected(tmp_path: Path) -> None:
    notes_dir, paths = _two_notes(tmp_path)
    before = [p.read_bytes() for p in paths]
    for value in ("2026-06-01", [], ["2026-13-01"], [1], ["2026-06-01", "2026-06-01"]):
        input_path = _declaration_path(
            tmp_path,
            notes_dir=notes_dir,
            items=_items("2026-06-01"),
            context={"ghostwrite_dates": value},
        )
        result = _run_apply(input_path)
        assert result.returncode == 2, value
        assert result.stdout == ""
        assert result.stderr.startswith("ghostwrite_dates"), value
        assert [p.read_bytes() for p in paths] == before
