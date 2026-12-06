# marginalia

Open-source library for persona-written annotations in the margins of notes written by people.
The product intent is to add margin notes without altering human-authored body text; annotation
features are not implemented yet—this release is a package, CI, and release skeleton only.

## Status

![Status](https://img.shields.io/badge/status-pre--1.0-orange)
![Version](https://img.shields.io/badge/version-0.1.0-blue)

This project is **pre-1.0** at version **0.1.0**. The published package exposes a minimal public
surface (`MarginaliaError`, `__version__`) and typed-package metadata. There is no stable API beyond
that skeleton and no annotation workflow yet.

## Installation

Requires Python 3.14 or newer.

```bash
pip install "marginalia @ git+https://github.com/sumipan/marginalia@v0.1.0"
```

## Quick Start

```python
from marginalia import MarginaliaError

try:
    raise MarginaliaError("sample")
except MarginaliaError:
    pass
```

## Public API

Symbols exported from `marginalia` (`marginalia.__all__`):

| Name | Kind | Contract |
|---|---|---|
| `MarginaliaError` | exception type | Base exception type exposed by marginalia |
| `__version__` | `str` | Installed distribution version; `"unknown"` for source-only import without metadata |

## Architecture

Layout under `src/marginalia/`:

| Path | Role |
|---|---|
| `src/marginalia/__init__.py` | Publishes distribution version and re-exports `MarginaliaError` |
| `src/marginalia/exceptions.py` | Defines `MarginaliaError` |
| `src/marginalia/py.typed` | PEP 561 typed-package marker |

Dependency direction is one-way only: `marginalia.__init__` → `marginalia.exceptions`.

## Configuration

No environment variables, configuration files, or CLI are provided at this time.

## Error Reference

| Exception | Base class | Notes |
|---|---|---|
| `MarginaliaError` | `Exception` | Sole public exception type |

## License

MIT License — SPDX identifier `MIT`. See [LICENSE](LICENSE) for the full text.

## What marginalia is not

- A system that assembles or generates the human-authored body of a note.
- A scoring or grading system for notes.
