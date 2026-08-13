# Test Ownership

This folder is the home for new milestone-based tests from `agent_unit_test_milestone_plan.md`.

## Current Convention

- Shared pytest configuration lives in `tests/conftest.py`.
- Shared state and artifact builders live in `tests/fixtures/`.
- Shared fake clients, fake graphs, filesystem helpers, and assertions live in `tests/helpers/`.
- New agent unit tests live under `tests/agents/<agent_name>/`.
- New cross-agent smoke or contract tests should live under `tests/integration/` when that milestone starts.

## Existing Tests

Existing tests outside this structure are intentionally left in place for now. Do not move or rewrite them as part of normal milestone tickets unless a later cleanup ticket explicitly asks for it.

In this workspace, the older shifted test suite currently lives under `app/test_druvan/`. Package-local tests under `app/Agents/**/tests/` are also left as-is.