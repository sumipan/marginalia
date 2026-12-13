"""Scheduled review: pending notes and review action."""

from __future__ import annotations

import re
from pathlib import Path

from mltgnt.interfaces.id_map import to_conversation_id
from mltgnt.interfaces.turn import TurnHandler, TurnInput
from mltgnt.scheduler.models import ScheduleJob
from mltgnt.skill.outcome import Outcome

from marginalia.exceptions import DuplicateSectionError
from marginalia.host.config import HostConfig
from marginalia.sections import find_section

_HEADING_RE = re.compile(r"^( {0,3})(#{1,6}) +(.+)$")


def _subsection_present(section_text: str, persona_name: str) -> bool:
    for line in section_text.splitlines():
        match = _HEADING_RE.match(line)
        if match is None:
            continue
        if len(match.group(2)) != 3:
            continue
        title = match.group(3).strip()
        if title == persona_name:
            return True
    return False


def _persona_reviewed(text: str, review_heading: str, persona_name: str) -> bool:
    try:
        span = find_section(text, review_heading, level=2)
    except DuplicateSectionError:
        return False
    if span is None:
        return False
    start, end = span
    section_text = "\n".join(text.splitlines()[start:end])
    return _subsection_present(section_text, persona_name)


def pending_notes(notes_dir: Path, review_heading: str, persona_name: str) -> list[Path]:
    """Notes under notes_dir missing a ### persona_name subsection in ## review_heading."""
    root = notes_dir.resolve()
    if not root.is_dir():
        return []
    paths = sorted(root.rglob("*.md"))
    pending: list[Path] = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if _persona_reviewed(text, review_heading, persona_name):
            continue
        pending.append(path)
    return pending


def review_action(
    job: ScheduleJob,
    *,
    handler: TurnHandler,
    config: HostConfig,
) -> Outcome:
    """Run review turns for each pending note for job.action_args['persona']."""
    raw_persona = job.action_args.get("persona") if job.action_args else None
    persona = str(raw_persona).strip() if raw_persona is not None else ""
    if not persona:
        return Outcome.failed("ACTION_ARGS_INVALID", f"job {job.id}: persona is not set")

    lines: list[str] = []
    for note in pending_notes(config.notes_dir, config.review_heading, persona):
        rel = note.relative_to(config.notes_dir.resolve())
        turn = TurnInput(
            conversation_id=to_conversation_id("review", persona),
            text=f"note: {rel.as_posix()}\n\nReview this note.",
            persona_id=persona,
        )
        result = handler.handle(turn)
        lines.append(result.text)
    return Outcome.ok("\n".join(line for line in lines if line))