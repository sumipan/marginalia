"""Load host.yaml into a frozen HostConfig."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

_REQUIRED_KEYS = (
    "state_dir",
    "notes_dir",
    "agents_dir",
    "skills_dir",
    "schedule",
    "review_heading",
    "append_heading",
    "observe_heading",
    "webchat_persona",
    "webchat_port",
)

_ALLOWED_KEYS = frozenset(_REQUIRED_KEYS)

_LLM_MODELS_REMOVED = (
    "'llm_models' was removed; put the same file at .ghdag/models.yml next to "
    "host.yaml (or point models in .ghdag/config.yml at it)"
)


@dataclass(frozen=True)
class HostConfig:
    state_dir: Path
    notes_dir: Path
    agents_dir: Path
    skills_dir: Path
    schedule: Path
    review_heading: str
    observe_heading: str
    webchat_persona: str
    webchat_port: int
    append_heading: str = "Log"

    @property
    def jobs_dir(self) -> Path:
        return self.state_dir / "jobs"

    @property
    def webchat_dir(self) -> Path:
        return self.state_dir / "webchat"

    @property
    def schedule_state_dir(self) -> Path:
        return self.state_dir / "schedule"

    @property
    def observe_state_dir(self) -> Path:
        return self.state_dir / "observe"


def _resolve_path(base: Path, raw: object, key: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{key}: expected non-empty path string")
    path = Path(raw)
    if not path.is_absolute():
        path = (base / path).resolve()
    return path


def load_host_config(path: Path) -> HostConfig:
    """Parse host.yaml; relative paths resolve from the config file directory."""
    config_path = path.resolve()
    if not config_path.is_file():
        raise ValueError(f"config file not found: {config_path}")

    try:
        raw_loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML in {config_path.name}: {exc}") from exc

    if not isinstance(raw_loaded, dict):
        raise TypeError("host.yaml must be a mapping at the top level")

    reasons: list[str] = []
    unknown = sorted(k for k in raw_loaded if k not in _ALLOWED_KEYS and k != "llm_models")
    for key in unknown:
        reasons.append(f"unknown key {key!r}")
    if "llm_models" in raw_loaded:
        reasons.append(_LLM_MODELS_REMOVED)

    missing = [k for k in _REQUIRED_KEYS if k not in raw_loaded]
    for key in missing:
        reasons.append(f"missing required key {key!r}")

    if reasons:
        raise ValueError("; ".join(reasons))

    base = config_path.parent

    def _path_field(key: str) -> Path | None:
        try:
            return _resolve_path(base, raw_loaded[key], key)
        except ValueError as exc:
            reasons.append(str(exc))
            return None

    state_dir = _path_field("state_dir")
    notes_dir = _path_field("notes_dir")
    agents_dir = _path_field("agents_dir")
    skills_dir = _path_field("skills_dir")
    schedule = _path_field("schedule")

    review_heading = raw_loaded["review_heading"]
    if not isinstance(review_heading, str) or not review_heading.strip():
        reasons.append("review_heading: expected non-empty string")

    append_heading = raw_loaded["append_heading"]
    if not isinstance(append_heading, str) or not append_heading.strip():
        reasons.append("append_heading: expected non-empty string")

    observe_heading = raw_loaded["observe_heading"]
    if not isinstance(observe_heading, str) or not observe_heading.strip():
        reasons.append("observe_heading: expected non-empty string")

    webchat_persona = raw_loaded["webchat_persona"]
    if not isinstance(webchat_persona, str) or not webchat_persona.strip():
        reasons.append("webchat_persona: expected non-empty string")

    webchat_port = raw_loaded["webchat_port"]
    if isinstance(webchat_port, bool) or not isinstance(webchat_port, int):
        reasons.append("webchat_port: expected integer")

    if reasons:
        raise ValueError("; ".join(reasons))

    assert state_dir is not None
    assert notes_dir is not None
    assert agents_dir is not None
    assert skills_dir is not None
    assert schedule is not None

    return HostConfig(
        state_dir=state_dir,
        notes_dir=notes_dir,
        agents_dir=agents_dir,
        skills_dir=skills_dir,
        schedule=schedule,
        review_heading=review_heading.strip(),
        append_heading=append_heading.strip(),
        observe_heading=observe_heading.strip(),
        webchat_persona=webchat_persona.strip(),
        webchat_port=int(webchat_port),
    )