# ADR-0004: SemVer monorepo versioning & tags

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/*`, root

## Decision
Do not bump `__version__` on docs-only edits. On feature/fix releases, update the tool's `__version__`, `CHANGELOG.md`, and `README.md` together and tag on `main` (`<tool>/vX.Y.Z` for single-tool releases, `vX.Y.Z` for umbrella releases).

## Why
Consistent tagging keeps release notes and installer pinning predictable across independent tools.

## Enforcement
- Review verifies docs-only commits skip version bumps and release commits update all three files together.
