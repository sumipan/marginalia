"""Apply MARGINALIA_OBSERVE declarations to a note file."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NoReturn

from marginalia import DuplicateSectionError, append_to_section, check_edit
from marginalia.observe import ack, digest
from marginalia.sections import _parse_spec
from marginalia.skills._io import check_parent, emit, host_fail, load_input, write_note

_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


def _optional_parent(context: dict[str, object], key: str) -> str | None:
    if key not in context:
        return None
    value = context[key]
    if not isinstance(value, str):
        host_fail(f"{key} must be a string")
    if not value.strip():
        host_fail(f"{key} must be non-empty")
    return value.strip()


def _forbidden_subheading_re(min_level: int) -> re.Pattern[str]:
    return re.compile(rf"^ {{0,3}}#{{{min_level},6}}(?: |$)")


def _require_context(data: dict[str, object]) -> tuple[str, str, str, str, str, str | None]:
    context = data.get("context")
    if not isinstance(context, dict):
        host_fail("context must be an object")
    keys = ("note_path", "review_heading", "observe_heading", "observe_state_dir", "persona_name")
    missing = [key for key in keys if key not in context]
    if missing:
        host_fail(f"context missing keys: {', '.join(missing)}")
    values = tuple(str(context[key]) for key in keys)
    note_path, review_heading, observe_heading, observe_state_dir, persona_name = values
    if not Path(note_path).is_absolute():
        host_fail("note_path must be an absolute path")
    if not review_heading.strip() or not observe_heading.strip() or not persona_name.strip():
        host_fail("review_heading, observe_heading, and persona_name must be non-empty")
    if not observe_state_dir.strip():
        host_fail("observe_state_dir must be non-empty")
    parent = _optional_parent(context, "observe_parent")
    return (
        note_path,
        review_heading.strip(),
        observe_heading.strip(),
        observe_state_dir.strip(),
        persona_name.strip(),
        parent,
    )


def _parse_payload(data: dict[str, object], *, min_subheading_level: int) -> tuple[str | None, str | None, str | None]:
    payload = data.get("payload")
    if not isinstance(payload, dict):
        return None, None, "payload must be an object"
    if payload.get("version") != 1:
        return None, None, "payload version must be 1"
    digest_hex = payload.get("digest")
    body = payload.get("body")
    if not isinstance(digest_hex, str) or not _DIGEST_RE.match(digest_hex):
        return None, None, "payload digest must be a 64-character hex string"
    if not isinstance(body, str):
        return None, None, "payload body must be a string"
    stripped = body.strip("\n")
    if not stripped.strip():
        return None, None, "payload body is empty"
    forbidden = _forbidden_subheading_re(min_subheading_level)
    for line in stripped.splitlines():
        if forbidden.match(line):
            return None, None, f"payload body must not contain subheading lines: {line!r}"
    return digest_hex, stripped, None


def main(input_path: str) -> NoReturn:
    data = load_input(input_path)
    note_path_str, review_heading, observe_heading, observe_state_dir, persona_name, parent = _require_context(data)
    check_parent(observe_heading, parent)
    _name, observe_level = _parse_spec(observe_heading, 2)

    digest_hex, body, payload_error = _parse_payload(data, min_subheading_level=observe_level + 1)
    if payload_error is not None:
        emit(payload_error)

    note_path = Path(note_path_str)
    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        emit(f"note not found: {note_path}")
    if not before.strip():
        emit("note is empty")

    writable = (review_heading, observe_heading)
    assert digest_hex is not None
    assert body is not None
    if digest(before, writable) != digest_hex:
        emit("note changed since check; not written")

    try:
        after = append_to_section(before, observe_heading, body + "\n", level=2, parent=parent)
        after = after.rstrip("\n") + "\n"
        violations = check_edit(before, after, writable)
    except DuplicateSectionError as exc:
        emit(str(exc))

    if violations:
        first = violations[0]
        emit(f"{len(violations)} violation(s); first {first.kind} at line {first.line}: {first.text!r}")

    write_note(note_path, after)
    ack(note_path, Path(observe_state_dir), digest_hex, writable=writable)
    emit(f"observation by {persona_name} written to {note_path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")