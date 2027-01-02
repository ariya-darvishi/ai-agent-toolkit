# ADR-0001: Always fail open in editor hooks

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/step-budget/`

## Decision
`step-budget-hook.py` must always fail open on malformed input, missing telemetry, or unexpected exceptions and report missing values as unknown (`n/a` / `null`) rather than fabricated `0` or invented prices.

## Why
A telemetry/budget hook must never crash or block an active coding session.

## Enforcement
- `python3 tests/check.py` and review of exception boundaries.
