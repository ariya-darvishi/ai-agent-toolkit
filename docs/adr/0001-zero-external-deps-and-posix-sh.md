# ADR-0001: Zero external Python deps & POSIX `sh`

- **Status:** Accepted | **Date:** 2027-01-02 | **Scope:** `tools/`, `install.sh`

## Decision
Custom Python CLIs use the Python standard library only (no `pip` packages). Installer scripts stay portable POSIX `sh` (`#!/bin/sh`, `set -eu`) with no bashisms.

## Why
The toolkit must drop into any developer machine or CI runner without virtualenvs or package installs.

## Enforcement
- `sh -n install.sh tools/code-review/install.sh tools/mobile-app-review/install.sh`
- `python3 tests/check.py` runs isolated stdlib-only checks.
