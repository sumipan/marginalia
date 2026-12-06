"""Apply MARGINALIA_OBSERVE declarations to a note file."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from marginalia import DuplicateSectionError, append_to_section, check_edit
from marginalia.observe import ack, digest

_SUBHEADING_LINE_RE = re.compile(r"^ {0,3}#{3,6}(?: |$)")
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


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


def _require_context(data: dict[str, object]) -> tuple[str, str, str, str, str]:
    context = data.get("context")
    if not isinstance(context, dict):
        _host_fail("context must be an object")
    keys = ("note_path", "review_heading", "observe_heading", "observe_state_dir", "persona_name")
    missing = [key for key in keys if key not in context]
    if missing:
        _host_fail(f"context missing keys: {', '.join(missing)}")
    values = tuple(str(context[key]) for key in keys)
    note_path, review_heading, observe_heading, observe_state_dir, persona_name = values
    if not Path(note_path).is_absolute():
        _host_fail("note_path must be an absolute path")
    if not review_heading.strip() or not observe_heading.strip() or not persona_name.strip():
        _host_fail("review_heading, observe_heading, and persona_name must be non-empty")
    if not observe_state_dir.strip():
        _host_fail("observe_state_dir must be non-empty")
    return note_path, review_heading.strip(), observe_heading.strip(), observe_state_dir.strip(), persona_name.strip()


def _parse_payload(data: dict[str, object]) -> tuple[str | None, str | None, str | None]:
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
    for line in stripped.splitlines():
        if _SUBHEADING_LINE_RE.match(line):
            return None, None, f"payload body must not contain subheading lines: {line!r}"
    return digest_hex, stripped, None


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
    note_path_str, review_heading, observe_heading, observe_state_dir, persona_name = _require_context(data)
    note_path = Path(note_path_str)

    digest_hex, body, payload_error = _parse_payload(data)
    if payload_error is not None:
        _emit(payload_error)

    try:
        before = note_path.read_text(encoding="utf-8")
    except OSError:
        _emit(f"note not found: {note_path}")
    if not before.strip():
        _emit("note is empty")

    writable = (review_heading, observe_heading)
    assert digest_hex is not None
    assert body is not None
    if digest(before, writable) != digest_hex:
        _emit("note changed since check; not written")

    try:
        after = append_to_section(before, observe_heading, body + "\n", level=2)
        after = after.rstrip("\n") + "\n"
        violations = check_edit(before, after, [observe_heading])
    except DuplicateSectionError as exc:
        _emit(str(exc))

    if violations:
        first = violations[0]
        _emit(f"{len(violations)} violation(s); first {first.kind} at line {first.line}: {first.text!r}")

    _write_note(note_path, after)
    ack(note_path, Path(observe_state_dir), digest_hex, writable=writable)
    _emit(f"observation by {persona_name} written to {note_path}")


if __name__ == "__main__":
    main()