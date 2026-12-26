# `mobile-app-review` & `mobile-review-prep`

A zero-dependency, offline **360° Mobile App Review CLI & Agent Skill** built for **all 4 native/cross-platform mobile topologies**:

1. **Kotlin Android** (`Jetpack Compose`, `Android Views XML`, `Gradle`, `AndroidManifest.xml`)
2. **Swift iOS** (`SwiftUI`, `UIKit`, `Xcode`, `Info.plist`, `PrivacyInfo.xcprivacy`)
3. **Kotlin Multiplatform / Compose Multiplatform (KMP / CMP)** (`commonMain` + `androidMain` + `iosMain`/`iosApp`)
4. **Swift on Android** (`Skip` / `SkipUI` / `SkipFuse`, `Swift Android SDK`, `#if os(Android)` / `#if SKIP`)

Works **standalone in any plain terminal or CI/CD pipeline (no AI agent required)** AND as a Progressive-Disclosure Agent Skill across **Antigravity (App & `agy` CLI)**, **Claude Code (`claude`)**, **Cursor**, and **Codex CLI**.

---

## Install

### Standalone Terminal CLI Only (No AI Agent Required)
```sh
sh tools/mobile-app-review/install.sh cli
```

### AI Agent Clients + Terminal CLI
```sh
# All 4 clients (Antigravity, Cursor, Codex, Claude Code) + standalone CLI
sh tools/mobile-app-review/install.sh all

# Or via the unified toolkit installer
./install.sh --only mobile-app-review --clients all --force

# Online one-liner (no clone required)
curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/mobile-app-review/install.sh \
  | sh -s -- all
```

Verify in any terminal:
```sh
mobile-review-prep --version
```

---

## 15 Modular Domains (`--focus`) — Call Any Single Domain or Combine Freely

| `#` | Focus ID (`--focus`) | Reference Checklist | Covers |
| :---: | --- | --- | --- |
| 1 | `engineering` | [`references/01-engineering-architecture.md`](references/01-engineering-architecture.md) | Architecture, Concurrency, Compose/SwiftUI, KMP `commonMain`/`expect-actual`, Swift-Android guards, tests |
| 2 | `security-store` | [`references/02-security-privacy-store.md`](references/02-security-privacy-store.md) | OWASP MASVS, Keychain/Keystore, `PrivacyInfo.xcprivacy`, App Store & Google Play rejection guards |
| 3 | `performance` | [`references/03-performance-stability.md`](references/03-performance-stability.md) | Startup TTID/TTFD, 60/120fps Jank, memory/leaks, battery, network efficiency, disk budget, release controls |
| 4 | `ui-ux` | [`references/04-design-ui-ux-native.md`](references/04-design-ui-ux-native.md) | Design systems, Dark Mode, Material 3 vs HIG native idioms, keyboard/form ergonomics, Nielsen heuristics |
| 5 | `components` | [`references/05-components-placement.md`](references/05-components-placement.md) | Thumb Zone map, component selection & placement matrix, Screen State (`Loading`/`Empty`/`Error`) inventory |
| 6 | `icons` | [`references/06-iconography.md`](references/06-iconography.md) | Parameter-to-icon decision matrix, Icon+Label, SF/Material Symbols, vector assets, RTL mirroring, a11y icons |
| 7 | `product` | [`references/07-product-monetization.md`](references/07-product-monetization.md) | User journeys, Onboarding/TTV, Paywall, StoreKit/Play Billing, notifications, support, business edge cases |
| 8 | `marketing` | [`references/08-marketing-growth-analytics.md`](references/08-marketing-growth-analytics.md) | Analytics QA, event schema, attribution/deep links, ASO, In-App Review, A/B testing, microcopy |
| 9 | `psychology` | [`references/09-psychology-ethics.md`](references/09-psychology-ethics.md) | Hick/Fitts/Jakob/Miller/Gestalt, Goal-Gradient, Peak-End, trust signals, anti-dark-pattern audit |
| 10 | `a11y-rtl` | [`references/10-accessibility-rtl-l10n.md`](references/10-accessibility-rtl-l10n.md) | WCAG contrast, TalkBack/VoiceOver, Dynamic Type 200%, RTL layout, BiDi, Persian digits & Jalali |
| 11 | `chaos` | [`references/11-realworld-device-chaos.md`](references/11-realworld-device-chaos.md) | Compact/Foldable/Low-RAM matrix, 2G/Captive Portal/offline, Process Death, permission revocation |
| 12 | `states-lists` | [`references/13-states-shimmers-lists-paging.md`](references/13-states-shimmers-lists-paging.md) | Exhaustive Screen & Sheet state matrix (Load/Shimmer/Empty/Error/Offline/PTR/Retry), LazyColumn/Paging, 120Hz iOS |
| 13 | `motion` | [`references/14-animations-jank-motion.md`](references/14-animations-jank-motion.md) | Shimmer engine, Composition/Layout/Draw phases, Skiko iOS `InfiniteTransition` battery leaks, RTL transitions, Reduce Motion, Predictive Back & Motion Roadmap |
| 14 | `database` | [`references/15-database-tables-migrations.md`](references/15-database-tables-migrations.md) | Local DB tables, PK/FK/indices, money/blob safety, Room/SQLDelight/CoreData/SwiftData migrations & WAL |
| + | `parity` | [`references/12-cross-platform-parity.md`](references/12-cross-platform-parity.md) | Android ↔ iOS parity (analytics, l10n, deep links, permissions, feature flags, UI) — KMP & Skip aware |

### Team Presets (`--mode`)
- `quick` — `engineering, security-store, performance, database, a11y-rtl`
- `tech` — `engineering, security-store, performance, states-lists, database, chaos`
- `design` — `ui-ux, components, icons, motion, states-lists, a11y-rtl`
- `growth` — `product, marketing, psychology`
- `release` — `security-store, performance, states-lists, database, marketing, chaos`
- `parity` — `parity` (Android ↔ iOS)
- `full` *(default)* — All 14 core domains (+ `parity` automatically when both Android & iOS targets exist)

---

## Standalone Terminal Usage (Zero AI Agent)

```sh
# Full 360° static pre-audit in terminal (auto-detects Kotlin, Swift, KMP/CMP, or Swift-Android)
mobile-review-prep --dir /path/to/mobile-app

# Call ONE specific domain surgically
mobile-review-prep --dir /path/to/app --focus icons
mobile-review-prep --dir /path/to/app --focus states-lists
mobile-review-prep --dir /path/to/app --focus motion
mobile-review-prep --dir /path/to/app --focus database
mobile-review-prep --dir /path/to/app --focus components,icons,a11y-rtl

# Dual-repo Android <-> iOS Parity Check
mobile-review-prep --android /path/to/android-app --ios /path/to/ios-app --mode parity

# Export clean Markdown or JSON, track regressions against a previous baseline, or gate CI
mobile-review-prep --dir . --format markdown > mobile-audit.md
mobile-review-prep --dir . --json > baseline.json
mobile-review-prep --dir . --baseline baseline.json --fail-on p0

# Index screenshots + ingest optional SARIF / Android Lint XML / JUnit test reports
mobile-review-prep --dir . --screenshots ./screenshots --sarif detekt.sarif --lint-xml lint-results.xml

# Print any offline domain checklist straight in your terminal
mobile-review-prep --checklist icons
mobile-review-prep --checklist components,psychology

# Deterministic A–F Grade + 4-Team Executive Scorecard
sh tools/mobile-app-review/examples/score-demo.sh
```

---

## Optional Project Profile (`.mobile-review.json` & `.mobile-review.md`)

Drop [`.mobile-review.json`](examples/mobile-review.example.json) (and optional [`.mobile-review.md`](examples/mobile-review.example.md)) in your repo root to tune rules by app domain (`fintech`, `edtech`, `ecommerce`, `social`, `health`, `general`), RTL/Persian digit rules, IAP/Auth flags, custom analytics wrappers, and ignored paths/rules.

---

## Agent Skill Prompts (Antigravity · Claude Code · Cursor · Codex)

- **Full 360° audit:** *"Use `mobile-app-review` (`full`) on this repo and give me a 4-team executive scorecard."*
- **Single-domain surgical audit:** *"Use `mobile-app-review` with `--focus icons,components` on these screenshots and screens."*
- **Pre-release store check:** *"Use `mobile-app-review` (`release`) to audit App Store & Google Play rejection risks."*
- **Cross-platform parity:** *"Use `mobile-app-review` (`parity`) across `./android` and `./ios` to find analytics, deep-link, and copy drift."*
- **Claude Code slash command:** `/mobile-app-review`
