"""Writable-scope edit guard (Issue #8835)."""

from __future__ import annotations

from marginalia import Violation, append_to_section, check_edit, replace_section


def test_section_helpers_only_change_writable_body() -> None:
    before = "# Top\n## Notes\nalpha\n## Tail\n"
    for new_text in (
        append_to_section(before, "Notes", "beta"),
        replace_section(before, "Notes", "omega"),
    ):
        assert check_edit(before, new_text, ["Notes"]) == []


def test_outside_edits_return_exact_violation_kinds() -> None:
    before = "## Notes\nalpha\n## Tail\nkeep\n"
    removed_after = "## Notes\nalpha\n## Tail\n"
    changed_after = "## Notes\nalpha\n## Tail\nchanged\n"
    inserted_after = "## Notes\nalpha\n## Tail\nkeep\nmore\n"

    removed = check_edit(before, removed_after, ["Notes"])
    changed = check_edit(before, changed_after, ["Notes"])
    inserted = check_edit(before, inserted_after, ["Notes"])

    assert removed == [Violation(kind="removed", line=4, text="keep")]
    assert changed == [Violation(kind="changed", line=4, text="changed")]
    assert inserted == [Violation(kind="inserted", line=4, text="more")]


def test_writable_heading_change_is_a_violation() -> None:
    before = "## Notes\nalpha\n"
    renamed = "### Notes\nalpha\n"
    deleted = "alpha\n"

    assert check_edit(before, renamed, ["Notes"]) != []
    assert check_edit(before, deleted, ["Notes"]) != []


def test_new_writable_section_may_appear_outside_trailing_edge() -> None:
    before = "## One\na\n"
    at_end = "## One\na\n\n## Two\nb\n"
    prepended = "## Two\nb\n\n## One\na\n"

    assert check_edit(before, at_end, ["One", "Two"]) == []
    assert check_edit(before, prepended, ["One", "Two"]) == []


def test_mixed_level_writable_specs_allow_edits_in_each_body() -> None:
    """Writables at different levels accept in-body edits only (Issue #8898 AC 4)."""
    before = "## Feedback\nalpha\n### Review\nbeta\n## Tail\nkeep\n"
    allowed = "## Feedback\nalpha!\n### Review\nbeta\n## Tail\nkeep\n"
    rejected = "## Feedback\nalpha\n### Review\nbeta\n## Tail\nchanged\n"

    assert check_edit(before, allowed, ["## Feedback", "### Review"]) == []
    changed = check_edit(before, rejected, ["## Feedback", "### Review"])
    assert changed == [Violation(kind="changed", line=6, text="changed")]


def test_new_writable_section_inside_parent_body_is_allowed() -> None:
    """New writable section inserted mid-document is not a violation (Issue #8898 AC 5)."""
    before = "## Day\nline\n## Other\ntail\n"
    after = "## Day\nline\n### Review\nbody\n## Other\ntail\n"

    assert check_edit(before, after, ["### Review"]) == []


def test_new_non_writable_section_is_rejected() -> None:
    before = "## One\na\n"
    after = "## One\na\n\n## Extra\nb\n"

    violations = check_edit(before, after, ["One"])

    assert violations == [
        Violation(kind="inserted", line=2, text="## Extra"),
        Violation(kind="inserted", line=2, text="b"),
    ]

def test_filling_empty_writable_section_is_allowed() -> None:
    for before in ("## Notes\n## Tail\nkeep\n", "# Top\n## Notes\n"):
        for after in (append_to_section(before, "Notes", "x"), replace_section(before, "Notes", "x\ny")):
            assert check_edit(before, after, ["Notes"]) == []


def test_new_section_after_trailing_blank_line_is_allowed() -> None:
    before = "## One\na\n\n"
    after = append_to_section(before, "Notes", "x")

    assert check_edit(before, after, ["One", "Notes"]) == []
    assert check_edit(before, "## One\na\n", ["Notes"]) == [Violation(kind="removed", line=3, text="")]


def test_new_nested_writable_sections_are_removed_once() -> None:
    """A new writable section nested in another new one does not shift removal."""
    before = "## Day\nx\n## Tail\nkeep\nk2\n"
    after = "## Day\nx\n## Feedback\nf\n### Review\nr\n## Tail\nkeep\nk2\n"

    assert check_edit(before, after, ["## Feedback", "### Review"]) == []


def test_repeated_writable_spec_is_accepted() -> None:
    """The same section named twice (with and without hashes) is not an error."""
    before = "## Day\nx\n## Tail\nkeep\n"
    after = "## Day\ny\n## Tail\nkeep\n"

    assert check_edit(before, after, ["Day", "## Day"]) == []
