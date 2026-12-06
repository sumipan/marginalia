"""Apply MARGINALIA_CALLOUT declarations to a note section."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import NoReturn

from marginalia import DuplicateSectionError, append_to_section, check_edit
from marginalia.skills._io import check_parent, emit, host_fail, load_input, write_note


def _optional_parent(context: dict[str, object], key: str) -> str | None:
    if key not in context:
        return None
    value = context[key]
    if not isinstance(value, str):
        host_fail(f"{key} must be a string")
    if not value.strip():
        host_fail(f"{key} must be non-empty")
    return value.strip()


def _require_context(data: dict[str, object]) -> tuple[Path, str, str | None]:
    context = data.get("context")
    if not isinstance(context, dict):
        host_fail("context must be an object")
    missing = [key for key in ("note_path", "callout_heading") if key not in context]
    if missing:
        host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    callout_heading = context["callout_heading"]
    if not isinstance(note_path, str) or not isinstance(callout_heading, str):
        host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        host_fail("note_path must be an absolute path")
    if not callout_heading.strip():
        host_fail("callout_heading must be non-empty")
    parent = _optional_parent(context, "callout_parent")
    return Path(note_path), callout_heading.strip(), parent


def _validate_payload(payload: object) -> tuple[str, str] | None:
    if not isinstance(payload, dict):
        return None
    if payload.get("version") != 1:
        return None
    text = payload.get("text")
    at = payload.get("at")
    if not isinstance(text, str) or not text:
        return None
    if not isinstance(at, str):
        return None
    return at, text


def main(input_path: str) -> NoReturn:
    data = load_input(input_path)
    note_path, heading, parent = _require_context(data)
    check_parent(heading, parent)

    parsed = _validate_payload(data.get("payload"))
    if parsed is None:
        emit("invalid callout payload")
    at, text = parsed

    if not note_path.is_file():
        emit("skipped (note not found)")

    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        emit("skipped (note not found)")

    block = f"{at}\n{text}"
    try:
        after = append_to_section(before, heading, block, level=2, parent=parent)
        violations = check_edit(before, after, [heading])
    except DuplicateSectionError as exc:
        emit(f"skipped ({exc})")

    if violations:
        first = violations[0]
        emit(f"skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})")

    write_note(note_path, after)
    emit(f"Copied to {heading}.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")