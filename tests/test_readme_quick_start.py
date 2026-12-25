"""Run the README Quick Start examples in an empty directory."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _quick_start_blocks() -> list[tuple[str, str]]:
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    body: list[str] = []
    in_section = False
    in_fence = False
    for line in lines:
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence and (line.startswith(("## ", "# "))):
            if in_section:
                break
            in_section = line.strip() == "## Quick Start"
            continue
        if in_section:
            body.append(line)
    assert in_section or body, "README.md has no '## Quick Start' section"

    blocks: list[tuple[str, str]] = []
    lang: str | None = None
    buf: list[str] = []
    for line in body:
        if lang is None:
            if line.startswith("```"):
                lang = line[3:].strip()
                buf = []
        elif line.startswith("```"):
            if lang in ("bash", "python"):
                blocks.append((lang, "\n".join(buf) + "\n"))
            lang = None
        else:
            buf.append(line)
    assert blocks, "Quick Start has no bash or python block"
    return blocks


def test_quick_start_blocks_run(tmp_path: Path) -> None:
    blocks = _quick_start_blocks()
    work = tmp_path / "work"
    work.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python").symlink_to(sys.executable)

    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(bin_dir), str(Path(sys.executable).parent), env.get("PATH", "")])
    src = str(REPO_ROOT / "src")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [src, env.get("PYTHONPATH", "")]))
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"

    for lang, code in blocks:
        cmd = ["bash", "-e", "-c", code] if lang == "bash" else [sys.executable, "-c", code]
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=120, check=False)
        assert proc.returncode == 0, (
            f"{lang} block failed ({proc.returncode}):\n{code}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
