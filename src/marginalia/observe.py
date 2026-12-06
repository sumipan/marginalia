"""Note change observation: settle, digest, and seen-state without LLM."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

from marginalia.sections import _iter_headings, _section_end_line


@dataclass(frozen=True, slots=True)
class Change:
    digest: str
    added: str


def _writable_names(writable: Sequence[str]) -> set[str]:
    return {name.strip() for name in writable}


def human_content(text: str, writable: Sequence[str], *, level: int = 2) -> str:
    """Return note text with writable sections (heading and body) removed."""
    names = _writable_names(writable)
    lines = text.splitlines()
    skip: set[int] = set()
    for heading_line, line_level, name in _iter_headings(text):
        if line_level != level or name not in names:
            continue
        body_end = _section_end_line(text, heading_line, level)
        # Drop the heading line too: the skill may create the section, and that
        # must not count as a human change.
        skip.update(range(heading_line, body_end))
    kept = [line for index, line in enumerate(lines) if index not in skip]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept)


def digest(text: str, writable: Sequence[str], *, level: int = 2) -> str:
    """SHA-256 hex digest of human content."""
    payload = human_content(text, writable, level=level)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _state_path(state_dir: Path, note: Path) -> Path:
    key = hashlib.sha256(str(note.resolve()).encode("utf-8")).hexdigest()[:16]
    return state_dir / f"{key}.json"


def _load_state(path: Path) -> tuple[str, str] | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("version") != 1:
        return None
    stored_digest = raw.get("digest")
    stored_text = raw.get("text")
    if not isinstance(stored_digest, str) or not isinstance(stored_text, str):
        return None
    return stored_digest, stored_text


def _write_state(path: Path, note: Path, digest_hex: str, human: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "note": str(note.resolve()),
        "digest": digest_hex,
        "text": human,
    }
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".observe.tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _added_lines(previous: str, current: str) -> str:
    matcher = SequenceMatcher(a=previous.splitlines(), b=current.splitlines(), autojunk=False)
    lines: list[str] = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag not in ("insert", "replace"):
            continue
        lines.extend(current.splitlines()[j1:j2])
    return "\n".join(lines)


def _mtime_aware(note: Path, now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    mtime = datetime.fromtimestamp(note.stat().st_mtime, tz=now.tzinfo)
    return mtime


def check(
    note: Path,
    state_dir: Path,
    *,
    writable: Sequence[str],
    settle: timedelta,
    now: datetime,
) -> Change | None:
    """Return a pending human-content change after settle, or None."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    try:
        text = note.read_text(encoding="utf-8")
    except OSError:
        return None

    current = human_content(text, writable)
    current_digest = hashlib.sha256(current.encode("utf-8")).hexdigest()
    state_file = _state_path(state_dir, note)
    loaded = _load_state(state_file)
    seen_digest = loaded[0] if loaded else None
    previous_human = loaded[1] if loaded else ""

    if seen_digest is not None and current_digest == seen_digest:
        return None

    if now - _mtime_aware(note, now) < settle:
        return None

    added = _added_lines(previous_human, current)
    if not added:
        return None

    return Change(digest=current_digest, added=added)


def ack(note: Path, state_dir: Path, digest_hex: str, *, writable: Sequence[str]) -> bool:
    """Record seen state when digest still matches the note."""
    try:
        text = note.read_text(encoding="utf-8")
    except OSError:
        return False

    current = human_content(text, writable)
    current_digest = hashlib.sha256(current.encode("utf-8")).hexdigest()
    if current_digest != digest_hex:
        return False

    _write_state(_state_path(state_dir, note), note, current_digest, current)
    return True