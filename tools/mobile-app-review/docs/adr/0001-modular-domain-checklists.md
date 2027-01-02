# ADR-0001: Modular domain checklists & deterministic grading

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/mobile-app-review/`

## Decision
Keep each mobile audit domain in its own checklist file so agents run single-domain surgical audits without loading all 17 domains. Preserve deterministic A–F grading and Python 3.9+ stdlib compatibility.

## Why
Loading all domains at once bloats context and degrades signal on focused reviews.

## Enforcement
- `python3 tests/check.py` and `sh -n tools/mobile-app-review/install.sh`.
