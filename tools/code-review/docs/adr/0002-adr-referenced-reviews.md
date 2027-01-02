# ADR-0002: ADR-referenced reviews & `.codereview.json` parity

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/code-review/`

## Decision
When a target repo has `docs/adr/README.md` (or module-level `docs/adr/README.md`), treat matching accepted ADRs as review criteria and flag violations with exact ADR links. Pair grep-able ADR rules with `.codereview.json` `customScans`.

## Why
Reviews stay consistent across sessions and models when anchored to short, explicit repo ADRs rather than ad-hoc preferences.

## Enforcement
- Review checklists and `review-prep.py` surface `.codereview.json` scan hits alongside ADR references.
