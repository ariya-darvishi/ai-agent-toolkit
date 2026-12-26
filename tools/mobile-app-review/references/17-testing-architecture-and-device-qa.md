# 17 · Test Suite Quality, Architecture Guards & Real-Device Release QA Gate

Load for `--focus testing-qa` (or `tech` / `release` / `full`). Audits automated test depth, architecture/contract guardrails, anti-weakening test hygiene, and real-device Release QA discipline (Risk Register + Confirmed Crash/ANR Gate).

## 1. Automated Test Pyramid & KMP / Native Coverage
- **Unit & Domain Tests (`P1`):** Verify pure business logic, ViewModels, state reducers, repositories, and mappers have fast deterministic unit tests (`src/androidHostTest/` or `src/commonTest/` in KMP/Android; `XCTest` / Swift Testing in iOS) with fake/mocked clocks and network clients.
- **Database Migration & Fresh-Install Tests (`P1`):** Every Room / SQLDelight / CoreData / SwiftData schema version MUST have automated upgrade tests (`v(N-1)->vN`, `v1->vN`) AND fresh-install schema integrity tests (`PRAGMA foreign_key_check`, FTS5 virtual tables/triggers, unique constraints).
- **Architecture & Consistency Guards (`P2`):** Verify automated architecture tests (e.g., Konsist, ArchUnit, Detekt custom rules, SwiftLint) enforce:
  - Layer & module boundaries (no cross-feature imports; zero platform imports in `commonMain`)
  - Zero client-side business math (prices, streaks, mastery, scores stay server-authoritative)
  - Localization catalog completeness across all shipped locales (zero missing keys / broken format specifiers)
  - Dual-theme / RTL / Accessibility preview & snapshot coverage (Roborazzi / Paparazzi / Swift SnapshotTesting across Light, Dark, RTL Dark, and large font scale `1.3x`–`2.0x`).

## 2. Anti-Weakening & Flake Discipline
- **Never Weaken Tests (`P1`):** Flag disabled tests (`@Ignore`, `@Disabled`, `XCTSkip`), tautological assertions (`assertTrue(true)`), swallowed exceptions inside tests, or PRs that loosen/delete assertions to hide a regression instead of fixing production code.
- **Deterministic Execution:** Flag `Thread.sleep`, unbounded network calls, wall-clock `System.currentTimeMillis()` dependencies, or shared mutable singleton state across tests.

## 3. Real-Device Release QA Gate (Risk Register & Crash Scenarios)
- **Paper Audit vs. Real-Device Proof (`P1`):** A static code audit or simulator debug run is NOT sufficient for first store launch. Verify the project maintains:
  1. **Living Risk Register (`RISK_REGISTER.md` or equivalent):** Tracks open/watch production risks (`P0`–`P3`) and attaches real-device / Release-binary pass evidence (device model, OS version, build SHA) rather than creating duplicate unmaintained audit docs.
  2. **Confirmed Crash/ANR Log (`CRASH_SCENARIOS.md` or equivalent):** Records **only** reproduced crashes, ANRs, or Release-only runtime failures with exact reproduction steps, de-obfuscated stack trace (`mapping.txt` / `dSYM`), root cause, owning module, and paired regression test. Unreproducible reports stay explicitly marked `deferred` — NEVER ship guesswork fixes.
- **Mandatory Release-Build Journey Matrix:** Before store sign-off, verify core flows on the actual obfuscated Android Release build and stripped iOS Release build:
  - Cold start & Auth (Login, Register, Token Refresh, Logout/Account Switch data wipe)
  - Core CRUD & Offline-first persistence (fresh DB `v1` or upgrade, FTS5 search, sync conflict)
  - Monetization & Ads (Store catalog, Play Billing / StoreKit 2 sandbox + Restore, Rewarded Ad)
  - Hardware & Media (Audio playback/recording/STT/Opus, permissions, notifications, deep links)
  - Chaos & Lifecycle (Airplane mode handoff, captive portal/5xx recovery, Android Process Death via `Don't keep activities`, rotation/split-screen).
- **Zero Open P0/P1 Release Gate:** Every confirmed `P0`/`P1` crash or ANR MUST be fixed in its owning module, covered by at least one unit or UI/Maestro regression test, and re-verified on a fresh Release binary before store submission.
