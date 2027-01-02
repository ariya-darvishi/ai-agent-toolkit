# AGENTS.md — AI Agent Toolkit

Repository working agreement for coding agents and contributors (Antigravity, Claude Code, Cursor, and Codex) working on **`ai-agent-toolkit`**. *(Root `CLAUDE.md` imports this file via `@AGENTS.md`.)*

## Repository Map
- **Self-Contained Tools & Skills (`tools/`):** `code-review/` (Python 3.9+ stdlib + 9 checklists), `mobile-app-review/` (Python 3.9+ stdlib + 17 modular checklists for Android/iOS/KMP/Swift-Android), `rgx/` (Python 3.9+ stdlib + `SKILL.md` — `rg`-backed file/content search & safe atomic rename/undo), `file-outline/`, `phased-plan/` (incl. `SKILL.md` + `demo/plans/`), `session-handoff/` (`SKILL.md`), `session-monitor/` (`SKILL.md`), `step-budget/` (Python 3.10+ stdlib)
- **Project Templates (`templates/`):** Drop-in `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.cursor/`, `.agents/`, ignore files, `.graphifyrc`
- **Optional Third-Party Integrations (`integrations/`):** `context-mode/` (incl. `fixtures/gradle-debug.log`), `rtk/`, `graphify/`, `ripgrep/`
- **Docs & Output Gallery (`docs/`):** `GUIDE.md`, `SHOWCASE.md`, `formula.txt`, `measurement.csv`, `verify.sh`, `adr/README.md` (links per-tool ADRs under `tools/*/docs/adr/`; do not edit ADRs for routine changes)
- **Unified Installer & Isolated Tests:** `install.sh`, `tools/code-review/install.sh`, `tests/`

## Non-Negotiable Engineering Invariants
1. **Zero external dependencies:** All custom Python CLIs MUST use Python's standard library only (never add `pip` requirements). All installer scripts MUST remain portable POSIX `sh` (`#!/bin/sh`, `set -eu`).
2. **Offline & local-only by default:** Custom Python tools must never call an AI model, telemetry endpoint, or external network API by default. Only `install.sh` / `tools/code-review/install.sh` (in remote `--repo` mode) and `code-review-prep` (when explicitly opted in via `--sonar`) may issue HTTP(S) requests, and tokens must come strictly from environment variables (`SONAR_TOKEN`) — never config files or logs.
3. **Fail-open & safe-by-default:**
   - `step-budget-hook.py` must always fail open and never crash or block an editor session.
   - `install.sh` and `tools/code-review/install.sh` must never silently overwrite existing user configs or customized skills without explicit `--force` or a new `TOKEN_GUIDE_HOME`.
   - `session-handoff` must refuse to save inside a Git repo unless `.handoffs/` is gitignored and has zero tracked files.
   - `rgx` must remain dry-run by default (0 bytes written without `--apply`), hard-block writes to OS/VCS/sensitive paths (`/`/`/System`/`/etc`/`~/.ssh`/`~/Library`/`.git`), verify SHA-256 on `undo`, and keep undo state outside Git repos.
   - Keep missing telemetry explicitly unknown (`n/a` / `null`) — never fabricate `0` or invent API prices.
4. **Strict privacy & mock-only fixtures:** Never commit personal paths, usernames, real emails, real conversation IDs, credentials, or proprietary project names. All files under `tools/*/examples/`, `tools/phased-plan/demo/`, `integrations/*/examples/`, `integrations/*/fixtures/`, `docs/`, and `tests/fixtures/` must stay 100% synthetic/mock.
5. **Narrow discovery & token hygiene:** Search first with `rg -n -F` / `rg --files -g` and `tools/file-outline/file-outline.py` before reading targeted line slices. Batch independent reads and checks in parallel.
6. **Keep docs & switches synced:** Any CLI switch, default threshold, or example-path change MUST update the tool's `README.md`, root `README.md`, and `docs/GUIDE.md` (verify zero broken relative links and GitHub `#anchor`s).
7. **Versioning & releases (SemVer monorepo):** Never bump `__version__` automatically on docs-only tweaks; bump when shipping a feature/fix release (`PATCH` bugfix, `MINOR` backward-compatible feature, `MAJOR` breaking CLI/JSON change). Always update the tool's `__version__`, `CHANGELOG.md`, and `README.md` together, and create annotated release tags **on `main`** (`<tool>/vX.Y.Z` for single-tool releases, `vX.Y.Z` for umbrella suite releases).

## Verification Commands
Run before reporting completion (all tests execute in disposable temp directories without modifying live `$HOME`):
```sh
python3 tests/check.py                                # Full suite (requires Python 3.10+; includes handoff.py & smoke-test.sh)
sh -n install.sh tools/code-review/install.sh tools/mobile-app-review/install.sh   # POSIX shell syntax check
python3 tools/code-review/scripts/review-prep.py \
  --score '{"correctness":96,"security":100,"architecture":94,"tests":92,"performance":96,"maintainability":94}'
```

## Code review
- **Architecture:** Modular, self-contained zero-dependency CLI tools + POSIX shell installers + Progressive Disclosure Markdown Agent Skills. Do **not** demand packaging as a PyPI package, framework, or OOP hierarchy.
- **Blocking boundaries (P0/P1):**
  - Any third-party Python import in custom CLIs or bashisms in POSIX `sh` scripts.
  - Shell injection (`shell=True` with dynamic input, unquoted variable expansion in `*.sh`), path traversal, unsafe file writes, or silent overwrites of live user configs.
  - Hardcoded personal paths, real secrets, or real session IDs anywhere in source, docs, or fixtures.
  - Breaking ANSI/Unicode card alignment, `--no-color`/`NO_COLOR` behavior, `--json` contracts, or Python 3.9 compatibility in `tools/code-review/scripts/review-prep.py`.
- **Ignore / Out of scope:** Intentional synthetic anti-patterns and mock fixtures inside `tests/`, `integrations/*/fixtures/`, and `*/examples/` are expected test inputs, not production vulnerabilities.
