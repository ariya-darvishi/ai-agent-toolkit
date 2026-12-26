# 12 · Cross-Platform Parity Audit (Android ↔ iOS)

Load for `--focus parity` (or `parity` / `full` when both Android & iOS targets exist). Supports **Dual-Native** (`--android` + `--ios`), **KMP / Compose Multiplatform**, and **Swift-on-Android (Skip / Swift Android SDK)**.

## 1. Topology-Aware Parity Rule (Zero False Positives)
- **KMP / CMP:** Recognize logic/analytics/flags/strings inside `commonMain` as inherently shared. Focus parity checks on `androidMain` vs `iosMain`/`iosApp` wrappers (manifests, deep links, permissions, push, billing, platform UI adaptations).
- **Swift-on-Android (Skip / Swift Android SDK):** Recognize shared Swift code as single-source, while strictly comparing Android target config (`AndroidManifest.xml`, Gradle, `#if os(Android)` / `#if SKIP` branches) against iOS target config (`Info.plist`, `PrivacyInfo.xcprivacy`, entitlements).
- **Dual-Native:** Compare full Android and iOS repositories across all 6 parity dimensions below.

## 2. Six Mandatory Parity Dimensions
1. **Analytics & Event Schema Parity (P1 on drift):**
   - Event names, casing (`purchase_completed` vs `purchaseCompleted`), and parameter keys MUST match identically so funnel/cohort charts don't silently split.
   - Flag core conversion/activation events firing on only one platform.
2. **Deep Links, Universal Links & App Links Parity (P1):**
   - Every marketing, referral, and push notification URL scheme/host/path in `AndroidManifest.xml` must map to an equivalent route in `Info.plist` (`CFBundleURLSchemes`) + `*.entitlements` (`applinks:`), and vice versa.
3. **Localization & Copy Parity (P2):**
   - Compare `strings.xml` against `.strings` / `.xcstrings`: flag missing keys, incomplete Persian/RTL locale coverage (`values-fa` vs `fa.lproj`), and mismatched format placeholders (`%1$s` vs `%@`, `%d`).
4. **Permissions & Privacy Parity (P2):**
   - Compare canonical permissions (Camera, Location, Mic, Photos, Contacts, Notifications, Biometrics) across `AndroidManifest.xml` and `Info.plist` — investigate any unexplained platform-only permission.
5. **Feature Flags & Remote Config Parity (P2):**
   - Verify identical Remote Config / Feature Flag key names and safe offline fallback defaults on both platforms.
6. **UX Flow Parity vs Native Fidelity (L2 Visual — Paired Screenshots):**
   - **Must stay aligned:** Core feature availability, pricing/paywall transparency, funnel step count, copy tone, and cognitive load.
   - **Must stay native (NOT carbon-copied!):** Navigation back gesture, Tab Bar vs Material Nav Bar, ActionSheet vs BottomSheet/Dialog, Pickers, Haptics, `48dp` vs `44pt` touch ergonomics, and Material Symbols vs SF Symbols.
