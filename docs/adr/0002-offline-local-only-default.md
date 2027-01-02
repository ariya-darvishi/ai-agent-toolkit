# ADR-0002: Offline & local-only by default

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** All `tools/*`

## Decision
Custom Python tools must never call AI models, telemetry endpoints, or external APIs by default. Network calls are limited to remote `--repo` installs and explicit opt-in integrations (e.g., `--sonar`), with secrets read strictly from env vars (`SONAR_TOKEN`).

## Why
Users rely on this toolkit for sensitive local codebases with zero unexpected data egress.

## Enforcement
- Review flags any unguarded network imports/calls or logged tokens.
