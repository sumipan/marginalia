"""Verify edits stay within writable section bodies."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from marginalia.exceptions import DuplicateSectionError
from marginalia.sections import (
    _iter_headings,
    _matching_heading_indices,
    _section_end_line,
)

_BODY_TOKEN = object()


@dataclass(frozen=True, slots=True)
class Violation:
    kind: Literal["removed", "changed", "inserted"]
    line: int
    text: str


def _writable_names(writable: Sequence[str]) -> set[str]:
    return {name.strip() for name in writable}


def _ensure_no_duplicate_writable(text: str, writable: set[str], level: int) -> None:
    for name in writable:
        if len(_matching_heading_indices(text, name, level)) > 1:
            raise DuplicateSectionError(f"duplicate writable section heading: {name!r}")


def _writable_spans(text: str, writable: set[str], level: int) -> list[tuple[int, int, int]]:
    spans: list[tuple[int, int, int]] = []
    for heading_line, line_level, name in _iter_headings(text):
        if line_level != level or name not in writable:
            continue
        body_start = heading_line + 1
        body_end = _section_end_line(text, heading_line, level)
        spans.append((heading_line, body_start, body_end))
    return spans


def _protected_view(text: str, writable: set[str], level: int) -> tuple[list[object], list[int]]:
    lines = text.splitlines()
    skip: set[int] = set()
    token_at: dict[int, object] = {}
    for _heading_line, body_start, body_end in _writable_spans(text, writable, level):
        for index in range(body_start, body_end):
            skip.add(index)
        if body_end > body_start:
            token_at[body_start] = _BODY_TOKEN

    protected: list[object] = []
    line_map: list[int] = []
    for index, line in enumerate(lines):
        if index in skip:
            if index in token_at:
                protected.append(_BODY_TOKEN)
                line_map.append(index + 1)
            continue
        protected.append(line)
        line_map.append(index + 1)
    return protected, line_map


def _section_names(text: str, level: int) -> set[str]:
    return {name for _index, line_level, name in _iter_headings(text) if line_level == level}


def _peel_trailing_new_sections(before: str, after: str, writable: set[str], level: int) -> str:
    if not before:
        return after
    lines = after.splitlines()
    before_names = _section_names(before, level)
    while lines:
        last_heading: int | None = None
        last_name = ""
        for heading_line, line_level, name in _iter_headings("\n".join(lines)):
            if line_level == level:
                last_heading = heading_line
                last_name = name
        if last_heading is None:
            break
        if last_name not in writable or last_name in before_names:
            break
        body_end = _section_end_line("\n".join(lines), last_heading, level)
        if body_end != len(lines):
            break
        lines = lines[:last_heading]
        while lines and lines[-1] == "":
            lines.pop()
    return "\n".join(lines)


def _expand_opcodes(
    before: list[object],
    after: list[object],
    before_lines: list[int],
    matcher: SequenceMatcher,
) -> list[Violation]:
    violations: list[Violation] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            for index in range(i1, i2):
                if before[index] is _BODY_TOKEN:
                    continue
                violations.append(
                    Violation(kind="removed", line=before_lines[index], text=str(before[index])),
                )
            continue
        if tag == "insert":
            anchor = before_lines[i1 - 1] if i1 > 0 else 0
            for index in range(j1, j2):
                violations.append(
                    Violation(kind="inserted", line=anchor, text=str(after[index])),
                )
            continue
        if tag == "replace":
            old_count = i2 - i1
            new_count = j2 - j1
            shared = min(old_count, new_count)
            for offset in range(shared):
                old_index = i1 + offset
                new_index = j1 + offset
                if before[old_index] is _BODY_TOKEN and after[new_index] is _BODY_TOKEN:
                    continue
                violations.append(
                    Violation(
                        kind="changed",
                        line=before_lines[old_index],
                        text=str(after[new_index]),
                    ),
                )
            for index in range(i1 + shared, i2):
                if before[index] is _BODY_TOKEN:
                    continue
                violations.append(
                    Violation(kind="removed", line=before_lines[index], text=str(before[index])),
                )
            anchor = before_lines[i2 - 1] if i2 > 0 else 0
            for index in range(j1 + shared, j2):
                violations.append(
                    Violation(kind="inserted", line=anchor, text=str(after[index])),
                )
    return violations


def check_edit(
    before: str,
    after: str,
    writable: Sequence[str],
    *,
    level: int = 2,
) -> list[Violation]:
    names = _writable_names(writable)
    _ensure_no_duplicate_writable(before, names, level)
    _ensure_no_duplicate_writable(after, names, level)

    trimmed_after = _peel_trailing_new_sections(before, after, names, level)
    before_view, before_lines = _protected_view(before, names, level)
    after_view, _after_lines = _protected_view(trimmed_after, names, level)

    matcher = SequenceMatcher(a=before_view, b=after_view, autojunk=False)
    violations = _expand_opcodes(before_view, after_view, before_lines, matcher)
    return violations