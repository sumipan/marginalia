"""Verify edits stay within writable section bodies."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from marginalia.exceptions import DuplicateSectionError
from marginalia.sections import (
    _matching_heading_indices,
    _parse_spec,
    _section_end_line,
)

_BODY_TOKEN = object()


@dataclass(frozen=True, slots=True)
class Violation:
    kind: Literal["removed", "changed", "inserted"]
    line: int
    text: str


def _parse_writable(writable: Sequence[str], default_level: int) -> list[tuple[str, int]]:
    # Deduplicate while keeping order: repeating a spec (or writing it with and
    # without hashes) names the same section and must not be an error.
    return list(dict.fromkeys(_parse_spec(item, default_level) for item in writable))


def _ensure_no_duplicate_writable(text: str, specs: list[tuple[str, int]]) -> None:
    for name, level in specs:
        if len(_matching_heading_indices(text, name, level)) > 1:
            raise DuplicateSectionError(f"duplicate writable section heading: {name!r}")


def _writable_spans(text: str, specs: list[tuple[str, int]]) -> list[tuple[int, int, int]]:
    spans: list[tuple[int, int, int]] = []
    for name, level in specs:
        for heading_line in _matching_heading_indices(text, name, level):
            body_start = heading_line + 1
            body_end = _section_end_line(text, heading_line, level)
            spans.append((heading_line, body_start, body_end))
    return spans


def _protected_view(text: str, specs: list[tuple[str, int]]) -> tuple[list[object], list[int]]:
    lines = text.splitlines()
    skip: set[int] = set()
    writable_headings: dict[int, int] = {}
    for heading_line, body_start, body_end in _writable_spans(text, specs):
        writable_headings[heading_line] = body_end
        skip.update(range(body_start, body_end))

    protected: list[object] = []
    line_map: list[int] = []
    for index, line in enumerate(lines):
        if index in skip:
            continue
        protected.append(line)
        line_map.append(index + 1)
        if index in writable_headings:
            protected.append(_BODY_TOKEN)
            line_map.append(writable_headings[index])
    return protected, line_map


def _present_writable_keys(text: str, specs: list[tuple[str, int]]) -> set[tuple[str, int]]:
    present: set[tuple[str, int]] = set()
    for name, level in specs:
        matches = _matching_heading_indices(text, name, level)
        if len(matches) > 1:
            raise DuplicateSectionError(f"duplicate writable section heading: {name!r}")
        if matches:
            present.add((name, level))
    return present


def _remove_new_writable_sections(before: str, after: str, specs: list[tuple[str, int]]) -> str:
    if not before:
        return after
    before_keys = _present_writable_keys(before, specs)
    lines = after.splitlines()
    removals: list[tuple[int, int]] = []
    for name, level in specs:
        key = (name, level)
        if key in before_keys:
            continue
        for heading_line in _matching_heading_indices(after, name, level):
            body_end = _section_end_line(after, heading_line, level)
            removals.append((heading_line, body_end))
    if not removals:
        return after
    # A new writable section may be nested in another new one; merge the
    # overlapping ranges so deleting one does not shift the other.
    merged: list[tuple[int, int]] = []
    for start, end in sorted(removals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    for start, end in reversed(merged):
        del lines[start:end]
    if not after:
        return ""
    had_trailing_newline = after.endswith(("\n", "\r\n"))
    if not lines:
        return "\n" if had_trailing_newline else ""
    rebuilt = "\n".join(lines)
    if had_trailing_newline:
        rebuilt += "\n"
    return rebuilt


def _expand_opcodes(
    before: list[object],
    after: list[object],
    before_lines: list[int],
    matcher: SequenceMatcher,
) -> list[Violation]:
    """Expand diff opcodes into violations; body tokens are never reported as text."""
    violations: list[Violation] = []

    def removed(index: int) -> None:
        if before[index] is not _BODY_TOKEN:
            violations.append(Violation(kind="removed", line=before_lines[index], text=str(before[index])))

    def inserted(index: int, anchor: int) -> None:
        if after[index] is not _BODY_TOKEN:
            violations.append(Violation(kind="inserted", line=anchor, text=str(after[index])))

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            for index in range(i1, i2):
                removed(index)
            continue
        if tag == "insert":
            anchor = before_lines[i1 - 1] if i1 > 0 else 0
            for index in range(j1, j2):
                inserted(index, anchor)
            continue
        shared = min(i2 - i1, j2 - j1)
        for offset in range(shared):
            old_index = i1 + offset
            new_index = j1 + offset
            old_is_token = before[old_index] is _BODY_TOKEN
            new_is_token = after[new_index] is _BODY_TOKEN
            if old_is_token and new_is_token:
                continue
            if old_is_token:
                anchor = before_lines[old_index]
                inserted(new_index, anchor)
                continue
            if new_is_token:
                removed(old_index)
                continue
            violations.append(
                Violation(kind="changed", line=before_lines[old_index], text=str(after[new_index])),
            )
        for index in range(i1 + shared, i2):
            removed(index)
        anchor = before_lines[i2 - 1] if i2 > 0 else 0
        for index in range(j1 + shared, j2):
            inserted(index, anchor)
    return violations


def check_edit(
    before: str,
    after: str,
    writable: Sequence[str],
    *,
    level: int = 2,
) -> list[Violation]:
    specs = _parse_writable(writable, level)
    _ensure_no_duplicate_writable(before, specs)
    _ensure_no_duplicate_writable(after, specs)

    trimmed_after = _remove_new_writable_sections(before, after, specs)
    before_view, before_lines = _protected_view(before, specs)
    after_view, _after_lines = _protected_view(trimmed_after, specs)

    matcher = SequenceMatcher(a=before_view, b=after_view, autojunk=False)
    return _expand_opcodes(before_view, after_view, before_lines, matcher)