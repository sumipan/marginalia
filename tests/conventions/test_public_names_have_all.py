"""Convention: names listed in marginalia.__all__ resolve on the package (Issue #8833)."""

from __future__ import annotations

import marginalia


def test_public_names_resolve() -> None:
    for name in marginalia.__all__:
        getattr(marginalia, name)