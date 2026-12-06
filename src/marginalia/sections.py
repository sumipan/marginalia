"""Markdown section parsing and editing (ATX headings, fenced code aware)."""

from __future__ import annotations

import re
from collections.abc import Iterator

from marginalia.exceptions import DuplicateSectionError

_HEADING_RE = re.compile(r"^( {0,3})(#{1,6}) +(.+)$")
_HEADING_SPEC_RE = re.compile(r"^(#{1,6}) +(.+)$")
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


def _parse_spec(spec: str, level: int) -> tuple[str, int]:
    """Parse a section spec into a heading name and ATX level."""
    stripped = spec.strip()
    if not stripped:
        raise ValueError("heading must be a non-empty string")
    match = _HEADING_SPEC_RE.match(stripped)
    if match is not None:
        parsed_level = len(match.group(1))
        name = _heading_name(match.group(2))
    else:
        parsed_level = level
        name = _heading_name(stripped)
    if not name:
        raise ValueError("heading must be a non-empty string")
    _validate_level(parsed_level)
    return name, parsed_level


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
    name, section_level = _parse_spec(heading, level)
    matches = _matching_heading_indices(text, name, section_level)
    if len(matches) > 1:
        raise DuplicateSectionError(f"duplicate section heading: {heading!r}")
    if not matches:
        return None
    start = matches[0] + 1
    end = _section_end_line(text, matches[0], section_level)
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


def _insert_missing_section(
    text: str,
    heading: str,
    *,
    level: int,
    section_level: int,
    content_lines: list[str],
    newline: str,
    parent: str | None,
) -> str:
    name, _ = _parse_spec(heading, level)
    heading_line = f"{'#' * section_level} {name}"
    new_lines = [heading_line, *content_lines]
    insert_at = len(text.splitlines())
    if parent is not None:
        _parent_name, parent_level = _parse_spec(parent, level)
        if parent_level >= section_level:
            raise ValueError("parent must be shallower than heading")
        parent_span = find_section(text, parent, level=level)
        if parent_span is not None:
            insert_at = parent_span[1]
    return _splice(text, insert_at, insert_at, new_lines, newline)


def append_to_section(
    text: str,
    heading: str,
    content: str,
    *,
    level: int = 2,
    parent: str | None = None,
) -> str:
    _validate_level(level)
    _validate_heading(heading)
    _name, section_level = _parse_spec(heading, level)
    newline = _normalize_newline(text)
    content_lines = _normalize_content_newlines(content, newline)

    span = find_section(text, heading, level=level)
    if span is None:
        return _insert_missing_section(
            text,
            heading,
            level=level,
            section_level=section_level,
            content_lines=content_lines,
            newline=newline,
            parent=parent,
        )

    _start, end = span
    return _splice(text, end, end, content_lines, newline)


def replace_section(
    text: str,
    heading: str,
    content: str,
    *,
    level: int = 2,
    parent: str | None = None,
) -> str:
    _validate_level(level)
    _validate_heading(heading)
    newline = _normalize_newline(text)
    content_lines = _normalize_content_newlines(content, newline)

    span = find_section(text, heading, level=level)
    if span is None:
        return append_to_section(text, heading, content, level=level, parent=parent)

    start, end = span
    return _splice(text, start, end, content_lines, newline)