# ADR-0001: Dry-run default, path guards & SHA-256 undo

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/rgx/`

## Decision
`rgx` renames remain dry-run by default (0 bytes written without `--apply`), hard-block writes to OS/VCS/sensitive paths, verify SHA-256 hashes on `undo`, and store undo state outside Git repositories.

## Why
Automated renames must never corrupt system files, Git metadata, or uncommitted edits silently.

## Enforcement
- `python3 tests/check.py` tests dry-run, blocked paths, and undo hash verification.
