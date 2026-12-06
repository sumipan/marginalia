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


def test_new_writable_section_is_allowed_only_at_end() -> None:
    before = "## One\na\n"
    allowed = "## One\na\n\n## Two\nb\n"
    rejected = "## Two\nb\n\n## One\na\n"

    assert check_edit(before, allowed, ["One", "Two"]) == []
    assert check_edit(before, rejected, ["One", "Two"]) != []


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
