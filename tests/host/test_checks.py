"""Startup checks for the minimal host CLI."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

pytest.importorskip("mltgnt")
pytest.importorskip("ghdag")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE_ROOT = _REPO_ROOT / "examples" / "minimal-host"
_SKILLS_DIR = _REPO_ROOT / "skills"


def _example_host_config(tmp_path: Path, *, state_dir: Path | None = None) -> Path:
    raw = yaml.safe_load((_EXAMPLE_ROOT / "host.yaml").read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    target_state = state_dir or (tmp_path / ".state")
    raw["state_dir"] = str(target_state)
    for key in ("notes_dir", "agents_dir", "skills_dir", "schedule", "llm_models"):
        path = (_EXAMPLE_ROOT / raw[key]).resolve() if key != "skills_dir" else _SKILLS_DIR
        raw[key] = str(path)
    config_path = tmp_path / "host.yaml"
    config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return config_path


def _run_check(config_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "marginalia.host", "--config", str(config_path), "check"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "GHDAG_LLM_MODELS": str(_EXAMPLE_ROOT / "llm-models.yaml")},
    )


def test_check_passes_on_example_config(tmp_path: Path) -> None:
    """Example host.yaml passes check with state_dir redirected to tmp_path (Issue #8838)."""
    config_path = _example_host_config(tmp_path)
    completed = _run_check(config_path)
    assert completed.returncode == 0, completed.stderr
    assert not (_EXAMPLE_ROOT / ".state").exists()


@pytest.mark.parametrize(
    ("setup_name", "needle"),
    [
        ("unknown_persona_key", "Unknown persona frontmatter"),
        ("unmet_needs", "notes_dir"),
        ("missing_append_heading", "append_heading"),
        ("unwritable_state", "state_dir is not writable"),
    ],
)
def test_check_fails_with_reasons(tmp_path: Path, setup_name: str, needle: str) -> None:
    """Startup check exits 1 and prints a specific reason (Issue #8838)."""
    state_dir = tmp_path / "state"
    config_path = _example_host_config(tmp_path, state_dir=state_dir)

    if setup_name == "unknown_persona_key":
        agent = _EXAMPLE_ROOT / "agents" / "critic.md"
        broken_dir = tmp_path / "agents"
        broken_dir.mkdir()
        broken = broken_dir / "critic.md"
        broken.write_text(
            agent.read_text(encoding="utf-8").replace("ops:", "extra: true\nops:", 1),
            encoding="utf-8",
        )
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        raw["agents_dir"] = str(broken_dir)
        config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    elif setup_name == "unmet_needs":
        bad_skills = tmp_path / "skills"
        bad_skills.mkdir()
        (bad_skills / "bad-needs").mkdir()
        (bad_skills / "bad-needs" / "SKILL.md").write_text(
            textwrap.dedent(
                """\
                ---
                name: bad-needs
                description: test skill with invalid needs
                declarations:
                  - name: BAD_TEST
                    payload: none
                    run: ["python3", "-c", "print('ok')"]
                    needs: [notes_dir]
                ---

                Body.
                """
            ),
            encoding="utf-8",
        )
        broken_dir = tmp_path / "agents-needs"
        broken_dir.mkdir()
        agent = _EXAMPLE_ROOT / "agents" / "critic.md"
        broken = broken_dir / "critic.md"
        agent_text = agent.read_text(encoding="utf-8")
        assert "skills: [review, append]" in agent_text
        broken.write_text(
            agent_text.replace("skills: [review, append]", "skills: [bad-needs]"),
            encoding="utf-8",
        )
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        raw["skills_dir"] = str(bad_skills)
        raw["agents_dir"] = str(broken_dir)
        config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    elif setup_name == "missing_append_heading":
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        assert isinstance(raw, dict)
        raw.pop("append_heading", None)
        config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    elif setup_name == "unwritable_state":
        state_dir.mkdir()
        os.chmod(state_dir, 0o500)

    completed = _run_check(config_path)
    assert completed.returncode == 1
    assert needle in completed.stderr