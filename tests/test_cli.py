"""CLI guard subcommand with real Git repositories (Issue #8835)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _run_guard(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia", "guard", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        check=False,
    )


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=path, check=True)


def test_guard_reports_json_and_exit_one(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    note = repo / "note.md"
    note.write_text("## Notes\nalpha\n## Tail\nkeep\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)
    note.write_text("## Notes\nalpha\n## Tail\nchanged\n", encoding="utf-8")

    result = _run_guard(repo, "--base", "HEAD", "--section", "Notes", "note.md")

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload == [
        {"path": "note.md", "kind": "changed", "line": 4, "text": "changed"},
    ]


def test_guard_has_empty_stdout_and_exit_zero(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    note = repo / "note.md"
    note.write_text("## Notes\nalpha\n## Tail\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)
    note.write_text("## Notes\nalpha\nbeta\n## Tail\n", encoding="utf-8")

    result = _run_guard(repo, "--base", "HEAD", "--section", "Notes", "note.md")

    assert result.returncode == 0
    assert result.stdout == ""


def test_guard_returns_exit_two_for_invalid_revision(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    note = repo / "note.md"
    note.write_text("## Notes\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)

    result = _run_guard(repo, "--base", "NOT_A_COMMIT", "--section", "Notes", "note.md")

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr


def test_guard_treats_missing_side_as_empty_text(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    subprocess.run(["git", "commit", "--allow-empty", "-m", "base"], cwd=repo, check=True, capture_output=True)

    new_file = repo / "new.md"
    new_file.write_text("## Notes\nfresh\n", encoding="utf-8")
    added = _run_guard(repo, "--base", "HEAD", "--section", "Notes", "new.md")
    assert added.returncode == 1
    assert json.loads(added.stdout)

    tracked = repo / "gone.md"
    tracked.write_text("## Notes\nold\n", encoding="utf-8")
    subprocess.run(["git", "add", "gone.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "track"], cwd=repo, check=True, capture_output=True)
    tracked.unlink()
    deleted = _run_guard(repo, "--base", "HEAD", "--section", "Notes", "gone.md")
    assert deleted.returncode == 1
    assert any(item["kind"] == "removed" for item in json.loads(deleted.stdout))

def test_guard_accepts_level_three_section_flag(tmp_path: Path) -> None:
    """Guard --section accepts hash-prefixed writable specs (Issue #8898 AC 7)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    note = repo / "note.md"
    note.write_text("## Day\nbody\n### Review\nold\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True, capture_output=True)
    note.write_text("## Day\nbody\n### Review\nnew\n", encoding="utf-8")

    in_section = _run_guard(repo, "--base", "HEAD", "--section", "### Review", "note.md")
    assert in_section.returncode == 0
    assert in_section.stdout == ""

    note.write_text("## Day\nchanged\n### Review\nold\n", encoding="utf-8")
    outside = _run_guard(repo, "--base", "HEAD", "--section", "### Review", "note.md")
    assert outside.returncode == 1
    assert json.loads(outside.stdout)


def test_skill_unknown_name_exits_two() -> None:
    """Unknown skill name is an argparse error (Issue #8898 AC 8)."""
    result = subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "unknown", "input.json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2


def test_guard_rejects_backslash_parent_path(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    subprocess.run(["git", "commit", "--allow-empty", "-m", "base"], cwd=repo, check=True, capture_output=True)

    result = _run_guard(repo, "--base", "HEAD", "--section", "Notes", "..\\outside.md")

    assert result.returncode == 2
    assert result.stdout == ""
