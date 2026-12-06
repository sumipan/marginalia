"""Apply MARGINALIA_APPEND declarations to a note file."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NoReturn

from marginalia import DuplicateSectionError, append_to_section, check_edit, find_section
from marginalia.skills._io import check_parent, emit, host_fail, load_input, write_note

_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _optional_parent(context: dict[str, object], key: str) -> str | None:
    if key not in context:
        return None
    value = context[key]
    if not isinstance(value, str):
        host_fail(f"{key} must be a string")
    if not value.strip():
        host_fail(f"{key} must be non-empty")
    return value.strip()


def _require_context(data: dict[str, object]) -> tuple[str, str, str | None]:
    context = data.get("context")
    if not isinstance(context, dict):
        host_fail("context must be an object")
    missing = [key for key in ("note_path", "append_heading") if key not in context]
    if missing:
        host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    append_heading = context["append_heading"]
    if not isinstance(note_path, str) or not isinstance(append_heading, str):
        host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        host_fail("note_path must be an absolute path")
    if not append_heading.strip():
        host_fail("append_heading must be non-empty")
    parent = _optional_parent(context, "append_parent")
    return note_path, append_heading.strip(), parent


def _valid_time(value: object) -> bool:
    return isinstance(value, str) and (value == "" or _TIME_RE.match(value) is not None)


def _valid_entry(entry: object) -> tuple[str, str] | None:
    if not isinstance(entry, dict):
        return None
    time_value = entry.get("time")
    text_value = entry.get("text")
    if not _valid_time(time_value):
        return None
    if not isinstance(text_value, str):
        return None
    stripped = text_value.strip()
    if not stripped or "\n" in text_value or "\r" in text_value:
        return None
    return str(time_value), stripped


def _parse_payload(data: dict[str, object]) -> tuple[list[tuple[str, str]] | None, str | None]:
    payload = data.get("payload")
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    if payload.get("version") != 1:
        return None, "payload version must be 1"
    entries = payload.get("entries")
    if not isinstance(entries, list) or not (1 <= len(entries) <= 7):
        return None, "payload entries must be a list of 1 to 7 items"
    parsed: list[tuple[str, str]] = []
    for entry in entries:
        item = _valid_entry(entry)
        if item is None:
            return None, "payload entries must have valid time and text"
        parsed.append(item)
    return parsed, None


def _format_line(time_value: str, text: str) -> str:
    if time_value:
        return f"- {time_value} {text}"
    return f"- {text}"


def _existing_lines(text: str, append_heading: str) -> set[str]:
    span = find_section(text, append_heading, level=2)
    if span is None:
        return set()
    start, end = span
    lines = text.splitlines()[start:end]
    return {line.rstrip() for line in lines if line.strip()}


def _dedupe_lines(
    entries: list[tuple[str, str]],
    existing: set[str],
) -> tuple[list[str], int]:
    seen: set[str] = set(existing)
    lines: list[str] = []
    skipped = 0
    for time_value, text in entries:
        line = _format_line(time_value, text)
        normalized = line.rstrip()
        if normalized in seen:
            skipped += 1
            continue
        seen.add(normalized)
        lines.append(line)
    return lines, skipped


def main(input_path: str) -> NoReturn:
    data = load_input(input_path)
    note_path_str, append_heading, parent = _require_context(data)
    check_parent(append_heading, parent)

    entries, payload_error = _parse_payload(data)
    if payload_error is not None:
        emit(payload_error)

    note_path = Path(note_path_str)
    if not note_path.is_file():
        emit("note not found")

    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        emit("note not found")

    assert entries is not None
    try:
        existing = _existing_lines(before, append_heading)
    except DuplicateSectionError as exc:
        emit(f"skipped ({exc})")
    lines, dup_skipped = _dedupe_lines(entries, existing)
    if not lines:
        emit("nothing to append")

    try:
        after = append_to_section(before, append_heading, "\n".join(lines), level=2, parent=parent)
        violations = check_edit(before, after, [append_heading])
    except DuplicateSectionError as exc:
        emit(f"skipped ({exc})")

    if violations:
        first = violations[0]
        emit(f"skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})")

    write_note(note_path, after)
    message = f"appended {len(lines)} line(s)"
    if dup_skipped:
        message += f" ({dup_skipped} duplicate(s) skipped)"
    emit(message)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")