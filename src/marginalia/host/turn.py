"""One-turn handling: note targeting, prompt extension, declaration postprocess."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from uuid import uuid4

from mltgnt.agent.persona_turn import EnqueueFn, PersonaTurnConfig, PersonaTurnHandler
from mltgnt.interfaces.turn import TurnHandler, TurnInput, TurnResult
from mltgnt.persona import load_persona
from mltgnt.skill import discover, load
from mltgnt.skill.declarations import (
    DeclarationResult,
    DeclaredLine,
    run_declaration,
    split_declarations,
)

from marginalia.callout import complete, resolve
from marginalia.host.config import HostConfig

CONTEXT_KEYS = frozenset(
    {
        "note_path",
        "review_heading",
        "append_heading",
        "observe_heading",
        "observe_state_dir",
        "persona_name",
        "callout_heading",
    },
)

_NOTE_LINE_RE = re.compile(r"^note:\s*(.+)\s*$", re.IGNORECASE)


def note_under(notes_dir: Path, rel: str) -> Path | None:
    """Return resolved note path when rel is safe and the file exists under notes_dir."""
    rel = rel.strip()
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        return None
    notes_root = notes_dir.resolve()
    candidate = (notes_root / rel).resolve()
    try:
        candidate.relative_to(notes_root)
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


def target_note(turn: TurnInput, notes_dir: Path) -> Path | None:
    """Return the note path from the first ``note: <relative>`` line, if valid."""
    for line in (turn.text or "").splitlines():
        match = _NOTE_LINE_RE.match(line.strip())
        if not match:
            continue
        return note_under(notes_dir, match.group(1))
    return None


def _skills_for_persona(config: HostConfig, persona_name: str) -> dict:
    registry = discover([config.skills_dir])
    persona = load_persona(persona_name, persona_dir=config.agents_dir)
    allowed = frozenset(persona.fm.skills)
    return {name: meta for name, meta in registry.items() if name in allowed}


def _append_parts(parts: list[str], block: str) -> None:
    block = block.strip()
    if block:
        parts.append(block)


def _declaration_display_name(decl: DeclaredLine) -> str:
    if decl.declaration.name == "MARGINALIA_CALLOUT":
        return "callout"
    return decl.declaration.name


def _declaration_line(decl: DeclaredLine, result: DeclarationResult) -> str:
    name = _declaration_display_name(decl)
    if decl.mark == "unreadable":
        return f"{name}: unreadable"
    if decl.mark == "not_allowed":
        return f"{name}: not_allowed"
    if result.status == "done":
        return result.text.strip()
    if result.status == "unreadable":
        return f"{name}: unreadable"
    if result.status == "not_allowed":
        return f"{name}: not_allowed"
    return f"{name}: failed"


def _callout_declared_line(config: HostConfig, *, payload: dict[str, object]) -> DeclaredLine | None:
    registry = discover([config.skills_dir])
    meta = registry.get("callout")
    if meta is None:
        return None
    for decl in meta.declarations:
        if decl.name == "MARGINALIA_CALLOUT":
            return DeclaredLine(
                skill="callout",
                skill_dir=meta.path.parent,
                declaration=decl,
                payload=payload,
                raw="",
                mark="ok",
            )
    return None


class _CalloutAwareHandler:
    def __init__(
        self,
        inner: PersonaTurnHandler,
        *,
        config: HostConfig,
        jobs_dir: Path,
        done_dir: Path,
        now: Callable[[], datetime],
    ) -> None:
        self._inner = inner
        self._config = config
        self._jobs_dir = jobs_dir
        self._done_dir = done_dir
        self._now = now
        self._callout_state = config.state_dir / "callout"

    def handle(self, turn: TurnInput) -> TurnResult:
        at = self._now()
        target = resolve(self._callout_state, turn.conversation_id, at)
        if target is None:
            return self._inner.handle(turn)

        payload = {
            "version": 1,
            "text": turn.text or "",
            "at": at.strftime("%Y-%m-%d %H:%M"),
        }
        line = _callout_declared_line(self._config, payload=payload)
        if line is None:
            return TurnResult(kind="reply", text="callout: failed")

        context = {
            "note_path": str(target.note_path),
            "callout_heading": target.heading,
        }
        result = run_declaration(
            line,
            context=context,
            jobs_dir=self._jobs_dir,
            exec_done_dir=self._done_dir,
            timeout=120,
            idempotency_key=f"callout-{uuid4().hex}",
        )
        if result.status == "done":
            complete(self._callout_state, turn.conversation_id)
            return TurnResult(kind="reply", text=result.text)
        return TurnResult(kind="reply", text="callout: failed")


def build_turn_handler(
    config: HostConfig,
    *,
    enqueue: EnqueueFn | None = None,
    now: Callable[[], datetime] | None = None,
) -> TurnHandler:
    """Build a TurnHandler wired to marginalia host paths and declarations."""
    jobs_dir = config.jobs_dir
    jobs_dir.mkdir(parents=True, exist_ok=True)
    done_dir = jobs_dir / "done"
    done_dir.mkdir(parents=True, exist_ok=True)

    clock = now or (lambda: datetime.now().astimezone())

    turn_config = PersonaTurnConfig(
        persona_dir=config.agents_dir,
        jobs_dir=jobs_dir,
        exec_done_dir=done_dir,
        memory=None,
    )

    def resolve_persona(turn: TurnInput) -> str:
        if turn.persona_id:
            return turn.persona_id
        return config.webchat_persona

    def extend_prompt(turn: TurnInput) -> str:
        name = resolve_persona(turn)
        persona = load_persona(name, persona_dir=config.agents_dir)
        parts: list[str] = []
        registry = discover([config.skills_dir])
        for skill_name in persona.fm.skills:
            meta = registry.get(skill_name)
            if meta is None:
                continue
            skill = load(meta)
            _append_parts(parts, skill.body)
        note = target_note(turn, config.notes_dir)
        if note is not None:
            try:
                body = note.read_text(encoding="utf-8")
            except OSError:
                body = ""
            rel = note.relative_to(config.notes_dir.resolve())
            _append_parts(parts, f"note_path: {rel}\n\n{body}")
        return "\n\n".join(parts)

    def postprocess(turn: TurnInput, reply: str) -> TurnResult | str:
        persona_name = resolve_persona(turn)
        skills = _skills_for_persona(config, persona_name)
        allowed_skills = frozenset(name for name in skills if name != "callout")
        body, declared = split_declarations(reply or "", skills, allowed=allowed_skills)
        body = body.rstrip()
        note = target_note(turn, config.notes_dir)
        append_lines: list[str] = []
        for index, line in enumerate(declared):
            if note is None:
                append_lines.append(
                    f"{line.declaration.name}: skipped (no target note; "
                    'start the message with "note: <path>")'
                )
                continue
            context = {
                "note_path": str(note),
                "review_heading": config.review_heading,
                "append_heading": config.append_heading,
                "observe_heading": config.observe_heading,
                "observe_state_dir": str(config.observe_state_dir / persona_name),
                "persona_name": persona_name,
            }
            result = run_declaration(
                line,
                context=context,
                jobs_dir=jobs_dir,
                exec_done_dir=done_dir,
                timeout=120,
                idempotency_key=f"decl-{uuid4().hex}-{index}",
            )
            text = _declaration_line(line, result)
            if text:
                append_lines.append(text)
        if append_lines:
            combined = body
            if combined:
                combined = f"{combined}\n\n" + "\n".join(append_lines)
            else:
                combined = "\n".join(append_lines)
            return TurnResult(kind="reply", text=combined)
        return TurnResult(kind="reply", text=body)

    handler_class = (
        PersonaTurnHandler if enqueue is None else partial(PersonaTurnHandler, enqueue=enqueue)
    )
    inner = handler_class(
        turn_config,
        resolve_persona=resolve_persona,
        extend_prompt=extend_prompt,
        postprocess=postprocess,
    )
    return _CalloutAwareHandler(
        inner,
        config=config,
        jobs_dir=jobs_dir,
        done_dir=done_dir,
        now=clock,
    )