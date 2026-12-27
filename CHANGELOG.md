# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Added

- `ghostwrite` accepts an optional `ghostwrite_dates` context key; when given, the payload dates must match it as a set, otherwise the skill exits 2 and writes no note.

### Changed

- The `host` extra now requires `mltgnt[webchat]>=0.155.1`.
- Migrating from `llm_models`: remove the `llm_models` line from `host.yaml`, then either put the same
  file at `.ghdag/models.yml` or point `models:` in `.ghdag/config.yml` at it. Also stop setting
  `GHDAG_LLM_MODELS`; `check` fails while it is set.

## [0.2.0] - 2026-12-06

### Added

- Section helpers: `find_section`, `append_to_section`, `replace_section`, and `DuplicateSectionError`
- Edit guard: `check_edit` and `Violation`, plus the `python -m marginalia guard` CLI
- Skills `review`, `ghostwrite`, `observe`, `append`, and `callout` (`skills/*/SKILL.md`), with their apply logic packaged as `marginalia.skills` and run via `python -m marginalia skill <name> <input>`
- Minimal host `marginalia.host` with the `host` extra and `examples/minimal-host/`
- Section specs with heading levels (`"### Log"`) and a `parent` section

### Changed

- README rewritten for 0.2.0

## [0.1.0] - 2026-12-06

### Added

- Initial skeleton: package, CI, and release workflow.
