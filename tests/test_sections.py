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

def test_edits_preserve_mixed_line_breaks_outside_the_section() -> None:
    text = "## A\nx\n## B\r\ny\x0cz\r\nlast"

    appended = append_to_section(text, "A", "new")
    replaced = replace_section(text, "A", "new")
    created = append_to_section(text, "C", "body")

    assert appended == "## A\nx\nnew\n## B\r\ny\x0cz\r\nlast"
    assert replaced == "## A\nnew\n## B\r\ny\x0cz\r\nlast"
    assert created == "## A\nx\n## B\r\ny\x0cz\r\nlast\n## C\nbody"


def test_edits_keep_missing_trailing_newline() -> None:
    assert append_to_section("## A\nx", "A", "y") == "## A\nx\ny"
    assert replace_section("## A\nx", "A", "") == "## A"
    assert replace_section("## A\nx\n", "A", "") == "## A\n"
    assert append_to_section("", "A", "y") == "## A\ny"


def test_hash_prefixed_spec_finds_level_without_matching_shallower_heading() -> None:
    """Hash-prefixed spec selects the intended ATX level (Issue #8898 AC 2)."""
    text = "## Review\nshallow\n### Review\ndeep\n"
    found = find_section(text, "### Review")
    assert found is not None
    start, end = found
    assert text.splitlines()[start:end] == ["deep"]


def test_append_under_parent_inserts_before_next_sibling() -> None:
    """Missing section is created inside parent body when parent exists (Issue #8898 AC 3)."""
    text = "## Day\none\ntwo\n## Other\nfooter\n"
    nested = append_to_section(text, "### Review", "x", parent="## Day")
    lines = nested.splitlines()
    review_index = lines.index("### Review")
    other_index = lines.index("## Other")
    assert review_index < other_index
    assert lines[review_index + 1] == "x"
    assert lines[1:3] == ["one", "two"]

    missing_parent = append_to_section(text, "### Review", "y", parent="## Missing")
    assert missing_parent.startswith(text)
    assert missing_parent.endswith("### Review\ny\n")
