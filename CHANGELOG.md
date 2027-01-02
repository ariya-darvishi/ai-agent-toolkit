# Changelog

All notable changes to **AI Agent Toolkit** and its individual tools are documented here.

This monorepo follows **[Semantic Versioning](https://semver.org/)** with **independent per-tool Git tags** alongside umbrella toolkit releases:

- **Toolkit suite releases:** `vX.Y.Z` (e.g. `v1.0.0`)
- **Independent per-tool releases:** `<tool>/vX.Y.Z` (e.g. `code-review/v1.0.0`, `session-handoff/v1.0.0`) — lets you bump or pin a single tool (`--ref <tool>/vX.Y.Z`) without forcing version churn on unrelated tools.

---

## Release Matrix

| Module | Current Version | Git Tag | CLI Check |
| --- | :-: | --- | --- |
| **AI Agent Toolkit (Suite)** | `1.4.0` | `v1.4.0` | `./install.sh --help` |
| [`code-review` & `code-review-prep`](tools/code-review/README.md) | `1.5.0` | `code-review/v1.5.0` | `code-review-prep --version` |
| [`mobile-app-review` & `mobile-review-prep`](tools/mobile-app-review/README.md) | `1.3.1` | `mobile-app-review/v1.3.1` | `mobile-review-prep --version` |
| [`file-outline`](tools/file-outline/README.md) | `1.1.0` | `file-outline/v1.1.0` | `file-outline --version` |
| [`phased-plan`](tools/phased-plan/README.md) | `1.3.0` | `phased-plan/v1.3.0` | `phased-plan --version` |
| [`rgx`](tools/rgx/README.md) | `1.1.0` | `rgx/v1.1.0` | `rgx --version` |
| [`session-handoff`](tools/session-handoff/README.md) | `1.0.0` | `session-handoff/v1.0.0` | `session-handoff --version` |
| [`session-monitor`](tools/session-monitor/README.md) | `1.1.0` | `session-monitor/v1.1.0` | `session-monitor --version` |
| [`step-budget`](tools/step-budget/README.md) | `1.1.0` | `step-budget/v1.1.0` | `step-budget-hook.py --version` |

---

## `[v1.4.0]` — 2027-01-02 (Suite Release)

Umbrella release bundling **`code-review/v1.5.0`** (function-scoped `lock_timeout_raw_map_err_db` Rust scan + Fix-sweep rule) and **`phased-plan/v1.3.0`** (`phased-plan finish` ordered 6-step post-phase checklist + updated `phased-planning` skill), along with synchronized root & package READMEs and sample outputs.

---

## `[phased-plan/v1.3.0]` — 2027-01-02

### Added
- **`phased-plan finish [slug] [phase]`:** Prints an ordered 6-step post-phase checklist card that clearly separates **Terminal (0 tokens)** steps (`Verification Commands` extracted from the phase file, `code-review-prep --no-color | pbcopy`, fix re-verification, `phased-plan done`, `phased-plan next --copy`) from the **Fresh Session** `code-review` step, including exact output-handling guidance for every step. Supports `--base REF`, `--risk auto|low|standard|high`, `--copy` (copies the Step 3 review prompt), `--raw`, and `--json`.
- **Ordered Post-Phase Next Steps in `SKILL.md`:** Updated `phased-planning` (`tools/phased-plan/SKILL.md`) so agents end every phase reply with the same ordered Terminal vs. Fresh Session checklist instead of only printing raw verify/done blocks.

---

## `[code-review/v1.5.0]` — 2027-01-02

### Added
- **Function-scoped `lock_timeout_raw_map_err_db` scan:** Automatically scans every changed/untracked non-test `.rs` file (no manual `.codereview.json` `paths` list required) and reports every raw `.map_err(db)` inside any `fn` that contains `lock_timeout` — including untouched lines outside the diff hunk — so incomplete retry/503 fixes are caught deterministically at 0 tokens. Suppressible via `ignoreScans: ["lock_timeout_raw_map_err_db"]`.
- **Fix-sweep rule in `SKILL.md`:** Added a concise rule instructing reviewers to sweep the entire enclosing function, sibling handlers, and all callers whenever a fix adds a guard/pattern (`lock_timeout` + `503` retry mapping, `CAS` predicate, auth check, or `audit_log`).

---

## `[code-review/v1.4.0]` — 2027-01-02

### Added
- **Prod-first `prescanSummary` & high-volume JSON hits:** Raises JSON pre-scan hit capacity to 500 and emits a production-first `prescanSummary` so real risks are never buried under test noise.
- **Custom project scans (`customScans`):** `.codereview.json` now supports up to 30 repo-specific regex scans (`customScans`) executed locally during zero-token pre-scan.
- **Cross-boundary call & retry intelligence:** Detects `retrySignalFiles`, `changedSymbolCallers` (external callers of modified shared helpers/guards), and `externalCallees` (side-effecting callees on modified/retry paths) to surface hidden replay, lock-timeout, and contract regressions.
- **Multi-Lens + Adversarial Critic Pass & unverified-tests gate:** Updated `SKILL.md` and `references/security.md` with focused multi-lens review for `L`/`XL`/`deep` diffs, one-time token/JTI retry path checklists, and a readiness gate preventing `READY TO MERGE` when relevant tests were not executed.

---

## `[code-review/v1.3.1]` — 2027-01-01

### Fixed
- **Missing base refs:** When `--base` does not exist, `code-review-prep` now tries `origin/<REF>`, the default branch of `origin`, `master`, and `dev`, reporting the fallback in terminal and JSON output. It exits with an error listing the attempted refs if none exists.
- **Review instructions:** The skill and docs now direct reviewers to run `code-review-prep` without flags for uncommitted work, use `--base` only for branch/PR reviews, and report pre-scan errors instead of silently skipping the pre-scan.

## `[v1.3.0]` — 2026-12-30 (Suite Release)

Umbrella release adding optional high-precision OSS engine integrations (zero pip deps, fail-open, offline by default) across four core CLIs:
- **`file-outline/v1.1.0`:** Optional **Universal Ctags** JSON backend (`--engine auto|ctags|regex`, `--doctor`, `--json`) unlocking exact spans across 40+ languages (Python, Go, Java, C#, C/C++, SQL, etc., with `--map-TypeScript=+.tsx` and automatic BSD `/usr/bin/ctags` rejection), plus native built-in regex support for `.swift`, `.go`, and `.kts`.
- **`rgx/v1.1.0`:** Optional **`fd`** fast file-discovery backend (`--no-fd` escape hatch), optional **`ast-grep`** structural AST search & rewrite (`--ast`, `--lang`) preserving comments/strings while keeping all 6 `rgx` safety layers + SHA-256 atomic `undo`, and `rgx doctor`.
- **`code-review/v1.3.0`:** Added offline `--doctor` and strictly opt-in diff-scoped `--run-tools` (`gitleaks`, `semgrep --metrics=off`, `trivy`, `--semgrep-config`, `--offline`) staging only in-scope non-symlink files into a disposable temp dir and deduplicating SARIF findings.
- **`phased-plan/v1.2.0`:** Added compact delta-decisions ledger (`phased-plan decide` / `phased-plan decisions` -> `decisions.md`, validated by `check` <= 40 lines, surfaced in `status` and `next` fresh-session prompts).

---

## `[v1.2.0]` — 2026-12-30 (Suite Release)

Umbrella release adding [`rgx/v1.0.0`](#rgxv100--2026-12-30) (`rg`-backed file/content search + safe dry-run-first atomic rename/undo CLI & Agent Skill across 6 ecosystems), Python 3.9+ `--only rgx` support in `install.sh`, and unified toolkit counts (**8 CLIs + 6 Agent Skills**) across docs, tests, and showcase.

---

## `[rgx/v1.0.0]` — 2026-12-30

### Added
- **New zero-dependency tool & Agent Skill [`tools/rgx/`](tools/rgx/README.md) (`rgx 1.0.0`, Python 3.9+ stdlib + `rg` primary engine with automatic stdlib fallback):**
  - **System-wide & scoped file/content search (`rgx files`, `rgx find`):** Exact `path:line:col`, context lines (`-C/-B/-A`), multi-language enclosing symbol detection (`in fun ...`, `in func ...`, `in def ...`, `in class ...`), `--home`/`--system` presets (pruning macOS caches and virtual/firmlink loops), optional macOS `--spotlight` (`mdfind`) fast-path, `--lines START:END`, `--skip-comments`, progressive-disclosure `--summary` / `--compact` / `--json`, plus interactive `--pick` (`--fzf`), `--open`, and `--copy`.
  - **6-ecosystem `--package` & `--module` scoping (with `--with-importers` & `--exact-package`):** Supports Android/Kotlin/Java (`package`, Gradle `:feature:billing`), Swift/iOS (`Package.swift` `Sources/<Target>`, Xcode dirs, `@testable import`), Python, TypeScript/JS (`@scope/pkg`), Rust (`Cargo.toml`), and Go (`go.mod`), plus exact multi-path filename targeting (`--in pathA pathB --name Config.kt`).
  - **Dry-run-first atomic `replace` & `rename`:** Literal by default (`--word`, `--regex`, `--preserve-case` across camelCase/PascalCase/snake_case/SCREAMING_SNAKE/kebab-case, non-chaining `--map`/`--map-file`, combined content + filename/dir rename via `--with-paths`/`--include-dirs`, interactive `-i`, and preservation of `chmod`, UTF-8 BOM, and `LF`/`CRLF`).
  - **6-layer safety architecture & SHA-256 verified `undo` / `history`:** Dry-run default, protected OS/VCS/sensitive path hard-block, `$HOME` `--allow-broad` gate, blast-radius `--max-files`/`--max-matches` gates, collision/binary/symlink/Git (`--require-clean-git`) checks, and external atomic undo journal (`RGX_STATE_DIR`).
  - Wired into unified [`install.sh`](install.sh) (`--only rgx`, `all`, `core`, `clis`, `skills` — now **8 CLIs + 6 Agent Skills**), [`tests/rgx.py`](tests/rgx.py), and [`tests/check.py`](tests/check.py).

---

## `[v1.1.0]` — 2026-12-27 (Suite Release)

Umbrella release bundling `mobile-app-review/v1.3.1` (17 modular domains), `phased-plan/v1.1.0` (1-phase-1-repo & phase-naming suffixes), `code-review/v1.2.0` (C#/.NET + SARIF + SonarQube), and `session-monitor/v1.1.0` + `step-budget/v1.1.0` (over-budget overflow bar visualization), plus unified docs/installer counts (7 CLIs + 5 Skills).

---

## `[mobile-app-review/v1.3.1]` — 2026-12-27

### Added
- **2 new production-readiness `--focus` domains (`references/16..17.md` — 17 total modules):**
  - **`release-binary` (`references/16-release-binary-packaging.md`):** Audits Android R8/ProGuard (`-dontobfuscate`/`-dontshrink`, blanket package keeps, missing `SourceFile,LineNumberTable`, obsolete `retrofit2` rules, owning-module `consumer-rules.pro`), iOS Release binary strip & `dSYM` preservation (`COPY_PHASE_STRIP = YES`, `DEBUG_INFORMATION_FORMAT = dwarf`, missing dead-code/strip flags), release AdMob test IDs, and `aps-environment = development` in Release entitlements.
  - **`testing-qa` (`references/17-testing-architecture-and-device-qa.md`):** Audits unit/host/DB/snapshot test coverage inventory (`qaInventory`), flags missing unit tests (`qa_no_unit_tests`), missing DB migration tests when migrations exist (`qa_missing_db_migration_tests`), and missing pre-store real-device `RISK_REGISTER.md` tracking (`qa_missing_risk_register`).
- Refined `08-marketing-growth-analytics.md` and `15-database-tables-migrations.md` checklists and added offline integration tests in [`tests/mobile_review.py`](tests/mobile_review.py).

---

## `[session-monitor/v1.1.0]` & `[step-budget/v1.1.0]` — 2026-12-27

### Added
- **Over-budget overflow progress bar visualization:** When active context exceeds `100%` of the chosen hard budget, both `session-monitor` (`[██████████████]▓▓▓ (+X over)`) and `step-budget-hook.py` (`[██████████]▓▓▓ · +X.XK over`) now render proportional overflow cells (`▓`, capped with `+`) instead of clamping flat at 100%, making context overrun immediately visible.

---

## `[phased-plan/v1.1.0]` — 2026-12-26

### Added
- **Strict `1 Phase = 1 Repository/Project` enforcement (`init` & `check`):**
  - Added `--phase-repos repo1,repo2,...` to `phased-plan init` so multi-repository plans assign exactly one target repository per phase (auto-inferring `--phases` from the list when omitted, rejecting combined `--repo` + `--phase-repos`, and rejecting multi-repo values inside `--repo`).
  - `phased-plan check` now flags any phase whose `Target Repository:` lists multiple repositories as a structural `ERROR` (while safely ignoring single-repo commentary in parentheses or after `—`/`–`).
- **Optional phase filename suffixes (`--phase-naming short|full|none`):**
  - **`short` (default when a repo is provided):** appends a concise role/layer suffix (`phase-01-backend.md`, `phase-02-mcp.md`, `phase-03-crm.md`, `phase-04-web.md`, `phase-05-mobile.md`, `phase-06-plans.md`) for clean readability in IDE sidebars and `phased-plan status`.
  - **`full` (optional):** appends the full slugified project/repository name (`phase-01-acme-backend.md`, `phase-02-acme-mobile.md`).
  - **`none` (optional, or when no repo is set):** keeps plain numbering (`phase-01.md`, `phase-02.md`) for full backward compatibility.
- **Smart phase resolution & auto-sized `status` dashboard:**
  - `resolve_phase_file()` resolves suffixed phase files seamlessly from bare numbers (`1`), zero-padded numbers (`01`), prefixes (`phase-01` / `phase-01.md`), or full filenames (`phase-01-backend.md`).
  - `phased-plan status` dynamically sizes the filename column (`min 20` chars) so suffixed phase filenames align cleanly without wrapping.
- Updated the colocated `phased-planning` Agent Skill ([`tools/phased-plan/SKILL.md`](tools/phased-plan/SKILL.md)), tool documentation, and offline integration tests in [`tests/check.py`](tests/check.py).

---

## `[mobile-app-review/v1.2.1]` — 2026-12-26

### Fixed
- **Nonexistent target directory guard:** `mobile-review-prep` now exits with a clear error when `--dir`, `--android`, or `--ios` points to a missing path instead of printing an empty `Grade A+ (100/100)` card, and suppresses `review_prompt_not_found` noise when `topology == "unknown"`.

### Documentation
- Added a clear **Required (zero extra installs) vs. Optional Open-Source Bundles** installation guide (macOS Homebrew & Linux) in [`tools/mobile-app-review/README.md`](tools/mobile-app-review/README.md).

---

## `[mobile-app-review/v1.2.0]` — 2026-12-26

### Added
- **Zero-friction Open-Source Ecosystem Integration in `mobile-review-prep`:**
  - **`--auto-reports`:** Automatically discovers standard OSS report artifacts & snapshot dirs across the repo (SARIF from Detekt/SwiftLint/Semgrep, Android Lint XML, JUnit/Maestro XML, Compose Compiler Metrics, Gitleaks/Trivy/MobSF JSON, and Paparazzi/Roborazzi/`__Snapshots__`/screenshots folders) with symlink guards and 20MB safety caps.
  - **First-class Compose Compiler Metrics parser (`--compose-metrics`):** Parses `*-classes.txt` and `*-composables.txt` to surface `unstable` classes and `non-skippable` restartable composables directly in the report.
  - **First-class Security/CVE/MobSF parsers (`--gitleaks`, `--trivy`, `--mobsf`):** Normalizes findings cleanly (redacting raw secret values) and enforces `--fail-on` CI gates across both built-in static and external OSS findings.
  - **`--doctor`:** Topology-aware OSS Tool Health Card showing installed vs. missing tools (`detekt`, `swiftlint`, `periphery`, `semgrep`, `gitleaks`, `trivy`, `maestro`, `mitmproxy`, `adb`, `xcrun`, `fastlane`) with copy-paste install & run recipes.
  - **Opt-in safe `--run-tools [LIST]`:** Strict allowlist (`semgrep`, `gitleaks`, `trivy`, `swiftlint`, `detekt`, `periphery`), `shell=False`, 120s timeout, fail-open execution into temporary directories without touching repo files.
  - Reference CI/local pipeline script [`tools/mobile-app-review/examples/oss-pipeline.sh`](tools/mobile-app-review/examples/oss-pipeline.sh) and upgraded terminal/Markdown OSS report cards.
- Full offline tests for `--auto-reports`, Compose Compiler Metrics, Gitleaks/Trivy/MobSF parsers, `--doctor`, and `--run-tools` allowlist + mock executable execution in [`tests/mobile_review.py`](tests/mobile_review.py).

---

## `[mobile-app-review/v1.1.0]` — 2026-12-26

### Added
- **3 deep new surgical `--focus` domains (`references/13..15.md` — 15 total modules):**
  - **`states-lists` (`references/13-states-shimmers-lists-paging.md`):** Exhaustive 8-flag per-screen & bottom-sheet state matrix (`Loading`, `Shimmer`, `Empty`, `Error`, `Offline`, `Pull-to-Refresh`, `Retry`, `Preview`), `LazyColumn`/`LazyRow` `contentType` & `Paging 3` `LoadState` completeness, async image placeholder/error checks, and iOS 120Hz ProMotion list smoothness.
  - **`motion` (`references/14-animations-jank-motion.md`):** Composition/Layout/Draw phase animation audit (`Modifier.offset` vs lambda, `alpha`/`scale` vs `graphicsLayer`, shimmer `Brush.linearGradient` caching via `drawWithCache`), Skiko iOS `rememberInfiniteTransition()` & SwiftUI `.repeatForever` battery leaks, deprecated implicit `.animation(...)`, list `.blur`/`.shadow` jank, RTL/Persian physical slide direction bugs, Reduce Motion & Predictive Back checks, and a 3-tier `Fix / Improve / Add` Motion Roadmap.
  - **`database` (`references/15-database-tables-migrations.md`):** Local DB tables & migrations inventory (`dbInventory`) and static checks across Room, KMP SQLDelight (`.sq`/`.sqm`), CoreData, SwiftData (`@Model`/`VersionedSchema`), and SQLite — flagging destructive migrations, `allowMainThreadQueries()`, `exportSchema = false`, unindexed foreign keys, `Float`/`Double`/`REAL` money columns, `ALTER TABLE ADD COLUMN NOT NULL` without `DEFAULT`, media BLOBs, and missing SQLDelight `verifyMigrations`.
- Offline tests for `states-lists`, `motion` (Compose/CMP Skiko + SwiftUI), and `database` (Room + SQLDelight `.sq`/`.sqm` + SwiftData) in [`tests/mobile_review.py`](tests/mobile_review.py).

---

## `[mobile-app-review/v1.0.0]` — 2026-12-26

### Added
- **New 360° Mobile App Review tool & Agent Skill (`tools/mobile-app-review/`):**
  - Standalone zero-dependency Python 3.9+ CLI (`mobile-review-prep`) usable directly in plain terminals/CI without an AI agent (`--format terminal|markdown|json`, `--checklist`, `--baseline`, `--fail-on p0|p1|p2`, `--score`) AND as a Progressive-Disclosure Agent Skill across Antigravity (`agy`), Claude Code (`claude`), Cursor, and Codex (`--clients cli|agy|cursor|codex|claude|all`).
  - Orthogonal 3-axis detection (`targetPlatforms`, `codeStacks`, `uiFrameworks`) supporting **Kotlin Android**, **Swift iOS**, **KMP / Compose Multiplatform (Android + iOS)**, **Swift-on-Android (Skip / Swift Android SDK)**, and **Dual-Native** (`--android` + `--ios`) repositories.
  - **12 surgical modular domains (`--focus`)** with 1-to-1 progressive-disclosure checklists (`references/01..12.md`): `engineering`, `security-store`, `performance`, `ui-ux`, `components`, `icons`, `product`, `marketing`, `psychology`, `a11y-rtl`, `chaos`, and `parity`, plus 7 team presets (`quick`, `tech`, `design`, `growth`, `release`, `parity`, `full`) and a 4-team executive A–F scorecard.
  - Cross-platform Android ↔ iOS parity engine (analytics event naming drift, localization keys, deep links, permissions, feature flags) that recognizes KMP `commonMain` & Swift-Android shared code without false mismatches.
  - Optional L2 screenshot/snapshot indexing (`--screenshots`), L3 report ingestion (`--sarif`, `--lint-xml`, `--junit`), symlink traversal protection, and `.mobile-review.json`/`.mobile-review.md` project profiles.
- Offline end-to-end tests across all 4 mobile topologies, standalone `cli`-only install, and all 4 AI clients in [`tests/mobile_review.py`](tests/mobile_review.py) (wired into [`tests/check.py`](tests/check.py)).

---

## `[code-review/v1.2.0]` — 2026-12-26

### Added
- **First-class C# & .NET review support (`references/csharp-dotnet.md`):** Dedicated progressive-disclosure checklist covering ASP.NET Core, EF Core, Blazor/Razor, and Desktop/general .NET — including `async void`, `.Result`/`.Wait()`/`.GetAwaiter().GetResult()` deadlocks, `CancellationToken` propagation, `FromSqlRaw($"...")` SQL injection, `BinaryFormatter`/`TypeNameHandling` RCE, TLS bypass, `[Authorize]`/`[AllowAnonymous]`/CSRF/over-posting, `@Html.Raw` XSS, `new HttpClient()` socket exhaustion, captive `DbContext` lifetimes, `IDisposable`, EF Core N+1/client-eval, and `decimal` money math.
- **Zero-token C# / .NET pre-scanner & triage rules in `code-review-prep`:**
  - Auto-routes `.cs`, `.csx`, `.razor`, `.cshtml`, `.csproj`, `.props`, `.targets`, `.sln`, `.slnx`, `global.json`, `Directory.Build.*`, `Directory.Packages.props`, `NuGet.Config`, and `appsettings*.json` (with `appsettings*.json` also triggering `security.md`).
  - Adds 6 high-signal deterministic scans (`cs_async_void`, `cs_sync_over_async`, `cs_sql_raw_interp`, `cs_unsafe_sec`, `cs_xss_raw_html`, `cs_httpclient_new`), Razor `@*` comment stripping, ASP.NET Core `removed_guard` detection (`[Authorize]`, `RequireAuthorization`, `UseAuthorization`, `UseAuthentication`, `ValidateAntiForgeryToken`, `FixedTimeEquals`, `RequireRateLimiting`), `.Tests/` & `*Tests.cs` test recognition, and `.NET` generated/artifact skips (`packages.lock.json`, `.g.cs`, `.Designer.cs`, `bin/Debug/`, `bin/Release/`, `obj/`).
- Offline C# / .NET pre-scan, negative false-positive, artifact-skip, and deleted-`[Authorize]` tests in [`tests/check.py`](tests/check.py).

---

## `[code-review/v1.1.0]` — 2026-12-26

### Added
- **Universal offline SARIF 2.1.0 support (`--sarif`, repeatable, + `--sarif-all`):** Ingests findings from SonarQube, Semgrep, Detekt, Ruff, ESLint, Clippy, or CodeQL locally with zero dependencies, filters to diff/target files by default, auto-routes `references/security.md` on security rules, and ships an offline demo ([`examples/sample.sarif`](tools/code-review/examples/sample.sarif), [`examples/sarif-demo.sh`](tools/code-review/examples/sarif-demo.sh)).
- **Optional opt-in SonarQube REST API integration (`--sonar`, `--sonar-url`, `--sonar-project`, `--sonar-branch`, `--sonar-pr`, `--sonar-all`):** Pure Python stdlib `urllib.request` client (10s timeout, fail-open, `http://`/`https://` scheme guard, zero MCP server needed) fetching Quality Gate status and diff-scoped new-code issues. Reads `SONAR_TOKEN` strictly from environment variables and warns if a token key appears in `.codereview.json`.
- Offline tests in [`tests/check.py`](tests/check.py) covering SARIF diff-filtering, `.codereview.json` token-leak guard, invalid URL scheme rejection, and pure SonarQube payload parsing.

---

## `[v1.0.0]` — 2026-12-26 (Initial Public Release)

### Suite & Infrastructure
- Unified POSIX `sh` installer ([`install.sh`](install.sh)) supporting local offline clones and remote `curl | sh` (`--only`, `--clients agy,cursor,codex,claude,all`, `--ref`, `--force`).
- Cross-client project templates ([`templates/`](templates/README.md)) including `AGENTS.md`, `CLAUDE.md` (`@AGENTS.md`), `.claude/rules/`, `.claude/settings.json`, `.cursor/rules/`, `.cursorignore`, and `.graphifyrc`.
- Optional third-party setup helpers ([`integrations/`](integrations/README.md)) for `ripgrep`, `Graphify`, `RTK`, and `Context Mode MCP`.
- Unified visual showcase ([`docs/SHOWCASE.md`](docs/SHOWCASE.md)), cross-tool user guide ([`docs/GUIDE.md`](docs/GUIDE.md)), and isolated offline test suite ([`tests/`](tests/README.md)).

### `code-review/v1.0.0`
- Progressive-disclosure security-first `code-review` Agent Skill with 8 on-demand language/stack checklists (OWASP/MASVS, Android/Kotlin/Java/KMP, Swift/iOS, Rust, TypeScript/JS/Next.js, Go, Python, SQL Migrations/Docker/CI).
- Zero-token `code-review-prep` CLI (Python 3.9+ stdlib) with diff sizing (`S/M/L/XL`), untracked file scanning, deleted security guard (`removed_guard`) detection, `.codereview.json` filters, deterministic A–F Quality Grade (`--score`), `--version`, and standalone `install.sh`.
- Supports `quick`, `standard`, and `deep` / `security` review modes plus `.codereview.md` / `AGENTS.md` / `CLAUDE.md` architecture customization (`Modular MVI`, `MVVM`, `Hexagonal`).

### `file-outline/v1.0.0`
- Zero-dependency heuristic structural outline generator for `.kt`, `.rs`, `.ts`, `.tsx`, `.js`, and `.jsx` supporting `Outline-First + Slice` discovery, `--include-previews`, `--max-depth`, `--ext`, and `--version`.

### `phased-plan/v1.0.0`
- Zero-dependency `phased-plan` CLI (`init`, `status`, `list`, `next`, `check`, `add-task`, `done`, `--version`) paired with the `phased-planning` Agent Skill (`Entry Anchors`, `Follow Pattern`, `Contract Parity`, horizontal slicing for 50–100+ file features) and practice demo plan.

### `session-handoff/v1.0.0`
- Zero-token workspace-verified checkpoint & cross-model resume generator across Antigravity, Claude Code CLI, Cursor, and Codex, with interactive `--sessions` / `--pick`, `--emergency` quota-exhaustion recovery (`--tail`, `--auto-plan`, `--repos`, secret-scanned `--with-patch`), `--sync-progress`, `--copy`, `--version`, and paired `session-handoff` Skill.

### `session-monitor/v1.0.0`
- Read-only local token, cache hit rate, compaction, MCP/tool spike attribution, `--today` partial/complete daily summary, explicit pricing estimates, `--health`, and `--version` across Antigravity App/CLI, Claude Code CLI (with streaming `message.id` deduplication & sidechain filtering), Codex, and Cursor, paired with the `session-monitor` Skill.

### `step-budget/v1.0.0`
- Fail-open advisory lifecycle hook (`PreInvocation` / `PostToolUse` / `preToolUse`) with 3-tier escalation (`WATCH` → `COMPACT / WRAP UP` → `HANDOFF RECOMMENDED`), culprit tool/MCP attribution, per-turn cooldown, SQLite WAL state, `--doctor`, `--version`, per-client reset scripts, `config.py` generator, and 300K/1M context presets.
