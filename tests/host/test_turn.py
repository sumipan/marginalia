"""Turn postprocess and declaration wiring for the minimal host."""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("mltgnt")
pytest.importorskip("ghdag")

from mltgnt.interfaces.turn import TurnInput

from marginalia.callout import Target, register, resolve
from marginalia.host.config import HostConfig
from marginalia.host.turn import build_turn_handler

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKILLS_DIR = _REPO_ROOT / "skills"
_TZ = UTC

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

_CALLOUT_CRITIC = textwrap.dedent(
    """\
    ---
    persona:
      name: critic
    ops:
      engine: claude
      model: claude-sonnet-5-5
      skills: [review, callout]
    ---

    ## Background

    Test critic with callout skill.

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


def _no_llm_enqueue(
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
    if engine != "shell":
        raise AssertionError("LLM enqueue must not run for callout reply turns")
    raise AssertionError("unexpected shell enqueue in this test")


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


def _callout_note(tmp_path: Path) -> Path:
    note = tmp_path / "notes" / "example.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("# Example\n\n## Callout\n\n", encoding="utf-8")
    return note


def _wait_patch(monkeypatch: pytest.MonkeyPatch, config: HostConfig) -> None:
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


def _wait_patch_run_callout_apply(monkeypatch: pytest.MonkeyPatch, config: HostConfig) -> None:
    apply_script = _REPO_ROOT / "skills" / "callout" / "scripts" / "apply.py"

    def _wait_side_effect(
        exec_done_dir: Path,
        step_uuid: str,
        *,
        timeout: float,
        poll_interval: float = 0.5,
    ) -> tuple[str, str]:
        del timeout, poll_interval
        decl_files = sorted((config.jobs_dir / "declarations").glob("callout-*.json"))
        assert decl_files
        proc = subprocess.run(
            [sys.executable, str(apply_script), str(decl_files[-1])],
            capture_output=True,
            text=True,
            cwd=_REPO_ROOT,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        result_name = ""
        for line in reversed((config.jobs_dir / "exec.jsonl").read_text(encoding="utf-8").splitlines()):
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
        (config.jobs_dir / result_name).write_text(proc.stdout.strip(), encoding="utf-8")
        exec_done_dir.mkdir(parents=True, exist_ok=True)
        (exec_done_dir / step_uuid).write_text("ACCEPTED\n", encoding="utf-8")
        return ("success", "ACCEPTED")

    monkeypatch.setattr("ghdag.pipeline.wait_for_result", _wait_side_effect)


def test_reply_to_callout_is_copied_without_llm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Registered conversation replies copy verbatim without LLM (Issue #8841 AC 7)."""
    config = _host_config(tmp_path)
    note = _callout_note(tmp_path)
    now = datetime(2026, 12, 6, 21, 30, tzinfo=_TZ)
    callout_state = config.state_dir / "callout"
    register(
        callout_state,
        "webchat:callout",
        Target(note_path=note.resolve(), heading="Callout"),
        now + timedelta(hours=3),
    )
    _wait_patch_run_callout_apply(monkeypatch, config)
    handler = build_turn_handler(config, enqueue=_no_llm_enqueue, now=lambda: now)
    result = handler.handle(
        TurnInput(conversation_id="webchat:callout", text="Three calm lines.", persona_id="critic"),
    )

    assert result.text == "Copied to Callout."
    body = note.read_text(encoding="utf-8")
    assert "2026-12-06 21:30\nThree calm lines." in body
    assert resolve(callout_state, "webchat:callout", now) is None


def test_reply_in_other_conversation_goes_to_llm(tmp_path: Path) -> None:
    """Unregistered conversations still use the LLM (Issue #8841 AC 8)."""
    config = _host_config(tmp_path)
    note = _callout_note(tmp_path)
    before = note.read_text(encoding="utf-8")
    now = datetime(2026, 12, 6, 21, 30, tzinfo=_TZ)
    callout_state = config.state_dir / "callout"
    register(
        callout_state,
        "webchat:callout",
        Target(note_path=note.resolve(), heading="Callout"),
        now + timedelta(hours=3),
    )
    llm_reply = "Plain reply."
    handler = build_turn_handler(config, enqueue=_llm_enqueue_factory(llm_reply), now=lambda: now)
    result = handler.handle(
        TurnInput(conversation_id="webchat:other", text="Hello.", persona_id="critic"),
    )

    assert result.text == llm_reply
    assert note.read_text(encoding="utf-8") == before


def test_reply_after_expiry_goes_to_llm(tmp_path: Path) -> None:
    """Expired callout registration falls back to the LLM (Issue #8841 AC 9)."""
    config = _host_config(tmp_path)
    note = _callout_note(tmp_path)
    before = note.read_text(encoding="utf-8")
    start = datetime(2026, 12, 6, 21, 0, tzinfo=_TZ)
    late = start + timedelta(hours=4)
    callout_state = config.state_dir / "callout"
    register(
        callout_state,
        "webchat:callout",
        Target(note_path=note.resolve(), heading="Callout"),
        start + timedelta(hours=3),
    )
    llm_reply = "Late reply."
    handler = build_turn_handler(config, enqueue=_llm_enqueue_factory(llm_reply), now=lambda: late)
    result = handler.handle(
        TurnInput(conversation_id="webchat:callout", text="Too late.", persona_id="critic"),
    )

    assert result.text == llm_reply
    assert note.read_text(encoding="utf-8") == before


def test_llm_declared_callout_is_not_allowed(tmp_path: Path) -> None:
    """LLM-authored callout declarations are rejected (Issue #8841 AC 10)."""
    config = _host_config(tmp_path)
    agents = config.agents_dir / "critic.md"
    agents.write_text(_CALLOUT_CRITIC, encoding="utf-8")
    note = _callout_note(tmp_path)
    before = note.read_text(encoding="utf-8")
    llm_reply = 'Hi.\nMARGINALIA_CALLOUT: {"version": 1, "text": "sneak", "at": "2026-12-06 12:00"}'
    handler = build_turn_handler(config, enqueue=_llm_enqueue_factory(llm_reply))
    turn = TurnInput(conversation_id="webchat:demo", text="note: example.md\n\nHi.", persona_id="critic")
    result = handler.handle(turn)

    assert "callout: not_allowed" in result.text
    assert note.read_text(encoding="utf-8") == before