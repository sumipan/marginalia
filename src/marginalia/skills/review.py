"""Apply MARGINALIA_REVIEW declarations to a note file."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NoReturn

from marginalia import DuplicateSectionError, append_to_section, check_edit, find_section, replace_section
from marginalia.sections import _parse_spec
from marginalia.skills._io import check_parent, emit, host_fail, load_input, write_note


def _forbidden_subheading_re(min_level: int) -> re.Pattern[str]:
    return re.compile(rf"^ {{0,3}}#{{{min_level},6}}(?: |$)")


def _require_context(data: dict[str, object]) -> tuple[str, str, str, str | None]:
    context = data.get("context")
    if not isinstance(context, dict):
        host_fail("context must be an object")
    missing = [key for key in ("note_path", "review_heading", "persona_name") if key not in context]
    if missing:
        host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    review_heading = context["review_heading"]
    persona_name = context["persona_name"]
    if not all(isinstance(value, str) for value in (note_path, review_heading, persona_name)):
        host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        host_fail("note_path must be an absolute path")
    if not review_heading.strip() or not persona_name.strip():
        host_fail("review_heading and persona_name must be non-empty")
    parent = _optional_parent(context, "review_parent")
    return note_path, review_heading.strip(), persona_name.strip(), parent


def _optional_parent(context: dict[str, object], key: str) -> str | None:
    if key not in context:
        return None
    value = context[key]
    if not isinstance(value, str):
        host_fail(f"{key} must be a string")
    if not value.strip():
        host_fail(f"{key} must be non-empty")
    return value.strip()


def _parse_payload(data: dict[str, object], *, min_subheading_level: int) -> tuple[str | None, str | None]:
    payload = data.get("payload")
    if not isinstance(payload, dict):
        return None, "payload must be an object"
    if payload.get("version") != 1:
        return None, "payload version must be 1"
    body = payload.get("body")
    if not isinstance(body, str):
        return None, "payload body must be a string"
    stripped = body.strip("\n")
    if not stripped.strip():
        return None, "payload body is empty"
    forbidden = _forbidden_subheading_re(min_subheading_level)
    for line in stripped.splitlines():
        if forbidden.match(line):
            return None, f"payload body must not contain subheading lines: {line!r}"
    return stripped, None


def _apply_review(
    text: str,
    review_heading: str,
    persona_name: str,
    body: str,
    *,
    parent: str | None,
) -> str:
    _name, review_level = _parse_spec(review_heading, 2)
    persona_level = review_level + 1
    persona_block = f"{'#' * persona_level} {persona_name}\n{body}"
    span = find_section(text, review_heading, level=2)
    if span is None:
        return append_to_section(text, review_heading, persona_block, level=2, parent=parent)
    start, end = span
    lines = text.splitlines()
    section_body = "\n".join(lines[start:end])
    new_section_body = replace_section(section_body, persona_name, body, level=persona_level)
    return replace_section(text, review_heading, new_section_body, level=2, parent=parent)


def main(input_path: str) -> NoReturn:
    data = load_input(input_path)
    note_path_str, review_heading, persona_name, parent = _require_context(data)
    check_parent(review_heading, parent)
    _name, review_level = _parse_spec(review_heading, 2)
    if review_level >= 6:
        host_fail("review_heading must be shallower than level 6")

    body, payload_error = _parse_payload(data, min_subheading_level=review_level + 1)
    if payload_error is not None:
        emit(payload_error)

    note_path = Path(note_path_str)
    try:
        with open(note_path, encoding="utf-8", newline="") as handle:
            before = handle.read()
    except OSError:
        emit(f"note not found: {note_path}")
    if not before.strip():
        emit("note is empty")

    try:
        after = _apply_review(before, review_heading, persona_name, body or "", parent=parent)
        violations = check_edit(before, after, [review_heading])
    except DuplicateSectionError as exc:
        emit(str(exc))

    if violations:
        first = violations[0]
        emit(f"{len(violations)} violation(s); first {first.kind} at line {first.line}: {first.text!r}")

    write_note(note_path, after)
    emit(f"review by {persona_name} written to {note_path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")