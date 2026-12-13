"""Apply MARGINALIA_GHOSTWRITE declarations to per-day note files."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import NoReturn

from marginalia import DuplicateSectionError, check_edit, replace_section
from marginalia.skills._io import (
    check_parent,
    emit,
    host_fail,
    load_input,
    optional_context,
    require_context,
    write_note,
)


def _require_context(data: dict[str, object]) -> tuple[Path, str, str | None]:
    notes_dir, ghostwrite_heading = require_context(data, "notes_dir", "ghostwrite_heading")
    if not Path(notes_dir).is_absolute():
        host_fail("notes_dir must be an absolute path")
    parent = optional_context(data, "ghostwrite_parent")
    return Path(notes_dir), ghostwrite_heading, parent


def _valid_calendar_date(value: str) -> bool:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _validate_payload(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return "payload must be an object"
    if payload.get("version") != 1:
        return "payload version must be 1"
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return "payload items must be a non-empty list"
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            return "each item must be an object"
        day = item.get("date")
        body = item.get("body")
        if not isinstance(day, str) or not _valid_calendar_date(day):
            return "item date must be a real YYYY-MM-DD date"
        if day in seen:
            return "duplicate item dates are not allowed"
        seen.add(day)
        if not isinstance(body, str) or not body.strip("\n").strip():
            return "item body must be a non-empty string"
    return None


def _apply_one_day(
    notes_dir: Path,
    ghostwrite_heading: str,
    *,
    day: str,
    body: str,
    parent: str | None,
) -> str:
    path = notes_dir / f"{day}.md"
    if not path.is_file():
        return f"{day}: skipped (note not found)"

    try:
        with open(path, encoding="utf-8", newline="") as handle:
            before = handle.read()
    except OSError:
        return f"{day}: skipped (note not found)"

    normalized_body = body.strip("\n")
    try:
        after = replace_section(before, ghostwrite_heading, normalized_body, level=2, parent=parent)
        violations = check_edit(before, after, [ghostwrite_heading])
    except DuplicateSectionError as exc:
        return f"{day}: skipped ({exc})"

    if violations:
        first = violations[0]
        return f"{day}: skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})"

    write_note(path, after)
    return f"{day}: written"


def main(input_path: str) -> NoReturn:
    data = load_input(input_path)
    notes_dir, ghostwrite_heading, parent = _require_context(data)
    check_parent(ghostwrite_heading, parent)

    payload_error = _validate_payload(data.get("payload"))
    if payload_error is not None:
        emit(payload_error)

    items = data["payload"]["items"]  # type: ignore[index]
    lines: list[str] = []
    for item in items:
        day = item["date"]
        body = item["body"]
        lines.append(
            _apply_one_day(
                notes_dir,
                ghostwrite_heading,
                day=str(day),
                body=str(body),
                parent=parent,
            ),
        )

    emit("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")