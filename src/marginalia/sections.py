"""Markdown section parsing and editing (ATX headings, fenced code aware)."""

from __future__ import annotations

import re
from collections.abc import Iterator

from marginalia.exceptions import DuplicateSectionError

_HEADING_RE = re.compile(r"^( {0,3})(#{1,6}) +(.+)$")
_FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*(.*)$")
_CLOSING_HASHES_RE = re.compile(r"\s+#+\s*$")


class _FenceState:
    __slots__ = ("length", "marker")

    def __init__(self, marker: str, length: int) -> None:
        self.marker = marker
        self.length = length


def _validate_level(level: int) -> None:
    if level < 1 or level > 6:
        raise ValueError("level must be between 1 and 6")


def _validate_heading(heading: str) -> None:
    if not heading or not heading.strip():
        raise ValueError("heading must be a non-empty string")


def _has_line_break(line: str) -> bool:
    return line.splitlines() != [line]


def _normalize_newline(text: str) -> str:
    """Return the document's first line break (CRLF, LF, or CR), defaulting to LF."""
    for line in text.splitlines(keepends=True):
        if _has_line_break(line):
            stripped = line.splitlines()[0]
            ending = line[len(stripped):]
            if ending in ("\r\n", "\n", "\r"):
                return ending
            return "\n"
    return "\n"


def _heading_name(raw: str) -> str:
    name = raw.strip()
    name = _CLOSING_HASHES_RE.sub("", name)
    return name.strip()


def _parse_heading(line: str, *, inside_fence: bool) -> tuple[int, str] | None:
    if inside_fence:
        return None
    match = _HEADING_RE.match(line)
    if match is None:
        return None
    level = len(match.group(2))
    name = _heading_name(match.group(3))
    return level, name


def _update_fence(line: str, fence: _FenceState | None) -> _FenceState | None:
    match = _FENCE_RE.match(line)
    if match is None:
        return fence
    run = match.group(2)
    marker = run[0]
    length = len(run)
    if fence is None:
        return _FenceState(marker=marker, length=length)
    if marker == fence.marker and length >= fence.length:
        return None
    return fence


def _iter_headings(text: str) -> Iterator[tuple[int, int, str]]:
    fence: _FenceState | None = None
    for index, line in enumerate(text.splitlines()):
        fence = _update_fence(line, fence)
        parsed = _parse_heading(line, inside_fence=fence is not None)
        if parsed is None:
            continue
        level, name = parsed
        yield index, level, name


def _matching_heading_indices(text: str, heading: str, level: int) -> list[int]:
    target = heading.strip()
    return [index for index, line_level, name in _iter_headings(text) if line_level == level and name == target]


def _section_end_line(text: str, heading_line: int, level: int) -> int:
    lines = text.splitlines()
    fence: _FenceState | None = None
    for index in range(heading_line + 1, len(lines)):
        line = lines[index]
        fence = _update_fence(line, fence)
        parsed = _parse_heading(line, inside_fence=fence is not None)
        if parsed is not None and parsed[0] <= level:
            return index
    return len(lines)


def find_section(text: str, heading: str, *, level: int = 2) -> tuple[int, int] | None:
    """Return 0-based half-open body line indices for a section, or None."""
    _validate_level(level)
    _validate_heading(heading)
    matches = _matching_heading_indices(text, heading, level)
    if len(matches) > 1:
        raise DuplicateSectionError(f"duplicate section heading: {heading!r}")
    if not matches:
        return None
    start = matches[0] + 1
    end = _section_end_line(text, matches[0], level)
    return start, end


def _normalize_content_newlines(content: str, newline: str) -> list[str]:
    if not content:
        return []
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.split("\n")


def _splice(text: str, start: int, end: int, new_lines: list[str], newline: str) -> str:
    """Replace lines ``[start, end)`` with ``new_lines``, keeping every other byte of ``text``."""
    parts = text.splitlines(keepends=True)
    trailing = bool(parts) and _has_line_break(parts[-1])
    head = parts[:start]
    tail = parts[end:]
    inserted = [f"{line}{newline}" for line in new_lines]
    if not tail:
        if head and not _has_line_break(head[-1]):
            head[-1] += newline
        if not trailing:
            if inserted:
                inserted[-1] = inserted[-1][: -len(newline)]
            elif head:
                head[-1] = head[-1].splitlines()[0]
    return "".join([*head, *inserted, *tail])


def append_to_section(text: str, heading: str, content: str, *, level: int = 2) -> str:
    _validate_level(level)
    _validate_heading(heading)
    newline = _normalize_newline(text)
    content_lines = _normalize_content_newlines(content, newline)

    span = find_section(text, heading, level=level)
    if span is None:
        end_of_text = len(text.splitlines())
        heading_line = f"{'#' * level} {heading.strip()}"
        return _splice(text, end_of_text, end_of_text, [heading_line, *content_lines], newline)

    _start, end = span
    return _splice(text, end, end, content_lines, newline)


def replace_section(text: str, heading: str, content: str, *, level: int = 2) -> str:
    _validate_level(level)
    _validate_heading(heading)
    newline = _normalize_newline(text)
    content_lines = _normalize_content_newlines(content, newline)

    span = find_section(text, heading, level=level)
    if span is None:
        return append_to_section(text, heading, content, level=level)

    start, end = span
    return _splice(text, start, end, content_lines, newline)