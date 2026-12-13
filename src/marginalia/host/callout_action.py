"""Scheduled callout: ask a question and register the conversation for the reply."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from mltgnt.interfaces.turn import TurnHandler, TurnInput
from mltgnt.scheduler.models import ScheduleJob
from mltgnt.skill.outcome import Outcome

from marginalia.callout import Target, complete, expires_in_minutes, register
from marginalia.host.config import HostConfig
from marginalia.host.turn import note_under

_CALLOUT_PROMPT = "Write one callout question."


def _callout_state_dir(config: HostConfig) -> Path:
    return config.state_dir / "callout"


def callout_action(
    job: ScheduleJob,
    *,
    handler: TurnHandler,
    config: HostConfig,
    now: Callable[[], datetime],
) -> Outcome:
    """Run one callout turn and register where the human reply should be copied."""
    args = job.action_args or {}
    persona = args.get("persona")
    conversation_id = args.get("conversation_id")
    note_rel = args.get("note")
    heading = args.get("heading")
    expires_in = args.get("expires_in_minutes")

    if not isinstance(persona, str) or not persona.strip():
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: persona is missing or invalid",
        )
    if not isinstance(conversation_id, str) or not conversation_id.strip():
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: conversation_id is missing or invalid",
        )
    if not isinstance(note_rel, str) or not note_rel.strip():
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: note is missing or invalid",
        )
    if not isinstance(heading, str) or not heading.strip():
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: heading is missing or invalid",
        )
    if isinstance(expires_in, bool) or not isinstance(expires_in, int) or expires_in <= 0:
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: expires_in_minutes must be a positive integer",
        )

    note_path = note_under(config.notes_dir, note_rel.strip())
    if note_path is None:
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: note is outside notes_dir or does not exist",
        )

    cid = conversation_id.strip()
    state = _callout_state_dir(config)
    complete(state, cid)

    turn = TurnInput(
        conversation_id=cid,
        text=_CALLOUT_PROMPT,
        persona_id=persona.strip(),
    )
    result = handler.handle(turn)

    at = now()
    register(
        state,
        cid,
        Target(note_path=note_path, heading=heading.strip()),
        expires_in_minutes(at, expires_in),
    )
    return Outcome.ok(result.text)