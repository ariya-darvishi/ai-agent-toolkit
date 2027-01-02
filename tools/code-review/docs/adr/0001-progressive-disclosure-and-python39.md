# ADR-0001: Progressive disclosure & Python 3.9 compat

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/code-review/`

## Decision
Keep `tools/code-review/scripts/review-prep.py` compatible with Python 3.9+, preserve `--json` contracts, `--no-color`/`NO_COLOR` behavior, and ANSI/Unicode card alignment. Load domain checklists lazily instead of dumping all checklists into every review.

## Why
macOS/system Python environments may run 3.9, and eager checklist loading wastes context tokens.

## Enforcement
- `python3 tests/check.py` verifies `review-prep.py` output and scoring behavior.
