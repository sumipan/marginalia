"""Startup checks for the marginalia host."""

from __future__ import annotations

from pathlib import Path

from ghdag import GhdagError

from marginalia.host.config import HostConfig, load_host_config


def _format_ghdag_error(exc: GhdagError) -> str:
    cwd = Path.cwd()
    hint = f" ({exc.hint})" if exc.hint else ""
    return f"ghdag settings in {cwd}/.ghdag: {exc.code}: {exc.message}{hint}"


def run_checks(config_path: Path) -> list[str]:
    """Return human-readable failure reasons (empty when all checks pass)."""
    reasons: list[str] = []

    try:
        import ghdag  # noqa: F401
    except ImportError:
        reasons.append("ghdag is not installed")

    try:
        import mltgnt  # noqa: F401
    except ImportError:
        reasons.append("mltgnt is not installed")

    if reasons:
        return reasons

    try:
        from ghdag.llm import load_engine_models

        load_engine_models()
    except GhdagError as exc:
        reasons.append(_format_ghdag_error(exc))
        return reasons

    config: HostConfig | None = None
    try:
        config = load_host_config(config_path)
    except (TypeError, ValueError) as exc:
        reasons.append(str(exc))

    if config is None:
        return reasons

    from mltgnt.persona import PersonaValidationError, load_persona
    from mltgnt.skill import discover
    from mltgnt.skill.declarations import DeclarationError, check_declarations

    from marginalia.host.turn import CONTEXT_KEYS

    persona_skill_names: set[str] = set()
    if config.agents_dir.is_dir():
        for path in sorted(config.agents_dir.glob("*.md")):
            stem = path.stem
            try:
                persona = load_persona(stem, persona_dir=config.agents_dir)
                persona_skill_names.update(persona.fm.skills)
            except PersonaValidationError as exc:
                reasons.append(str(exc))
            except (FileNotFoundError, OSError) as exc:
                reasons.append(f"persona {stem!r}: {exc}")
    else:
        reasons.append(f"agents_dir not found: {config.agents_dir}")

    skills = discover([config.skills_dir]) if config.skills_dir.is_dir() else {}
    if not config.skills_dir.is_dir():
        reasons.append(f"skills_dir not found: {config.skills_dir}")
    skills_for_host = {name: meta for name, meta in skills.items() if name in persona_skill_names}
    try:
        check_declarations(skills_for_host, provided=CONTEXT_KEYS)
    except DeclarationError as exc:
        reasons.extend(exc.reasons)

    state_dir = config.state_dir
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        probe = state_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        reasons.append(f"state_dir is not writable: {state_dir} ({exc})")

    return reasons