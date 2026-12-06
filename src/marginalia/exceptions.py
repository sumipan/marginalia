"""Public exception types for marginalia."""


class MarginaliaError(Exception):
    """Base exception raised by marginalia."""


class DuplicateSectionError(MarginaliaError):
    """Raised when the same section heading appears more than once."""