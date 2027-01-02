# ADR-0001: Refuse tracked handoff files inside Git repos

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/session-handoff/`

## Decision
`session-handoff` refuses to write inside a Git repo unless `.handoffs/` is gitignored and contains zero tracked files.

## Why
Session checkpoints can hold local context or WIP notes that must never be accidentally committed.

## Enforcement
- `python3 tests/check.py` runs `handoff.py` checks in disposable temp repos.
