"""Apply MARGINALIA_CALLOUT declarations to a note section."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from marginalia import DuplicateSectionError, append_to_section, check_edit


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
    missing = [key for key in ("note_path", "callout_heading") if key not in context]
    if missing:
        _host_fail(f"context missing keys: {', '.join(missing)}")
    note_path = context["note_path"]
    callout_heading = context["callout_heading"]
    if not isinstance(note_path, str) or not isinstance(callout_heading, str):
        _host_fail("context values must be strings")
    if not Path(note_path).is_absolute():
        _host_fail("note_path must be an absolute path")
    if not callout_heading.strip():
        _host_fail("callout_heading must be non-empty")
    return Path(note_path), callout_heading.strip()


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
    note_path, heading = _require_context(data)

    parsed = _validate_payload(data.get("payload"))
    if parsed is None:
        _emit("invalid callout payload")
    at, text = parsed

    if not note_path.is_file():
        _emit("skipped (note not found)")

    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        _emit("skipped (note not found)")

    block = f"{at}\n{text}"
    try:
        after = append_to_section(before, heading, block, level=2)
        violations = check_edit(before, after, [heading], level=2)
    except DuplicateSectionError as exc:
        _emit(f"skipped ({exc})")

    if violations:
        first = violations[0]
        _emit(f"skipped ({len(violations)} violation(s); first {first.kind} at line {first.line})")

    _write_note(note_path, after)
    _emit(f"Copied to {heading}.")


if __name__ == "__main__":
    main()