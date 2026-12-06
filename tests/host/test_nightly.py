"""Pending-note selection for scheduled review."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("mltgnt")

from marginalia.host.nightly import pending_notes


def test_pending_notes_skips_reviewed_persona(tmp_path: Path) -> None:
    """Only ### persona under ## Review excludes a note for that persona (Issue #8838)."""
    notes = tmp_path / "notes"
    notes.mkdir()
    reviewed = notes / "reviewed.md"
    reviewed.write_text(
        "# Note\n\n## Review\n\n### critic\n\nAlready here.\n",
        encoding="utf-8",
    )
    outside = notes / "outside.md"
    outside.write_text("# Note\n\n### critic\n\nOutside the review section.\n", encoding="utf-8")
    fresh = notes / "fresh.md"
    fresh.write_text("# Note\n\nNo review yet.\n", encoding="utf-8")

    critic_pending = pending_notes(notes, "Review", "critic")
    assert reviewed not in critic_pending
    assert outside in critic_pending
    assert fresh in critic_pending

    editor_pending = pending_notes(notes, "Review", "editor")
    assert set(editor_pending) == {reviewed, outside, fresh}