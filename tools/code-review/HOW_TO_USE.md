# How to Use the `code-review` Skill & `code-review-prep` CLI

This guide walks through installation, everyday chat usage in **Antigravity**, **Claude Code (CLI)**, and **Cursor** (plus optional **Codex**), standalone zero-token terminal pre-scans (both Git diffs and direct file audits), `.codereview.md` / `.codereview.json` customization, and the deterministic A–F Quality Grade model.

---

## 1. Prerequisites

- **OS:** macOS or Linux with POSIX `sh`
- **Python:** `Python 3.9+` (`python3` in `PATH`) — zero third-party packages required
- **Git:** Required for branch/staged/unstaged diff triage (optional when auditing files directly with `--files` or outside a Git repository)
- **Optional (recommended for even lower token usage):** `ripgrep` (`rg`) and `file-outline`

---

## 2. Installation

### Local Clone (Offline)

```sh
# Install for Antigravity, Cursor, and Claude Code + install `code-review-prep` into ~/.local/bin
./install.sh agy cursor claude

# Install for a single client or all clients (agy, cursor, codex, claude, all)
./install.sh agy      # -> ~/.gemini/config/skills/code-review/
./install.sh claude   # -> ~/.claude/skills/code-review/ (callable as /code-review in Claude Code CLI)
./install.sh cursor   # -> ~/.cursor/skills/code-review/
./install.sh codex    # -> ~/.agents/skills/code-review/
./install.sh --force all
```

### Online One-Liner (No Clone Required)

```sh
curl -fsSL https://raw.githubusercontent.com/<OWNER>/ai-agent-toolkit/main/tools/code-review/install.sh \
  | sh -s -- --repo <OWNER>/ai-agent-toolkit agy cursor claude
```

### Custom CLI Directory

By default `install.sh` installs `code-review-prep` into `~/.local/bin` (override with `CODE_REVIEW_BIN_DIR`):

```sh
CODE_REVIEW_BIN_DIR="$HOME/bin" sh install.sh --force agy cursor
export PATH="$HOME/.local/bin:$PATH"
command -v code-review-prep
```

### Verify Installation

```sh
code-review-prep \
  --score '{"correctness":96,"security":100,"architecture":94,"tests":92,"performance":96,"maintainability":94}' \
  --blockers '[]' --majors '[]' --minors '[]'
```

You should see a rounded `🟢 READY TO MERGE` card (`Grade A · 96/100`).

---

## 3. Using `code-review` Inside Chat (Antigravity / Claude Code / Cursor / Codex)

Because the skill automatically matches the language of your prompt (English, Persian, etc.), you can invoke it naturally in either language — or directly as `/code-review` in **Claude Code CLI** (e.g., `/code-review quick on staged changes` or `/code-review standard against main`).

### Review Modes

| Mode | When to Use | What It Does |
| --- | --- | --- |
| **`standard`** *(default)* | Everyday branch/PR/MR review | Full 6-dimension audit + matching `references/*.md` + backwards-compatibility & AI-trap checks + deterministic A–F Quality Grade & Release Readiness |
| **`quick`** | Fast pre-commit sanity check | P0/P1 bugs, crashes, removed guards, and security flaws only — skips numeric grading (`--score`) for maximum speed and lowest token usage |
| **`deep` / `security`** | Auth, billing, payments, migrations, webhooks, CI/CD, mobile permissions | Full threat model + mandatory `references/security.md` + line-by-line audit |

### Ready-to-Use Prompt Recipes

**1. Standard branch review (vs. `main`):**
> Use `code-review` to review this branch against `main`.

**2. Fast pre-commit check on staged changes (`quick`):**
> Use `code-review` in `quick` mode on my staged changes.

**3. Deep security, SQL migration & CI/CD audit:**
> Use `code-review` in `deep security` mode on changes touching auth, payments, SQL migrations, and GitHub workflows.

**4. Audit specific existing files or folders (no Git diff required):**
> Use `code-review` to audit `src/billing/` and `src/routes/refunds.rs` for correctness, race conditions, and security issues.

**5. Review with Ticket / Plan Scope (catches scope creep & respects intentional stubs):**
> Use `code-review` against `main`. Plan scope: `todos/phase-02.md` — payment UI wiring is out of scope (compile-only stubs are intentional); verify all backend acceptance criteria, RBAC, and zero-downtime migration safety.

---

## 4. Standalone Terminal Usage (0 Tokens!)

Run `code-review-prep` directly in your terminal **without using any AI tokens** to inspect diff scope, PR size (`S/M/L/XL`), removed security guards, and high-signal traps before opening a review chat:

```sh
# Auto-detect working tree changes (including untracked files!) or last commit if clean
code-review-prep

# Inspect branch changes vs main
code-review-prep --base main

# Inspect only staged changes before committing
code-review-prep --staged

# Audit specific existing files/folders directly (works inside or outside Git!)
code-review-prep --files --paths src/auth/ migrations/0021_billing.sql

# Emit machine-readable JSON (for scripts / CI pipelines)
code-review-prep --base origin/main --json
```

### What `code-review-prep` Automatically Handles
- **Skips noisy files:** Lockfiles (`pnpm-lock.yaml`, `Cargo.lock`, `go.sum`, `poetry.lock`, etc.) and minified/generated bundles are filtered automatically.
- **Metadata-only diff detection & Diff Size (`S/M/L/XL`):** Flags routine lockfile/version bumps and classifies churn (`S <= 150`, `M <= 400`, `L <= 800`, `XL > 800`) with a risk-priority hint for large diffs.
- **Renamed-file protection + comment filtering:** Uses `git diff -M --unified=0`, strips comment-only lines for language scans (secrets are still scanned even in comments), and pre-scans **both added (`+`) lines and untracked files**.
- **Deleted-guard detection (`removed_guard`):** Flags deleted lines (`-`) removing auth, RBAC, signature verification, CSRF, rate-limit, or `FOR UPDATE` guards when not re-added in the same hunk.
- **Smart Progressive-Disclosure routing:** Prints the exact `references/*.md` files the agent needs (including `sql-infra.md` for SQL migrations, Dockerfiles, and CI workflows) — nothing more.

---

## 5. Understanding the Deterministic A–F Quality Grade Model (0–100)

To prevent inconsistent LLM arithmetic or score inflation, `SKILL.md` delegates grading to `code-review-prep --score`:

| Dimension | Weight | What It Covers |
| --- | --- | --- |
| `correctness` | `25%` | Functional logic, edge cases, concurrency/races, crash & data integrity |
| `security` | `25%` | AuthN/AuthZ/IDOR, injections, secrets/PII, crypto, mobile/web/CI security |
| `architecture` | `15%` | Boundaries, API/DB contracts, backwards compatibility, rollout safety |
| `tests` | `15%` | Unit/integration/regression tests for changed & risky paths |
| `performance` | `10%` | Complexity, N+1 queries, allocations/recomposition, blocking I/O |
| `maintainability` | `10%` | Readability, typing, simplicity, avoiding duplication, necessary docs |

### Base Score Calibration & `N/A` Exclusion
- **`95–100`**: Clean, idiomatic, no defects
- **`85–94`**: Solid overall, minor polish only
- **`75–84`**: Notable room for improvement even before deductions
- **`null` / `"N/A"`**: Dimension genuinely has zero surface in this diff (excluded from weighted denominator so unrelated dimensions never dilute real issues; cannot conceal a dimension with a P0 or P1 finding)

### Severity Deductions, Readiness Gates & Letter Grades
1. **Per-dimension severity deductions (applied deterministically):**
   - **P0 Blocker (`--blockers`):** `−35` points per blocker on that dimension
   - **P1 Major (`--majors`):** `−15` points per major on that dimension
   - **P2 Minor (`--minors`, optional):** `−5` points per minor on that dimension
2. **Overall Release Readiness gates:**
   - **Any P0 Blocker (`b` total):** overall index capped at `max(0, 50 - 15 * (b - 1))` (`b=1 → ≤50`, `b=2 → ≤35`, `b=3 → ≤20`)
   - **Zero P0, any P1 Major (`m` total):** overall index capped at `max(55, 70 - 5 * (m - 1))` (`m=1 → ≤70`, `m=2 → ≤65`, `m=3 → ≤60`)
3. **Letter Grades & Release Readiness statuses:**
   - **`A` (`90–100`)**, zero P0/P1 → **`🟢 READY TO MERGE`**
   - **`B` (`75–89`)**, zero P0/P1 → **`🟡 MERGE WITH MINOR NOTES`**
   - **`C` (`60–74`)** or any P1 Major → **`🟠 FIX BEFORE MERGE`**
   - **`D` (`45–59`) / `F` (`0–44`)** with non-security P0 → **`🟠 FIX BEFORE MERGE (BLOCKER)`**
   - Any P0 in `security` *(auto-enabled!)* OR `--block-release` (data corruption/loss P0) → **`🔴 DO NOT MERGE — SECURITY / DATA RISK`**

Example standalone grading checks:

```sh
# P1 Major bug with N/A security -> Grade C 70/100 (FIX BEFORE MERGE)
code-review-prep \
  --score '{"correctness":92,"security":"N/A","architecture":94,"tests":90,"performance":96,"maintainability":95}' \
  --blockers '[]' --majors '["correctness"]' --minors '[]'

# P0 security blocker -> automatically DO NOT MERGE — SECURITY / DATA RISK (Grade D 50/100)
code-review-prep \
  --score '{"correctness":95,"security":95,"architecture":92,"tests":90,"performance":95,"maintainability":94}' \
  --blockers '["security"]'
```

---

## 6. Customizing Architecture (`MVI`, `MVVM`, `Modular`, `Hexagonal`) & Zero-Token Ignores

You can tailor `code-review` per repository at two levels — both completely optional (zero penalty if absent):

1. **Human & LLM Review Rules (`.codereview.md`, `AGENTS.md`, and/or `CLAUDE.md`):**
   - Put review-specific architecture, module boundary, and out-of-scope rules in `<repo>/.codereview.md` (keeps review rules cleanly separated from general agent instructions), or inside a `## Code review` section in `<repo>/AGENTS.md` / `<repo>/CLAUDE.md`.
   - If multiple files exist, `code-review` reads them once and `.codereview.md` overrides overlapping review rules.
2. **Zero-Token Pre-Scanner Filters (`.codereview.json`):**
   - Put `<repo>/.codereview.json` at the repo root so `code-review-prep` filters ignored directories/files and unwanted pre-scan tags **at 0 tokens** before the LLM even starts!
   - Pass `--no-config` anytime you want a strict unfiltered audit, or `--config path/to/file.json` to test an alternate profile.

### Copy-Paste `.codereview.json` Template ([`examples/codereview.example.json`](examples/codereview.example.json))

```json
{
  "architecture": "multi-module-mvi",
  "ignorePaths": [
    "**/generated/**",
    "app/src/debug/**",
    "docs/**"
  ],
  "ignoreScans": [
    "kt_physical_dir"
  ],
  "ignoreSecuritySignals": [
    "fixtures/**"
  ],
  "extraRefs": []
}
```

| Field | Purpose |
| --- | --- |
| `architecture` | Short label shown on the triage card (`multi-module-mvi`, `single-module-mvvm`, `hexagonal`, `monolith`). |
| `ignorePaths` | Globs or folder prefixes skipped completely by `code-review-prep` in both Git diff and `--files` modes. |
| `ignoreScans` | Pre-scan rule tags to skip (e.g. `kt_physical_dir` for LTR-only apps, `kt_not_null_assert`, `rust_unwrap_panic`, `ts_unsafe_cast`, `swift_unchecked_sendable`, `py_bare_except`, `sql_blocking_ddl`). |
| `ignoreSecuritySignals` | Path globs that won't auto-load `references/security.md` by filename alone (real secrets/security hits inside them still trigger). |
| `extraRefs` | Optional extra `references/*.md` filenames to always include (e.g. `["security.md"]`). |

### Ready-to-Use `.codereview.md` Architecture Templates

#### A) Multi-Module Clean Architecture + MVI ([`examples/AGENTS-modular-mvi.example.md`](examples/AGENTS-modular-mvi.example.md))

```markdown
## Code review
- **Architecture:** Multi-module Clean Architecture + MVI (`UiState`, `UiIntent`, `UiEffect`).
- **Module boundaries (P1 if violated):**
  - `:feature:*` modules must NEVER import `:data:*` or platform SDKs directly (only `:core:*` and `:domain:*`).
  - `:domain` must remain pure Kotlin with zero Android, Compose, or Retrofit imports.
- **MVI rules:** Single immutable `StateFlow<UiState>`, one-shot events via buffered `Channel`/`UiEffect` (never sticky state), atomic updates via `_state.update { it.copy(...) }`, zero business logic in Composables.
- **Ignore / Out of scope:** Skip RTL/i18n checks on internal debug screens and ignore missing Compose UI tests unless requested.
```

#### B) Single-Module Pragmatic MVVM ([`examples/codereview-mvvm.example.md`](examples/codereview-mvvm.example.md))

```markdown
# Project Code Review Rules (Single-Module Pragmatic MVVM)
- **Architecture:** Single-module pragmatic MVVM (`Screen -> ViewModel -> Repository`). Do **not** flag missing `UseCase` classes or multi-module splits.
- **MVVM rules (P1 if violated):** ViewModels expose read-only `StateFlow<UiState>`, never hold `Context`/`Activity`/`View`, delegate I/O to Repositories, and mutate state via `.update { it.copy(...) }`.
- **Ignore / Out of scope:** Ignore `kt_physical_dir` (LTR-only app) and skip KDoc/documentation nits on internal classes.
```

#### C) Backend Hexagonal / Clean Architecture ([`examples/codereview-hexagonal.example.md`](examples/codereview-hexagonal.example.md))

```markdown
# Project Code Review Rules (Hexagonal Backend)
- **Architecture:** Hexagonal (`domain -> application -> infrastructure -> presentation/routes`).
- **Boundaries (P1 if violated):** `domain/` stays pure (zero SQL drivers, HTTP frameworks, or env lookups); `presentation/` validates inputs, enforces AuthN/RBAC middleware, and delegates logic to `application/`.
- **Financial & DB invariants (P0 if violated):** Exact integer minor units for money, single-transaction multi-table writes (`FOR UPDATE` + idempotency keys), and `CREATE INDEX CONCURRENTLY` on prod migrations.
- **Ignore / Out of scope:** Ignore seed scripts under `scripts/seed/` and fixtures under `tests/fixtures/`.
```

---

## 7. Keeping Token Usage Minimal During Large Reviews

1. **Always start with `code-review-prep`:** It replaces reading 20 files blindly with a 30-line structured triage card.
2. **Keep reviews scoped to one feature/branch:** For `XL` (50–100+ file) changes, review per logical layer/commit (`--paths backend/`, `--paths mobile/data/`, etc.) so context stays under ~80K–100K.
3. **Pair with `file-outline`:** On files larger than ~250 lines, the skill uses `file-outline` to inspect symbols first and reads only the exact line slices around changed hunks.
4. **Never copy-paste raw build logs or full files into chat** — let the skill run targeted `rg` and slice reads on demand.

---

## 8. Uninstalling

```sh
rm -rf ~/.gemini/config/skills/code-review ~/.claude/skills/code-review ~/.cursor/skills/code-review ~/.agents/skills/code-review
rm -f ~/.local/bin/code-review-prep
```
