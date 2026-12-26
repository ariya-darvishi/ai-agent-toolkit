# Mobile App Review Skill & Standalone 360° CLI (`mobile-app-review` / `mobile-review-prep`)

A zero-dependency, offline **360° Mobile App Review CLI** (`mobile-review-prep`) paired with a Progressive-Disclosure **Agent Skill** (`mobile-app-review`) covering **17 modular audit domains** across **all 4 native and cross-platform mobile topologies**:

1. **Kotlin Android** (`Jetpack Compose`, `Android Views XML`, `Gradle`, `AndroidManifest.xml`, `Room`)
2. **Swift iOS** (`SwiftUI`, `UIKit`, `Xcode`, `Info.plist`, `PrivacyInfo.xcprivacy`, `CoreData`/`SwiftData`)
3. **Kotlin Multiplatform / Compose Multiplatform (KMP / CMP)** (`commonMain` + `androidMain` + `iosMain`/`iosApp` + `SQLDelight` + Skiko iOS)
4. **Swift on Android** (`Skip` / `SkipUI` / `SkipFuse`, `Swift Android SDK`, `#if os(Android)` / `#if SKIP`)

Works **100% standalone in any plain terminal or CI/CD pipeline (zero AI agent required)** AND as a reusable skill across **Antigravity (App & `agy` CLI)**, **Claude Code (`claude` CLI)**, **Cursor**, and **Codex CLI**.

> **Zero external dependencies & 100% offline:** `scripts/mobile-review-prep.py` uses Python's standard library (`Python 3.9+`) only, never calls an AI model or network endpoint, never edits repository files, and guards against symlink traversal and oversized report files.

---

## Client & Terminal Support Matrix

| Environment | How You Run It | Installed Paths |
| --- | --- | --- |
| **Plain Terminal / CI (No AI Agent)** | `mobile-review-prep --dir .` (supports `terminal`, `markdown`, `json`, `--checklist`, `--baseline`, `--fail-on`) | `~/.local/bin/mobile-review-prep` + `~/.local/share/mobile-app-review/references/` |
| **Antigravity (App & `agy` CLI)** | Skill `mobile-app-review` + CLI `mobile-review-prep` | `~/.gemini/config/skills/mobile-app-review/` |
| **Claude Code (`claude` CLI)** | Slash command `/mobile-app-review` + CLI `mobile-review-prep` | `~/.claude/skills/mobile-app-review/` *(or `$CLAUDE_CONFIG_DIR/skills/mobile-app-review/`)* |
| **Cursor** | Skill `mobile-app-review` + CLI `mobile-review-prep` | `~/.cursor/skills/mobile-app-review/` |
| **Codex CLI** | Skill `mobile-app-review` + CLI `mobile-review-prep` | `~/.agents/skills/mobile-app-review/` |

---

## Sample Output

### 1. Deterministic 360° A–F Grade & 4-Team Scorecard (`--score`)

```text
╭─ Mobile App Review · Full 360° Audit ─────────────── 🟡 RELEASE WITH MINOR NOTES
│  Grade       Grade A  [███████████░]  91/100
├─ 4-Team Executive Breakdown ────────────────────────────────────────────────────
│  Engineering & Performance      [█████████░]  93/100
│  Security, Privacy & Store      [██████████]  96/100
│  Design, UI/UX, Icons & a11y    [█████████░]  87/100
│  Product, Growth & Psychology   [█████████░]  91/100
├─ Module Breakdown ──────────────────────────────────────────────────────────────
│  engineering      [█████████░]  94/100
│  security-store   [██████████]  96/100
│  performance      [█████████░]  92/100
│  ui-ux            [█████████░]  90/100
│  components       [█████████░]  88/100
│  icons            [████████░░]  79/100  · 1 P2
│  product          [█████████░]  92/100
│  marketing        [█████████░]  90/100
│  psychology       [█████████░]  88/100
│  a11y-rtl         [█████████░]  91/100
│  chaos            [█████████░]  89/100
│  states-lists     [█████████░]  90/100
│  motion           [█████████░]  87/100
│  database         [██████████]  95/100
│  parity           [█████████░]  93/100
╰─ Release Readiness: 🟡 RELEASE WITH MINOR NOTES
```

### 2. Standalone Terminal Audit (`mobile-review-prep --dir <app>`)

```text
╭─ Mobile App Review Prep (360°) ──── 🔴 DO NOT RELEASE — SECURITY / STORE BLOCKER
│  Topology      kmp-multiplatform  targets: android, ios  stacks: compose-multiplatform, kmp, kotlin-android
│  UI Stack      compose-multiplatform
│  Profile       ✓ .mobile-review.json  (domain=fintech · rtl=on · persian=on)
│  Focus         states-lists, motion, database  (mode=full)
│  Load Refs     references/13-states-shimmers-lists-paging.md, references/14-animations-jank-motion.md, references/15-database-tables-migrations.md
│  Static Grade  Grade D  [██████░░░░░░]  50/100  (2 P0 blocker(s) -> max 50)
├─ Screen & Sheet State Inventory (2 total · 1 incomplete) ───────────────────────
│  [L·E·O·TP] FeedScreen               composeApp/src/commonMain/kotlin/FeedScreen.kt:4
│  Legend: L=Load · S=Shimmer · E=Empty · R=Error · O=Offline · F=PTR · T=Retry · P=Preview
├─ Database Inventory (3 tables · 1 migrations) ──────────────────────────────────
│  [Room @Entity    ] orders                   composeApp/src/commonMain/kotlin/FeedScreen.kt:13
│  [SQL (.sqm)      ] wallet_tx                composeApp/src/commonMain/sqldelight/demo/1.sqm:1
│  [Migration       ] SQLDelight .sqm          composeApp/src/commonMain/sqldelight/demo/1.sqm:1
╰─ 💡 Run `--checklist <module>` in terminal, or pair with `mobile-app-review` skill for L2 visual/UX/psychology review.
```

### 3. OSS Tool Health Check (`mobile-review-prep --doctor --dir <app>`)

```text
╭─ Mobile Review · OSS Tool Doctor ──────────────────────────── ● 6/11 installed
│  Topology      kmp-multiplatform  targets: android, ios
├─ Code & Compose ────────────────────────────────────────────────────────────────
│  ● detekt       [auto-run]  installed  · focus: engineering,performance
│  ● swiftlint    [auto-run]  installed  · focus: engineering,ui-ux
│  ○ periphery    [auto-run]  missing    · brew install peripheryapp/periphery/periphery
├─ Security & Secrets ────────────────────────────────────────────────────────────
│  ● semgrep      [auto-run]  installed  · focus: security-store
│  ● gitleaks     [auto-run]  installed  · focus: security-store
│  ○ trivy        [auto-run]  missing    · brew install trivy
├─ E2E, Snapshots & Chaos ────────────────────────────────────────────────────────
│  ● maestro      [report]    installed  · focus: states-lists,chaos
│  ○ mitmproxy    [report]    missing    · brew install mitmproxy
├─ Platform & Release ────────────────────────────────────────────────────────────
│  ● adb          [report]    installed  · focus: performance,chaos
│  ○ xcrun        [report]    missing    · xcode-select --install
│  ○ fastlane     [report]    missing    · brew install fastlane
├─ Quick Integration Commands ────────────────────────────────────────────────────
│  Auto-ingest reports:  mobile-review-prep --dir . --auto-reports
│  Run installed OSS:    mobile-review-prep --dir . --run-tools
│  CI pipeline recipe:   tools/mobile-app-review/examples/oss-pipeline.sh
╰─ 💡 All OSS integrations are 100% optional & fail-open; core CLI always runs with 0 deps.
```

---

## 17 Modular Domains (`--focus`) — Call Any Single Domain or Combine Freely

Progressive Disclosure ensures zero wasted tokens: invoking `--focus icons` or `--focus motion` scans **only** that module and loads **only** its single matching `references/*.md` file.

| `#` | Focus ID (`--focus`) | Reference Checklist | Covers |
| :---: | --- | --- | --- |
| 1 | `engineering` | [`references/01-engineering-architecture.md`](references/01-engineering-architecture.md) | Architecture, Concurrency, Compose/SwiftUI, KMP `commonMain`/`expect-actual`, Swift-Android `#if os(Android)` guards, tests |
| 2 | `security-store` | [`references/02-security-privacy-store.md`](references/02-security-privacy-store.md) | OWASP MASVS, Keychain/Keystore, `FLAG_SECURE`, `PrivacyInfo.xcprivacy`, App Store & Google Play rejection guards |
| 3 | `performance` | [`references/03-performance-stability.md`](references/03-performance-stability.md) | Startup TTID/TTFD, 60/120fps Jank, memory/leaks, battery, network efficiency, disk budget, release controls |
| 4 | `ui-ux` | [`references/04-design-ui-ux-native.md`](references/04-design-ui-ux-native.md) | Design systems, Dark Mode, Material 3 vs HIG native idioms, keyboard/form ergonomics, Nielsen heuristics |
| 5 | `components` | [`references/05-components-placement.md`](references/05-components-placement.md) | Thumb Zone map, component selection & placement matrix (Sheet vs Dialog vs Tab vs FAB vs Snackbar) |
| 6 | `icons` | [`references/06-iconography.md`](references/06-iconography.md) | Parameter-to-icon decision matrix, Icon+Label, SF/Material Symbols, vector assets, RTL mirroring, a11y icons |
| 7 | `product` | [`references/07-product-monetization.md`](references/07-product-monetization.md) | User journeys, Onboarding/TTV, Paywall, StoreKit/Play Billing, notifications, support, business edge cases |
| 8 | `marketing` | [`references/08-marketing-growth-analytics.md`](references/08-marketing-growth-analytics.md) | Analytics QA, event schema, attribution/deep links, ASO, In-App Review, A/B testing, microcopy |
| 9 | `psychology` | [`references/09-psychology-ethics.md`](references/09-psychology-ethics.md) | Hick/Fitts/Jakob/Miller/Gestalt, Goal-Gradient, Peak-End, trust signals, anti-dark-pattern audit |
| 10 | `a11y-rtl` | [`references/10-accessibility-rtl-l10n.md`](references/10-accessibility-rtl-l10n.md) | WCAG contrast, TalkBack/VoiceOver, Dynamic Type 200%, RTL layout, BiDi, Persian digits & Jalali |
| 11 | `chaos` | [`references/11-realworld-device-chaos.md`](references/11-realworld-device-chaos.md) | Compact/Foldable/Low-RAM matrix, 2G/Captive Portal/offline, Process Death, permission revocation |
| 12 | `states-lists` | [`references/13-states-shimmers-lists-paging.md`](references/13-states-shimmers-lists-paging.md) | Exhaustive Screen & Sheet state matrix (Load/Shimmer/Empty/Error/Offline/PTR/Retry), LazyColumn/Paging, 120Hz iOS |
| 13 | `motion` | [`references/14-animations-jank-motion.md`](references/14-animations-jank-motion.md) | Shimmer engine, Composition/Layout/Draw phases, Skiko iOS `InfiniteTransition` battery leaks, RTL transitions, Reduce Motion, Predictive Back & Motion Roadmap |
| 14 | `database` | [`references/15-database-tables-migrations.md`](references/15-database-tables-migrations.md) | Local DB tables, PK/FK/indices, money/blob safety, Room/SQLDelight/CoreData/SwiftData migrations, KMP lockstep & pre-store `v1` reset |
| 15 | `release-binary` | [`references/16-release-binary-packaging.md`](references/16-release-binary-packaging.md) | Android R8/ProGuard & `consumer-rules.pro`, iOS Release strip & `dSYM`, KMP Release framework link, Release entitlements/AdMob/SPKI guards |
| 16 | `testing-qa` | [`references/17-testing-architecture-and-device-qa.md`](references/17-testing-architecture-and-device-qa.md) | Unit/migration/snapshot/Konsist test depth, anti-weakening checks, Real-Device Release QA (`RISK_REGISTER.md`, `CRASH_SCENARIOS.md`) |
| + | `parity` | [`references/12-cross-platform-parity.md`](references/12-cross-platform-parity.md) | Android ↔ iOS parity (analytics, l10n, deep links, permissions, feature flags, UI) — KMP & Skip aware |

### Team Presets (`--mode`)
- `quick` — `engineering, security-store, performance, database, a11y-rtl`
- `tech` — `engineering, security-store, performance, states-lists, database, chaos, testing-qa`
- `design` — `ui-ux, components, icons, motion, states-lists, a11y-rtl`
- `growth` — `product, marketing, psychology`
- `release` — `security-store, performance, states-lists, database, marketing, chaos, release-binary, testing-qa`
- `parity` — `parity` (Android ↔ iOS)
- `full` *(default)* — All 16 core domains (+ `parity` automatically when both Android & iOS targets exist)

---

## Token Cost & Coverage Matrix (0-Token Terminal CLI vs. AI Agent)

Running `mobile-review-prep` directly in your terminal or CI consumes **0 AI tokens across all 17 modules** (100% local, offline, stdlib-only). The difference across modules is how much of the audit is already completed deterministically at 0 tokens versus what benefits from an AI agent (code reasoning or visual screenshot review):

### Tier 1 — Static-Heavy (High Coverage at **0 Tokens** in Terminal; AI Optional for Deep Refactoring)
| Module | 0-Token Terminal CLI Coverage | AI Agent Value-Add (Low Tokens) |
| --- | --- | --- |
| **`release-binary`** | `.pro` & `.pbxproj` / `.xcconfig` scans: R8 minify/shrink off, blanket `-keep`, `-dontobfuscate`, obsolete `retrofit2.*` rules, missing `SourceFile,LineNumberTable`, iOS `COPY_PHASE_STRIP=YES`, missing `dwarf-with-dsym`, missing Release strip/`-O` flags, Release `aps-environment=development`, AdMob test IDs | Per-module `consumer-rules.pro` tightening & archive/dSYM verification walkthrough |
| **`testing-qa`** | Test pyramid inventory (unit/`androidHostTest`/arch/migration/snapshot tests), `@Ignore`/`@Disabled`/`XCTSkip` flags, missing migration tests when migrations exist, `RISK_REGISTER.md` & `CRASH_SCENARIOS.md` discovery | Test quality, anti-weakening diff audit & real-device Release QA playbook |
| **`database`** | Full table & migration inventory, `exportSchema=false`, unindexed foreign keys, `Float`/`Double`/`REAL` money columns, `ALTER TABLE ADD COLUMN NOT NULL` without `DEFAULT`, `allowMainThreadQueries`, `fallbackToDestructiveMigration`, media BLOBs, KMP Android↔iOS Room migration lockstep drift, SwiftData `VersionedSchema`, SQLDelight `verifyMigrations` | SQL migration edge-case logic, pre-store `v1` reset FTS5/PRAGMA safety & encryption design |
| **`parity`** | Automated Android ↔ iOS diff for analytics naming drift, missing localization keys, deep-link mismatches, permissions & feature flags (KMP & Skip aware) | Side-by-side visual parity review of paired Android & iOS screenshots |
| **`security-store`** | Cleartext traffic, ATS exceptions, `debuggable`, `exported` without permission, hardcoded secrets, `UserDefaults`/`SharedPreferences` secrets, `PrivacyInfo.xcprivacy`, `FLAG_SECURE`, Sign in with Apple, Restore Purchases, Account Deletion, `targetSdk` | Full threat modeling, Biometric `CryptoObject` verification & WebView origin auditing |
| **`engineering`** | `GlobalScope`, `runBlocking`, `!!`, swallowed `CancellationException`, KMP `commonMain` purity, `expect`/`actual`, Swift-Android unguarded iOS imports, `DispatchSemaphore.wait`, `@ObservedObject` init traps | Deep concurrency race conditions, architecture boundaries & test quality |
| **`states-lists`** | Exhaustive 8-flag per-screen & bottom-sheet matrix (`L/S/E/R/O/F/T/P`), `LazyColumn` missing `key`/`contentType`, `Paging 3` `LoadState` gaps, `AsyncImage`/`KFImage` placeholder/error checks | Deep Compose model stability, caching & 120Hz scroll architecture |
| **`motion`** | Skiko iOS `rememberInfiniteTransition` leaks, `Modifier.offset`/`.alpha`/`.scale` recomposition traps, uncached shimmer `Brush.linearGradient`, RTL physical `SlideDirection.Left/Right`, Reduce Motion, Predictive Back, SwiftUI `.animation` without `value:`, `.repeatForever` leaks, list `.blur`/`.shadow` | Tailored 3-tier **Motion Roadmap (Fix · Improve · Add)** matching product identity |

### Tier 2 — Hybrid (Technical Rules at **0 Tokens** + Visual/Semantic Audit with AI Agent)
| Module | 0-Token Terminal CLI Coverage | AI Agent Value-Add (Medium Tokens) |
| --- | --- | --- |
| **`icons`** | Directional icons missing `AutoMirrored`/RTL mirror, missing `contentDescription`/`accessibilityLabel`, raster `.png` icon assets | Deciding which screen parameters need/should drop icons & visual stroke consistency |
| **`a11y-rtl`** | Physical `Left`/`Right` layout, hardcoded UI strings, fixed `height` text clipping, missing Persian digit normalization | Visual contrast ratios, Persian/Arabic BiDi inspection & TalkBack/VoiceOver focus order |
| **`components`** | Undersized clickable touch targets (`<48dp` / `<44pt`) & screen state gaps | Right component choice (Bottom Sheet vs Dialog vs Tab vs FAB) & Thumb Zone placement |
| **`ui-ux`** | Raw hex `Color(0x...)`, missing `KeyboardOptions`/`keyboardType`, CMP FAB idiom leak on iOS | Visual hierarchy, real Dark Mode depth, Material 3 vs HIG fidelity & Nielsen heuristics |
| **`marketing`** | Analytics event extraction, PII leak detection, Compose-body duplicate event fires, native Review API & Fastlane metadata checks | End-to-end funnel completeness, UX microcopy tone & ASO positioning |
| **`performance`** | Unkeyed `LazyColumn`/`ForEach` & SwiftUI `DateFormatter` inside `body` | Startup hot-path profiling, memory/leak traces & network caching strategy |
| **`chaos`** | Missing HTTP client timeouts | Offline-first architecture, Captive Portal recovery, Process Death & interruption flows |

### Tier 3 — AI / Visual-Heavy (Requires Product & Psychological Reasoning — Uses AI Tokens)
*(In standalone terminal runs without an AI agent, these modules intentionally stay `N/A` in `staticScore` rather than fabricating scores.)*
- **`product`:** User journey friction, Onboarding/Time-to-Value, payment gateway interruption handling, Paywall timing & dead-end discovery.
- **`psychology`:** UX laws (Hick, Fitts, Jakob, Miller, Gestalt, Goal-Gradient, Peak-End), cognitive load, trust signals & **anti-dark-pattern** auditing on UI copy and screenshots.

> **Token-Saving Workflow:** Run `mobile-review-prep` in your terminal/CI first (**0 tokens**), fix Tier 1 & Tier 2 static findings immediately, then invoke the `mobile-app-review` skill surgically with `--focus <1–2 modules>` (e.g., `--focus icons,psychology`) so the agent loads only those specific `references/*.md` files. Reserve `--mode full` + screenshots for major pre-release audits.

---

## Installation & Verification

### Prerequisites: Required vs. Optional Tools

**Required (Zero Extra Installs):**
- **macOS or Linux (`sh`)** and **Python `3.9+`** (standard library only).
- **Nothing else is required!** All 15 `--focus` modules, `--checklist`, `--baseline`, `--score`, `--fail-on`, and Android↔iOS `parity` work 100% offline with zero third-party installs.

**Optional Open-Source Enhancers (Only if you want `--run-tools` or `--auto-reports`):**
You do **not** need to install all 11 tools reported by `--doctor` — install only the bundle matching your stack:

| Bundle | Tools | Who Needs It | macOS (Homebrew) Install |
| --- | --- | --- | --- |
| **Security & Secrets** *(highest ROI)* | `gitleaks`, `trivy`, `semgrep` | Everyone (Android, iOS, KMP, Swift-Android) | `brew install gitleaks trivy semgrep` |
| **Kotlin / Android / KMP** | `detekt`, `adb` | Android & KMP projects | `brew install detekt && brew install --cask android-platform-tools` |
| **Swift / iOS / Swift-Android** | `swiftlint`, `xcrun` *(via Xcode)*, `periphery` *(optional dead-code)* | iOS & Swift-Android projects | `brew install swiftlint` *(optional: `brew install peripheryapp/periphery/periphery`)* |
| **E2E, Chaos & Store Release** *(optional)* | `maestro`, `mitmproxy`, `fastlane` | Teams running UI E2E flows, network chaos, or Fastlane store checks | `brew install mitmproxy fastlane` · Maestro: `curl -Ls https://get.maestro.mobile.dev \| bash` |

> **Linux (Ubuntu/Debian) note:** Install `semgrep` via `pipx install semgrep`, `trivy`/`gitleaks`/`detekt` from their official GitHub Releases (or `apt` repos), `adb` via `sudo apt install adb`, and `maestro` via the official script above. Run `mobile-review-prep --dir /path/to/your-real-app --doctor` at any time to see exactly which optional tools are detected for your project's stack.

### Option 1 — Local Clone (Offline)

```sh
# 1) Plain terminal CLI + offline checklists ONLY (no AI agent files installed)
sh tools/mobile-app-review/install.sh cli
# Or via root installer:
./install.sh --only mobile-app-review --clients cli

# 2) Individual AI clients (+ standalone CLI)
sh tools/mobile-app-review/install.sh agy      # -> ~/.gemini/config/skills/mobile-app-review/
sh tools/mobile-app-review/install.sh claude   # -> ~/.claude/skills/mobile-app-review/ (/mobile-app-review)
sh tools/mobile-app-review/install.sh cursor   # -> ~/.cursor/skills/mobile-app-review/
sh tools/mobile-app-review/install.sh codex    # -> ~/.agents/skills/mobile-app-review/

# 3) All 4 AI clients (Antigravity, Cursor, Codex, Claude Code) + standalone CLI
sh tools/mobile-app-review/install.sh --force all
# Or via unified toolkit installer:
./install.sh --only mobile-app-review --clients all --force
```

### Option 2 — Online One-Liner (No Clone Required)

```sh
# Standalone terminal CLI only
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/mobile-app-review/install.sh \
  | sh -s -- cli

# All 4 AI clients + standalone CLI (optionally pin a release tag with --ref mobile-app-review/v1.1.0)
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/mobile-app-review/install.sh \
  | sh -s -- all
```

### Environment Overrides & Verification
- `MOBILE_REVIEW_BIN_DIR` — CLI symlink target dir (default: `~/.local/bin`)
- `MOBILE_REVIEW_SHARE_DIR` — Offline CLI bundle & checklists dir (default: `~/.local/share/mobile-app-review`)
- `CLAUDE_CONFIG_DIR` — Claude Code root dir (default: `~/.claude`)

Ensure `~/.local/bin` is on your `PATH`, then verify in any terminal:
```sh
command -v mobile-review-prep
mobile-review-prep --version
sh tools/mobile-app-review/examples/score-demo.sh
```

### Clean Uninstall / Rollback
```sh
rm -rf ~/.local/bin/mobile-review-prep ~/.local/share/mobile-app-review \
  ~/.gemini/config/skills/mobile-app-review ~/.cursor/skills/mobile-app-review \
  ~/.agents/skills/mobile-app-review "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/mobile-app-review"
```

---

## Standalone Terminal & CI Usage (Zero AI Agent)

```sh
# Full 360° static audit (auto-detects Kotlin, Swift, KMP/CMP, or Swift-Android)
mobile-review-prep --dir /path/to/mobile-app

# Call ONE specific domain surgically (or combine any subset)
mobile-review-prep --dir /path/to/app --focus icons
mobile-review-prep --dir /path/to/app --focus states-lists
mobile-review-prep --dir /path/to/app --focus motion
mobile-review-prep --dir /path/to/app --focus database
mobile-review-prep --dir /path/to/app --focus components,icons,a11y-rtl

# Dual-repo Android <-> iOS Parity Check
mobile-review-prep --android /path/to/android-app --ios /path/to/ios-app --mode parity

# Export Markdown report, save JSON baseline, track score deltas & gate CI pipelines
mobile-review-prep --dir . --format markdown > mobile-audit.md
mobile-review-prep --dir . --json > baseline.json
mobile-review-prep --dir . --baseline baseline.json --fail-on p0

# Auto-discover standard OSS reports (Detekt/SwiftLint/Semgrep/Lint/JUnit/ComposeMetrics/Gitleaks/Trivy/MobSF/Snapshots)
mobile-review-prep --dir . --auto-reports

# Check which local OSS tools are installed for this project's topology + copy-paste recipes
mobile-review-prep --dir . --doctor

# Opt-in: safely run installed allowlisted OSS analyzers (shell=False, 120s timeout, fail-open)
mobile-review-prep --dir . --run-tools
mobile-review-prep --dir . --run-tools semgrep,gitleaks,swiftlint --fail-on p0

# Explicit report flags + Compose Compiler Metrics + screenshots
mobile-review-prep --dir . --screenshots ./screenshots --sarif detekt.sarif --lint-xml lint-results.xml --junit tests.xml --compose-metrics build/compose_metrics --gitleaks gitleaks.json --trivy trivy.json --mobsf mobsf.json

# Ready-to-use CI / local OSS pipeline script
sh tools/mobile-app-review/examples/oss-pipeline.sh /path/to/app

# Print any offline checklist directly in your terminal
mobile-review-prep --checklist motion
mobile-review-prep --checklist database,states-lists
```

---

## Complete CLI Switches Reference

| Switch | Description |
| --- | --- |
| `-V`, `--version` | Print version (`mobile-review-prep 1.2.1`) |
| `--dir DIR` | Project root (single-platform, KMP/CMP, Swift-Android/Skip, or monorepo; default `.`) |
| `--android DIR` / `--ios DIR` | Separate Android & iOS roots for dual-repo auditing & `parity` |
| `--paths PATHS...` | Restrict audit to specific screens, features, or files |
| `--mode PRESET` | `quick`, `tech`, `design`, `growth`, `release`, `parity`, `full` *(default)* |
| `--focus LIST` | Comma-separated module IDs (1 to 15) overriding `--mode`, or `all` |
| `--config PATH` / `--no-config` | Load custom `.mobile-review.json` or ignore project profile |
| `--screenshots DIR` | Repeatable directory of screenshots/snapshots for L2 visual indexing & Android/iOS pairing |
| `--sarif FILE` / `--lint-xml FILE` / `--junit FILE` | Repeatable optional L3 report ingestion (Detekt, SwiftLint, Semgrep, Android Lint, Gradle/Maestro/XCUITest) |
| `--compose-metrics PATH` | Repeatable Compose Compiler Metrics file or directory (`*-classes.txt`, `*-composables.txt`) for unstable/non-skippable detection |
| `--gitleaks FILE` / `--trivy FILE` / `--mobsf FILE` | Repeatable optional JSON security/CVE/MobSF report ingestion (secrets stay redacted; 20MB cap) |
| `--auto-reports` | Auto-discover all standard OSS reports & snapshot directories under the repo (fail-open, symlink-safe) |
| `--doctor` | Render an OSS Tool Health Card for the detected topology with install & run recipes (`--json` supported) |
| `--run-tools [LIST]` | Opt-in, strict-allowlist (`semgrep,gitleaks,trivy,swiftlint,detekt,periphery`), `shell=False` local runner feeding directly into the report |
| `--baseline FILE` | Compare against a previous `--json` output (prints score delta, resolved & new findings) |
| `--checklist MODULE` | Print bundled offline Markdown checklist(s) directly in terminal (`icons`, `motion,database`, or `all`) |
| `--score JSON` | Compute deterministic A–F Grade + 4-Team Scorecard (supports `null`/`"N/A"`, `--blockers`, `--majors`, `--minors`, `--block-release`) |
| `--format FMT` / `--json` | `terminal` *(default)*, `markdown`, or `json` |
| `--fail-on LVL` | CI gate exiting with code `2` when findings meet `p0`, `p1`, or `p2` *(default `none`)* |
| `--color` / `--no-color` | Force or disable ANSI colors (also respects `NO_COLOR`) |

---

## Optional Project Profile (`.mobile-review.json` & `.mobile-review.md`)

Drop [`.mobile-review.json`](examples/mobile-review.example.json) and/or [`.mobile-review.md`](examples/mobile-review.example.md) in your repository root to tailor checks by `domain` (`fintech`, `edtech`, `ecommerce`, `social`, `health`, `general`), `rtlSupport`, `persianDigits`, `hasIap`, `hasAuth`, custom `analyticsWrappers`, `ignorePaths`, and `ignoreRules`.

---

## Using `mobile-app-review` in Chat (Antigravity · Claude Code · Cursor · Codex)

The skill automatically matches your prompt language (Persian, English, etc.) while keeping code identifiers and paths in English. In **Claude Code CLI**, invoke it directly with `/mobile-app-review`.

### Ready-to-Use Prompt Recipes
- **Full 360° App Review:**
  > Use `mobile-app-review` (`full`) on this repo and produce a 4-team executive scorecard plus prioritized P0–P3 findings.
- **Exhaustive Screen/Sheet States, Shimmers & Paging Audit:**
  > Use `mobile-app-review` with `--focus states-lists` to audit every screen and bottom sheet for Loading, Shimmer, Empty, Error, Offline, Pull-to-Refresh, Retry, LazyColumn keys/contentType, and 120Hz iOS smoothness.
- **Animations, Jank, Skiko iOS Battery & Motion Roadmap:**
  > Use `mobile-app-review` with `--focus motion` to audit Composition/Layout/Draw phases, Skiko iOS `InfiniteTransition` leaks, Persian RTL transitions, Reduce Motion, Predictive Back, and produce a Fix / Improve / Add motion roadmap.
- **Database Tables & Migrations Audit:**
  > Use `mobile-app-review` with `--focus database` to audit all Room/SQLDelight/CoreData/SwiftData tables, foreign-key indices, column types, and migration safety.
- **UI/UX Components, Iconography & Visual Screenshot Review:**
  > Use `mobile-app-review` with `--focus ui-ux,components,icons,psychology` on this repo and `--screenshots ./screenshots` to review Thumb Zone placement, icon parameters, Material 3 vs HIG fidelity, and dark patterns.
- **Pre-Release Store Rejection Check (App Store & Google Play):**
  > Use `mobile-app-review` (`release`) to audit App Store & Google Play rejection risks, privacy manifests, IAP Restore Purchases, and Account Deletion.
- **Cross-Platform Parity Audit (Android ↔ iOS):**
  > Use `mobile-app-review` (`parity`) across `./android` and `./ios` to find analytics naming drift, deep-link mismatches, and localization divergence.
