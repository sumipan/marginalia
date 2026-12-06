"""Apply MARGINALIA_REVIEW declarations to a note file."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from marginalia import DuplicateSectionError, append_to_section, check_edit, find_section, replace_section

_SUBHEADING_LINE_RE = re.compile(r"^ {0,3}#{3,6}(?: |$)")


def _host_fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def _emit(text: str, *, code: int = 0) -> None:
    print(json.dumps({"text": text, "artifacts": []}, ensure_ascii=False))
    raise SystemExit(code)


def _load_input(path: str) -> dict[str, object]:
    if not path:
        _host_fail("missing declaration input path")
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        _host_fail(f"cannot read declaration input: {exc}")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        _host_fail(f"declaration input is not JSON: {exc}")
    if not isinstance(parsed, dict):
        _host_fail("declaration input must be a JSON object")
    return parsed


def _require_context(data: dict[str, object]) -> tuple[str, str, str]:
    context = data.get("context")
    if not isinstance(context, dict):
        _host_fail("context must be an object")
    missing = [key for key in ("note_path", "review_heading", "persona_name") if key not in context]
    if missing:
        _host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    review_heading = context["review_heading"]
    persona_name = context["persona_name"]
    if not all(isinstance(value, str) for value in (note_path, review_heading, persona_name)):
        _host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        _host_fail("note_path must be an absolute path")
    if not review_heading.strip() or not persona_name.strip():
        _host_fail("review_heading and persona_name must be non-empty")
    return note_path, review_heading.strip(), persona_name.strip()


def _parse_payload(data: dict[str, object]) -> tuple[str | None, str | None]:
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
    for line in stripped.splitlines():
        if _SUBHEADING_LINE_RE.match(line):
            return None, f"payload body must not contain subheading lines: {line!r}"
    return stripped, None


def _apply_review(text: str, review_heading: str, persona_name: str, body: str) -> str:
    span = find_section(text, review_heading, level=2)
    persona_block = f"### {persona_name}\n{body}"
    if span is None:
        return append_to_section(text, review_heading, persona_block, level=2)
    start, end = span
    lines = text.splitlines()
    section_body = "\n".join(lines[start:end])
    new_section_body = replace_section(section_body, persona_name, body, level=3)
    return replace_section(text, review_heading, new_section_body, level=2)


def _write_note(path: Path, content: str) -> None:
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=directory, suffix=".marginalia.tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def main() -> None:
    data = _load_input(sys.argv[1] if len(sys.argv) > 1 else "")
    note_path_str, review_heading, persona_name = _require_context(data)
    note_path = Path(note_path_str)

    body, payload_error = _parse_payload(data)
    if payload_error is not None:
        _emit(payload_error)

    try:
        with open(note_path, encoding="utf-8", newline="") as handle:
            before = handle.read()
    except OSError:
        _emit(f"note not found: {note_path}")
    if not before.strip():
        _emit("note is empty")

    try:
        after = _apply_review(before, review_heading, persona_name, body or "")
        violations = check_edit(before, after, [review_heading], level=2)
    except DuplicateSectionError as exc:
        _emit(str(exc))

    if violations:
        first = violations[0]
        _emit(
            f"{len(violations)} violation(s); first {first.kind} at line {first.line}: {first.text!r}",
        )

    _write_note(note_path, after)
    _emit(f"review by {persona_name} written to {note_path}")


if __name__ == "__main__":
    main()