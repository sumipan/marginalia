"""Startup checks for the minimal host CLI."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

pytest.importorskip("mltgnt")
pytest.importorskip("ghdag")
from ghdag.config.env import MOVED_ENV

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE_ROOT = _REPO_ROOT / "examples" / "minimal-host"
_SKILLS_DIR = _REPO_ROOT / "skills"


def _example_host_config(tmp_path: Path, *, state_dir: Path | None = None) -> Path:
    raw = yaml.safe_load((_EXAMPLE_ROOT / "host.yaml").read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    target_state = state_dir or (tmp_path / ".state")
    raw["state_dir"] = str(target_state)
    for key in ("notes_dir", "agents_dir", "skills_dir", "schedule"):
        path = (_EXAMPLE_ROOT / raw[key]).resolve() if key != "skills_dir" else _SKILLS_DIR
        raw[key] = str(path)
    config_path = tmp_path / "host.yaml"
    config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return config_path


def _run_check(
    config_path: Path,
    *,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ}
    for name in MOVED_ENV:
        env.pop(name, None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-m", "marginalia.host", "--config", str(config_path), "check"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _copy_example_host(tmp_path: Path) -> Path:
    shutil.copytree(
        _EXAMPLE_ROOT,
        tmp_path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".state"),
    )
    config_path = tmp_path / "host.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    raw["skills_dir"] = str(_SKILLS_DIR)
    raw["state_dir"] = str(tmp_path / ".state")
    config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return config_path


def test_check_passes_on_example_config(tmp_path: Path) -> None:
    """Example host.yaml passes check with state_dir redirected to tmp_path (Issue #8838)."""
    config_path = _example_host_config(tmp_path)
    completed = _run_check(config_path)
    assert completed.returncode == 0, completed.stderr
    assert not (_EXAMPLE_ROOT / ".state").exists()


def test_check_passes_with_example_ghdag_settings(tmp_path: Path) -> None:
    """Example tree with .ghdag settings passes check from repository root (Issue #10442)."""
    config_path = _copy_example_host(tmp_path)
    completed = _run_check(config_path)
    assert completed.returncode == 0, completed.stderr
    assert not (_EXAMPLE_ROOT / ".state").exists()


def test_check_reports_moved_env_without_traceback(tmp_path: Path) -> None:
    """Moved env vars fail check without a traceback on stderr (Issue #10442)."""
    config_path = _example_host_config(tmp_path)
    completed = _run_check(
        config_path,
        extra_env={"GHDAG_LLM_MODELS": str(tmp_path / "models.yml")},
    )
    assert completed.returncode == 1
    stderr = completed.stderr
    assert "Traceback" not in stderr
    assert "ENV_MOVED" in stderr
    assert "GHDAG_LLM_MODELS" in stderr
    assert ".ghdag/models.yml" in stderr


def test_check_rejects_removed_llm_models_key(tmp_path: Path) -> None:
    """Removed llm_models key fails check with migration guidance (Issue #10442)."""
    config_path = _example_host_config(tmp_path)
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    raw["llm_models"] = "llm-models.yaml"
    config_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    completed = _run_check(config_path)
    assert completed.returncode == 1
    stderr = completed.stderr
    assert "'llm_models' was removed" in stderr
    assert ".ghdag/models.yml" in stderr


def test_check_reads_ghdag_settings_next_to_host_yaml(tmp_path: Path) -> None:
    """Check loads .ghdag settings from the host.yaml directory (Issue #10442)."""
    config_path = _example_host_config(tmp_path)
    ghdag_dir = tmp_path / ".ghdag"
    ghdag_dir.mkdir()
    (ghdag_dir / "config.yml").write_text("no_such_key: 1\n", encoding="utf-8")
    completed = _run_check(config_path)
    assert completed.returncode == 1
    stderr = completed.stderr
    assert "Traceback" not in stderr
    assert "PROJECT_CONFIG_UNKNOWN_KEY" in stderr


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