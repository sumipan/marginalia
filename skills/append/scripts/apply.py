"""Apply MARGINALIA_APPEND declarations to a note file."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from marginalia import DuplicateSectionError, append_to_section, check_edit, find_section

_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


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


def _require_context(data: dict[str, object]) -> tuple[str, str]:
    context = data.get("context")
    if not isinstance(context, dict):
        _host_fail("context must be an object")
    missing = [key for key in ("note_path", "append_heading") if key not in context]
    if missing:
        _host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    append_heading = context["append_heading"]
    if not isinstance(note_path, str) or not isinstance(append_heading, str):
        _host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        _host_fail("note_path must be an absolute path")
    if not append_heading.strip():
        _host_fail("append_heading must be non-empty")
    return note_path, append_heading.strip()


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
    note_path_str, append_heading = _require_context(data)

    entries, payload_error = _parse_payload(data)
    if payload_error is not None:
        _emit(payload_error)

    note_path = Path(note_path_str)
    if not note_path.is_file():
        _emit("note not found")

    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        _emit("note not found")

    assert entries is not None
    try:
        existing = _existing_lines(before, append_heading)
    except DuplicateSectionError as exc:
        _emit(f"skipped ({exc})")
    lines, dup_skipped = _dedupe_lines(entries, existing)
    if not lines:
        _emit("nothing to append")

    try:
        after = append_to_section(before, append_heading, "\n".join(lines), level=2)
        violations = check_edit(before, after, [append_heading], level=2)
    except DuplicateSectionError as exc:
        _emit(f"skipped ({exc})")

    if violations:
        first = violations[0]
        _emit(f"skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})")

    _write_note(note_path, after)
    message = f"appended {len(lines)} line(s)"
    if dup_skipped:
        message += f" ({dup_skipped} duplicate(s) skipped)"
    _emit(message)


if __name__ == "__main__":
    main()