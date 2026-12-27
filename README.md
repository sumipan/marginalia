# marginalia

Library for adding annotations in the margins of human-written notes without changing the body text
outside the sections you designate. It provides section-scoped Markdown editing, an edit guard,
packaged skills, and an optional minimal host (runner, webchat, scheduler).

## Status

![Status](https://img.shields.io/badge/status-pre--1.0-orange)
![Version](https://img.shields.io/github/v/tag/sumipan/marginalia)

The Version badge shows the latest tag. See [Versioning](#versioning).

## What marginalia is not

- A system that assembles or generates the human-authored body of a note.
- A scoring or grading system for notes.

## Installation

Requires Python 3.14 or newer. `<tag>` is a release tag from the [releases page](https://github.com/sumipan/marginalia/releases).

```bash
pip install "marginalia @ git+https://github.com/sumipan/marginalia@<tag>"
# host extra: mltgnt[webchat]>=0.155.1 (mltgnt is not on PyPI)
pip install "mltgnt[webchat] @ git+https://github.com/sumipan/mltgnt@v0.155.1"
pip install "marginalia[host] @ git+https://github.com/sumipan/marginalia@<tag>"
```

`skills/` and `examples/` are not part of the installed package; get them with `git clone https://github.com/sumipan/marginalia`.
The `runner` component shells out to `ghdag` (see [Configuration](#configuration)).

## Quick Start

```python
from marginalia import append_to_section, check_edit
before = "# Day\n## Log\n- morning coffee\n"
after = append_to_section(before, "Log", "- afternoon walk\n")
assert check_edit(before, after, ["Log"]) == []
```

```bash
git init
printf '# Day\n## Log\n- morning coffee\n' > note.md && git add note.md
git -c user.name=demo -c user.email=demo@example.com commit -m init
printf -- '- afternoon walk\n' >> note.md
python -m marginalia guard --base HEAD --section Log note.md
```

```python
import json, pathlib
ctx = {"note_path": str(pathlib.Path("note.md").resolve()), "append_heading": "Log"}
pathlib.Path("input.json").write_text(json.dumps({"name": "MARGINALIA_APPEND", "payload": {"version": 1, "entries": [{"time": "", "text": "evening tea"}]}, "context": ctx}))
```

```bash
python -m marginalia skill append input.json
```

## Concepts

- **Writable section**: a heading and its body that marginalia may edit; everything else is left untouched.
- **Section spec**: names a section as a heading name plus `level` (default `2`, so `"Log"` is `## Log`),
  or as an ATX prefix such as `"### Log"` that fixes the level.
- **Declaration line**: a `MARGINALIA_<NAME>: {json payload}` line (for example `MARGINALIA_APPEND`) that a persona writes at the end of its reply. The host strips it from the reply and runs the matching skill with that JSON payload.
- **Skill**: a `skills/<name>/SKILL.md` that reads one JSON input and edits only its writable section.
- **Persona**: a named agent, defined by a Markdown file in `agents_dir`, that writes reviews and chat replies.

### How a note is protected

- **The model does not edit files.** It writes the content in a declaration line, and the skill's code edits the note. For `callout`, the host builds the payload from the person's reply instead.
- **Each skill edits a configured section.** The host passes the heading names in `context`. `append`, `observe` and `callout` add to the section body. `ghostwrite` replaces the section body. `review` replaces only the subsection named after the persona.
- **Each skill checks its own edit.** It compares the text before and after with `check_edit`. When a line outside the writable sections was removed, changed or inserted, the skill does not write the note, and the reason is in `text`.
- **`observe` also checks that the note did not change.** When the digest of the writable sections differs from the payload `digest`, it does not write the note.
- **Skills do not commit.** To check a working tree before a commit, whoever made the edit, run `python -m marginalia guard`.
- Lines inside fenced code blocks are not headings.

### Materials v1

`ghostwrite` writes from materials that the host collects. marginalia defines only the shape:

```json
{"version": 1, "items": [{"date": "2026-06-01", "materials": [{"time": "2026-06-01T12:00:00+00:00", "source": "chat", "text": "Had lunch in the park."}]}]}
```

- The host appends this JSON to the message for the model. marginalia code does not read it.
- `source` is a free label such as `chat` or `post`.
- The dates in the reply must be the same set as the dates in the materials. The command enforces this only when the host passes `ghostwrite_dates` (see [Skills](#skills)).

## Public API

Names in `marginalia.__all__`. For section specs, `level`, and `parent`, see [Concepts](#concepts). For exceptions, see [Error Reference](#error-reference).

| Name | Signature or meaning |
|---|---|
| `DuplicateSectionError` | Exception class |
| `MarginaliaError` | Exception class |
| `Violation` | Dataclass: `kind` (`removed`, `changed`, or `inserted`), `line` (1-based), `text` |
| `__version__` | `str`: installed distribution version, or `"unknown"` without package metadata |
| `append_to_section` | `append_to_section(text, heading, content, *, level=2, parent=None) -> str`. Appends to the section body; creates the section when missing |
| `check_edit` | `check_edit(before, after, writable, *, level=2) -> list[Violation]`. Lists edits outside the writable section bodies |
| `find_section` | `find_section(text, heading, *, level=2) -> tuple[int, int] \| None`. 0-based half-open body line indices |
| `replace_section` | `replace_section(text, heading, content, *, level=2, parent=None) -> str`. Replaces the section body; appends when the section is missing |

## CLI Reference

```
python -m marginalia guard --base <rev> --section <spec> [--section <spec> ...] [--level N] <path>...
python -m marginalia skill <name> <input_path>
python -m marginalia.host --config <host.yaml> <component>
```

- `guard`: compares each `<path>` with its text at `<rev>` (`git show`) and reports edits outside the `--section` specs. `--level` is the default heading level (default `2`). On violations, stdout is JSON `[{"path", "kind", "line", "text"}, ...]`.
- `skill`: reads JSON from `<input_path>` and runs the skill `<name>`. Prints `{"text", "artifacts"}` to stdout. Exit 0 does not always mean the note was updated; read `text`. For names and input, see [Skills](#skills).
- `marginalia.host`: `<component>` is one of `runner`, `webchat`, `scheduler`, `check`. `check` runs startup validation and exits. Every component exits 1 when startup checks fail. The host needs `ghdag` and `mltgnt`.

| Command | Exit | Case |
|---|---|---|
| `guard` | 0 | No violation |
| `guard` | 1 | An edit outside the writable sections |
| `guard` | 2 | Invalid input or Git failure (unknown `--base`, `--level 9`); message on stderr |
| `skill` | 0 | Success, or a bad `payload` (the reason is in `text`) |
| `skill` | 2 | Unreadable or non-object JSON input, bad `context`, missing context key, relative `note_path`, `parent` not shallower than the heading, `ghostwrite` payload dates that differ from `ghostwrite_dates` |
| `marginalia.host` | 0 | Success (for example a passing `check`) |
| `marginalia.host` | 1 | Missing config file or failed startup validation |
| `marginalia.host` | 2 | Missing or invalid arguments |

## Skills

Bundled skills live under `skills/<name>/SKILL.md`. To add your own, write a `SKILL.md` whose `run` is `["python3", "-m", "marginalia", "skill", "<name>"]`.

Each skill reads one JSON object with these fields:

| Field | Role |
|---|---|
| `name` | Declaration name (for example `MARGINALIA_REVIEW`) |
| `payload` | Skill-specific body; always includes `"version": 1` |
| `context` | Host-provided strings, except `ghostwrite_dates`, a list of dates; each skill also accepts an optional `<skill>_parent` key |

| Skill | Declaration | Payload (`version: 1`) | Required `context` keys |
|---|---|---|---|
| `review` | `MARGINALIA_REVIEW` | `{"body": "<markdown without subheadings>"}` | `note_path`, `review_heading`, `persona_name` |
| `ghostwrite` | `MARGINALIA_GHOSTWRITE` | `{"items": [{"date": "YYYY-MM-DD", "body": "..."}]}` | `notes_dir`, `ghostwrite_heading` |
| `observe` | `MARGINALIA_OBSERVE` | `{"digest": "<64 hex>", "body": "..."}` | `note_path`, `review_heading`, `observe_heading`, `observe_state_dir`, `persona_name` |
| `append` | `MARGINALIA_APPEND` | `{"entries": [{"time": "HH:MM or empty", "text": "..."}]}` (1 to 7 entries) | `note_path`, `append_heading` |
| `callout` | `MARGINALIA_CALLOUT` | `{"text": "<question>", "at": "<ISO timestamp>"}` | `note_path`, `callout_heading` |

- Optional keys: `review_parent`, `ghostwrite_parent`, `observe_parent`, `append_parent`, `callout_parent`. A parent must name a shallower section than the target heading. `ghostwrite` also accepts `ghostwrite_dates`, a list of `YYYY-MM-DD` strings; when given, the payload dates must match it as a set, otherwise the command exits 2 and no note is written.
- `note_path` and `notes_dir` must be absolute paths. For exit codes, see [CLI Reference](#cli-reference).
- `ghostwrite` needs a host that supplies `notes_dir` and `ghostwrite_heading`. The minimal host does not, so the skill does not work there.

## Configuration

Minimal host settings live in `host.yaml`. All keys below are **required**; unknown keys are rejected. Relative paths resolve from the directory that contains the config file.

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

Example: [`examples/minimal-host/host.yaml`](examples/minimal-host/host.yaml). Run it (install the `host` extra first, see [Installation](#installation)):
```bash
git clone https://github.com/sumipan/marginalia && cd marginalia
python -m marginalia.host --config examples/minimal-host/host.yaml check
python -m marginalia.host --config examples/minimal-host/host.yaml runner     # process 1
python -m marginalia.host --config examples/minimal-host/host.yaml webchat    # process 2
python -m marginalia.host --config examples/minimal-host/host.yaml scheduler  # process 3
```

- `check`: startup validation (`host/checks.py`), then exit.
- `runner`: runs `ghdag run <state_dir>/jobs/exec.jsonl` through `os.execvp`.
- `webchat`: serves on `127.0.0.1:<webchat_port>`.
- `scheduler`: runs the `review`, `observe`, and `callout` actions from `schedule`.
- State: `jobs/`, `webchat/`, `schedule/`, `observe/` under `state_dir` (the example: `examples/minimal-host/.state/`).

ghdag settings such as the models file are read from `.ghdag/` in the directory that contains `host.yaml` (the host changes into it at startup); see [`config.yml`](examples/minimal-host/.ghdag/config.yml).

## Error Reference

| Exception | Base class | When raised |
|---|---|---|
| `MarginaliaError` | `Exception` | Base type for marginalia errors |
| `DuplicateSectionError` | `MarginaliaError` | A section heading appears more than once. Raised by `find_section`, `append_to_section`, `replace_section`, and `check_edit` |
| `ValueError` | `Exception` | `level` outside 1 to 6, an empty heading, or a `parent` that is not shallower than the heading. Raised by the public functions |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `check` exits 1: `'llm_models' was removed; put the same file at .ghdag/models.yml next to host.yaml (or point models in .ghdag/config.yml at it)` | Delete the `llm_models` key from `host.yaml` and point `models:` in `.ghdag/config.yml` at the file |
| `check` exits 1: `ghdag settings in <dir>/.ghdag: ENV_MOVED: environment variables moved: GHDAG_LLM_MODELS -> .ghdag/models.yml ...` | Unset `GHDAG_LLM_MODELS` |
| `check` exits 1: `unknown key '<name>'` | Delete the key; the allowed keys are in [Configuration](#configuration) |
| `skill` exits 2: `note_path must be an absolute path` | Pass an absolute `note_path` |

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
| `skills/__init__.py` | Skill package marker |
| `skills/_io.py` | Shared JSON input, parent checks, atomic note writes |
| `skills/review.py` | Apply `MARGINALIA_REVIEW` |
| `skills/ghostwrite.py` | Apply `MARGINALIA_GHOSTWRITE` |
| `skills/observe.py` | Apply `MARGINALIA_OBSERVE` |
| `skills/append.py` | Apply `MARGINALIA_APPEND` |
| `skills/callout.py` | Apply `MARGINALIA_CALLOUT` |
| `host/__init__.py` | Host package marker |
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

## Versioning

Pre-1.0: minor versions may change the public API. Changes are listed in [CHANGELOG.md](CHANGELOG.md); the test policy is in [TESTING.md](TESTING.md).

## Security

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## License

MIT License — SPDX identifier `MIT`. See [LICENSE](LICENSE) for the full text.
