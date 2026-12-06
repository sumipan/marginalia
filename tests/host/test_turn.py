"""Turn postprocess and declaration wiring for the minimal host."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")
pytest.importorskip("ghdag")

from mltgnt.interfaces.turn import TurnInput

from marginalia.host.config import HostConfig
from marginalia.host.turn import build_turn_handler

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILLS_DIR = _REPO_ROOT / "skills"

_PERSONA = textwrap.dedent(
    """\
    ---
    persona:
      name: critic
    ops:
      engine: claude
      model: claude-sonnet-5-5
      skills: [review]
    ---

    ## Background

    Test critic.

    ## Values

    Fair notes.

    ## Reaction patterns

    Ask questions.

    ## Tone

    Plain.

    ## Output format

    Short replies.
    """
)


def _host_config(tmp_path: Path) -> HostConfig:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "example.md").write_text("# Example\n", encoding="utf-8")
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "critic.md").write_text(_PERSONA, encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir()
    return HostConfig(
        state_dir=state,
        notes_dir=notes,
        agents_dir=agents,
        skills_dir=_SKILLS_DIR,
        schedule=tmp_path / "schedule.yaml",
        llm_models=tmp_path / "llm-models.yaml",
        review_heading="Review",
        observe_heading="Observations",
        webchat_persona="critic",
        webchat_port=8765,
        append_heading="Log",
    )


def _materialize_shell_result(jobs_dir: Path, exec_done_dir: Path, step_uuid: str) -> None:
    exec_path = jobs_dir / "exec.jsonl"
    result_name = ""
    for line in reversed(exec_path.read_text(encoding="utf-8").splitlines()):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        record = json.loads(line)
        if step_uuid in json.dumps(record):
            result_path = record.get("result_path", "")
            result_name = Path(result_path).name
            break
    if not result_name:
        result_name = f"shell-result-{step_uuid}.md"
    (jobs_dir / result_name).write_text(
        json.dumps({"text": "ok", "artifacts": []}),
        encoding="utf-8",
    )
    exec_done_dir.mkdir(parents=True, exist_ok=True)
    (exec_done_dir / step_uuid).write_text("ACCEPTED\n", encoding="utf-8")


def _llm_enqueue_factory(llm_reply: str):
    def enqueue(
        prompt: str,
        engine: str,
        model: str | None,
        timeout: float,
        idempotency_key: str,
        jobs_dir: Path,
        exec_done_dir: Path,
        **kwargs: object,
    ) -> tuple[bool, str]:
        del prompt, model, timeout, idempotency_key, jobs_dir, exec_done_dir, kwargs
        if engine == "shell":
            raise AssertionError("PersonaTurnHandler must not enqueue shell jobs in this test")
        return True, llm_reply

    return enqueue


def _exec_job_lines(jobs_dir: Path) -> list[dict]:
    exec_path = jobs_dir / "exec.jsonl"
    if not exec_path.is_file():
        return []
    rows: list[dict] = []
    for line in exec_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rows.append(json.loads(line))
    return rows


def test_declaration_runs_with_host_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Declarations enqueue a shell job with host-built context only (Issue #8838)."""
    config = _host_config(tmp_path)
    llm_reply = (
        'Nice.\nMARGINALIA_REVIEW: {"version": 1, "body": "ok", "note_path": "/etc/passwd"}'
    )

    def _wait_side_effect(
        exec_done_dir: Path,
        step_uuid: str,
        *,
        timeout: float,
        poll_interval: float = 0.5,
    ) -> tuple[str, str]:
        del timeout, poll_interval
        _materialize_shell_result(config.jobs_dir, exec_done_dir, step_uuid)
        return ("success", "ACCEPTED")

    monkeypatch.setattr("ghdag.pipeline.wait_for_result", _wait_side_effect)
    handler = build_turn_handler(config, enqueue=_llm_enqueue_factory(llm_reply))
    turn = TurnInput(conversation_id="webchat:demo", text="note: example.md\n\nHi.", persona_id="critic")
    result = handler.handle(turn)

    assert "MARGINALIA_REVIEW:" not in result.text
    jobs = _exec_job_lines(config.jobs_dir)
    assert len(jobs) == 1

    decl_files = list((config.jobs_dir / "declarations").glob("*.json"))
    assert len(decl_files) == 1
    payload = json.loads(decl_files[0].read_text(encoding="utf-8"))
    expected_note = str((config.notes_dir / "example.md").resolve())
    assert payload["context"] == {
        "note_path": expected_note,
        "review_heading": "Review",
        "append_heading": "Log",
        "observe_heading": "Observations",
        "observe_state_dir": str((config.state_dir / "observe" / "critic").resolve()),
        "persona_name": "critic",
    }


def test_declaration_without_target_note_is_skipped(tmp_path: Path) -> None:
    """Declarations without a target note line do not enqueue jobs (Issue #8838)."""
    config = _host_config(tmp_path)
    llm_reply = 'MARGINALIA_REVIEW: {"version": 1, "body": "ok"}'
    handler = build_turn_handler(config, enqueue=_llm_enqueue_factory(llm_reply))
    turn = TurnInput(conversation_id="webchat:demo", text="Hello without a note line.", persona_id="critic")
    result = handler.handle(turn)

    assert _exec_job_lines(config.jobs_dir) == []
    assert "skipped (no target note" in result.text