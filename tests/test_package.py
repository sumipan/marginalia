"""Installed distribution metadata matches the typed package (Issue #8833)."""

from __future__ import annotations

import importlib.metadata
import json
import subprocess
import sys
from pathlib import Path

import marginalia


def test_distribution_metadata_matches_typed_package() -> None:
    distribution = importlib.metadata.distribution("marginalia")
    assert distribution.version == marginalia.__version__

    package_dir = Path(marginalia.__file__).resolve().parent
    assert (package_dir / "py.typed").is_file()
    assert (package_dir / "skills" / "review.py").is_file()


def test_skill_review_runs_from_arbitrary_working_directory(tmp_path: Path) -> None:
    """Installed package skill entry works outside the source tree (Issue #8898 AC 9)."""
    note = tmp_path / "note.md"
    note.write_text("## Notes\nToday.\n", encoding="utf-8")
    input_path = tmp_path / "input.json"
    input_path.write_text(
        json.dumps(
            {
                "name": "MARGINALIA_REVIEW",
                "payload": {"version": 1, "body": "Good pace."},
                "context": {
                    "note_path": str(note.resolve()),
                    "review_heading": "Reviews",
                    "persona_name": "critic",
                },
            },
        ),
        encoding="utf-8",
    )
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    result = subprocess.run(
        [sys.executable, "-m", "marginalia", "skill", "review", str(input_path)],
        cwd=outside,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Good pace." in note.read_text(encoding="utf-8")