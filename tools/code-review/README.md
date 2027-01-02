# Code Review Skill & Zero-Token Prep CLI

An ultra-token-efficient, security-first **Agent Skill** (`code-review`) paired with a zero-dependency Python companion CLI (`code-review-prep`) for high-precision code reviews across **10+ languages, mobile/web platforms, SQL migrations, Docker, and CI/CD** in **Antigravity**, **Claude Code (CLI)**, **Cursor**, and **Codex**.

> **Zero external dependencies & offline by default:** `scripts/review-prep.py` uses Python's standard library (`Python 3.9+`) only, never calls an AI model, never edits repository files, and stays 100% offline unless you explicitly opt into `--sonar`.

---

## Sample Output

### Zero-Token Diff Triage & Pre-Scanner (`code-review-prep`)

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
```

### Function-Scoped `lock_timeout` Sweep (`lock_timeout_raw_map_err_db`, v1.5.0+)

Automatically catches untouched raw `.map_err(db)` calls inside **any** changed/untracked non-test Rust `fn` that sets `lock_timeout` — even when the offending line was not in the diff hunk and without needing a manual `.codereview.json` `paths` list:

```text
╭─ Code Review Prep ────────────────────────────── S · 1 changed · 0 untracked
│  Target      demo  (.codereview.md: ○ · AGENTS.md: ○ · CLAUDE.md: ○)
│  Churn       +2 -1 lines  (S)
│  Load Refs   references/rust.md, references/security.md
│  Security    ⚠ src/pg_billing.rs
│  Retry/Lock  ⚠ src/pg_billing.rs  (trace tokens/JTI, audits & lock_timeout)
├─ Changed Files (1) ─────────────────────────────────────────────────────────
│  M     +2    -1     src/pg_billing.rs
├─ Deterministic Pre-Scan Hits (1 · 1 prod, 0 test) ──────────────────────────
│  ⚠ [lock_timeout_raw_map_err_db] src/pg_billing.rs:4  →  let _b = insert_ledger().await.map_err(db)?;  (fn settle_invoice sets lock_timeout — map 55P03/40P01 to 503?)
╰─ 💡 Load ONLY listed references/*.md · inspect every hit directly · never guess.
```

### Deterministic A–F Quality Grade (`--score` — P1 Example)

```text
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

### Sample Agent Review Report (What You See in Chat)

Running the `code-review` skill on the `demo` diff above produces a complete, read-only review with a **Release Readiness verdict**, **exact `file:line` source quotes**, **concrete impact**, **minimal drop-in fixes**, **Pre-Scan Disposition**, and **missing tests**:

> #### 🔴 DO NOT MERGE — SECURITY / DATA RISK · Grade D (`50/100`) `█████░░░░░`
> **Readiness Gate:** Gated from `80` → `50` (`1 P0 blocker → max 50`; auto-blocked on `security` P0)
> **Scope:** `demo` (`src/refunds.ts`, `migrations/0021_refunds.sql`) · **Diff Size:** `S` (`+3 / -2`) · **Mode:** `standard` · **Loaded Refs:** `security.md`, `sql-infra.md`, `ts-js.md`
>
> - **Release blocker:** `requireAuth(user)` was removed from the refund handler (`src/refunds.ts`), opening an unauthenticated refund path.
> - **Zero-downtime risk:** `migrations/0021_refunds.sql` creates an index without `CONCURRENTLY`, locking writes during rollout.
> - **Validation & tests:** Untrusted request JSON is cast with `as any`, and no test asserts `401 Unauthorized` on unauthenticated calls.

| Dimension | Weight | Bar | Score | Notes |
| --- | :-: | --- | :-: | --- |
| `correctness` | 25% | `█████████░` | `87/100` | `· 1 P2 (−5)` unvalidated `as any` payload |
| `security` | 25% | `██████░░░░` | `60/100` | `✕ 1 P0 (−35)` removed `requireAuth` guard |
| `architecture` | 15% | `█████████░` | `92/100` | Clean module boundary |
| `tests` | 15% | `████████░░` | `82/100` | Missing `401` auth & malformed-body tests |
| `performance` | 10% | `████████░░` | `80/100` | `⚠ 1 P1 (−15)` blocking table-lock DDL |
| `maintainability` | 10% | `█████████░` | `94/100` | Concise diff |

#### [🔴 P0 · security · high confidence] `src/refunds.ts:1` — Authentication Guard Removed from Refund Handler
```diff
- requireAuth(user);
```
- **Impact:** Any unauthenticated caller can invoke the refund endpoint and trigger unauthorized refunds.
- **Minimal Fix:**
```ts
requireAuth(user);
```

#### [🟠 P1 · performance · high confidence] `migrations/0021_refunds.sql:1` — Blocking Non-Concurrent Index on Production Table
```sql
CREATE INDEX idx_refunds_user ON refunds(user_id);
```
- **Impact:** Holds a `SHARE` lock on `refunds` for the entire index build, blocking concurrent writes during deployment.
- **Minimal Fix:**
```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_refunds_user ON refunds(user_id);
```

#### [🟡 P2 · correctness · high confidence] `src/refunds.ts:2` — Unvalidated Request Body via `as any`
```ts
const payload = (await req.json()) as any;
```
- **Impact:** Malformed payloads or negative refund amounts bypass validation before reaching billing logic.
- **Minimal Fix:**
```ts
const payload = RefundRequestSchema.parse(await req.json());
```

| Check | Outcome | Notes |
| --- | --- | --- |
| `removed_guard` | 🔴 Confirmed (1) | `src/refunds.ts:1` — `requireAuth(user)` deleted without replacement |
| `sql_blocking_ddl` | 🔴 Confirmed (1) | `migrations/0021_refunds.sql:1` — missing `CONCURRENTLY` |
| `ts_unsafe_cast` | 🔴 Confirmed (1) | `src/refunds.ts:2` — `as any` on untrusted HTTP JSON body |

**Verification & Missing Tests:** Add an unauthenticated `401 Unauthorized` refund test and a malformed-body `400 Bad Request` test, then run `npm test -- refunds.test.ts`. *(In **`quick`** mode, the numeric grade and table are skipped and only the Readiness verdict + `P0`/`P1` findings with exact quotes & fixes are emitted.)*

---

## Why Progressive Disclosure?

1. **Zero-Token Triage (`code-review-prep`):** Runs locally in ~0.2s on your Git diff (or standalone files outside Git via `--files`), filters lockfiles/generated code, classifies PR size (`S` / `M` / `L` / `XL`), pre-scans **added (`+`) lines AND untracked files** with production-first `prescanSummary` (no silent 40-hit truncation) plus repo-specific `customScans` from `.codereview.json`, strips comment noise, flags **deleted security/integrity guards (`removed_guard`)** on `-` lines, runs a **function-scoped `lock_timeout_raw_map_err_db` sweep** on changed/untracked Rust `.rs` files (catching untouched `.map_err(db)` calls inside any `fn` that uses `lock_timeout`), detects **retry/lock-timeout contracts (`retrySignalFiles`)**, and lists both **external callers (`changedSymbolCallers`)** and **external stateful callees (`externalCallees`)**.
2. **On-Demand Checklists (`references/*.md`):** The core [`SKILL.md`](SKILL.md) is only **75 lines** (~1,050 tokens). The agent loads **only** the language/risk checklist(s) actually touched by your diff — zero wasted tokens and zero penalties for stacks/CI tools your repo doesn't use.
3. **Architecture-Aware & Configurable Reviews:** Reads `<repo>/.codereview.md`, `AGENTS.md`, and/or `CLAUDE.md` once (if present) so you can enforce project-specific boundaries (`Modular MVI`, `MVVM`, `Hexagonal`, Monolith) and ignore rules consistently — plus optional zero-token `<repo>/.codereview.json` path & pre-scan filters directly inside `code-review-prep`.
4. **Deterministic A–F Quality Grading (0–100):** Percentage-weighted dimensions, explicit `"N/A"` exclusion, direct per-dimension severity deductions (`−35` P0 / `−15` P1 / `−5` P2), round readiness gates (`<=50` P0, `<=70` P1), automatic `🔴 DO NOT MERGE` on any `security` P0, and an **unverified-tests gate** preventing `🟢 READY TO MERGE` on `L`/`XL` or auth/money/concurrency diffs when new tests were not executed.

---

## Supported Languages & Deep Checklists

| Reference File | Covered Languages, Frameworks & Key Audits |
| --- | --- |
| [`references/security.md`](references/security.md) | **OWASP Web / API + Mobile MASVS:** AuthN/AuthZ/IDOR (BOLA/BFLA), SQL/NoSQL/Command/XSS/SSRF/Path Traversal/Deserialization, Crypto/Secrets/PII logs, Race/TOCTOU/Idempotency, Retry/Recovery & One-Time Token (JTI/nonce) contracts, integer money math, Webhook HMAC, Android/iOS security, Supply Chain |
| [`references/kotlin-android-kmp.md`](references/kotlin-android-kmp.md) | **Android, Kotlin, Java, Jetpack/CMP Compose, KMP (Android & iOS):** `!!`, `GlobalScope`, `CancellationException` swallowing, `StateFlow.update`, Compose stability/keys/RTL/i18n, `commonMain` purity, `expect`/`actual`, ObjC/Swift interop (`@Throws`, Flow cancellation), Java nullability/resources/unsafe deserialization, Room/SQLDelight migrations, R8 |
| [`references/swift-ios.md`](references/swift-ios.md) | **Swift & iOS:** Swift 6 concurrency (`@MainActor`, `Sendable`, actor reentrancy, cooperative pool starvation), ARC retain cycles, SwiftUI (`@State` vs `@ObservedObject`, `ForEach` identity), CoreData/SwiftData threading, Keychain/ATS/Universal Links/`PrivacyInfo.xcprivacy` |
| [`references/rust.md`](references/rust.md) | **Rust:** `.unwrap()`/`panic!` in prod, `unsafe` `// SAFETY:` invariants, Tokio (`std::sync::Mutex` across `.await`, blocking on async workers, `select!` cancel-safety), integer overflow & `i128` money micros, UTF-8 slicing, SQLx transactions & `format!` SQL injection |
| [`references/ts-js.md`](references/ts-js.md) | **TypeScript, JavaScript, Node.js, React, Next.js:** `as any` escapes, Zod boundary validation, React `useEffect` races/stale closures, Next.js App Router RSC/Client boundary & `'use server'` Server Action auth/cache leaks, XSS, TLS/CORS traps, Prototype Pollution |
| [`references/go.md`](references/go.md) | **Go:** Goroutine & `context.Context` leaks, data races & mutex copying, `defer` in loops, typed `nil` interface trap, slice aliasing, `http.Client` timeouts & `resp.Body.Close()`, SQL `rows.Err()`, shell exec injection, `%w` wrapping |
| [`references/python.md`](references/python.md) | **Python:** `eval`/`exec`/`pickle`/`yaml.load`/`shell=True`, SQL f-strings, path traversal, `asyncio` event-loop blocking, mutable default args, late-binding closures, `0`/`None` truthiness bugs, N+1 ORM queries, context managers |
| [`references/csharp-dotnet.md`](references/csharp-dotnet.md) | **C# & .NET (ASP.NET Core, EF Core, Blazor/Razor, Desktop):** `async void`, `.Result`/`.Wait()`/`.GetAwaiter().GetResult()` deadlocks, `CancellationToken` propagation, `FromSqlRaw($"...")` SQLi, `BinaryFormatter`/`TypeNameHandling` RCE, TLS bypass, `[Authorize]`/`[AllowAnonymous]`/CSRF/over-posting, `@Html.Raw` XSS, `new HttpClient()` socket exhaustion, captive `DbContext` lifetimes, `IDisposable`, EF Core N+1 & client-eval, `decimal` money math |
| [`references/sql-infra.md`](references/sql-infra.md) | **SQL Migrations, Docker & CI/CD:** Zero-downtime expand-and-contract DDL, `CREATE INDEX CONCURRENTLY`, table-locking `NOT NULL`/`ALTER TYPE`, FK indexes, Docker non-root `USER` & layer secrets, GitHub Actions `pull_request_target` RCE, `${{ ... }}` script injection, SHA pinning |

---

## Installation & Verification

**Prerequisites:** macOS or Linux (`sh`), `Python 3.9+` (stdlib only), and `git` (optional when auditing files directly with `--files`). Pair with `rg` and `file-outline` for even lower token usage.

### Option 1 — Local Clone (Offline)

```sh
# Install for Antigravity, Cursor, and Claude Code + `code-review-prep` CLI in ~/.local/bin
./install.sh agy cursor claude

# Single client or all clients (agy, cursor, codex, claude, all)
./install.sh agy      # -> ~/.gemini/config/skills/code-review/
./install.sh claude   # -> ~/.claude/skills/code-review/ (callable as /code-review in Claude Code CLI)
./install.sh cursor   # -> ~/.cursor/skills/code-review/
./install.sh codex    # -> ~/.agents/skills/code-review/
./install.sh --force all
```

### Option 2 — Online One-Liner (No Clone Required)

```sh
# Latest on main
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/code-review/install.sh \
  | sh -s -- agy cursor claude

# Or pin to a specific release tag (e.g. code-review/v1.2.0)
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/code-review/v1.2.0/tools/code-review/install.sh \
  | sh -s -- --ref code-review/v1.2.0 agy cursor claude
```

Override the CLI target directory with `CODE_REVIEW_BIN_DIR="$HOME/bin" sh install.sh --force agy cursor`, ensure `~/.local/bin` is in your `PATH`, and verify:

```sh
command -v code-review-prep
code-review-prep \
  --score '{"correctness":96,"security":100,"architecture":94,"tests":92,"performance":96,"maintainability":94}' \
  --blockers '[]' --majors '[]' --minors '[]'
```

You should see a rounded `🟢 READY TO MERGE` card (`Grade A · 96/100`).

---

## Using `code-review` in Chat (Antigravity / Claude Code / Cursor / Codex)

The skill automatically matches the language of your prompt (English, Persian, etc.) while keeping code identifiers and paths in English — and in **Claude Code CLI** you can also invoke it directly via `/code-review`.

### Review Modes

| Mode | When to Use | What It Does |
| --- | --- | --- |
| **`standard`** *(default)* | Everyday branch/PR/MR review | Full 6-dimension audit + matching `references/*.md` + backwards-compatibility & AI-trap checks + deterministic A–F Quality Grade & Release Readiness |
| **`quick`** | Fast pre-commit sanity check | P0/P1 bugs, crashes, removed guards, and security flaws only — skips numeric grading (`--score`) and Quality Breakdown table for maximum speed and lowest token usage |
| **`deep` / `security`** | Auth, billing, payments, migrations, webhooks, CI/CD, mobile permissions | Full threat model + mandatory `references/security.md` + line-by-line audit |

### Ready-to-Use Prompt Recipes

- **Standard branch review (vs. `main`):**
  > Use `code-review` to review this branch against `main`.
- **Fast pre-commit check on staged changes (`quick`):**
  > Use `code-review` in `quick` mode on my staged changes. *(Claude Code: `/code-review quick on staged changes`)*
- **Deep security, SQL migration & CI/CD audit:**
  > Use `code-review` in `deep security` mode on changes touching auth, payments, SQL migrations, and GitHub workflows.
- **Audit specific existing files or folders (no Git diff required):**
  > Use `code-review` to audit `src/billing/` and `src/routes/refunds.rs` for correctness, race conditions, and security issues.
- **Review with Ticket / Plan Scope (catches scope creep & respects intentional stubs):**
  > Use `code-review` against `main`. Plan scope: `todos/phase-02.md` — payment UI wiring is out of scope (compile-only stubs are intentional); verify all backend acceptance criteria, RBAC, and zero-downtime migration safety.

---

## Standalone Terminal Usage (0 Tokens!) & CLI Switches

Run `code-review-prep` directly from your terminal **without consuming any AI tokens** to inspect diff scope, PR size (`S/M/L/XL`), removed security guards (`removed_guard`), and high-signal traps:

```sh
code-review-prep                                         # Uncommitted work vs HEAD (default); clean tree: HEAD~1..HEAD
code-review-prep --base main                             # Branch changes vs main (with rename detection -M)
code-review-prep --staged                                # Staged changes only
code-review-prep --files --paths src/auth/ migrations/   # Audit files/folders directly (works outside Git!)
code-review-prep --base origin/main --json               # Machine-readable JSON for CI/scripts
```

**What `code-review-prep` handles automatically:** skips lockfiles & generated bundles · detects metadata-only diffs and classifies churn (`S <= 150`, `M <= 400`, `L <= 800`, `XL > 800`) · strips comment-only lines for language scans (secrets are still scanned even in comments) · pre-scans **both `+` lines and untracked files** with production-first ordering, `prescanSummary` (`prodCount`/`testCount`/`byScan`/`byFile`), up to 500 JSON hits (`prescanHitsTruncated`), and optional repo-specific `customScans` in `.codereview.json` · flags deleted security/integrity guards (`removed_guard`) on `-` lines · detects retry/lock-timeout contracts (`retrySignalFiles`) · lists external non-diff callers (`changedSymbolCallers`) and stateful external callees (`externalCallees`) · routes only the exact `references/*.md` files needed.

### All `code-review-prep` Switches

```sh
code-review-prep [options]
```

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `code-review-prep` version and exit. |
| `--dir DIR` | Path (default: `.`) | Target Git repository or directory (gracefully falls back to direct file mode outside Git). |
| `--base REF` | Git ref (e.g. `main`, `origin/main`) | Diff branch changes using `<REF>...HEAD` (with rename detection `-M`). If `REF` does not exist, tries `origin/<REF>`, the default branch of `origin` (`refs/remotes/origin/HEAD`), `master`, then `dev`, in that order. The chosen fallback is shown in the terminal output and in `--json` as `base`, `baseResolvedFrom`, and `baseNotice`. Exits non-zero if none exists. |
| `--staged` | Flag | Inspect staged changes only (`git diff --cached`). |
| `--unstaged` | Flag | Inspect unstaged working-tree changes only. |
| `--files` | Flag | Scan files/directories directly without requiring a Git diff. |
| `--paths [PATHS ...]` | Optional paths | Restrict diff triage/pre-scan or specify target files/folders in `--files` / non-Git mode. |
| `--config PATH` | Path (default: `<dir>/.codereview.json`) | Load optional zero-token project ignore/architecture config (ignores paths, pre-scan tags, security filename signals, adds `extraRefs`, or stores non-secret SonarQube `url`/`projectKey`). |
| `--no-config` | Flag | Ignore `.codereview.json` for a strict unfiltered audit. |
| `--sarif PATH` | File path (repeatable) | Load local **SARIF 2.1.0** report(s) from SonarQube, Semgrep, Roslyn Analyzers (`dotnet build /p:ErrorLog=out.sarif`), Detekt, Ruff, ESLint, Clippy, or CodeQL (100% offline; filtered to changed/target files by default). |
| `--sarif-all` | Flag | Include SARIF findings outside the current diff/target scope. |
| `--doctor` | Flag | Check installed local static-analysis scanners (`gitleaks`, `semgrep`, `trivy`, `detekt`, `swiftlint`, `ruff`, `eslint`) offline with zero network calls. |
| `--run-tools TOOLS` | `auto` or CSV (`gitleaks,semgrep,trivy`) | Opt-in: execute installed read-only scanners on **changed/target files only** inside a disposable temp staging directory and merge deduplicated SARIF findings into the triage card (`semgrep` runs with `--metrics=off`). |
| `--semgrep-config CFG` | Path or ruleset | Optional Semgrep config with `--run-tools semgrep` (defaults to local `.semgrep.yml` if present, otherwise `auto`). |
| `--offline` | Flag | Enforce strictly offline scanner flags with `--run-tools` (passes `--offline-scan` to `trivy` and skips `semgrep` if no local ruleset exists). |
| `--sonar` | Flag (opt-in) | Fetch SonarQube Quality Gate & unresolved issues via REST API (stdlib `urllib` only; 10s timeout; fail-open; reads `SONAR_TOKEN` from env only). |
| `--sonar-url URL` | `http://` or `https://` URL | SonarQube server base URL (overrides `SONAR_HOST_URL` and `.codereview.json` `sonar.url`). |
| `--sonar-project KEY` | String | SonarQube project key (overrides `SONAR_PROJECT_KEY` and `.codereview.json` `sonar.projectKey`). |
| `--sonar-branch NAME` | String | Optional SonarQube branch (defaults to `SONAR_BRANCH`, `.codereview.json`, or current Git branch). |
| `--sonar-pr ID` | String | Optional SonarQube Pull Request ID (takes precedence over `--sonar-branch`). |
| `--sonar-all` | Flag | Include all open SonarQube issues instead of filtering to changed files & `inNewCodePeriod=true`. |
| `--score JSON` | JSON object | Compute deterministic A–F Quality Grade from dimension scores (`correctness`, `security`, `architecture`, `tests`, `performance`, `maintainability`; supports `null` / `"N/A"`). |
| `--blockers JSON` | JSON array (default: `[]`) | Dimensions with `P0 Blocker` findings (`−35` each, caps overall index `<= 50`; any `security` P0 auto-triggers `DO NOT MERGE`). |
| `--majors JSON` | JSON array (default: `[]`) | Dimensions with `P1 Major` findings (`−15` each, caps overall index `<= 70` and enforces `FIX BEFORE MERGE`). |
| `--minors JSON` | JSON array (default: `[]`) | Optional dimensions with `P2 Minor` findings (`−5` each). |
| `--block-release` | Flag | Force `DO NOT MERGE — SECURITY / DATA RISK` readiness (auto-enabled on `security` P0; pass for data-loss P0s in `correctness`). |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colors in terminal cards. |
| `--json` | Flag | Output machine-readable JSON for automation or CI scripts. |

---

## Deterministic A–F Quality Grade Model (0–100)

To prevent inconsistent LLM arithmetic or score inflation, `SKILL.md` delegates grading to `code-review-prep --score`:

| Dimension | Weight | What It Covers |
| --- | :-: | --- |
| `correctness` | `25%` | Functional logic, edge cases, concurrency/races, crash & data integrity |
| `security` | `25%` | AuthN/AuthZ/IDOR, injections, secrets/PII, crypto, mobile/web/CI security |
| `architecture` | `15%` | Boundaries, API/DB contracts, backwards compatibility, rollout safety |
| `tests` | `15%` | Unit/integration/regression tests for changed & risky paths |
| `performance` | `10%` | Complexity, N+1 queries, allocations/recomposition, blocking I/O |
| `maintainability` | `10%` | Readability, typing, simplicity, avoiding duplication, necessary docs |

- **Base calibration:** `95–100` clean · `85–94` minor polish only · `75–84` notable room to improve · `null` / `"N/A"` excluded from weighted average when a dimension has zero surface (cannot conceal a P0/P1 finding).
- **Per-dimension severity deductions:** `P0 Blocker` `−35` · `P1 Major` `−15` · `P2 Minor` `−5`.
- **Overall readiness gates:**
  - Any `P0` (`b` total) → capped at `max(0, 50 - 15 * (b - 1))` (`b=1 → ≤50`, `b=2 → ≤35`, `b=3 → ≤20`)
  - Zero `P0`, any `P1` (`m` total) → capped at `max(55, 70 - 5 * (m - 1))` (`m=1 → ≤70`, `m=2 → ≤65`, `m=3 → ≤60`)
- **Letter Grades & Release Readiness:**
  - **`A` (`90–100`)**, zero P0/P1 → **`🟢 READY TO MERGE`**
  - **`B` (`75–89`)**, zero P0/P1 → **`🟡 MERGE WITH MINOR NOTES`**
  - **`C` (`60–74`)** or any P1 Major → **`🟠 FIX BEFORE MERGE`**
  - **`D` (`45–59`) / `F` (`0–44`)** with non-security P0 → **`🟠 FIX BEFORE MERGE (BLOCKER)`**
  - Any `security` P0 *(auto-enabled!)* or `--block-release` (data corruption/loss P0) → **`🔴 DO NOT MERGE — SECURITY / DATA RISK`**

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

## Customizing Architecture (`MVI`, `MVVM`, `Modular`, `Hexagonal`) & Zero-Token Ignores

Tailor `code-review` per repository at two optional levels (zero penalty if absent):

1. **Human & LLM Review Rules (`.codereview.md`, `AGENTS.md`, and/or `CLAUDE.md`):** Put architecture, module boundary, and out-of-scope rules in `<repo>/.codereview.md` (overrides overlapping review rules in `AGENTS.md`/`CLAUDE.md`).
2. **Zero-Token Pre-Scanner Filters (`.codereview.json`):** Filter ignored paths, pre-scan tags, or filename security signals **at 0 tokens** before the LLM starts (`--no-config` disables temporarily; `--config PATH` tests an alternate profile).

| `.codereview.json` Field | Purpose |
| --- | --- |
| `architecture` | Short label shown on the triage card (`multi-module-mvi`, `single-module-mvvm`, `hexagonal`, `monolith`). |
| `ignorePaths` | Globs or folder prefixes skipped completely in both Git diff and `--files` modes. |
| `ignoreScans` | Pre-scan tags to skip (e.g. `kt_physical_dir`, `kt_not_null_assert`, `cs_httpclient_new`, `cs_async_void`, `rust_unwrap_panic`, `lock_timeout_raw_map_err_db`, `ts_unsafe_cast`, `swift_unchecked_sendable`, `py_bare_except`, `sql_blocking_ddl`). |
| `ignoreSecuritySignals` | Path globs that won't auto-load `references/security.md` by filename alone (real secret/security hits inside them still trigger). |
| `extraRefs` | Optional extra `references/*.md` filenames to always include (e.g. `["security.md"]`). |

<details>
<summary><strong>Copy-Paste Templates: <code>.codereview.json</code>, Modular MVI, Pragmatic MVVM &amp; Hexagonal Backend</strong></summary>

#### `.codereview.json` ([`examples/codereview.example.json`](examples/codereview.example.json))

```json
{
  "architecture": "multi-module-mvi",
  "ignorePaths": ["**/generated/**", "app/src/debug/**", "docs/**"],
  "ignoreScans": ["kt_physical_dir"],
  "ignoreSecuritySignals": ["fixtures/**"],
  "extraRefs": []
}
```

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

</details>

---

## Optional Static Analysis (`--doctor`, `--run-tools`, `--sarif` & `--sonar`)

All integrations are **100% optional** (zero score penalty and zero network calls when unused) and run inside `code-review-prep` at **0 AI tokens**, filtering findings down to only the files in your diff so context stays compact:

### Option A — Opt-In Local Scanners (`--doctor` & `--run-tools`, Diff-Scoped)
Check installed binaries offline, then run `gitleaks`, `semgrep` (`--metrics=off`), and/or `trivy` exclusively on the changed/target files (staged read-only into a disposable temp directory; never mutates the repo):

```sh
code-review-prep --doctor                                         # Inspect installed scanners (0 network)
code-review-prep --base main --run-tools auto                     # Run installed runners on changed files only
code-review-prep --staged --run-tools gitleaks,trivy --offline    # Strictly offline secret + vuln scan
```

### Option B — Universal Offline SARIF 2.1.0 (`--sarif`, Recommended)
Works with **any** static analyzer that exports SARIF (**SonarQube**, **Semgrep**, **Roslyn Analyzers** for C#/.NET via `dotnet build /p:ErrorLog=roslyn.sarif`, **Detekt** for Kotlin, **Ruff** for Python, **ESLint**, **Cargo Clippy**, **CodeQL**):

```sh
# Diff-scoped SARIF findings merged directly into the zero-token triage card
code-review-prep --base main --sarif semgrep.sarif --sarif detekt.sarif

# Try the bundled offline demo
sh tools/code-review/examples/sarif-demo.sh
```

### Option C — Direct Opt-In SonarQube REST API (`--sonar`, Zero MCP Needed)
Uses Python's stdlib `urllib.request` only (no MCP server, no `pip install`, 10s timeout, fail-open). **Never put tokens in `.codereview.json`** — `code-review-prep` reads `SONAR_TOKEN` exclusively from your shell environment and warns if a token key appears in JSON:

```sh
export SONAR_HOST_URL="https://sonar.example.com"
export SONAR_TOKEN="squ_..."

# Fetch Quality Gate + new-code issues on changed files for the current branch (or --sonar-pr 42)
code-review-prep --base main --sonar --sonar-project my-service
```

Optional non-secret defaults in `.codereview.json`:

```json
{
  "sonar": {
    "url": "https://sonar.example.com",
    "projectKey": "my-service",
    "newCodeOnly": true
  }
}
```

---

## Bundled Examples, Token Tips & Uninstall

### Examples (`examples/`)
- [`examples/triage-demo.sh`](examples/triage-demo.sh) — Direct file-mode pre-scan demo (`--files`).
- [`examples/sarif-demo.sh`](examples/sarif-demo.sh) & [`examples/sample.sarif`](examples/sample.sarif) — Offline SARIF 2.1.0 diff-scoped static analysis demo.
- [`examples/score-demo.sh`](examples/score-demo.sh) — Deterministic P1 + `N/A` scorecard demo.
- [`examples/codereview.example.json`](examples/codereview.example.json) — `.codereview.json` zero-token ignore & architecture template.
- [`examples/AGENTS-modular-mvi.example.md`](examples/AGENTS-modular-mvi.example.md) · [`examples/codereview-mvvm.example.md`](examples/codereview-mvvm.example.md) · [`examples/codereview-hexagonal.example.md`](examples/codereview-hexagonal.example.md) — Architecture rule templates.

### Token-Efficient Review Workflow (Step-by-Step: Terminal vs. Session)

To achieve the **highest review precision at the lowest token cost**, follow this exact 5-step order so deterministic triage, static scanning, and build/test checks run at **0 tokens** in your terminal before opening a fresh review session (eliminating 3–5 extra $O(\text{Steps}^2)$ tool turns):

#### What Runs Where

| Step | Where | Token Cost | Command / Action |
| --- | --- | --- | --- |
| 1. Diff triage, sizing (`S/M/L/XL`), `removed_guard`, `Retry/Lock`, `External Callers` & `External Callees` | **Terminal** | **0** | `code-review-prep --no-color` |
| 2. Local diff-scoped security scanners (`gitleaks` / `semgrep` / `trivy`) | **Terminal** | **0** | `code-review-prep --run-tools auto --offline --no-color` |
| 3. Formatter, linter, compiler & unit/integration tests | **Terminal** | **0** | `cargo clippy` / `cargo test` / `./gradlew test` / `npm test` / `ruff` |
| 4. Repo-specific deterministic rules (`customScans`) | **Terminal** | **0** | Auto-loaded from `<repo>/.codereview.json` |
| 5. Semantic, security, concurrency & callee analysis + final report | **Fresh Session** | Minimal | `code-review` skill (`quick` / `standard` / `deep`) |
| 6. Deterministic `A–F` grade (`0–100`) | **Session** (or Terminal) | Negligible | `code-review-prep --score '{...}'` |

#### Ordered 5-Step Sequence (Start to Merge)

1. **Run 0-token prep + verification in your terminal** (copy straight to clipboard on macOS with `pbcopy`, or pipe to a file; omit `#` comments when pasting into interactive macOS `zsh` unless `setopt interactivecomments` is enabled):
   ```sh
   # Rust
   {
     echo "=== CODE-REVIEW-PREP ==="
     code-review-prep --no-color                                # or: --base dev --run-tools auto --offline --no-color
     echo "=== VERIFY ==="
     cargo fmt --all -- --check && cargo clippy --workspace --all-targets -- -D warnings && echo "FMT+CLIPPY: PASS"
   } | pbcopy

   # Kotlin / Android / KMP
   {
     echo "=== CODE-REVIEW-PREP ==="
     code-review-prep --base dev --no-color
     echo "=== VERIFY ==="
     ./gradlew testDebugUnitTest --quiet && echo "TESTS: PASS"
   } | pbcopy

   # TypeScript / Next.js / Node
   {
     echo "=== CODE-REVIEW-PREP ==="
     code-review-prep --base dev --no-color
     echo "=== VERIFY ==="
     npm run lint && npm test && echo "CHECKS: PASS"
   } | pbcopy
   ```
2. **Open a fresh session & pick the right model tier** (never review at the end of an 80K–120K+ coding session):

| Diff Size & Risk | Mode (`default: standard`) | Recommended Model Tier | Why |
| --- | --- | --- | --- |
| **`S` / `M` routine** (UI, docs, simple CRUD, low-risk refactor) | `quick` or `standard` | **Medium / Fast** (e.g., Gemini Medium, Sonnet) | Fast & low-cost; `prescanSummary` + `External Callees` catch surface & mid-tier bugs cheaply. |
| **`L` / `XL` or high-risk** (money/ledger, DB locks/transactions, Auth/JWT/JTI, migrations, concurrency) *(primary choice)* | `standard` or `deep` | **High / Strong** (e.g., Gemini High, Opus, Pro) | Traces cross-file side effects (`verify()` → `claim_jti`, lock ordering) without trusting function names; triggers Multi-Lens + Critic Pass (parallel subagents **only** on `XL`/>800 lines + security/money/SQL triggers; lighter model `flash`/`haiku`/`fast` for Tests/Scripts/Postman/Docs). |
| **Final pre-release audit of ultra-critical changes** (ledger architecture, crypto/JWT protocol, multi-service concurrency — ~5% of PRs) | `deep` | **XHigh / Max-Reasoning** | Extra depth for irreversible financial, cryptographic, or data-integrity changes. |

3. **Open the fresh session and paste in clipboard-safe order:** **first** press `Cmd+V` (`Ctrl+V`) to paste the terminal output from `pbcopy` (so copying the prompt below does not overwrite your clipboard), **then** put one of these short kickoff prompts **above** it and send:
   - **Standard *(default)*:**
     > *"Review this diff using `code-review` (`standard`). The `code-review-prep` output and check/test results are pasted below — **do not re-run them**. Load only the listed `references/*.md` and focus on `Retry/Lock`, `External Callers`, `External Callees`, and `removed_guard`."*
   - **Quick *(P0/P1 & security only, skips grade table)*:**
     > *"Review this diff using `code-review` (`quick`) for P0/P1 and security risks only. The `code-review-prep` output is pasted below — **do not re-run it**."*
   - **Deep *(L/XL financial/security/concurrency)*:**
     > *"Review this diff using `code-review` (`deep`) with Multi-Lens and an Adversarial Critic Pass. The `code-review-prep` output and check/test results are pasted below — **do not re-run them**. Trace every `External Callee` and `Retry/Lock` path to its real definition."*
4. **Fix findings & run real tests (choose same session vs. fresh session by context cost):**
   - **Light review session (`< ~80K` context) & small delta (1–3 `P0`/`P1` items):** Fix directly in the same session to avoid re-reading files.
   - **Heavy review session (`> ~80K–100K` context) or larger batch of findings *(lowest token cost)*:** Open a **fresh session**, paste **only** the `P0`/`P1` findings (omit the scorecard and prose), and prepend:
     > *"Fix the P0 and P1 findings below. For each fix, sweep the entire enclosing function, sibling handlers, and callers so the pattern is applied consistently. Do not weaken tests or expand scope."*
   - Then run the concrete build, lint, and edge-case tests in your terminal (**0 tokens**) until green.
5. **Quick verification pass (if fixes added new logic) & encode recurring traps:** If your fix only touched trivial lines and tests pass, you are ready to merge; if it introduced new control flow (e.g., retry branches), re-run Step 1 for a fast delta check. Encode recurring repo traps as 0-token `customScans` in `<repo>/.codereview.json`:
   ```json
   {
     "architecture": "Hexagonal",
     "customScans": [
       { "id": "tx_begin_timeout", "pattern": "pool\\.begin\\(\\)", "paths": ["crates/infrastructure/**"], "security": true, "note": "Verify SET LOCAL lock_timeout" }
     ]
   }
   ```
   *(For massive 50–100+ file branches, scope per layer via `--paths backend/` or `--paths mobile/data/`, pair with `file-outline` on >250-line files, and never paste raw build logs or full files into chat.)*

### Uninstalling

```sh
rm -rf ~/.gemini/config/skills/code-review ~/.claude/skills/code-review ~/.cursor/skills/code-review ~/.agents/skills/code-review
rm -f ~/.local/bin/code-review-prep
```
