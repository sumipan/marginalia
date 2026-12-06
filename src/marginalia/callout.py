"""Conversation-scoped callout targets (media-agnostic)."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class Target:
    note_path: Path
    heading: str


def _require_tz(dt: datetime, label: str) -> None:
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise ValueError(f"{label} must be timezone-aware")


def _state_path(state_dir: Path) -> Path:
    return state_dir / "callouts.json"


def _load(state_dir: Path) -> dict[str, dict[str, str]]:
    path = _state_path(state_dir)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, dict):
            out[key] = value
    return out


def _write(state_dir: Path, data: dict[str, dict[str, str]]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    path = _state_path(state_dir)
    fd, tmp_name = tempfile.mkstemp(dir=state_dir, suffix=".marginalia.tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            json.dump(data, handle, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def register(state_dir: Path, conversation_id: str, target: Target, expires_at: datetime) -> None:
    _require_tz(expires_at, "expires_at")
    data = _load(state_dir)
    data[conversation_id] = {
        "note_path": str(target.note_path.resolve()),
        "heading": target.heading,
        "expires_at": expires_at.isoformat(),
    }
    _write(state_dir, data)


def resolve(state_dir: Path, conversation_id: str, now: datetime) -> Target | None:
    _require_tz(now, "now")
    entry = _load(state_dir).get(conversation_id)
    if entry is None:
        return None
    expires_raw = entry.get("expires_at", "")
    note_raw = entry.get("note_path", "")
    heading = entry.get("heading", "")
    if not isinstance(expires_raw, str) or not isinstance(note_raw, str) or not isinstance(heading, str):
        return None
    try:
        expires_at = datetime.fromisoformat(expires_raw)
    except ValueError:
        return None
    _require_tz(expires_at, "expires_at")
    if now >= expires_at:
        return None
    return Target(note_path=Path(note_raw), heading=heading)


def complete(state_dir: Path, conversation_id: str) -> None:
    data = _load(state_dir)
    if conversation_id not in data:
        return
    del data[conversation_id]
    _write(state_dir, data)


def expires_in_minutes(now: datetime, minutes: int) -> datetime:
    _require_tz(now, "now")
    if minutes <= 0:
        raise ValueError("minutes must be positive")
    return now + timedelta(minutes=minutes)