"""Installed distribution metadata matches the typed package (Issue #8833)."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import marginalia


def test_distribution_metadata_matches_typed_package() -> None:
    distribution = importlib.metadata.distribution("marginalia")
    assert distribution.version == marginalia.__version__

    package_dir = Path(marginalia.__file__).resolve().parent
    assert (package_dir / "py.typed").is_file()