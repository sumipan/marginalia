"""Every ``python -m`` CLI command documented in the README must accept --help (Issue #9147)."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1")
_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
_PY_MODULE_RE = re.compile(r"^python\s+-m\s+(\S+)(?:\s+(.+))?$")


def _code_fragments(text: str) -> list[str]:
    fragments: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            fragments.append(line)
            continue
        fragments.extend(m.group(2) for m in _CODE_SPAN_RE.finditer(line))
    return fragments


def extract_documented_commands(text: str) -> set[tuple[str, ...]]:
    """Extract ``(<module>, <subcommand>...)`` from ``python -m`` fragments."""
    commands: set[tuple[str, ...]] = set()
    for fragment in _code_fragments(text):
        stripped = fragment.strip()
        match = _PY_MODULE_RE.match(stripped)
        if not match:
            continue
        module = match.group(1)
        if not (module == "marginalia" or module.startswith("marginalia.")):
            continue
        rest = (match.group(2) or "").strip()
        if not rest:
            commands.add((module,))
            continue
        tokens: list[str] = []
        for word in rest.split():
            if not _TOKEN_RE.match(word):
                break
            tokens.append(word)
        commands.add((module, *tokens))
    return commands


def run_help(command: tuple[str, ...]) -> int:
    argv = [sys.executable, "-m", *command, "--help"]
    completed = subprocess.run(argv, cwd=REPO_ROOT, check=False)
    return completed.returncode


def test_documented_commands_show_help() -> None:
    readme = REPO_ROOT / "README.md"
    cmds = extract_documented_commands(readme.read_text(encoding="utf-8"))
    assert cmds
    failures: list[tuple[str, ...]] = []
    for cmd in sorted(cmds):
        if cmd[0] == "marginalia.host" and importlib.util.find_spec("mltgnt") is None:
            continue
        if run_help(cmd) != 0:
            failures.append(cmd)
    assert failures == [], f"commands with non-zero --help: {failures!r}"


def test_unregistered_command_is_reported() -> None:
    text = "`python -m marginalia no-such-command`"
    cmds = extract_documented_commands(text)
    assert cmds == {("marginalia", "no-such-command")}
    assert run_help(("marginalia", "no-such-command")) != 0