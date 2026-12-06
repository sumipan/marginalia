"""Public exception surface for marginalia (Issue #8833)."""

from __future__ import annotations

from marginalia import MarginaliaError


def test_marginalia_error_is_public_and_catchable() -> None:
    err = MarginaliaError("sample")

    try:
        raise err
    except MarginaliaError as caught_specific:
        assert caught_specific is err
    else:
        raise AssertionError("MarginaliaError must be catchable as MarginaliaError")

    assert issubclass(MarginaliaError, Exception)

    try:
        raise MarginaliaError("again")
    except Exception as caught_base:  # noqa: BLE001 - the base-class catch is the contract under test.
        assert caught_base.args == ("again",)
    else:
        raise AssertionError("MarginaliaError must be catchable as Exception")
