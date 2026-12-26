# Code Review Skill & Zero-Token Prep CLI

An ultra-token-efficient, security-first **Agent Skill** (`code-review`) paired with a zero-dependency Python companion CLI (`code-review-prep`) for high-precision code reviews across **10+ languages, mobile/web platforms, SQL migrations, Docker, and CI/CD** in **Antigravity**, **Claude Code (CLI)**, **Cursor**, and **Codex**.

> **Zero external dependencies:** `scripts/review-prep.py` uses Python's standard library (`Python 3.9+`) only, never calls an AI model, and never edits repository files.

---

## Sample Output (`code-review-prep`)

### Zero-Token Diff Triage & Pre-Scanner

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

1. **Zero-Token Triage (`code-review-prep`):** Runs locally in ~0.2s on your Git diff (or standalone files outside Git via `--files`), filters lockfiles/generated code, classifies PR size (`S` / `M` / `L` / `XL`), pre-scans **added (`+`) lines AND untracked files**, strips comment noise, and detects **deleted security/integrity guards (`removed_guard`) on `-` lines**.
2. **On-Demand Checklists (`references/*.md`):** The core `SKILL.md` is only **73 lines** (~1,000 tokens). The agent loads **only** the language/risk checklist(s) actually touched by your diff — zero wasted tokens and zero penalties for stacks/CI tools your repo doesn't use.
3. **Architecture-Aware & Configurable Reviews:** Reads `<repo>/.codereview.md`, `AGENTS.md`, and/or `CLAUDE.md` once (if present) so you can enforce project-specific boundaries (`Modular MVI`, `MVVM`, `Hexagonal`, Monolith) and ignore rules consistently — plus optional zero-token `<repo>/.codereview.json` path & pre-scan filters directly inside `code-review-prep`.
4. **Deterministic A–F Quality Grading (0–100):** Percentage-weighted dimensions (`correctness: 25%`, `security: 25%`, `architecture: 15%`, `tests: 15%`, `performance: 10%`, `maintainability: 10%`), explicit `"N/A"` exclusion, direct per-dimension severity deductions (`−35` P0 / `−15` P1 / `−5` P2), round readiness gates (`<=50` P0, `<=70` P1), and automatic `🔴 DO NOT MERGE` on any `security` P0.

---

## Supported Languages & Deep Checklists

| Reference File | Covered Languages, Frameworks & Key Audits |
| --- | --- |
| [`references/security.md`](references/security.md) | **OWASP Web / API + Mobile MASVS:** AuthN/AuthZ/IDOR (BOLA/BFLA), SQL/NoSQL/Command/XSS/SSRF/Path Traversal/Deserialization, Crypto/Secrets/PII logs, Race/TOCTOU/Idempotency & integer money math, Webhook HMAC, Android/iOS security, Supply Chain |
| [`references/kotlin-android-kmp.md`](references/kotlin-android-kmp.md) | **Android, Kotlin, Java, Jetpack/CMP Compose, KMP (Android & iOS):** `!!`, `GlobalScope`, `CancellationException` swallowing, `StateFlow.update`, Compose stability/keys/RTL/i18n, `commonMain` purity, `expect`/`actual`, ObjC/Swift interop (`@Throws`, Flow cancellation), Java nullability/resources/unsafe deserialization, Room/SQLDelight migrations, R8 |
| [`references/swift-ios.md`](references/swift-ios.md) | **Swift & iOS:** Swift 6 concurrency (`@MainActor`, `Sendable`, actor reentrancy, cooperative pool starvation), ARC retain cycles, SwiftUI (`@State` vs `@ObservedObject`, `ForEach` identity), CoreData/SwiftData threading, Keychain/ATS/Universal Links/`PrivacyInfo.xcprivacy` |
| [`references/rust.md`](references/rust.md) | **Rust:** `.unwrap()`/`panic!` in prod, `unsafe` `// SAFETY:` invariants, Tokio (`std::sync::Mutex` across `.await`, blocking on async workers, `select!` cancel-safety), integer overflow & `i128` money micros, UTF-8 slicing, SQLx transactions & `format!` SQL injection |
| [`references/ts-js.md`](references/ts-js.md) | **TypeScript, JavaScript, Node.js, React, Next.js:** `as any` escapes, Zod boundary validation, React `useEffect` races/stale closures, Next.js App Router RSC/Client boundary & `'use server'` Server Action auth/cache leaks, XSS, TLS/CORS traps, Prototype Pollution |
| [`references/go.md`](references/go.md) | **Go:** Goroutine & `context.Context` leaks, data races & mutex copying, `defer` in loops, typed `nil` interface trap, slice aliasing, `http.Client` timeouts & `resp.Body.Close()`, SQL `rows.Err()`, shell exec injection, `%w` wrapping |
| [`references/python.md`](references/python.md) | **Python:** `eval`/`exec`/`pickle`/`yaml.load`/`shell=True`, SQL f-strings, path traversal, `asyncio` event-loop blocking, mutable default args, late-binding closures, `0`/`None` truthiness bugs, N+1 ORM queries, context managers |
| [`references/sql-infra.md`](references/sql-infra.md) | **SQL Migrations, Docker & CI/CD:** Zero-downtime expand-and-contract DDL, `CREATE INDEX CONCURRENTLY`, table-locking `NOT NULL`/`ALTER TYPE`, FK indexes, Docker non-root `USER` & layer secrets, GitHub Actions `pull_request_target` RCE, `${{ ... }}` script injection, SHA pinning |

---

## Quick Install

### Option 1 — Local Clone (Offline)

```sh
# Install for Antigravity, Cursor, and Claude Code + `code-review-prep` CLI in ~/.local/bin
./install.sh agy cursor claude

# Or install for Claude Code only / overwrite all clients (agy, cursor, codex, claude, all)
./install.sh claude
./install.sh --force all
```

### Option 2 — Online One-Liner (No Clone Required)

```sh
curl -fsSL https://raw.githubusercontent.com/<OWNER>/ai-agent-toolkit/main/tools/code-review/install.sh \
  | sh -s -- --repo <OWNER>/ai-agent-toolkit agy cursor claude
```

Ensure `~/.local/bin` is in your `PATH`, then verify:

```sh
command -v code-review-prep
code-review-prep --help
```

---

## `code-review-prep` CLI Switches

```sh
code-review-prep [options]
```

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message and exit. |
| `--dir DIR` | Path (default: `.`) | Target Git repository or directory (gracefully falls back to direct file mode outside Git). |
| `--base REF` | Git ref (e.g. `main`, `origin/main`) | Diff branch changes using `<REF>...HEAD` (with rename detection `-M`). |
| `--staged` | Flag | Inspect staged changes only (`git diff --cached`). |
| `--unstaged` | Flag | Inspect unstaged working-tree changes only. |
| `--files` | Flag | Scan files/directories directly without requiring a Git diff. |
| `--paths [PATHS ...]` | Optional paths | Restrict diff triage/pre-scan or specify target files/folders in `--files` / non-Git mode. |
| `--config PATH` | Path (default: `<dir>/.codereview.json`) | Load optional zero-token project ignore/architecture config (ignores paths, pre-scan tags, security filename signals, or adds `extraRefs`). |
| `--no-config` | Flag | Ignore `.codereview.json` for a strict unfiltered audit. |
| `--score JSON` | JSON object | Compute deterministic A–F Quality Grade from dimension scores (`correctness`, `security`, `architecture`, `tests`, `performance`, `maintainability`; supports `null` / `"N/A"`). |
| `--blockers JSON` | JSON array (default: `[]`) | Dimensions with `P0 Blocker` findings (`−35` each, caps overall index `<= 50`; any `security` P0 auto-triggers `DO NOT MERGE`). |
| `--majors JSON` | JSON array (default: `[]`) | Dimensions with `P1 Major` findings (`−15` each, caps overall index `<= 70` and enforces `FIX BEFORE MERGE`). |
| `--minors JSON` | JSON array (default: `[]`) | Optional dimensions with `P2 Minor` findings (`−5` each). |
| `--block-release` | Flag | Force `DO NOT MERGE — SECURITY / DATA RISK` readiness (auto-enabled on `security` P0; pass for data-loss P0s in `correctness`). |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colors in terminal cards. |
| `--json` | Flag | Output machine-readable JSON for automation or CI scripts. |

---

## Bundled Examples (`examples/`)

- [`examples/triage-demo.sh`](examples/triage-demo.sh) — Direct file-mode pre-scan demo (`--files`).
- [`examples/score-demo.sh`](examples/score-demo.sh) — Deterministic P1 + `N/A` scorecard demo.
- [`examples/codereview.example.json`](examples/codereview.example.json) — Copy-paste `.codereview.json` zero-token ignore & architecture config template.
- [`examples/AGENTS-modular-mvi.example.md`](examples/AGENTS-modular-mvi.example.md) — Copy-paste Multi-Module Clean Architecture + MVI rules template (for `.codereview.md` or `AGENTS.md`).
- [`examples/codereview-mvvm.example.md`](examples/codereview-mvvm.example.md) — Copy-paste Single-Module Pragmatic MVVM `.codereview.md` template.
- [`examples/codereview-hexagonal.example.md`](examples/codereview-hexagonal.example.md) — Copy-paste Backend Hexagonal Architecture `.codereview.md` template.

---

## Next Step

Read **[HOW_TO_USE.md](HOW_TO_USE.md)** for full setup steps, chat prompt recipes (`quick`, `standard`, `deep security`), `AGENTS.md` architecture templates (Modular MVI / MVVM / Hexagonal), and exact scoring formulas.
