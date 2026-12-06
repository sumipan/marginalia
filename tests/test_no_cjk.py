"""Gate: tracked text must not contain literal or escaped CJK (Issue #8833)."""

from __future__ import annotations

import re
import subprocess
import unicodedata
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]

_CJK_RANGES = (
    (0x3000, 0x30FF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0xFF00, 0xFFEF),
)
_UNICODE_ESCAPE_RE = re.compile(r"\\u([0-9a-fA-F]{4})")
_UNICODE_WIDE_ESCAPE_RE = re.compile(r"\\U([0-9a-fA-F]{8})")
_NAMED_ESCAPE_RE = re.compile(r"\\N\{([^}]+)\}")


def _is_cjk(codepoint: int) -> bool:
    return any(start <= codepoint <= end for start, end in _CJK_RANGES)


def _is_cjk_named_escape(match: re.Match[str]) -> bool:
    try:
        character = unicodedata.lookup(match.group(1))
    except KeyError:
        return False
    return _is_cjk(ord(character))


def cjk_violations_in_text(text: str, *, label: str = "text") -> list[str]:
    """Return violation messages for every line in *text* that carries CJK."""
    found: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if any(_is_cjk(ord(character)) for character in line):
            found.append(f"{label}:{lineno}: literal CJK character")
        if any(_is_cjk(int(match.group(1), 16)) for match in _UNICODE_ESCAPE_RE.finditer(line)):
            found.append(f"{label}:{lineno}: CJK \\u escape")
        if any(_is_cjk(int(match.group(1), 16)) for match in _UNICODE_WIDE_ESCAPE_RE.finditer(line)):
            found.append(f"{label}:{lineno}: CJK \\U escape")
        if any(_is_cjk_named_escape(match) for match in _NAMED_ESCAPE_RE.finditer(line)):
            found.append(f"{label}:{lineno}: CJK \\N{{}} escape")
    return found


def tracked_text_violations() -> list[str]:
    if (
        subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=_REPO_ROOT,
            capture_output=True,
            check=False,
        ).returncode
        != 0
    ):
        return []

    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []

    violations: list[str] = []
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if not rel or rel.startswith(".git/"):
            continue
        path = _REPO_ROOT / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        violations.extend(cjk_violations_in_text(text, label=rel))
    return violations


def test_tracked_text_rejects_literal_and_escaped_cjk(tmp_path: Path) -> None:
    assert tracked_text_violations() == []

    literal = tmp_path / "literal.py"
    literal.write_text("x = " + chr(0x3042) + "\n", encoding="utf-8")
    assert cjk_violations_in_text(literal.read_text(encoding="utf-8"), label="literal.py")

    unicode_escape = tmp_path / "unicode_escape.py"
    unicode_escape.write_text('s = "' + "\\" + 'u3042"\n', encoding="utf-8")
    assert cjk_violations_in_text(unicode_escape.read_text(encoding="utf-8"), label="unicode_escape.py")

    wide_escape = tmp_path / "wide_escape.py"
    wide_escape.write_text('s = "' + "\\" + 'U00003042"\n', encoding="utf-8")
    assert cjk_violations_in_text(wide_escape.read_text(encoding="utf-8"), label="wide_escape.py")

    named_escape = tmp_path / "named_escape.py"
    named_escape.write_text("s = " + '"' + "\\" + "N{HIRAGANA LETTER A}" + '"' + "\n", encoding="utf-8")
    assert cjk_violations_in_text(named_escape.read_text(encoding="utf-8"), label="named_escape.py")