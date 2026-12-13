"""Scheduled observe action for the minimal host (Issue #8839)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")

from mltgnt.interfaces.turn import TurnInput, TurnResult
from mltgnt.scheduler.models import ScheduleJob

from marginalia.host.config import HostConfig
from marginalia.host.watch import observe_action
from marginalia.observe import ack, check

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILLS_DIR = _REPO_ROOT / "skills"
_WRITABLE = ("Review", "Observations")
_SETTLE = timedelta(minutes=5)
_TZ = UTC


class _RecordingHandler:
    def __init__(self) -> None:
        self.turns: list[TurnInput] = []

    def handle(self, turn: TurnInput) -> TurnResult:
        self.turns.append(turn)
        return TurnResult(kind="reply", text="ok")


def _host_config(tmp_path: Path) -> HostConfig:
    notes = tmp_path / "notes"
    notes.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    agents = tmp_path / "agents"
    agents.mkdir()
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


def _touch(path: Path, when: datetime) -> None:
    import os

    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    os.utime(path, (when.timestamp(), when.timestamp()))


def test_observe_action_runs_one_turn_per_changed_note(tmp_path: Path) -> None:
    """One turn per settled change; unchanged notes are skipped (Issue #8839 AC 7)."""
    config = _host_config(tmp_path)
    observe_state = config.observe_state_dir / "reader"
    observe_state.mkdir(parents=True)
    now = datetime(2026, 3, 1, 12, 0, tzinfo=_TZ)

    quiet = config.notes_dir / "quiet.md"
    quiet.write_text("Still.\n", encoding="utf-8")
    _touch(quiet, now - _SETTLE)
    change = check(quiet, observe_state, writable=_WRITABLE, settle=_SETTLE, now=now)
    assert change is not None
    assert ack(quiet, observe_state, change.digest, writable=_WRITABLE)

    changed = config.notes_dir / "changed.md"
    changed.write_text("New line.\n", encoding="utf-8")
    _touch(changed, now - _SETTLE)

    handler = _RecordingHandler()
    job = ScheduleJob(
        id="observe-reader",
        mode="interval",
        action="observe",
        notify="silent",
        action_args={"persona": "reader", "settle_minutes": 5},
    )
    outcome = observe_action(job, handler=handler, config=config, now=lambda: now)
    assert outcome.outcome == "ok"
    assert len(handler.turns) == 1
    turn = handler.turns[0]
    assert turn.persona_id == "reader"
    assert turn.text.startswith("note: changed.md\n\nReact to this change.\n\n")
    payload = json.loads(turn.text.split("\n\nReact to this change.\n\n", 1)[1])
    assert payload["version"] == 1
    assert "digest" in payload and "added" in payload


def test_observe_action_fails_on_invalid_args(tmp_path: Path) -> None:
    """Invalid persona or settle_minutes yields ACTION_ARGS_INVALID without handler calls."""
    config = _host_config(tmp_path)
    handler = _RecordingHandler()
    now = datetime(2026, 3, 1, 12, 0, tzinfo=_TZ)

    missing_persona = ScheduleJob(
        id="observe-no-persona",
        mode="interval",
        action="observe",
        notify="silent",
        action_args={"settle_minutes": 5},
    )
    r1 = observe_action(missing_persona, handler=handler, config=config, now=lambda: now)
    assert r1.outcome == "failed"
    assert r1.code == "ACTION_ARGS_INVALID"
    assert handler.turns == []

    bad_settle = ScheduleJob(
        id="observe-bad-settle",
        mode="interval",
        action="observe",
        notify="silent",
        action_args={"persona": "reader", "settle_minutes": 0},
    )
    r2 = observe_action(bad_settle, handler=handler, config=config, now=lambda: now)
    assert r2.outcome == "failed"
    assert r2.code == "ACTION_ARGS_INVALID"
    assert handler.turns == []