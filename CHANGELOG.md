# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

## [0.3.1] - 2027-01-01

No user-visible changes.

## [0.3.0] - 2026-12-29

### Added

- `ghostwrite` accepts an optional `ghostwrite_dates` context key; when given, the payload dates must match it as a set, otherwise the skill exits 2 and writes no note.
- host: align minimal host with mltgnt Outcome API
- **Breaking:** host: read ghdag settings from .ghdag next to host.yaml
- ghostwrite: check payload dates against optional ghostwrite_dates

### Changed

- The `host` extra now requires `mltgnt[webchat]>=0.155.1`.
- Migrating from `llm_models`: remove the `llm_models` line from `host.yaml`, then either put the same
  file at `.ghdag/models.yml` or point `models:` in `.ghdag/config.yml` at it. Also stop setting
  `GHDAG_LLM_MODELS`; `check` fails while it is set.
- testing: add repository testing policy for marginalia
- skills: centralize declaration context validation
- llms: align llms.txt with README and __all__ (#9914)
- readme: document .ghdag host settings after llm_models removal
- readme: drop llm_models and GHDAG_LLM_MODELS, document .ghdag/
- git: configure union merge driver for CHANGELOG.md
- deps: update ghdag and mltgnt pins to v0.165.2 and v0.155.1
- security: add vulnerability reporting policy
- readme: reorder sections and move llm_models migration note to changelog
- readme: rewrite opening, add concepts, and test the quick start
- readme: correct declaration line definition in concepts
- readme: align API, CLI, skills, and error sections with the code
- readme: add host run steps, troubleshooting, versioning; slim llms.txt
- readme: explain how a note is protected and the materials v1 shape

### Fixed

- host: reject GHDAG_LLM_MODELS when it disagrees with host.yaml
- repair: import MOVED_ENV after ghdag importorskip (#10442)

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
