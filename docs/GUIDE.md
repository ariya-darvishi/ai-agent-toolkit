# User Guide — AI Agent Toolkit

Cross-tool installation, daily engineering workflow, Agent Skill prompts, offline testing, rollback, and troubleshooting across **Antigravity (App & CLI)**, **Claude Code (CLI)**, **Cursor**, and **Codex**.

← Back to **[Repository Overview](../README.md)** · Browse visual previews in **[Output Gallery (`SHOWCASE.md`)](SHOWCASE.md)**

> **Tool-specific manuals live inside each tool's folder** (`tools/<tool>/README.md`) to stay compact and avoid duplication — jump straight to any tool in [Section 2](#2-tool-by-tool-manuals-templates--integrations).

---

## Table of Contents

1. [Installation, Upgrades & Shared State](#1-installation-upgrades--shared-state)
2. [Tool-by-Tool Manuals, Templates & Integrations](#2-tool-by-tool-manuals-templates--integrations)
3. [Core Agent Skills (Ready-to-Use Prompts & Slash Commands)](#3-core-agent-skills-ready-to-use-prompts--slash-commands)
4. [End-to-End Daily Engineering Lifecycle](#4-end-to-end-daily-engineering-lifecycle)
5. [Testing, Rollback & Troubleshooting](#5-testing-rollback--troubleshooting)

---

## 1. Installation, Upgrades & Shared State

All commands below assume your working directory is the repository root (`ai-agent-toolkit/`).

### Prerequisites

```sh
python3 --version   # Python 3.10+ for full suite (code-review-prep, mobile-review-prep & rgx work on Python 3.9+)
git --version       # Required for Git diff/status inspection and offline tests
```

> **macOS note:** macOS's `/usr/bin/python3` may still be Python 3.9. If `python3 --version` prints `3.9.x`, place Homebrew Python 3.10+ (for example `/opt/homebrew/opt/python@3.12/libexec/bin`) ahead of `/usr/bin` in your `PATH`, or invoke the newer interpreter explicitly.

### Option A — Install Everything (Unified `install.sh` — Local or Online)

From a local clone:

```sh
./install.sh                                      # All 8 CLIs + 6 Skills for Antigravity & Cursor
./install.sh --clients agy,cursor,claude          # Include Claude Code CLI (`~/.claude/skills/`)
./install.sh --clients claude                     # Claude Code CLI only
./install.sh --clients all --force                # All 4 clients (Antigravity, Cursor, Codex & Claude Code)
./install.sh --only code-review --clients claude --force
```

Or online via `curl | sh` (no clone required; optionally pin any release tag with `--ref v1.2.0`):

```sh
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/install.sh \
  | sh -s -- --clients agy,cursor,claude

# Pin to a specific release tag:
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/v1.2.0/install.sh \
  | sh -s -- --ref v1.2.0 --clients agy,cursor,claude
```

Add both bin directories to your shell `PATH` (persist in `~/.zshrc` or `~/.bashrc`) and verify:

```sh
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
command -v file-outline rgx session-monitor session-handoff phased-plan step-budget-hook.py code-review-prep mobile-review-prep
```

### Option B — Install Individual Modules Only

Every utility is standalone and can be installed or run without the others:

```sh
./install.sh --only rgx --clients cli             # Plain terminal only (0 tokens, no agent skills)
./install.sh --only rgx --clients all             # CLI + Skill for Antigravity (App/CLI), Cursor, Claude Code & Codex
./install.sh --only file-outline
./install.sh --only session-monitor --clients agy,cursor,claude
./install.sh --only step-budget
./install.sh --only session-handoff --clients agy,cursor,claude
./install.sh --only phased-plan --clients agy,cursor,claude
sh tools/code-review/install.sh agy cursor claude
sh tools/mobile-app-review/install.sh all   # or `cli` for standalone terminal without AI agents
```

You can also execute any script straight from its folder without installing (e.g., `python3 tools/session-monitor/session-monitor.py --help`).

### Safe Upgrades & Shared State Directory

- `./install.sh` refuses to overwrite existing binaries or skills by default. Pass `--force` to update in place, or export `TOKEN_GUIDE_HOME="$HOME/.local/share/ai-agent-toolkit"` for side-by-side upgrades.
- `tools/code-review/install.sh` supports `--force` and `CODE_REVIEW_BIN_DIR="$HOME/bin"`.
- Both `step-budget-hook.py` and `session-monitor` share a private state directory (`0700`) defaulting to `~/.local/state/token-guide-v2` (storing `events.sqlite3`, `errors.log`, `error_streak.json`, and optional `pricing.json`). Override consistently via `STEP_BUDGET_DIR` if needed.

---

## 2. Tool-by-Tool Manuals, Templates & Integrations

Each module keeps its own full reference, CLI switches, environment variables, setup recipes, and runnable examples right inside its directory:

| Module | Dedicated Manual | What Lives Inside |
| --- | --- | --- |
| **`rgx`** | [`tools/rgx/README.md`](../tools/rgx/README.md) | `rg`-backed file/content search anywhere on disk, 6-ecosystem `--package`/`--module` scoping, `--preserve-case`, `--map`, `--with-paths`, 6-layer safety gates & SHA-256 verified `undo` |
| **`file-outline`** | [`tools/file-outline/README.md`](../tools/file-outline/README.md) | Outline-first + slice across 40+ languages (Universal Ctags JSON + built-in regex fallback), `--doctor`, `--json` & Kotlin demo |
| **`session-monitor`** | [`tools/session-monitor/README.md`](../tools/session-monitor/README.md) | 5-client transcript paths, token/cache/MCP spike audits, pricing JSON & switches |
| **`step-budget-hook.py`** | [`tools/step-budget/README.md`](../tools/step-budget/README.md) | 3-tier escalation ladder, 300K/1M context presets, client hook configs, `--doctor` & resets |
| **`session-handoff`** | [`tools/session-handoff/README.md`](../tools/session-handoff/README.md) | `.gitignore` setup, `--pick --emergency` zero-token quota recovery, multi-repo & patch options |
| **`phased-plan`** | [`tools/phased-plan/README.md`](../tools/phased-plan/README.md) | CLI vs. Skill vs. Developer workflow, 1-phase-1-repo enforcement (`--phase-repos`), optional `--phase-naming short\|full\|none` suffixes, `finish` ordered post-phase checklist, validation, sync & [practice demo](../tools/phased-plan/demo/README.md) |
| **`code-review` & `code-review-prep`** | [`tools/code-review/README.md`](../tools/code-review/README.md) | Chat modes (`quick`/`standard`/`deep`), prod-first `prescanSummary`, function-scoped `lock_timeout_raw_map_err_db`, `retrySignalFiles` & `changedSymbolCallers`, fix-sweep rule, full sample report, deterministic A–F grading (with unverified-tests gate) & `.codereview.md`/`.codereview.json` templates |
| **`mobile-app-review` & `mobile-review-prep`** | [`tools/mobile-app-review/README.md`](../tools/mobile-app-review/README.md) | 360° Android/iOS/KMP/Swift-Android audit, 17 modular `--focus` domains (incl. `release-binary` & `testing-qa`), `--auto-reports` (ComposeMetrics/SARIF/Lint/Gitleaks/Trivy/MobSF), `--doctor`, opt-in `--run-tools`, Android↔iOS `parity` & 4-team A–F scorecard |
| **Repo Templates (`templates/`)** | [`templates/README.md`](../templates/README.md) | Drop-in `AGENTS.md`, `CLAUDE.md` (`@AGENTS.md`), `.claude/rules/`, `.claude/settings.json`, `.cursorignore`, `.graphifyrc` |
| **Optional 3rd-Party Integrations** | [`integrations/README.md`](../integrations/README.md) | Setup helpers for `ripgrep` (`rg`), `Graphify`, `RTK`, and `Context Mode MCP` |

---

## 3. Core Agent Skills (Ready-to-Use Prompts & Slash Commands)

All six skills pair compact `SKILL.md` instructions with local zero-token CLI helpers (see [`tools/README.md`](../tools/README.md) for install paths per client):

| Skill | Ready-to-Use Chat Prompt (or Claude Code Slash Command) |
| --- | --- |
| **`rgx`** | *"Use `rgx` (`--summary` / `--compact`) to locate [symbol/file], preview a scoped rename with dry-run first, and only apply once verified."* · Claude Code: `/rgx` |
| **`phased-planning`** | *"Use `phased-planning` to plan [feature] across [repos]. Do not edit product code yet. Freeze contracts, Entry Anchors, Follow Pattern, verification commands, and list open questions."* · Claude Code: `/phased-planning` |
| **`session-handoff`** | *"Use `session-handoff` to pause cleanly, preview with `session-handoff --dry-run`, save the checkpoint, and return the Resume Prompt."* · Claude Code: `/session-handoff` |
| **`session-monitor`** | *"Use `session-monitor` on this session and advise whether to continue, `/compact`, or run `session-handoff`."* · Claude Code: `/session-monitor` |
| **`code-review`** | *"Use `code-review` (standard / quick / deep security) to review this branch against `main`."* · Claude Code: `/code-review` |
| **`mobile-app-review`** | *"Use `mobile-app-review` (`--mode full`, `design`, `release`, `parity`, or `--focus release-binary,testing-qa,motion`) to audit this mobile app."* · Claude Code: `/mobile-app-review` |

---

## 4. End-to-End Daily Engineering Lifecycle

1. **Discover & refactor narrowly:** Use [`rgx`](../tools/rgx/README.md) (`rgx files`, `rgx find --summary/--compact`, optional `--ast` structural search/rewrite via `ast-grep`, dry-run `rgx rename --preserve-case` + `rgx undo`) and [`file-outline`](../tools/file-outline/README.md) (40+ languages with Universal Ctags) + line slices for known targets; use `graphify query` for unfamiliar cross-module flows.
2. **Plan anything >5 files:** Run `phased-plan init` (using `--phase-repos` for multi-repo work so **1 phase = 1 repo**, with short role suffixes like `phase-01-backend.md` by default or `--phase-naming full|none`), invoke the `phased-planning` skill to freeze contracts + `Entry Anchors` + `Follow Pattern`, validate `phased-plan check` (`STRUCTURE OK`), and execute **one phase per fresh session** via `phased-plan next --copy` (or your project's custom kickoff prompt). At the end of each phase, have the agent print the ordered **Post-Phase Next Steps** checklist (also available at 0 tokens via `phased-plan finish <slug> <phase>`), clearly separating **Terminal (0 tokens)** steps (`Verification Commands`, `code-review-prep --no-color | pbcopy`, `phased-plan done`, `phased-plan next --copy`) from the **Fresh Session** `code-review` step — avoiding ~140K–200K re-sent context tokens in an extra follow-up turn.
3. **Keep terminal noise small:** Filter everyday Git/test output with [`RTK`](../integrations/rtk/README.md); sanitize and index huge build logs via [`Context Mode MCP`](../integrations/context-mode/README.md).
4. **Watch context health:** Rely on [`step-budget-hook.py`](../tools/step-budget/README.md) 3-tier alerts or run [`session-monitor`](../tools/session-monitor/README.md) on demand:
   - Under warning (`<80K`) → continue.
   - Orange warning (`110K–176K`) with a small remaining step → `/compact` (Antigravity/Claude Code/Codex) or `/summarize` (Cursor).
   - Red warning (`>176K`), phase boundary, model switch, or quota limit → `session-handoff --pick --emergency --copy` (0 tokens) and open a fresh session (or run `/clear` in Claude Code before pasting the Resume Prompt).
5. **Pre-merge audit:** Run `code-review-prep` with no flags for uncommitted work, or `code-review-prep --base <your default branch>` for a branch (0 tokens), and invoke [`code-review`](../tools/code-review/README.md) (or `/code-review` in Claude Code) in a fresh read-only session before merging.

---

## 5. Testing, Rollback & Troubleshooting

### Run the Offline Verification Suite

```sh
python3 tests/check.py                 # End-to-end tests in isolated temporary homes
sh tools/step-budget/smoke-test.sh     # Standalone hook smoke tests
code-review-prep --score '{"correctness":96,"security":100,"architecture":94,"tests":92,"performance":96,"maintainability":94}'
```

Details of every test case: [`tests/README.md`](../tests/README.md).

### Clean Rollback

1. Remove only the hook/MCP entries you merged into client configs and reload the client.
2. Delete installed binaries (`~/.local/share/token-guide-v2/bin/` and `~/.local/bin/code-review-prep`) and skill folders (`~/.gemini/config/skills/`, `~/.claude/skills/`, `~/.cursor/skills/`, `~/.agents/skills/`).
3. Remove `~/.local/state/token-guide-v2` only if you want to clear local SQLite history, error logs, and pricing files.

### Troubleshooting Quick Reference

| Symptom | Cause & Fix |
| --- | --- |
| `Python 3.10+ required` | Check `python3 --version`; place Homebrew Python 3.10+ ahead of macOS `/usr/bin/python3` in `PATH`. |
| Hook logs in `--doctor` but no Cursor dialog pops up | Cursor `preToolUse` `ask` mode logs events cleanly but does not guarantee a visible modal; test `--cursor-mode post` or `deny` in a test profile. |
| `session-handoff` exits with code `2` | Zero or multiple workspace-verified sessions matched non-interactively; run `session-handoff --sessions`, then pass `--pick`, `--agent <c> --sid <id>`, or `--no-transcript`. |
| `session-handoff` refuses to write | `.handoffs/` must be gitignored and have zero tracked files (`echo '.handoffs/' >> .gitignore`). |
| `session-monitor` shows `n/a` for costs | Provide `--pricing path/to/pricing.json` (exact model IDs) or demo `--price in,cached,out`. |
| `phased-plan check` prints `REVIEW` or `ERROR` | `REVIEW`: unfilled `TBD` / `Draft` markers remain, or `## Handoff` exceeds 8 non-blank lines. `ERROR`: broken links, missing sections, or a phase targeting multiple repositories (split so 1 phase = 1 repo). |
| `code-review-prep` shows `FIX BEFORE MERGE` despite high numbers | A `P1 Major` finding (`--majors`) deducts `15` points on that dimension, gates the overall index at `<= 70` (`Grade C`), and enforces `FIX BEFORE MERGE` by design. |
| `rtk` did not activate in Codex or Claude Code | `sh integrations/rtk/hooks.sh codex` and `sh integrations/rtk/hooks.sh claude` run `--dry-run` preview only; run `codex-apply` or `claude-apply` to activate. |
