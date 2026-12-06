"""Section parsing and editing contracts (Issue #8835)."""

from __future__ import annotations

import pytest

from marginalia import DuplicateSectionError, append_to_section, find_section, replace_section


def test_find_section_returns_zero_based_half_open_body_range() -> None:
    text = "# Title\n## Target\nnested body\n### Deep\nmore\n## Other\n"
    lines = text.splitlines()
    found = find_section(text, "Target", level=2)

    assert found is not None
    start, end = found
    assert lines[start:end] == ["nested body", "### Deep", "more"]


def test_fenced_hash_lines_are_not_headings() -> None:
    text = (
        "## Notes\n"
        "```\n"
        "## Fake\n"
        "```\n"
        "real line\n"
        "~~~\n"
        "## AlsoFake\n"
        "~~~\n"
        "after fence\n"
    )
    found = find_section(text, "Notes", level=2)

    assert found is not None
    start, end = found
    assert text.splitlines()[start:end] == [
        "```",
        "## Fake",
        "```",
        "real line",
        "~~~",
        "## AlsoFake",
        "~~~",
        "after fence",
    ]


def test_duplicate_section_raises() -> None:
    text = "## Target\none\n## Target\ntwo\n"

    with pytest.raises(DuplicateSectionError):
        find_section(text, "Target", level=2)


def test_append_and_replace_preserve_document_boundaries() -> None:
    text = "# Top\n## Target\nbody\n## Tail\nkeep\n"
    appended = append_to_section(text, "Target", "extra")
    replaced = replace_section(text, "Target", "new body")

    assert appended.startswith("# Top\n## Target\nbody\nextra")
    assert appended.endswith("## Tail\nkeep\n")
    assert appended.count("## Target") == 1
    assert "## Tail" in appended

    assert replaced.startswith("# Top\n## Target\nnew body")
    assert replaced.endswith("## Tail\nkeep\n")
    assert "body\nextra" not in replaced


def test_missing_section_is_appended_with_input_newline_style() -> None:
    text = "# Title\r\n## Existing\r\nbody\r\n"
    created = append_to_section(text, "Fresh", "line one")

    assert "\r\n" in created
    assert "## Fresh\r\nline one\r\n" in created
    assert not created.endswith("\n") or created.endswith("\r\n")
    assert created.count("\n") == created.count("\r\n")