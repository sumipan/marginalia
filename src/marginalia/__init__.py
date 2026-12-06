"""marginalia — annotations in the margins of human-written notes."""

from importlib.metadata import PackageNotFoundError, version

from marginalia.exceptions import MarginaliaError

try:
    __version__ = version("marginalia")
except PackageNotFoundError:
    __version__ = "unknown"

__all__ = [
    "MarginaliaError",
    "__version__",
]