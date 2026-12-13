"""Scheduled observe: settled note changes trigger persona turns."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from mltgnt.interfaces.id_map import to_conversation_id
from mltgnt.interfaces.turn import TurnHandler, TurnInput
from mltgnt.scheduler.models import ScheduleJob
from mltgnt.skill.outcome import Outcome

from marginalia.host.config import HostConfig
from marginalia.observe import check


def observe_action(
    job: ScheduleJob,
    *,
    handler: TurnHandler,
    config: HostConfig,
    now: Callable[[], datetime] | None = None,
) -> Outcome:
    """Run observe turns for each note with a settled human-content change."""
    clock = now or (lambda: datetime.now(UTC))
    raw_persona = job.action_args.get("persona") if job.action_args else None
    raw_settle = job.action_args.get("settle_minutes") if job.action_args else None
    persona = str(raw_persona).strip() if raw_persona is not None else ""
    if not persona:
        return Outcome.failed("ACTION_ARGS_INVALID", f"job {job.id}: persona is not set")
    if isinstance(raw_settle, bool) or not isinstance(raw_settle, int) or raw_settle <= 0:
        return Outcome.failed(
            "ACTION_ARGS_INVALID",
            f"job {job.id}: settle_minutes must be a positive integer",
        )

    state_root = config.observe_state_dir / persona
    settle = timedelta(minutes=int(raw_settle))
    writable = (config.review_heading, config.observe_heading)
    current = clock()
    lines: list[str] = []
    notes_root = config.notes_dir.resolve()
    if not notes_root.is_dir():
        return Outcome.ok()

    for note in sorted(notes_root.glob("*.md")):
        change = check(
            note,
            state_root,
            writable=writable,
            settle=settle,
            now=current,
        )
        if change is None:
            continue
        rel = note.relative_to(notes_root)
        payload = json.dumps(
            {"version": 1, "digest": change.digest, "added": change.added},
            ensure_ascii=False,
        )
        turn = TurnInput(
            conversation_id=to_conversation_id("observe", persona),
            text=f"note: {rel.as_posix()}\n\nReact to this change.\n\n{payload}",
            persona_id=persona,
        )
        result = handler.handle(turn)
        lines.append(result.text)
    return Outcome.ok("\n".join(line for line in lines if line))