"""Shared helpers for skill apply modules."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

from marginalia.sections import _parse_spec


def host_fail(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(2)


def check_parent(heading: str, parent: str | None) -> None:
    """Fail as an input error when the parent is not shallower than the heading."""
    if parent is None:
        return
    try:
        _name, heading_level = _parse_spec(heading, 2)
        _parent_name, parent_level = _parse_spec(parent, 2)
    except ValueError as exc:
        host_fail(str(exc))
    if parent_level >= heading_level:
        host_fail("parent must be shallower than heading")


def emit(text: str, *, code: int = 0) -> NoReturn:
    print(json.dumps({"text": text, "artifacts": []}, ensure_ascii=False))
    raise SystemExit(code)


def load_input(path: str) -> dict[str, object]:
    if not path:
        host_fail("missing declaration input path")
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        host_fail(f"cannot read declaration input: {exc}")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        host_fail(f"declaration input is not JSON: {exc}")
    if not isinstance(parsed, dict):
        host_fail("declaration input must be a JSON object")
    return parsed


def write_note(path: Path, content: str) -> None:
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