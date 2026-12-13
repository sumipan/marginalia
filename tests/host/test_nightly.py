"""Pending-note selection and review action for scheduled review."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")

from mltgnt.interfaces.turn import TurnInput, TurnResult
from mltgnt.scheduler.models import ScheduleJob

from marginalia.host.config import HostConfig
from marginalia.host.nightly import pending_notes, review_action

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILLS_DIR = _REPO_ROOT / "skills"

_PERSONA = textwrap.dedent(
    """\
    ---
    persona:
      name: critic
    ops:
      engine: claude
      model: claude-sonnet-5-5
      skills: [review]
    ---

    ## Background

    Test critic.

    ## Values

    Fair notes.

    ## Reaction patterns

    Ask questions.

    ## Tone

    Plain.

    ## Output format

    Short replies.
    """
)


class _RecordingHandler:
    def __init__(self, reply: str = "Review done.") -> None:
        self.reply = reply
        self.turns: list[TurnInput] = []

    def handle(self, turn: TurnInput) -> TurnResult:
        self.turns.append(turn)
        return TurnResult(kind="reply", text=self.reply)


def _host_config(tmp_path: Path) -> HostConfig:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "fresh.md").write_text("# Note\n\nNo review yet.\n", encoding="utf-8")
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "critic.md").write_text(_PERSONA, encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    return HostConfig(
        state_dir=state,
        notes_dir=notes,
        agents_dir=agents,
        skills_dir=_SKILLS_DIR,
        schedule=tmp_path / "schedule.yaml",
        llm_models=tmp_path / "llm-models.yaml",
        review_heading="Review",
        observe_heading="Observations",
        webchat_persona="critic",
        webchat_port=8765,
    )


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


def test_review_action_returns_ok_with_replies(tmp_path: Path) -> None:
    """Review action returns ok Outcome with handler reply text (Issue #9911)."""
    config = _host_config(tmp_path)
    handler = _RecordingHandler("Looks good.")
    job = ScheduleJob(
        id="review-critic",
        mode="interval",
        action="review",
        notify="silent",
        action_args={"persona": "critic"},
    )

    result = review_action(job, handler=handler, config=config)

    assert result.outcome == "ok"
    assert result.body == "Looks good."
    assert len(handler.turns) == 1


def test_review_action_fails_without_persona(tmp_path: Path) -> None:
    """Review action rejects missing persona without calling the handler (Issue #9911)."""
    config = _host_config(tmp_path)
    handler = _RecordingHandler()
    job = ScheduleJob(
        id="review-missing",
        mode="interval",
        action="review",
        notify="silent",
        action_args={},
    )

    result = review_action(job, handler=handler, config=config)

    assert result.outcome == "failed"
    assert result.code == "ACTION_ARGS_INVALID"
    assert handler.turns == []