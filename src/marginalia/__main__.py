"""Command-line entry point for marginalia."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

from marginalia.guard import check_edit

_GIT_ENV = {**os.environ, "LC_ALL": "C", "LANGUAGE": "C"}
_SKILL_NAMES = ("review", "ghostwrite", "observe", "append", "callout")


def _repo_root() -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise _CliError("not inside a git repository")
    return Path(result.stdout.strip())


def _validate_revision(revision: str) -> None:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", f"{revision}^{{commit}}"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise _CliError(f"invalid git revision: {revision}")


def _validate_paths(paths: list[str]) -> list[str]:
    if not paths:
        raise _CliError("at least one path is required")
    validated: list[str] = []
    for raw in paths:
        candidate = PurePosixPath(raw.replace("\\", "/"))
        if candidate.is_absolute() or PureWindowsPath(raw).is_absolute() or PureWindowsPath(raw).drive:
            raise _CliError(f"path must be repository-relative: {raw}")
        if ".." in candidate.parts:
            raise _CliError(f"path must not contain '..': {raw}")
        validated.append(candidate.as_posix())
    return validated


def _git_show(revision: str, path: str) -> str:
    result = subprocess.run(
        ["git", "show", f"{revision}:{path}"],
        check=False,
        capture_output=True,
        env=_GIT_ENV,
    )
    if result.returncode == 0:
        try:
            return result.stdout.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise _CliError(f"file is not valid UTF-8 at {revision}:{path}") from exc
    stderr = result.stderr.decode("utf-8", errors="replace")
    if "exists on disk, but not in" in stderr or "does not exist in" in stderr:
        return ""
    raise _CliError(stderr.strip() or f"git show failed for {path}")


def _working_tree_text(root: Path, path: str) -> str:
    file_path = root / path
    if not file_path.is_file():
        return ""
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise _CliError(f"working tree file is not valid UTF-8: {path}") from exc


class _CliError(Exception):
    pass


def _guard_main(args: argparse.Namespace) -> int:
    if args.level < 1 or args.level > 6:
        print("level must be between 1 and 6", file=sys.stderr)
        return 2

    try:
        root = _repo_root()
        _validate_revision(args.base)
        paths = _validate_paths(args.paths)
    except _CliError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    findings: list[dict[str, object]] = []
    for path in paths:
        try:
            before = _git_show(args.base, path)
            after = _working_tree_text(root, path)
            violations = check_edit(before, after, args.sections, level=args.level)
        except _CliError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        except Exception as exc:  # noqa: BLE001 - surface unexpected parser errors on stderr
            print(str(exc), file=sys.stderr)
            return 2
        for item in violations:
            findings.append(
                {
                    "path": path,
                    "kind": item.kind,
                    "line": item.line,
                    "text": item.text,
                },
            )

    if findings:
        print(json.dumps(findings, ensure_ascii=True))
        return 1
    return 0


def _skill_main(args: argparse.Namespace) -> int:
    module = importlib.import_module(f"marginalia.skills.{args.name}")
    main = getattr(module, "main")
    main(args.input_path)
    return 0


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marginalia")
    subparsers = parser.add_subparsers(dest="command", required=True)

    guard = subparsers.add_parser("guard")
    guard.add_argument("--base", required=True)
    guard.add_argument("--section", action="append", required=True, dest="sections")
    guard.add_argument("--level", type=int, default=2)
    guard.add_argument("paths", nargs="+")

    skill = subparsers.add_parser("skill")
    skill.add_argument("name", choices=_SKILL_NAMES)
    skill.add_argument("input_path")

    args = parser.parse_args(argv)
    if args.command == "guard":
        return _guard_main(args)
    if args.command == "skill":
        return _skill_main(args)
    parser.error(f"unknown command: {args.command}")
    return 2


def main() -> None:
    raise SystemExit(_main())


if __name__ == "__main__":
    main()