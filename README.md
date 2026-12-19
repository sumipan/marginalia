# marginalia

Library for adding annotations in the margins of human-written notes without changing the body text
outside the sections you designate.

## Status

![Status](https://img.shields.io/badge/status-pre--1.0-orange)
![Version](https://img.shields.io/badge/version-0.2.0-blue)

This project is **pre-1.0** at version **0.2.0**. It provides section-scoped Markdown editing, edit
guards, packaged skills invoked via declaration lines, and an optional minimal host (runner, webchat,
scheduler).

## Installation

Requires Python 3.14 or newer.

```bash
pip install "marginalia @ git+https://github.com/sumipan/marginalia@v0.2.0"
```

To run the minimal host example, install the `host` extra (`mltgnt[webchat]>=0.151.0`). `mltgnt` is not
on PyPI; install it from a release tag on GitHub before installing marginalia with `host`. The
`runner` component shells out to the `ghdag` command (see [Configuration](#configuration)).

```bash
pip install "mltgnt[webchat] @ git+https://github.com/sumipan/mltgnt@v0.151.0"
pip install "marginalia[host] @ git+https://github.com/sumipan/marginalia@v0.2.0"
```

## Quick Start

Append to a writable section, then confirm nothing outside that section changed:

```python
from marginalia import append_to_section, check_edit

before = "# Day\n## Log\n- morning coffee\n"
after = append_to_section(before, "Log", "- afternoon walk\n")
assert check_edit(before, after, ["Log"]) == []
```

Section specs are either a heading name plus `level` (default `2`, so `"Log"` means `## Log`) or an ATX
prefix in the string (for example `"### Log"` fixes the level by hash count).

## Public API

Symbols exported from `marginalia` (`marginalia.__all__`):

| Name | Kind | Contract |
|---|---|---|
| `MarginaliaError` | exception | Base exception type for marginalia |
| `DuplicateSectionError` | exception | Subclass of `MarginaliaError`; same section heading appears more than once |
| `Violation` | dataclass | `kind` is `removed`, `changed`, or `inserted`; `line` (1-based); `text` |
| `__version__` | `str` | Installed distribution version, or `"unknown"` without package metadata |
| `find_section` | function | `find_section(text, heading, *, level=2) -> tuple[int, int] \| None` — 0-based half-open body line indices |
| `append_to_section` | function | `append_to_section(text, heading, content, *, level=2, parent=None) -> str` — appends inside the section body; creates the section (optionally under `parent`) when missing |
| `replace_section` | function | `replace_section(text, heading, content, *, level=2, parent=None) -> str` — replaces the section body; delegates to append when the section is missing |
| `check_edit` | function | `check_edit(before, after, writable, *, level=2) -> list[Violation]` — lists edits outside writable section bodies |

`parent` must name a shallower section; edits apply only inside that parent when the target heading is
created or updated.

## CLI Reference

### `python -m marginalia guard`

```
python -m marginalia guard --base <rev> --section <spec> [--section ...] [--level N] <path>...
```

- `--base` — Git revision to read the before text (`git show`).
- `--section` — Writable section spec (repeatable); same rules as the Python API.
- `--level` — Default ATX level when a spec has no `#` prefix (default `2`).
- `paths` — Repository-relative paths (at least one).

Exit codes: **0** — no violations; **1** — violations (stdout is JSON
`[{"path", "kind", "line", "text"}, ...]`); **2** — invalid input or Git failure (message on stderr).

### `python -m marginalia skill`

```
python -m marginalia skill <name> <input_path>
```

`name` is one of `review`, `ghostwrite`, `observe`, `append`, `callout`. Reads JSON from `input_path`
(see [Skills](#skills)). On success prints `{"text", "artifacts"}` to stdout and exits **0**. Input
errors exit **2** (message on stderr).

### `python -m marginalia.host`

```
python -m marginalia.host --config <host.yaml> {runner,webchat,scheduler,check}
```

- `check` — Run startup validation and exit (no long-running process).
- `runner` — `ghdag run` on jobs under the configured state directory.
- `webchat` — Web chat UI for persona turns.
- `scheduler` — Cron-style actions for review, observe, and callout.

Startup checks require `ghdag` and `mltgnt` when using the host.

## Skills

Bundled skills live under `skills/<name>/SKILL.md`. Integrators can copy the pattern: author your own
`SKILL.md` and set `run` to `["python3", "-m", "marginalia", "skill", "<name>"]`.

Each skill reads one JSON object from the path passed on the CLI:

| Field | Role |
|---|---|
| `name` | Declaration name (for example `MARGINALIA_REVIEW`) |
| `payload` | Skill-specific body; always includes `"version": 1` |
| `context` | Host-provided strings (absolute paths where noted); optional `<skill>_parent` keys |

Success stdout: `{"text": "<summary>", "artifacts": []}`. Malformed input or context exits **2**.

| Skill | Declaration | Payload (`version: 1`) | Required `context` keys | Optional `context` |
|---|---|---|---|---|
| `review` | `MARGINALIA_REVIEW` | `{"body": "<markdown without subheadings>"}` | `note_path`, `review_heading`, `persona_name` | `review_parent` |
| `ghostwrite` | `MARGINALIA_GHOSTWRITE` | `{"items": [{"date": "YYYY-MM-DD", "body": "..."}]}` | `notes_dir`, `ghostwrite_heading` | `ghostwrite_parent` |
| `observe` | `MARGINALIA_OBSERVE` | `{"digest": "<64 hex>", "body": "..."}` | `note_path`, `review_heading`, `observe_heading`, `observe_state_dir`, `persona_name` | `observe_parent` |
| `append` | `MARGINALIA_APPEND` | `{"entries": [{"time": "HH:MM or empty", "text": "..."}]}` (1–7 entries) | `note_path`, `append_heading` | `append_parent` |
| `callout` | `MARGINALIA_CALLOUT` | `{"text": "<question>", "at": "<ISO timestamp>"}` | `note_path`, `callout_heading` | `callout_parent` |

`needs` in each `skills/<name>/SKILL.md` matches the required `context` keys above. Parent keys must
name a shallower section than the skill’s target heading.

## Architecture

Layout under `src/marginalia/`:

| Path | Role |
|---|---|
| `__init__.py` | Distribution version and public re-exports |
| `__main__.py` | `guard` and `skill` CLI entry points |
| `exceptions.py` | `MarginaliaError`, `DuplicateSectionError` |
| `sections.py` | ATX section parse, find, append, replace (fence-aware) |
| `guard.py` | Writable-scope diff and `Violation` reporting |
| `observe.py` | Settling, digest, and ack state for observation (no LLM) |
| `callout.py` | Callout target resolution and completion state |
| `skills/_io.py` | Shared JSON input, parent checks, atomic note writes |
| `skills/review.py` | Apply `MARGINALIA_REVIEW` |
| `skills/ghostwrite.py` | Apply `MARGINALIA_GHOSTWRITE` |
| `skills/observe.py` | Apply `MARGINALIA_OBSERVE` |
| `skills/append.py` | Apply `MARGINALIA_APPEND` |
| `skills/callout.py` | Apply `MARGINALIA_CALLOUT` |
| `host/__main__.py` | Host CLI (`runner`, `webchat`, `scheduler`, `check`) |
| `host/config.py` | Load and validate `host.yaml` |
| `host/checks.py` | Preflight imports, paths, personas, and skill declarations |
| `host/turn.py` | Persona turn routing, prompt extensions, declaration postprocess |
| `host/nightly.py` | Scheduled review action |
| `host/watch.py` | Scheduled observe action |
| `host/callout_action.py` | Scheduled callout action |
| `py.typed` | PEP 561 typed-package marker |

Dependency direction: `sections` / `exceptions` are foundational; `guard` and skills build on
`sections`; the host imports skills and core helpers but is not imported by them.

## Configuration

Minimal host settings live in `host.yaml`. All keys below are **required**; unknown keys are rejected.
Relative paths resolve from the directory that contains the config file.

| Key | Purpose |
|---|---|
| `state_dir` | Runtime state (jobs, webchat, schedule, observe) |
| `notes_dir` | Human-authored note files |
| `agents_dir` | Persona markdown files (for example `critic.md`) |
| `skills_dir` | Skill directories with `SKILL.md` |
| `schedule` | Scheduler YAML |
| `review_heading` | Writable section for reviews |
| `append_heading` | Writable section for append skill |
| `observe_heading` | Writable section for observations |
| `webchat_persona` | Persona stem for webchat |
| `webchat_port` | TCP port for webchat |

Example: [`examples/minimal-host/host.yaml`](examples/minimal-host/host.yaml) (persona examples under
`examples/minimal-host/agents/`).

At startup the host changes into the directory that contains `host.yaml` and reads ghdag settings (such
as the models file) from `.ghdag/` in that directory. See
[`examples/minimal-host/.ghdag/config.yml`](examples/minimal-host/.ghdag/config.yml).

Startup checks also validate ghdag settings. If legacy environment variables that ghdag no longer uses
(for example **`GHDAG_LLM_MODELS`**) are set, every component reports the reason and exits with code **1**.

To migrate from older configs: remove the `llm_models` key from `host.yaml`, place the same file as
`.ghdag/models.yml` next to `host.yaml` (or set `models:` in `.ghdag/config.yml` to point at that file),
and unset **`GHDAG_LLM_MODELS`** in your shell or process manager. Startup fails while `llm_models`
remains in `host.yaml`.

## Error Reference

| Exception | Base class | When raised |
|---|---|---|
| `MarginaliaError` | `Exception` | Base type for library errors |
| `DuplicateSectionError` | `MarginaliaError` | More than one matching writable section heading |

## What marginalia is not

- A system that assembles or generates the human-authored body of a note.
- A scoring or grading system for notes.

## License

MIT License — SPDX identifier `MIT`. See [LICENSE](LICENSE) for the full text.
