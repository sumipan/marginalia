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


def _normalize_newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    return "\n"


def _ends_with_newline(text: str) -> bool:
    return text.endswith(("\n", "\r\n"))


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


def _normalize_content_newlines(content: str, newline: str) -> str:
    if not content:
        return ""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    return newline.join(normalized.split("\n"))


def _join_lines(lines: list[str], newline: str, *, trailing_newline: bool) -> str:
    body = newline.join(lines)
    if trailing_newline and (lines or body == ""):
        return body + newline
    return body


def append_to_section(text: str, heading: str, content: str, *, level: int = 2) -> str:
    _validate_level(level)
    _validate_heading(heading)
    newline = _normalize_newline(text)
    trailing = _ends_with_newline(text)
    lines = text.splitlines()
    normalized = _normalize_content_newlines(content, newline)
    content_lines = normalized.split(newline) if normalized else []

    span = find_section(text, heading, level=level)
    if span is None:
        heading_line = f"{'#' * level} {heading.strip()}"
        new_block = _join_lines([heading_line, *content_lines], newline, trailing_newline=trailing)
        if not text:
            return new_block
        separator = "" if text.endswith(newline) else newline
        return text + separator + new_block

    _start, end = span
    updated = [*lines[:end], *content_lines, *lines[end:]]
    return _join_lines(updated, newline, trailing_newline=trailing)


def replace_section(text: str, heading: str, content: str, *, level: int = 2) -> str:
    _validate_level(level)
    _validate_heading(heading)
    newline = _normalize_newline(text)
    trailing = _ends_with_newline(text)
    lines = text.splitlines()
    normalized = _normalize_content_newlines(content, newline)
    content_lines = normalized.split(newline) if normalized else []

    span = find_section(text, heading, level=level)
    if span is None:
        return append_to_section(text, heading, content, level=level)

    start, end = span
    updated = [*lines[:start], *content_lines, *lines[end:]]
    return _join_lines(updated, newline, trailing_newline=trailing)