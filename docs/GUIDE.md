# User Guide — AI Agent Toolkit

Complete installation, configuration, and day-to-day operational manual for all **6 custom Python CLI utilities**, **4 Agent Skills**, **project rule/ignore templates**, **practice examples**, and **optional third-party integrations**.

← Back to **[Repository Overview](../README.md)** · Browse visual previews in **[Output Gallery (`SHOWCASE.md`)](SHOWCASE.md)**

---

## Table of Contents

1. [Installation & Environment Setup](#1-installation--environment-setup)
2. [`file-outline` — Outline-First + Slice Code Discovery](#2-file-outline--outline-first--slice-code-discovery)
3. [`session-monitor` — Local Token, Cache, Spike & Cost Audits](#3-session-monitor--local-token-cache-spike--cost-audits)
4. [`step-budget-hook.py` — Automatic 3-Tier Context Budget Warnings](#4-step-budget-hookpy--automatic-3-tier-context-budget-warnings)
5. [`session-handoff` — Clean Checkpoints & Quota-Emergency Recovery](#5-session-handoff--clean-checkpoints--quota-emergency-recovery)
6. [`phased-plan` — Multi-Phase Planning & Progress Synchronization](#6-phased-plan--multi-phase-planning--progress-synchronization)
7. [`code-review` & `code-review-prep` — Security-First Multi-Language Code Review](#7-code-review--code-review-prep--security-first-multi-language-code-review)
8. [Core Agent Skills (`phased-planning`, `session-handoff`, `session-monitor`, `code-review`)](#8-core-agent-skills)
9. [Project Rules, `AGENTS.md`, `CLAUDE.md` & Ignore Templates (`templates/`)](#9-project-rules-agentsmd-claudemd--ignore-templates)
10. [Optional Third-Party Tools (`rg`, `Graphify`, `RTK`, `Context Mode MCP`)](#10-optional-third-party-tools)
11. [End-to-End Daily Engineering Lifecycle](#11-end-to-end-daily-engineering-lifecycle)
12. [Testing, Rollback & Troubleshooting](#12-testing-rollback--troubleshooting)

---

## 1. Installation & Environment Setup

All commands below assume your working directory is the repository root (`ai-agent-toolkit/`).

### Prerequisites

```sh
python3 --version   # Python 3.10+ for full suite (code-review-prep works on Python 3.9+)
git --version       # Required for Git diff/status inspection and offline tests
```

> **macOS note:** macOS's `/usr/bin/python3` may still be Python 3.9. If `python3 --version` prints `3.9.x`, place Homebrew Python 3.10+ (for example `/opt/homebrew/opt/python@3.12/libexec/bin`) ahead of `/usr/bin` in your `PATH`, or invoke the newer interpreter explicitly.

### Option A — Install Everything (Unified `install.sh` — Local or Online)

From a local clone:

```sh
./install.sh                                      # All 6 CLIs + 4 Skills for Antigravity & Cursor
./install.sh --clients agy,cursor,claude          # Include Claude Code CLI (`~/.claude/skills/`)
./install.sh --clients claude                     # Claude Code CLI only
./install.sh --clients all --force                # All 4 clients (Antigravity, Cursor, Codex & Claude Code)
./install.sh --only code-review --clients claude --force
```

Or online via `curl | sh` (no clone required):

```sh
curl -fsSL https://raw.githubusercontent.com/<OWNER>/ai-agent-toolkit/main/install.sh \
  | sh -s -- --repo <OWNER>/ai-agent-toolkit --clients agy,cursor,claude
```

Add both bin directories to your shell `PATH` (persist in `~/.zshrc` or `~/.bashrc`) and verify:

```sh
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
command -v file-outline session-monitor session-handoff phased-plan step-budget-hook.py code-review-prep
```

### Option B — Install Individual Modules Only

Every utility is standalone and can be installed or run without the others:

```sh
./install.sh --only file-outline
./install.sh --only session-monitor --clients agy,cursor,claude
./install.sh --only step-budget
./install.sh --only session-handoff --clients agy,cursor,claude
./install.sh --only phased-plan --clients agy,cursor,claude
sh tools/code-review/install.sh agy cursor claude
```

You can also execute any script straight from its folder without installing (e.g., `python3 tools/session-monitor/session-monitor.py --help`).

### Safe Upgrades & Shared State Directory

- `./install.sh` refuses to overwrite existing binaries or skills by default. Pass `--force` to update in place, or export `TOKEN_GUIDE_HOME="$HOME/.local/share/ai-agent-toolkit"` for side-by-side upgrades.
- `tools/code-review/install.sh` supports `--force` and `CODE_REVIEW_BIN_DIR="$HOME/bin"`.
- Both `step-budget-hook.py` and `session-monitor` share a private state directory (`0700`) defaulting to `~/.local/state/token-guide-v2` (storing `events.sqlite3`, `errors.log`, `error_streak.json`, and optional `pricing.json`). Override consistently via `STEP_BUDGET_DIR` if needed.

---

## 2. `file-outline` — Outline-First + Slice Code Discovery

**Purpose:** Inspect declaration signatures and approximate line ranges of large files before reading only the targeted lines (`Outline-First + Slice`), avoiding dumping 500–2,000-line files into context.

**Supported extensions:** `.kt`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`

> **Limitation:** `file-outline` uses regex patterns and brace-depth counting rather than a full AST parser. Comments, multiline strings, macros, or unusual nesting can shift spans — always verify critical edits against actual source lines or your IDE/LSP.

```sh
# Outline a single file, then read only the target slice
file-outline tools/file-outline/examples/Tiny.kt
sed -n '2,4p' tools/file-outline/examples/Tiny.kt

# Outline a directory filtered by extension & depth
file-outline src/ --ext .kt,.rs --max-depth 3

# Include Kotlin @Preview functions (hidden by default to save tokens)
file-outline src/ui/HomeScreen.kt --include-previews

# Disable ANSI colors when piping output
file-outline src/ui/HomeScreen.kt --no-color
```

Full switch reference: [`tools/file-outline/README.md`](../tools/file-outline/README.md).

---

## 3. `session-monitor` — Local Token, Cache, Spike & Cost Audits

**Purpose:** Read-only local usage audit across five client formats without calling any model or billing API:

| Client | `--agent` | Local Transcript Path | Reported Metrics |
| --- | --- | --- | --- |
| **Claude Code (CLI)** | `claude` | `${CLAUDE_CONFIG_DIR:-~/.claude}/projects/*/*.jsonl` | Exact token samples (`input + cache_read + cache_creation`), streaming `message.id` deduplication, sidechain filtering, `compact_boundary`, tool & MCP spikes |
| **Codex** | `codex` | `$CODEX_HOME/sessions/**/rollout-*.jsonl` | Exact token samples, `model_context_window`, cache share, spikes, reasoning tokens (when present) |
| **Antigravity App** | `agy` | `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` | `PLANNER_RESPONSE` usage (assumes separate uncached + `cache_read_tokens`), tool & MCP activity, spikes, compactions |
| **Antigravity CLI** | `agy-cli` | `~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl` | Same schema assumptions as Antigravity App |
| **Cursor** | `cursor` | `~/.cursor/projects/*/agent-transcripts/*/*.jsonl` | Transcript characters, observable tool events, and SQLite hook event counts (Cursor does not log local token counts) |

### Common Commands

```sh
session-monitor                                        # Latest modified session across all clients
session-monitor --agent claude                         # Latest Claude Code CLI session
session-monitor --agent agy --sid <id-or-prefix>       # Exact Antigravity session
session-monitor --agent codex --by-model               # Codex breakdown by model/reasoning effort
session-monitor --recent 8                             # Recent sessions table
session-monitor --today                                # Local calendar-day totals (complete vs partial)
session-monitor --health                               # Hook DB diagnostics (--doctor) & skill parity
session-monitor --file tests/fixtures/rollout-demo.jsonl --price 2.5,0.25,15
```

### Accuracy, Privacy & Pricing Notes

- **Missing metrics remain `n/a` (`null` in JSON):** Never fabricated as `0`.
- **`--today` coverage:** Separates `complete` totals from `partial` `calculable` sums with `sessions_with_data` / `sessions_without_data`.
- **Safe tool/MCP breakdown:** Normalizes MCP calls to `mcp:<server>/<tool>` and prints only safe file basenames or command executables — never full paths or raw arguments.
- **Explicit pricing only:** Copy [`tools/session-monitor/pricing.example.json`](../tools/session-monitor/pricing.example.json) to `~/.local/state/token-guide-v2/pricing.json` (keyed by exact model ID) or pass `--pricing` / `--price`. Cache write charges, tiers, quotas, and taxes are not modeled; confirm real billing in your provider dashboard.

Full switch reference: [`tools/session-monitor/README.md`](../tools/session-monitor/README.md).

---

## 4. `step-budget-hook.py` — Automatic 3-Tier Context Budget Warnings

**Purpose:** Advisory lifecycle hook that watches transcript token telemetry (or hook event counts as fallback) and alerts you before context bloats or uncached input spikes. It **never** auto-compacts a chat and **fails open** on errors so your workflow is never blocked.

### Generate Client Config (Merge — Never Overwrite)

```sh
python3 tools/step-budget/config.py agy                        # -> merge into .agents/hooks.json or plugin hooks.json
python3 tools/step-budget/config.py claude                     # -> merge under "hooks" in ~/.claude/settings.json (PostToolUse)
python3 tools/step-budget/config.py codex                      # -> merge into ~/.codex/hooks.json (PostToolUse)
python3 tools/step-budget/config.py cursor --cursor-mode ask   # -> merge into ~/.cursor/hooks.json (preToolUse)
```

> **Client caveats:**
> - **Claude Code (CLI):** Merge the generated `PostToolUse` array under `"hooks"` inside `~/.claude/settings.json` (global) or `.claude/settings.json` (project). Claude Code renders `systemMessage` directly in your terminal while passing `hookSpecificOutput.additionalContext` to Claude for the next turn.
> - **Antigravity:** Do not register the exact same hook in both `.agents/hooks.json` and a plugin, or events fire twice.
> - **Cursor `ask` mode:** Accepted by `preToolUse` and logged to SQLite, but Cursor does not guarantee displaying a visible confirmation dialog; test with `--soft 2 --hard 3` or evaluate `--cursor-mode post` / `deny`.

### 3-Tier Escalation Ladder, Culprit Attribution & Cooldown

Every alert card displays a 10-block budget gauge, safe `Recent tools:` attribution (file basenames, command names, and `mcp:<server>/<tool>`), a concrete `What to do` action, and a one-line `Inspect:` command:

| Tier | Badge | Default Trigger | Action (After Current Reply Finishes) |
| --- | --- | --- | --- |
| **Tier 1** | `🟡 WATCH` | `80,000` (`CTX_SOFT`), `+25K` jump, or `HIGH UNCACHED INPUT` below ceiling | Finish the current step, narrow large reads, avoid starting a new task here. |
| **Tier 2** | `🟠 COMPACT / WRAP UP` | `110,000` (`CTX_HARD`), repeating every `50,000` (`CTX_REPEAT`) | Run `/compact` (or `/summarize` in Cursor) for a small remaining step, or run `session-handoff --dry-run`. |
| **Tier 3** | `🔴 HANDOFF RECOMMENDED` | `176,000` (`CTX_CRITICAL`, default `1.6× hard`) | Stop expanding this chat; run `session-handoff --agent <client> --sid <id> --emergency --copy` and open a fresh session. |

#### Recommended Presets by Model Context Window

| Model Context Window | `--soft-tokens` | `--hard-tokens` | `--critical-tokens` | `--repeat-tokens` | `--cooldown-steps` |
| --- | --- | --- | --- | --- | --- |
| **Default / 128K–200K** | `80,000` | `110,000` | `176,000` | `50,000` | `4` |
| **300K (balanced)** | `120,000` | `165,000` | `225,000` | `50,000` | `4` |
| **300K (strict quota-saving)** | `100,000` | `140,000` | `195,000` | `45,000` | `4` |
| **1M (large repo, quota-guarded)** | `150,000` | `220,000` | `320,000` | `80,000` | `5` |

```sh
# Example: 300K balanced Antigravity config
python3 tools/step-budget/config.py agy \
  --soft-tokens 120000 --hard-tokens 165000 --critical-tokens 225000 \
  --repeat-tokens 50000 --cooldown-steps 4
```

### Diagnostics, Reset & Smoke Tests

```sh
step-budget-hook.py --doctor                        # Check SQLite WAL DB, per-agent counts & errors.log
sh tools/step-budget/reset-agy.sh <CONVERSATION_ID> # Reset one Antigravity session's state
sh tools/step-budget/reset-claude.sh <SESSION_ID>   # Reset one Claude Code session's state
sh tools/step-budget/smoke-test.sh                  # Run isolated hook smoke tests
```

Full switch reference: [`tools/step-budget/README.md`](../tools/step-budget/README.md).

---

## 5. `session-handoff` — Clean Checkpoints & Quota-Emergency Recovery

**Purpose:** Generate a workspace-verified local Markdown checkpoint (`.handoffs/<YYYYMMDD-HHMM>-<slug>.md`) with reconciled tasks, Git state, and a copy-paste **Resume Prompt** — completely locally (**0 tokens**).

### Before First Save in Any Repository

`session-handoff` refuses to write inside a Git repo unless `.handoffs/` is gitignored and untracked:

```sh
echo '.handoffs/' >> .gitignore
sh tools/session-handoff/examples/check-ignore.sh
```

### Everyday Checkpoint Flow

```sh
session-handoff --dry-run          # Always preview first
session-handoff                    # Save checkpoint into .handoffs/
session-handoff --resume --copy    # Copy ONLY the Resume Prompt to clipboard
session-handoff --list             # List saved handoffs in .handoffs/
```

### Zero-Token Quota-Emergency Recovery (Standalone Terminal — No Agent Needed)

When your hourly/weekly quota runs out mid-task and you cannot call any agent, open a regular terminal in your repo:

```sh
# 1. Browse newest sessions across Antigravity, Claude Code, Codex, and Cursor (timestamps + first & last prompts)
session-handoff --sessions

# 2. Pick the interrupted session interactively and preview the full cross-model handover pack
session-handoff --pick --emergency --dry-run

# 3. Save with multi-repo snapshot, operator note, secret-scanned diff patch & copy Resume Prompt
session-handoff --pick --emergency \
  --note "Stopped mid-refactor on quota reset; keep API v2 stable" \
  --repos ../demo-backend ../demo-crm \
  --with-patch --copy
```

What `--emergency` adds automatically (still **0 tokens**):
- **Last 4 redacted turns (`--tail 4`)** so the next model sees the exact interrupted micro-step.
- **Tool & Command Ledger + User Constraints:** Edited/read files, failed commands, and EN/FA user corrections so the incoming model avoids repeating dead ends.
- **Semantic Git Context:** `git diff --stat`, function/class `@@ ... @@` hunk headers, declaration outlines for untracked source files, and optional secret-scanned `.patch` (`--with-patch`).
- **Auto-plan detection (`--auto-plan`) + Antigravity `brain/*/task.md` import** and a cross-model Resume Prompt.

### Skipping History or Linking to a Plan

```sh
# Manual checkpoint with zero transcript scanning (private/offline repos)
session-handoff --no-transcript --dry-run \
  --goal "Implement partial refunds" \
  --done "Added backend refund endpoint" \
  --todo "Add concurrent retry tests" \
  --verify "pytest tests/test_refunds.py"

# Link saved checkpoint directly into an active plan's progress.md
session-handoff --plan 01-billing-refund --sync-progress
```

Full switch reference: [`tools/session-handoff/README.md`](../tools/session-handoff/README.md).

---

## 6. `phased-plan` — Multi-Phase Planning & Progress Synchronization

**Purpose:** Manage multi-phase feature plans locally (**0 tokens**): scaffold folders, validate structure and line budgets, synchronize `progress.md`, and generate fresh-session prompts.

| Actor | Role |
| --- | --- |
| **`phased-plan` CLI** | Scaffolds templates, validates structure/links (`check`), updates task counts, syncs `progress.md`, prints fresh-session prompts. |
| **`phased-planning` Skill** | Performs bounded discovery, fills `Entry Anchors` (`file :: symbol()`) + `Follow Pattern` exemplars, freezes contracts, slices 50–100+ file features horizontally, executes approved phases. |
| **You (Developer)** | Sets Goal, Scope, Business Rules, Non-Goals; answers Open Questions; approves contracts before coding; runs final verification. |

### Command Reference

```sh
# 1. Scaffold a new plan
phased-plan init billing-refund --phases 2 --repo backend --model standard \
  --title "Billing Refund" --goal "Allow authorized partial refunds" --non-goals "Email receipts" --overview

# 2. Dashboard, inventory & structural validation
phased-plan                        # Visual progress dashboard (status)
phased-plan list                   # Compact table of all plans
phased-plan check 01-billing-refund  # STRUCTURE OK | REVIEW | ERROR (exit 1)

# 3. Generate & copy fresh-session prompt for the next open phase
phased-plan next 01-billing-refund --copy

# 4. Append, check off, or uncheck tasks (atomically syncs progress.md)
phased-plan add-task 01-billing-refund 1 "Add concurrent retry test"
phased-plan done 01-billing-refund 1 1
phased-plan done 01-billing-refund 1 1 --undo
phased-plan done 01-billing-refund 1 all --confirm-all
```

> **Note:** Custom user-written `Next Exact Action` prose in `progress.md` is preserved automatically during `done` and `add-task` unless you pass `--sync-next`.

Full switch reference: [`tools/phased-plan/README.md`](../tools/phased-plan/README.md).

---

## 7. `code-review` & `code-review-prep` — Security-First Multi-Language Code Review

**Purpose:** High-precision, ultra-low-token PR, branch, commit, and file reviews across **Android, Kotlin, Java, KMP (Android & iOS), Swift/iOS, Rust, TypeScript/JS/Next.js, Go, Python, SQL Migrations, Docker, and CI/CD**.

### Why It Stays Fast & Low-Token
1. **Zero-Token Pre-Scanner (`code-review-prep`):** Runs locally on Git diffs (or standalone files outside Git via `--files`), filters lockfiles/generated bundles, classifies PR size (`S/M/L/XL`), pre-scans **both `+` lines and untracked files**, strips comment noise, detects **deleted security guards (`removed_guard`) on `-` lines**, and routes only the exact `references/*.md` files needed.
2. **Progressive Disclosure (8 On-Demand Checklists):** The core [`tools/code-review/SKILL.md`](../tools/code-review/SKILL.md) is only **73 lines**. Unused language/infra checklists (including `sql-infra.md` for SQL/Docker/CI) are **never loaded** — costing 0 tokens and 0 score penalties when your project doesn't use them.
3. **Deterministic A–F Quality Grading (0–100):** Six percentage-weighted dimensions (`correctness: 25%`, `security: 25%`, `architecture: 15%`, `tests: 15%`, `performance: 10%`, `maintainability: 10%`), explicit `"N/A"` exclusion so unrelated dimensions don't inflate grades, per-dimension severity deductions (`−35` P0 / `−15` P1 / `−5` P2), round readiness gates (`<=50` P0, `<=70` P1), and automatic `🔴 DO NOT MERGE — SECURITY / DATA RISK` on any `security` P0.

### Standalone Terminal Commands (0 Tokens)

```sh
code-review-prep --base main                              # Branch diff vs main
code-review-prep --staged                                 # Staged changes before commit
code-review-prep --files --paths src/auth/ migrations/    # Audit existing files (works outside Git too!)
code-review-prep --base main --json                       # Machine-readable JSON for CI/scripts

# Deterministic A-F Quality Grade calculation
code-review-prep \
  --score '{"correctness":92,"security":"N/A","architecture":94,"tests":90,"performance":96,"maintainability":95}' \
  --blockers '[]' --majors '["correctness"]' --minors '[]'
```

### Chat Review Modes

- **`standard`** *(default)*: Full 6-dimension audit + backwards-compatibility, resilience & AI-trap checks + deterministic A–F Quality Grade & Release Readiness.
- **`quick`**: Ultra-fast pre-commit check — Readiness verdict + `P0`/`P1` bugs, crashes, removed guards, and security flaws only (skips `--score` and numeric grading for lowest tokens).
- **`deep` / `security`**: Full threat model with mandatory [`references/security.md`](../tools/code-review/references/security.md).

Full manual, scoring formulas, architecture templates & prompt recipes: [`tools/code-review/README.md`](../tools/code-review/README.md).

---

## 8. Core Agent Skills

All four skills follow the same design principle: compact `SKILL.md` instructions paired with local zero-token CLI helpers.

| Skill | Ready-to-Use Chat Prompt (or Claude Code Slash Command) |
| --- | --- |
| **`phased-planning`** | *"Use `phased-planning` to plan [feature] across [repos]. Do not edit product code yet. Freeze contracts, Entry Anchors, Follow Pattern, verification commands, and list open questions."* · Claude Code: `/phased-planning` |
| **`session-handoff`** | *"Use `session-handoff` to pause cleanly, preview with `session-handoff --dry-run`, save the checkpoint, and return the Resume Prompt."* · Claude Code: `/session-handoff` |
| **`session-monitor`** | *"Use `session-monitor` on this session and advise whether to continue, `/compact`, or run `session-handoff`."* · Claude Code: `/session-monitor` |
| **`code-review`** | *"Use `code-review` (standard / quick / deep security) to review this branch against `main`."* · Claude Code: `/code-review` |

Full details and client installation paths: [`tools/README.md`](../tools/README.md).

---

## 9. Project Rules, `AGENTS.md`, `CLAUDE.md` & Ignore Templates

Merge templates from [`templates/`](../templates/README.md) selectively into each target repository:

- **`AGENTS.md`** — Enforces narrow discovery (`rg` / `file-outline` / `graphify`) and prevents opening raw `graphify-out/graph.json`.
- **`CLAUDE.md`** — Concise Claude Code entry point that imports `@AGENTS.md` (keeping one single source of truth across all clients).
- **`.claude/rules/verification.md`** — Path-scoped Claude Code rule (`paths:` frontmatter) loaded dynamically only when Kotlin or Python files enter context.
- **`.claude/settings.json`** — Declarative Claude Code `permissions.deny` rules (`Read(./.env)`, `Read(**/*.pem)`, `Read(./.handoffs/**)`, `Read(./graphify-out/**)`) enforcing read exclusions deterministically.
- **`gitignore.fragment`** — Keeps `.handoffs/` and `graphify-out/` untracked.
- **`.cursorignore` & `.cursorindexingignore`** — Excludes secrets, build outputs, and graph caches from Cursor indexing.
- **`.graphifyrc`** — Caps Graphify query budget (`1500`) and depth (`2`).
- **`.cursor/rules/*.mdc` & `.agents/rules/verification.md`** — Glob-triggered rules loaded only when matching files are touched.

Full file-by-file breakdown: [`templates/README.md`](../templates/README.md).

---

## 10. Optional Third-Party Tools

Independent external tools that complement this toolkit (detailed in [`integrations/README.md`](../integrations/README.md)):

- **`ripgrep` (`rg`)** — Ultra-fast literal text (`rg -n -F`) and filename (`rg --files -g`) search (`sh integrations/ripgrep/install-macos.sh` / `install-ubuntu.sh`).
- **`Graphify` (`0.9.131`)** — Local cross-module code knowledge graph (`sh integrations/graphify/install.sh`; requires `uv` + Python 3.12).
- **`RTK` (Rust Token Killer)** — Condenses noisy Git/test terminal output (`sh integrations/rtk/install-macos.sh`, then `sh integrations/rtk/hooks.sh claude` / `codex` preview → `claude-apply` / `codex-apply` / `cursor` / `agy`).
- **`Context Mode MCP` (`2.2.22`)** — Indexes and queries massive build/debug logs via MCP (`sh integrations/context-mode/install.sh`, then `integrations/context-mode/claude-mcp.sh` / `.mcp.json` for Claude Code, `mcp.json` for Cursor/Antigravity, or `codex.toml` for Codex; requires Node.js 24.15.0+).

---

## 11. End-to-End Daily Engineering Lifecycle

1. **Discover narrowly:** Use `rg -n -F` / `rg --files -g` + `file-outline` + line slices for known targets; use `graphify query` for unfamiliar cross-module flows.
2. **Plan anything >5 files:** Run `phased-plan init`, invoke the `phased-planning` skill to freeze contracts + `Entry Anchors` + `Follow Pattern`, validate `phased-plan check` (`STRUCTURE OK`), and execute **one phase per fresh session** via `phased-plan next --copy`.
3. **Keep terminal noise small:** Filter everyday Git/test output with `RTK`; sanitize and index huge build logs via `Context Mode MCP`.
4. **Watch context health:** Rely on `step-budget-hook.py` 3-tier alerts or run `session-monitor` on demand:
   - Under warning (`<80K`) → continue.
   - Orange warning (`110K–176K`) with a small remaining step → `/compact` (Antigravity/Claude Code/Codex) or `/summarize` (Cursor).
   - Red warning (`>176K`), phase boundary, model switch, or quota limit → `session-handoff --pick --emergency --copy` (0 tokens) and open a fresh session (or run `/clear` in Claude Code before pasting the Resume Prompt).
5. **Pre-merge audit:** Run `code-review-prep --base main` (0 tokens) and invoke the `code-review` skill (or `/code-review` in Claude Code) in a fresh read-only session before merging.

---

## 12. Testing, Rollback & Troubleshooting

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
| `phased-plan check` prints `REVIEW` | Unfilled `TBD` / `Draft` markers remain, or `## Handoff` exceeds 8 non-blank lines. |
| `code-review-prep` shows `FIX BEFORE MERGE` despite high numbers | A `P1 Major` finding (`--majors`) deducts `15` points on that dimension, gates the overall index at `<= 70` (`Grade C`), and enforces `FIX BEFORE MERGE` by design. |
| `rtk` did not activate in Codex or Claude Code | `sh integrations/rtk/hooks.sh codex` and `sh integrations/rtk/hooks.sh claude` run `--dry-run` preview only; run `codex-apply` or `claude-apply` to activate. |
