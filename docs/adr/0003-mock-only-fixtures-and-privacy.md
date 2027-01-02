# ADR-0003: Strict privacy & synthetic fixtures only

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** Repo-wide (`examples/`, `fixtures/`, `demo/`, `docs/`)

## Decision
Never commit personal paths, usernames, real emails, real conversation IDs, credentials, or proprietary project names. All examples, demos, and test fixtures must remain 100% synthetic/mock.

## Why
Public toolkit history permanently exposes leaked personal paths or private project details.

## Enforcement
- `.codereview.json`: `personal_abs_path`.
- Review checks new docs/fixtures for synthetic placeholders only.
