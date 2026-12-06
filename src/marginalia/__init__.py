"""marginalia — annotations in the margins of human-written notes."""

from importlib.metadata import PackageNotFoundError, version

from marginalia.exceptions import DuplicateSectionError, MarginaliaError
from marginalia.guard import Violation, check_edit
from marginalia.sections import append_to_section, find_section, replace_section

try:
    __version__ = version("marginalia")
except PackageNotFoundError:
    __version__ = "unknown"

__all__ = [
    "DuplicateSectionError",
    "MarginaliaError",
    "Violation",
    "__version__",
    "append_to_section",
    "check_edit",
    "find_section",
    "replace_section",
]