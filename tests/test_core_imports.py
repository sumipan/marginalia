"""Core marginalia import must not pull host-only dependencies (Issue #8838)."""

from __future__ import annotations

import subprocess
import sys


def test_core_does_not_import_host_deps() -> None:
    """import marginalia does not load mltgnt, ghdag, or marginalia.host."""
    script = """
import sys
import marginalia
forbidden = ("mltgnt", "ghdag", "marginalia.host")
bad = [name for name in forbidden if name in sys.modules]
if bad:
    raise SystemExit(f"unexpected modules: {bad}")
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout