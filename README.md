# AI Agent Toolkit

[![Release](https://img.shields.io/github/v/tag/ariya-darvishi/ai-agent-toolkit?filter=v*&label=release&color=0ea5e9)](https://github.com/ariya-darvishi/ai-agent-toolkit/tags)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B%20(code--review%20%2F%20rgx%203.9%2B)-3776ab.svg)](docs/GUIDE.md#prerequisites)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-14b8a6.svg)](#)

A modular, zero-dependency suite of **8 local Python CLI utilities**, **6 Agent Skills**, **lifecycle budget hooks**, **project rule/ignore templates**, and **optional third-party setup helpers** built to make AI-assisted software engineering faster, safer, and drastically lower in token usage across **plain terminals (no AI agent required)**, **Antigravity (App & CLI)**, **Claude Code (CLI)**, **Cursor**, and **Codex**.

> **100% Local & Zero External Dependencies:** Every custom Python tool in this repository uses Python's standard library only, never calls an AI model or billing API, and runs completely offline from your terminal. *(When an AI assistant invokes a CLI or you paste its output into chat, only that compact output enters model context.)*

Start here for the big picture and live visual previews, or open **[`docs/GUIDE.md`](docs/GUIDE.md)** for the full step-by-step installation, configuration, and daily workflow manual.

---

## How the Ecosystem Fits Together

Every tool covers one concrete stage of the AI-assisted engineering loop — and each module is **self-contained** (with its own `README.md`, `examples/`, and standalone `install.sh`):

```text
  1. DISCOVER & RENAME (narrowly)   2. PLAN (>5 to 100+ files)        3. MONITOR & GUARD (live)
  ───────────────────────────────   ──────────────────────────        ─────────────────────────
  rgx + file-outline + Graphify     phased-plan + phased-planning     step-budget-hook.py (3-tier)
  Find files/content + safe undo    Entry Anchors + Follow Pattern    session-monitor (audit/cost)
  Read symbol ranges & slices       Horizontal mobile/multi-repo      Culprit attribution + cooldown
                │                              │                                 │
                └──────────────────────────────┼─────────────────────────────────┘
                                               ▼
  4. HANDOFF (0 tokens, even on quota exhaustion)     5. CODE & SECURITY REVIEW (pre-merge)
  ───────────────────────────────────────────────     ─────────────────────────────────────
  session-handoff (--pick --emergency --copy)         code-review + code-review-prep
  Workspace-verified checkpoints & cross-model        Progressive-disclosure 9-stack audits
  Resume Prompts from any standalone terminal         Deterministic A–F quality grade (0–100)
```

---

## Visual Showcase (Sample Outputs)

All examples below use **100% synthetic/mock data** rendered directly by the bundled CLIs (`--no-color` shown; interactive terminals display ANSI colors automatically). Browse the complete side-by-side gallery of all 8 CLIs + `rg` in **[`docs/SHOWCASE.md`](docs/SHOWCASE.md)**.

### `code-review-prep` — Zero-Token Diff Pre-Scanner & Deterministic A–F Quality Grade

```text
╭─ Code Review Prep ────────────────────────────── S · 1 changed · 1 untracked
│  Target      demo  (.codereview.md: ○ · AGENTS.md: ○ · CLAUDE.md: ○)
│  Churn       +3 -2 lines  (S)
│  Load Refs   references/security.md, references/sql-infra.md, references/ts-js.md
│  Security    ⚠ migrations/0021_refunds.sql, src/refunds.ts
├─ Changed Files (1) ─────────────────────────────────────────────────────────
│  M     +2    -2     src/refunds.ts
├─ Untracked (1 · pre-scanned) ───────────────────────────────────────────────
│  ??    +1           migrations/0021_refunds.sql
├─ Deterministic Pre-Scan Hits (3) ───────────────────────────────────────────
│  ⚠ [ts_unsafe_cast] src/refunds.ts:2  →  const payload = (await req.json()) as any;
│  ✕ [removed_guard] src/refunds.ts:1  →  - requireAuth(user);
│  ⚠ [sql_blocking_ddl] migrations/0021_refunds.sql:1  →  CREATE INDEX idx_refunds_user ON refunds(user_id);
╰─ 💡 Load ONLY listed references/*.md · inspect every hit directly · never guess.

╭─ Code Review · Quality Grade ─────────────────────────── 🟠 FIX BEFORE MERGE
│  Grade      Grade C  [████████░░░░]  70/100  (gated from 88 · 1 P1 major(s) → max 70)
├─ Dimension Breakdown (100% Weight) ─────────────────────────────────────────
│  correctness     (25%)  [████████░░]  77/100  ⚠ 1 P1 (−15)
│  security        (25%)  [··········]     N/A
│  architecture    (15%)  [█████████░]  94/100
│  tests           (15%)  [█████████░]  90/100
│  performance     (10%)  [██████████]  96/100
│  maintainability (10%)  [██████████]  95/100
╰─ Release Readiness: 🟠 FIX BEFORE MERGE
```

<details>
<summary><strong>Preview: Full <code>code-review</code> Skill Report in Chat (Exact <code>file:line</code>, Quoted Code, Impact &amp; Minimal Fix)</strong></summary>

> #### 🔴 DO NOT MERGE — SECURITY / DATA RISK · Grade D (`50/100`) `█████░░░░░`
> **Readiness Gate:** Gated from `80` → `50` (`1 P0 blocker → max 50`; auto-blocked on `security` P0)
> **Scope:** `demo` (`src/refunds.ts`, `migrations/0021_refunds.sql`) · **Diff Size:** `S` (`+3 / -2`) · **Mode:** `standard` · **Loaded Refs:** `security.md`, `sql-infra.md`, `ts-js.md`

##### [🔴 P0 · security · high confidence] `src/refunds.ts:1` — Authentication Guard Removed from Refund Handler
```diff
- requireAuth(user);
```
- **Impact:** Any unauthenticated caller can invoke the refund endpoint and trigger unauthorized refunds.
- **Minimal Fix:**
```ts
requireAuth(user);
```

##### [🟠 P1 · performance · high confidence] `migrations/0021_refunds.sql:1` — Blocking Non-Concurrent Index on Production Table
```sql
CREATE INDEX idx_refunds_user ON refunds(user_id);
```
- **Impact:** Holds a `SHARE` lock on `refunds` for the entire index build, blocking concurrent writes during deployment.
- **Minimal Fix:**
```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_refunds_user ON refunds(user_id);
```

*Includes Quality Breakdown table, `P2`/`P3` findings, Pre-Scan Disposition (`Confirmed` / `Safe` / `Needs Context`), and Missing Tests + Verification commands — see the full report in [`docs/SHOWCASE.md`](docs/SHOWCASE.md) or [`tools/code-review/README.md`](tools/code-review/README.md).*

</details>

### `session-monitor` — Local Token, Cache, Spike & Cost Audit

```text
╭─ Session Monitor · codex ──────────────────────────────── 🟢 BELOW WARNING
│  Session    rollout-demo  ·  2026-12-23 03:40  ·  20m 00s
│  Model      demo-model (low)
├─ Context & API Estimates ─────────────────────────────────────────────────
│  Budget     [█░░░░░░░░░░░░░]   9%  10,000 / 110,000 · Peak 90,000
│  Cache      [░░░░░░░░░░░░░░]   0%  0 cached · 10,000 uncached
│  Limits     80,000 warning · 110,000 budget
│  Total      In 100,000 · Cached 0 · Out 10,000 · API estimate ~$0.400000
│  Uncached   100,000 · Reasoning n/a
│  Cost       Last ~$0.100000 · Hypothetical cache difference ~$0.000000
├─ By Model / Effort ───────────────────────────────────────────────────────
│  ▸ demo-model (low)  ·  In 100,000 · Cached 0 · Out 10,000 · API estimate ~$0.400000
╰─ ✓ Below your warning threshold. Check usage before long steps.
```

<details>
<summary><strong>More Visual Previews: <code>session-handoff</code>, <code>phased-plan</code>, <code>step-budget-hook</code> &amp; <code>file-outline</code></strong></summary>

#### `session-handoff --sessions` (Zero-Token Standalone Terminal Recovery)
```text
╭─ Local Sessions (1) ─────────────────────────────────────────────────── demo
│  [1]  agy     · 0s ago   · ✓ tool paths       · aaaaaaaa
│       💬 First: Goal: Implement partial refunds endpoint with idempotency key
│       ↳  Last:  Great, now add concurrent retry unit tests
╰─ 💡 Run `session-handoff --pick --emergency --dry-run` or `--agent CLIENT --sid PREFIX`
```

#### `phased-plan status` & `phased-plan check`
```text
╭─ Phased Plan · Status ────────────────────────────────── 1 plan(s) · 0/6 tasks
│  Plan        01-billing-refund  (Phase 01 (`todos/phase-01.md`))
│  Progress    [░░░░░░░░░░░░░░]   0%  0/6 tasks  ·  updated 2026-12-25 23:03
│    ○ phase-01.md    [░░░░░░░░]  0/3   [standard]  Phase 01 — Billing Refund (Step 1)
│    ○ phase-02.md    [░░░░░░░░]  0/3   [standard]  Phase 02 — Billing Refund (Step 2)
╰─ 💡 Tip: run `phased-plan next <slug> --copy` to get the fresh-session prompt

╭─ Phased Plan · check ───────────────────────────────────────── 🟢 STRUCTURE OK
│  ✓ 01-billing-refund        STRUCTURE OK  ·  approval and tests are separate
╰─ ✓ All checked plan(s) passed structural checks.
```

#### `step-budget-hook.py` (3-Tier Inline Alert with Culprit Attribution)
```text
🟠 Step-Budget Hook · COMPACT / WRAP UP (SESSION BLOAT · Event 14)
Context: [██████████] 124.5K / 110K (113%) · Cache: 84% (104.6K cached · 19.9K uncached)
Recent tools: read_file(BillingService.kt), mcp:graphify/query_graph, run_command(pytest)
💡 What to do: Let this reply finish, then run `/compact` (for a small remaining step) or save a checkpoint with `session-handoff --agent agy --sid aaaaaaaa --dry-run`.
🔍 Inspect: `session-monitor --agent agy --sid aaaaaaaa`
```

#### `file-outline` (Outline-First + Slice Discovery)
```text
╭─ File Outline · tools/file-outline/examples/Tiny.kt ─── 4 lines · 0 imports
│          L1 | fun one() = 1
│       L2-L4 | fun two()
╰─ 2 symbols · approximate spans (verify against source)
```

</details>

---

## Complete Component Matrix

### 1. Custom Python CLI Utilities (8 Zero-Dependency Tools in [`tools/`](tools/README.md))

| CLI Tool | Version Tag | Source | Docs & Examples | What It Does | Python |
| --- | --- | --- | --- | --- | --- |
| **`rgx`** | `rgx/v1.1.0` | [`tools/rgx/rgx.py`](tools/rgx/rgx.py) | [`README.md`](tools/rgx/README.md) · [`examples/`](tools/rgx/examples/) | Fast file/content search (`fd`/`rg` + stdlib fallback + macOS `--spotlight` + `rgx doctor`) showing exact `path:line:col`, context & enclosing symbol, plus optional `ast-grep` `--ast` & dry-run-first atomic `replace`/`rename` (`--preserve-case`, `--map`, `--with-paths`, 6-ecosystem `--package`/`--module` incl. Android/Kotlin/Java & Swift/iOS), 6-layer safety gates & SHA-256 verified `undo`. | 3.9+ |
| **`file-outline`** | `file-outline/v1.1.0` | [`tools/file-outline/file-outline.py`](tools/file-outline/file-outline.py) | [`README.md`](tools/file-outline/README.md) · [`examples/`](tools/file-outline/examples/) | Extracts declaration signatures and line ranges across 40+ languages via optional Universal Ctags JSON (`--engine auto`, `--doctor`, `--json`) with built-in regex fallback (`.kt`, `.kts`, `.swift`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`, `.go`) so agents read targeted slices instead of whole files. | 3.10+ |
| **`session-monitor`** | `session-monitor/v1.1.0` | [`tools/session-monitor/session-monitor.py`](tools/session-monitor/session-monitor.py) | [`README.md`](tools/session-monitor/README.md) · [`examples/`](tools/session-monitor/examples/) | Read-only local usage audit across Antigravity App/CLI, Claude Code CLI, Codex, and Cursor (context size with over-budget overflow bar, cache share, MCP/tool spikes, compactions, `--today` partial/complete totals, explicit API estimates, `--health`). | 3.10+ |
| **`step-budget-hook.py`** | `step-budget/v1.1.0` | [`tools/step-budget/step-budget-hook.py`](tools/step-budget/step-budget-hook.py) | [`README.md`](tools/step-budget/README.md) · [`examples/`](tools/step-budget/examples/) | Advisory lifecycle hook (`PreInvocation` / `PostToolUse` / `preToolUse`) with 3-tier escalation (`WATCH` → `COMPACT` → `HANDOFF`), over-budget overflow bar, culprit tool/MCP attribution, per-turn cooldown, spike/uncached detection, and `--doctor`. | 3.10+ |
| **`session-handoff`** | `session-handoff/v1.0.0` | [`tools/session-handoff/session-handoff.py`](tools/session-handoff/session-handoff.py) | [`README.md`](tools/session-handoff/README.md) · [`examples/`](tools/session-handoff/examples/) | Workspace-verified Markdown checkpoints (`.handoffs/<TS>-<slug>.md`) with interactive `--pick` / `--sessions` browser, `--emergency` quota-exhaustion recovery, multi-repo snapshots, and cross-model Resume Prompts. | 3.10+ |
| **`phased-plan`** | `phased-plan/v1.2.0` | [`tools/phased-plan/phased-plan.py`](tools/phased-plan/phased-plan.py) | [`README.md`](tools/phased-plan/README.md) · [`examples/`](tools/phased-plan/examples/) | Scaffolds single-repo-per-phase plans (`plan.md`, `progress.md`, `todos/phase-XX-<role>.md` via optional `--phase-naming short\|full\|none` & `--phase-repos`), validates structure/1-phase-1-repo/line budgets/links (`check`), syncs checklists while preserving custom notes, records compact delta decisions (`decide`/`decisions`), and prints fresh-session prompts (`next --copy`). | 3.10+ |
| **`code-review-prep`** | `code-review/v1.3.1` | [`tools/code-review/scripts/review-prep.py`](tools/code-review/scripts/review-prep.py) | [`README.md`](tools/code-review/README.md) · [`examples/`](tools/code-review/examples/) | Zero-token Git diff & standalone file pre-scanner (`S/M/L/XL` sizing, untracked scanning, deleted security guard `removed_guard` detector, `.codereview.json` filters, `--doctor`, opt-in diff-scoped `--run-tools` for `gitleaks`/`semgrep`/`trivy`, `--sarif` & `--sonar` static analysis, progressive-disclosure router) + deterministic A–F Quality Grader (0–100). | 3.9+ |
| **`mobile-review-prep`** | `mobile-app-review/v1.3.1` | [`tools/mobile-app-review/scripts/mobile-review-prep.py`](tools/mobile-app-review/scripts/mobile-review-prep.py) | [`README.md`](tools/mobile-app-review/README.md) · [`examples/`](tools/mobile-app-review/examples/) | Standalone terminal & CI 360° mobile app auditor for Kotlin Android, Swift iOS, KMP/CMP & Swift-on-Android (Skip): 17 modular `--focus` domains (incl. `states-lists`, `motion`, `database`, `release-binary`, `testing-qa`, `parity`), `--auto-reports`, Compose Compiler Metrics, Gitleaks/Trivy/MobSF/SARIF/Lint/JUnit ingestion, `--doctor`, opt-in `--run-tools`, `--checklist`, `--baseline`, `--fail-on`, and 4-team A–F scorecard. | 3.9+ |

### 2. Reusable Agent Skills (6 Colocated Skills inside [`tools/`](tools/README.md))

| Skill | Location | Paired CLI | Best For |
| --- | --- | --- | --- |
| **`rgx`** | [`tools/rgx/SKILL.md`](tools/rgx/SKILL.md) | `rgx` | Progressive-disclosure file/content search (`--summary`/`--compact`, enclosing symbols, 6-ecosystem `--package`/`--module`) and dry-run-first atomic undoable renames instead of verbose `grep` or unsafe `sed -i`. |
| **`code-review`** | [`tools/code-review/SKILL.md`](tools/code-review/SKILL.md) + 9 `references/*.md` | `code-review-prep` + `file-outline` | Security-first, multi-language PR/branch/file reviews across Android, Kotlin, Java, KMP, Swift/iOS, Rust, TS/JS/Next.js, Go, Python, C#/.NET, SQL Migrations, Docker & CI/CD. Respects project architecture (`MVI`, `MVVM`, Modular, Hexagonal) via `.codereview.md`/`AGENTS.md`/`CLAUDE.md` and zero-token `.codereview.json` ignores. |
| **`mobile-app-review`** | [`tools/mobile-app-review/SKILL.md`](tools/mobile-app-review/SKILL.md) + 17 `references/*.md` | `mobile-review-prep` | 360° Mobile App Review across Android, iOS, KMP/CMP & Swift-Android: engineering, security/store compliance, performance, UI/UX, component placement, iconography, product, marketing/analytics, UX psychology, a11y/RTL/Persian, chaos resilience, screen/sheet states/shimmers/paging, animations/jank/Skiko motion, local DB tables/migrations, release binary hardening (R8/iOS strip/dSYM), test suite / real-device QA gates, and cross-platform parity. |
| **`phased-planning`** | [`tools/phased-plan/SKILL.md`](tools/phased-plan/SKILL.md) | `phased-plan` | Multi-layer & 50–100+ file features: bounded discovery with `Entry Anchors` + `Follow Pattern`, frozen contracts, horizontal mobile slicing, `Pre-Flight` & `Batch-First` execution. |
| **`session-handoff`** | [`tools/session-handoff/SKILL.md`](tools/session-handoff/SKILL.md) | `session-handoff` | Clean mid-task pauses, quota-limit saves, and verified model/session switches without leaking secrets or pasting raw transcripts. |
| **`session-monitor`** | [`tools/session-monitor/SKILL.md`](tools/session-monitor/SKILL.md) | `session-monitor` | Single-command on-demand token, cache, spike, and health audit with a 1-line next action (`continue`, `/compact`, or `session-handoff`). |

See **[`tools/README.md`](tools/README.md)** for full skill installation paths across Antigravity, Claude Code, Cursor, and Codex.

### 3. Templates, Integrations, Docs & Tests

| Directory | Documentation | Contents |
| --- | --- | --- |
| **`tools/`** | [`tools/README.md`](tools/README.md) | All 8 self-contained Python CLI utilities + 6 colocated Agent Skills + practice plan ([`tools/phased-plan/demo/`](tools/phased-plan/demo/README.md)). |
| **`templates/`** | [`templates/README.md`](templates/README.md) | Drop-in `AGENTS.md`, `CLAUDE.md`, `.claude/rules/` & `.claude/settings.json`, `.cursorignore`, `.cursorindexingignore`, `gitignore.fragment`, `.graphifyrc`, `.cursor/rules/*.mdc`, and `.agents/rules/verification.md`. |
| **`integrations/`** | [`integrations/README.md`](integrations/README.md) | Optional third-party helpers & configs: [`context-mode/`](integrations/context-mode/README.md) (incl. synthetic Gradle log fixture), [`rtk/`](integrations/rtk/README.md), [`graphify/`](integrations/graphify/README.md), and [`ripgrep/`](integrations/ripgrep/README.md). |
| **`docs/`** | [`docs/README.md`](docs/README.md) | **[User Guide (`GUIDE.md`)](docs/GUIDE.md)**, **[Output Gallery (`SHOWCASE.md`)](docs/SHOWCASE.md)** for all tools at a glance, token-math notes (`formula.txt`), optional `measurement.csv` template, and verification helper (`verify.sh`). |
| **`tests/`** | [`tests/README.md`](tests/README.md) | Isolated offline verification suite (`check.py`, `handoff.py`, `mobile_review.py`, `rgx.py`, `rollout-demo.jsonl`) that never modifies your real sessions or configs. |

---

## Client Compatibility

| Capability | Antigravity (App & CLI) | Claude Code (CLI) | Cursor | Codex |
| --- | --- | --- | --- | --- |
| **Core CLIs (`rgx`, `file-outline`, `phased-plan`, `code-review-prep`, `mobile-review-prep`)** | Full | Full | Full | Full |
| **`session-monitor` telemetry** | Token + cache + spikes + MCPs | Exact token + cache read/write + streaming dedup + spikes + MCPs | Chars + observable events + SQLite steps | Exact token + window + reasoning |
| **`step-budget-hook.py`** | `PreInvocation` (token + step) | `PostToolUse` (`systemMessage` + `additionalContext`, token + step) | `preToolUse` (`ask`/`deny`/`post`, step) | `PostToolUse` (token + step) |
| **`session-handoff` workspace discovery** | `tool_calls` paths + `brain/*/task.md` | `cwd` + `sessionId` + `~/.claude/projects/<slug>/` | `~/.cursor/projects/<slug>/` + `workspaceUri` | `session_meta.cwd` / `turn_context.cwd` |
| **Agent Skills install root** | `~/.gemini/config/skills/` | `~/.claude/skills/` *(also `/skill-name`)* | `~/.cursor/skills/` | `~/.agents/skills/` |
| **Project instructions & scoped rules** | `AGENTS.md` + `.agents/rules/` | `CLAUDE.md` (`@AGENTS.md`) + `.claude/rules/` + `.claude/settings.json` | `AGENTS.md` + `.cursor/rules/` + `.cursorignore` | `AGENTS.md` |

---

## Quick Start

### Option 1 — Local Clone (Recommended, Offline)

```sh
git clone https://github.com/ariya-darvishi/ai-agent-toolkit.git
cd ai-agent-toolkit

# Install all 8 CLIs + 6 Skills for Antigravity and Cursor (default)
./install.sh

# Include Claude Code CLI (or pass --clients all for Antigravity, Cursor, Codex & Claude Code)
./install.sh --clients agy,cursor,claude
./install.sh --clients claude

# Or install only one module (e.g. code-review only)
./install.sh --only code-review --clients agy,cursor,claude --force
```

### Option 2 — Online One-Liner (No Clone Required)

```sh
# Full toolkit (Antigravity + Cursor + Claude Code; optionally pin with --ref v1.3.0)
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/install.sh \
  | sh -s -- --clients agy,cursor,claude

# Or install ONLY standalone `code-review` (optionally pin with --ref code-review/v1.3.0)
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/code-review/install.sh \
  | sh -s -- agy cursor claude
```

### Add Binaries to `PATH` & Verify

```sh
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
command -v file-outline rgx session-monitor session-handoff phased-plan step-budget-hook.py code-review-prep mobile-review-prep
python3 tests/check.py
```

### (Optional) Generate Hook Config for Automatic Context Warnings

```sh
python3 tools/step-budget/config.py agy
python3 tools/step-budget/config.py claude
python3 tools/step-budget/config.py cursor --cursor-mode ask
python3 tools/step-budget/config.py codex
```

Merge the printed JSON entry into your client's hook configuration (for Claude Code, merge under `"hooks"` inside `~/.claude/settings.json` or `.claude/settings.json`; never overwrite existing entries). See **[`tools/step-budget/README.md`](tools/step-budget/README.md#recommended-presets-by-model-context-window)** for 300K/1M context threshold presets and exact client config paths.

---

## Quick CLI Switches Cheat Sheet

- **`rgx`:** `-V`/`--version` · Subcommands: `files` (`ls`/`locate`), `find` (`grep`/`search`), `replace`, `rename`, `undo [TX_ID]`, `history`, `doctor` · Key flags: `--ast`, `--lang LANG`, `--in PATH...`, `--home`, `--system`, `--spotlight`, `--package PKG`, `--with-importers`, `--module MOD`, `--name GLOB`, `--glob`, `--exclude`, `--ext`, `--type`, `--lines START:END`, `--skip-comments`, `--word`, `--regex`, `--preserve-case`, `--map OLD=NEW`, `--map-file FILE`, `--with-paths`, `--include-dirs`, `--apply`, `-i`/`--interactive`, `--max-files N`, `--allow-broad`, `--require-clean-git`, `--summary`, `--compact`, `--json`, `--pick`, `--open`, `--copy`, `--no-fd`, `--no-rg`, `--color`/`--no-color` ([full docs](tools/rgx/README.md))
- **`file-outline`:** `<paths...>`, `-V`/`--version`, `--engine {auto,ctags,regex}`, `--doctor`, `--json`, `--include-previews`, `--max-depth N`, `--ext .kt,.swift,.py`, `--color`, `--no-color` ([full docs](tools/file-outline/README.md))
- **`session-monitor`:** `-V`/`--version`, `--agent {auto,all,agy,agy-cli,codex,cursor,claude}`, `--sid ID`, `--file PATH`, `--recent [N]`, `--today`, `--health`, `--pricing PATH`, `--price IN,CACHED,OUT`, `--by-model`, `--soft-tokens N`, `--hard-tokens N`, `--json`, `--color`/`--no-color` ([full docs](tools/session-monitor/README.md))
- **`step-budget-hook.py`:** `-V`/`--version`, `--agent {cursor,agy,codex,claude}`, `--doctor`, `--reset`, `--soft N`, `--hard N`, `--soft-tokens N`, `--hard-tokens N`, `--critical-tokens N`, `--repeat-tokens N`, `--cooldown-steps N`, `--cursor-mode {ask,deny,post}`, `--color`/`--no-color` ([full docs](tools/step-budget/README.md))
- **`session-handoff`:** `-V`/`--version`, `--dir DIR`, `--repos DIR...`, `--agent {auto,agy,agy-cli,codex,cursor,claude}`, `--sid ID`, `--sessions [N]`, `--pick`, `--emergency`, `--tail N`, `--note TEXT`, `--with-patch`, `--auto-plan`, `--allow-unverified-workspace`, `--no-transcript`, `--slug`, `--title`, `--goal`, `--done`, `--todo`/`--next`, `--blocker`, `--verify`, `--model`, `--plan`, `--sync-progress`, `--dry-run`, `--list [N]`, `--latest`, `--resume`, `--copy`, `--json`, `--color`/`--no-color` ([full docs](tools/session-handoff/README.md))
- **`phased-plan`:** `-V`/`--version` · Common `--dir`, `--json`, `--color`/`--no-color` · Subcommands: `init <slug> [--repo|--phase-repos] [--phase-naming short|full|none]`, `status [slug]`, `list`, `next [slug] [--copy|--raw]`, `check [slug]`, `add-task <slug> <phase> <task> [--sync-next]`, `done <slug> <phase> <task> [--undo|--confirm-all|--sync-next]`, `decide <slug> "<decision>" [--phase N] [--rationale TEXT]`, `decisions [slug]` ([full docs](tools/phased-plan/README.md))
- **`code-review-prep`:** `-V`/`--version`, `--dir DIR`, `--base REF` (missing refs fall back to an available branch; see the [CLI docs](tools/code-review/README.md)), `--staged`, `--unstaged`, `--files`, `--paths [PATHS...]`, `--config PATH`, `--no-config`, `--doctor`, `--run-tools TOOLS`, `--semgrep-config CFG`, `--offline`, `--sarif PATH` *(repeatable)*, `--sarif-all`, `--sonar`, `--sonar-url`, `--sonar-project`, `--sonar-branch`, `--sonar-pr`, `--sonar-all`, `--score JSON`, `--blockers JSON`, `--majors JSON`, `--minors JSON`, `--block-release`, `--json`, `--color`/`--no-color` ([full docs](tools/code-review/README.md))
- **`mobile-review-prep`:** `-V`/`--version`, `--dir DIR`, `--android DIR`, `--ios DIR`, `--paths [PATHS...]`, `--mode {quick,tech,design,growth,release,parity,full}`, `--focus MODULES`, `--config PATH`, `--no-config`, `--screenshots DIR`, `--sarif PATH`, `--lint-xml PATH`, `--junit PATH`, `--compose-metrics PATH`, `--gitleaks PATH`, `--trivy PATH`, `--mobsf PATH`, `--auto-reports`, `--doctor`, `--run-tools [LIST]`, `--baseline PATH`, `--checklist MODULE`, `--score JSON`, `--blockers JSON`, `--majors JSON`, `--minors JSON`, `--block-release`, `--format {terminal,markdown,json}`, `--json`, `--fail-on {none,p0,p1,p2}`, `--color`/`--no-color` ([full docs](tools/mobile-app-review/README.md))

---

## Repository Layout

```text
ai-agent-toolkit/
├── README.md                    # Master overview, visual showcase & quick start (this file)
├── CHANGELOG.md                 # SemVer release history & per-tool tag matrix
├── AGENTS.md                    # Repository working agreement & code-review rules
├── CLAUDE.md                    # Claude Code entry point (imports @AGENTS.md)
├── install.sh                   # Unified installer (all modules, local clone OR curl | sh)
├── LICENSE                      # MIT License
├── .gitignore                   # Standard Git exclusions
├── tools/                       # All 8 self-contained CLIs + 6 colocated Agent Skills
│   ├── code-review/             # SKILL.md + review-prep.py + 9 references + standalone install.sh + examples/
│   ├── mobile-app-review/       # SKILL.md + mobile-review-prep.py + 17 references + standalone install.sh + examples/
│   ├── file-outline/            # file-outline.py + install.sh + examples/
│   ├── phased-plan/             # phased-plan.py + SKILL.md + demo/plans/ + install.sh + examples/
│   ├── rgx/                     # rgx.py + SKILL.md + install.sh + examples/ (search + safe atomic rename/undo)
│   ├── session-handoff/         # session-handoff.py + SKILL.md + install.sh + examples/
│   ├── session-monitor/         # session-monitor.py + SKILL.md + pricing.example.json + install.sh + examples/
│   └── step-budget/             # step-budget-hook.py + config.py + client hooks + resets + smoke-test.sh + examples/
├── templates/                   # Drop-in repo rules & ignores (AGENTS.md, CLAUDE.md, .claude/, .cursor/, .agents/)
├── integrations/                # Optional 3rd-party tools (context-mode/, rtk/, graphify/, ripgrep/)
├── docs/                        # User guide (GUIDE.md), output gallery (SHOWCASE.md), formula.txt & verify.sh
└── tests/                       # Offline end-to-end test suite (check.py, handoff.py, fixtures/)
```

---

## Privacy, Safety & License

- **Local-only:** None of the eight custom utilities make network calls or transmit transcripts/code externally by default.
- **Keep generated folders untracked:** Merge [`templates/gitignore.fragment`](templates/gitignore.fragment) into every target repo so `.handoffs/` and `graphify-out/` are never committed.
- **Review before sharing:** Always inspect `session-handoff --dry-run` before saving or sharing; redaction of secrets is best-effort.
- **License:** Released under the [MIT License](LICENSE).

---

## Next Step

Read **[`docs/GUIDE.md`](docs/GUIDE.md)** for cross-tool installation, daily engineering lifecycle workflows, rollback, and troubleshooting — or open any tool's dedicated `tools/<tool>/README.md` for full switches and examples.
