"""Scheduled callout action (Issue #8841)."""

from __future__ import annotations

import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")

from mltgnt.interfaces.turn import TurnInput, TurnResult
from mltgnt.scheduler.models import ScheduleJob

from marginalia.callout import Target, resolve
from marginalia.host.callout_action import callout_action
from marginalia.host.config import HostConfig

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILLS_DIR = _REPO_ROOT / "skills"
_TZ = UTC
_NOW = datetime(2026, 12, 6, 21, 0, tzinfo=_TZ)

_COMPANION = textwrap.dedent(
    """\
    ---
    persona:
      name: companion
    ops:
      engine: claude
      model: claude-sonnet-5-5
      skills: [callout]
    ---

    ## Background

    Test companion.

    ## Values

    Kind questions.

    ## Reaction patterns

    One question.

    ## Tone

    Warm.

    ## Output format

    One line.
    """
)


class _RecordingHandler:
    def __init__(self, reply: str = "How was your day?") -> None:
        self.reply = reply
        self.turns: list[TurnInput] = []

    def handle(self, turn: TurnInput) -> TurnResult:
        self.turns.append(turn)
        return TurnResult(kind="reply", text=self.reply)


def _host_config(tmp_path: Path) -> HostConfig:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "example.md").write_text("# Example\n\n## Callout\n\n", encoding="utf-8")
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "companion.md").write_text(_COMPANION, encoding="utf-8")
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
        webchat_persona="companion",
        webchat_port=8765,
    )


def test_action_registers_after_question(tmp_path: Path) -> None:
    """Callout action runs one turn and registers the reply target (Issue #8841 AC 11)."""
    config = _host_config(tmp_path)
    handler = _RecordingHandler("Summarize today in three lines.")
    job = ScheduleJob(
        id="callout",
        mode="scheduled",
        action="callout",
        notify="silent",
        action_args={
            "persona": "companion",
            "conversation_id": "webchat:callout",
            "note": "example.md",
            "heading": "Callout",
            "expires_in_minutes": 180,
        },
    )

    result = callout_action(job, handler=handler, config=config, now=lambda: _NOW)

    assert result.outcome == "ok"
    assert result.body == "Summarize today in three lines."
    assert len(handler.turns) == 1
    assert handler.turns[0].text == "Write one callout question."
    state = config.state_dir / "callout"
    expected_note = (config.notes_dir / "example.md").resolve()
    got = resolve(state, "webchat:callout", _NOW + timedelta(minutes=1))
    assert got == Target(note_path=expected_note, heading="Callout")


def test_action_rejects_note_outside_notes_dir(tmp_path: Path) -> None:
    """Unsafe note paths are rejected without enqueueing a turn (Issue #8841 AC 12)."""
    config = _host_config(tmp_path)
    handler = _RecordingHandler()
    job = ScheduleJob(
        id="callout",
        mode="scheduled",
        action="callout",
        notify="silent",
        action_args={
            "persona": "companion",
            "conversation_id": "webchat:callout",
            "note": "../outside.md",
            "heading": "Callout",
            "expires_in_minutes": 180,
        },
    )

    result = callout_action(job, handler=handler, config=config, now=lambda: _NOW)

    assert result.outcome == "failed"
    assert result.code == "ACTION_ARGS_INVALID"
    assert result.detail is not None and "job callout:" in result.detail
    assert handler.turns == []
    state = config.state_dir / "callout"
    assert resolve(state, "webchat:callout", _NOW) is None