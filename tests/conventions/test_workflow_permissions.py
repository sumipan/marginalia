"""Convention: GitHub workflow files declare least-privilege top-level permissions."""

from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOWS_DIR = _REPO_ROOT / ".github" / "workflows"


def _workflow_paths() -> list[Path]:
    paths = list(_WORKFLOWS_DIR.glob("*.yml")) + list(_WORKFLOWS_DIR.glob("*.yaml"))
    return sorted(paths)


_WORKFLOW_PATHS = _workflow_paths()


def _top_level_permissions_block(lines: list[str]) -> list[str]:
    for i, line in enumerate(lines):
        if line != "permissions:":
            continue
        block: list[str] = []
        for following in lines[i + 1 :]:
            if following.strip() == "":
                continue
            if not following[0].isspace():
                break
            block.append(following)
        return block
    return []


def test_at_least_one_workflow_file_exists() -> None:
    assert len(_WORKFLOW_PATHS) >= 1, "expected at least one file under .github/workflows/"


@pytest.mark.parametrize(
    "workflow_path",
    _WORKFLOW_PATHS,
    ids=[path.name for path in _WORKFLOW_PATHS],
)
def test_workflow_has_top_level_contents_read(workflow_path: Path) -> None:
    lines = workflow_path.read_text(encoding="utf-8").splitlines()
    assert "permissions:" in lines, f"{workflow_path.name}: missing top-level permissions:"
    block = _top_level_permissions_block(lines)
    assert block, f"{workflow_path.name}: permissions: has no indented block"
    assert any(line.strip() == "contents: read" for line in block), (
        f"{workflow_path.name}: top-level permissions must include contents: read"
    )
    assert not any("write" in line for line in block), (
        f"{workflow_path.name}: top-level permissions must not grant write"
    )