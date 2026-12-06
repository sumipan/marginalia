"""Apply MARGINALIA_GHOSTWRITE declarations to per-day note files."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

from marginalia import DuplicateSectionError, check_edit, replace_section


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


def _require_context(data: dict[str, object]) -> tuple[Path, str]:
    context = data.get("context")
    if not isinstance(context, dict):
        _host_fail("context must be an object")
    missing = [key for key in ("notes_dir", "ghostwrite_heading") if key not in context]
    if missing:
        _host_fail(f"context missing keys: {', '.join(missing)}")
    notes_dir = context["notes_dir"]
    ghostwrite_heading = context["ghostwrite_heading"]
    if not isinstance(notes_dir, str) or not isinstance(ghostwrite_heading, str):
        _host_fail("context values must be strings")
    if not Path(notes_dir).is_absolute():
        _host_fail("notes_dir must be an absolute path")
    if not ghostwrite_heading.strip():
        _host_fail("ghostwrite_heading must be non-empty")
    return Path(notes_dir), ghostwrite_heading.strip()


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


def _apply_one_day(
    notes_dir: Path,
    ghostwrite_heading: str,
    *,
    day: str,
    body: str,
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
        after = replace_section(before, ghostwrite_heading, normalized_body, level=2)
        violations = check_edit(before, after, [ghostwrite_heading], level=2)
    except DuplicateSectionError as exc:
        return f"{day}: skipped ({exc})"

    if violations:
        first = violations[0]
        return f"{day}: skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})"

    _write_note(path, after)
    return f"{day}: written"


def main() -> None:
    data = _load_input(sys.argv[1] if len(sys.argv) > 1 else "")
    notes_dir, ghostwrite_heading = _require_context(data)

    payload_error = _validate_payload(data.get("payload"))
    if payload_error is not None:
        _emit(payload_error)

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
            ),
        )

    _emit("\n".join(lines))


if __name__ == "__main__":
    main()