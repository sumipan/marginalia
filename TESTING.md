# Testing policy

Tests protect contracts: observable inputs, outputs, and side effects at process boundaries. They must not pin function names, private helpers, call order, source text, or documentation wording.

## Principles

1. Pin behavior and contracts, not implementation shape.
2. Do not write tests that fail only on correct changes (versions, counts, wording, structure) or that never fail on defects; delete tests fixed by updating expected values alone.
3. Keep one source of truth: derive expectations from source or config; do not copy facts into tests or assert exact doc phrases.
4. Fake only process boundaries (subprocess, HTTP, clocks, filesystem); do not mock same-package helpers.
5. Do not use real time, sleeps, or short timeouts as pass/fail; inject fake clocks and synchronize concurrency with events or queues.
6. Do not tolerate flaky tests; remove behavior and its tests in the same change.

## Rules

| ID | Rule |
|----|------|
| T1 | Do not pin implementation strings or bytecode outside justified convention scans in `tests/conventions/`. |
| T2 | Do not assert documentation wording; forbidden-pattern absence scans in convention tests are allowed. |
| T3 | Do not keep permanent removal or absence checks. |
| T4 | Do not name files or tests after issue numbers, acceptance criteria, or phases. |
| T5 | Do not patch same-package helpers and assert call arguments; check boundary outcomes instead. |
| T6 | Do not ratchet structural counts from directory scans; public `__all__` is a contract and may be listed. |
| T7 | Do not bake host-only vocabulary (chat products, pipeline phases, downstream repo paths) into tests. |
| T8 | Keep each test file under 1,000 lines; split by target module when they grow. |
| T9 | Do not add characterization tests that lock pre-change behavior; test the post-change contract directly. |
| T12 | Do not add tests only to satisfy coverage; keep any coverage threshold frozen. |
| T13 | Do not wait with sleeps or wall-clock timeouts; inject clocks and synchronize without per-test seconds. |
| T14 | Do not copy dependency or distribution version literals into tests. |
| T15 | Do not keep tests that assert nothing meaningful. |
| T16 | Do not copy tracked config or workflow file contents into tests as ground truth. |
| T17 | Do not keep flaky tests or stabilize them with longer waits, retries, or sleep disguises. |

## Flaky tests

A flaky test passes and fails on the same commit regardless of style. Delete flaky tests; do not extend waits, add retries, or replace sleeps with equivalent waits. Rewrite only when the contract still matters: one deterministic behavior test with faked clocks and faked process boundaries.

## Removing tests

For each candidate, in order: state the contract in one sentence; check whether a behavior test already protects it; decide whether the contract still matters; if it matters and no behavior test exists, rewrite to one short behavior test obeying T1–T6, otherwise delete. Delete when the contract is unclear, duplicated, a removal check, or rewrite would grow the suite.
