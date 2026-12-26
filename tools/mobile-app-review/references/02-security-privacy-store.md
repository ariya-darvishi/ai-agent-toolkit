# 02 · Security, Privacy & App Store / Google Play Compliance

Load for `--focus security-store` (or `tech` / `release` / `quick` / `full`). Enforce OWASP MASVS + platform privacy + store rejection guards strictly for detected `targetPlatforms`.

## 1. Secure Storage & Data Leakage (OWASP MASVS-STORAGE)
- **No plaintext secrets (P0):** Tokens, session keys, PINs, passwords, and PII MUST NEVER live in plain `SharedPreferences`, `UserDefaults`, unencrypted SQLite, local logs (`Log.d`, `print`, `NSLog`), or hardcoded constants.
  - **Android:** Use Android Keystore / AES-GCM encryption (`EncryptedSharedPreferences` or Jetpack Security / Tink).
  - **iOS:** Use Keychain with strict accessibility (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly` or stricter) and wipe stale Keychain items on fresh install if needed.
- **Secure Logout:** Logout MUST revoke server token/push token and wipe local tokens, DB caches, HTTP/image caches, and in-memory state.
- **Screen capture, clipboard & backup:**
  - For `fintech` / `health` / sensitive screens: enforce `FLAG_SECURE` (Android) and App Switcher privacy blur overlay (iOS); avoid copying OTPs/secrets to global pasteboard without expiration (`localOnly` / `expirationDate`).
  - Android `allowBackup="true"` without restrictive `dataExtractionRules` leaks app data (P1/P2).

## 2. Network, Auth & Platform Hardening (MASVS-NETWORK / AUTH / PLATFORM)
- **Transport security (P0):** Reject `android:usesCleartextTraffic="true"` and iOS `NSAllowsArbitraryLoads = true`. Disable trusting all certificates (`TrustAllCerts`, bypassed `URLSessionDelegate`).
- **Certificate Pinning (domain-dependent):** For `fintech`/high-risk apps, require TLS pinning WITH a backup pin / rotation strategy so cert expiry does not brick the app.
- **WebView safety:** Restrict `file://` access, disable unsafe JS interfaces on untrusted origins, enforce explicit URL allowlist before injecting tokens or bridges.
- **Biometrics & Auth:** Bind FaceID/Fingerprint to Keystore `CryptoObject` / Keychain Access Control (NOT a boolean success callback bypassable via Frida). Synchronize concurrent `401` token refreshes (single-flight lock/mutex).
- **Android Manifest & Binary Hardening:** Flag `android:debuggable="true"` (P0), `android:exported="true"` without `android:permission` on non-launcher components (P1), unvalidated deep-link/Intent extras, `FileProvider` path traversal, and disabled R8/ProGuard (`isMinifyEnabled = false`) in release builds.

## 3. Privacy & Permissions (GDPR / ATT / Data Safety)
- **Least privilege & Just-in-Time:** Request permissions only when the user triggers the feature (with a clear pre-prompt explaining value), never on first launch. Use Android Photo Picker instead of broad `READ_MEDIA_IMAGES`.
- **iOS Privacy Manifest (P1):** Verify `PrivacyInfo.xcprivacy` exists and accurately declares Required Reason APIs (`UserDefaults`, file timestamps, disk space, boot time) + tracking domains. Verify `AppTrackingTransparency` (ATT) before IDFA/cross-app tracking. Verify every `NS*UsageDescription` is specific and truthful.
- **Android Data Safety & OS rules:** Ensure declared SDK tracking matches Google Play Data Safety form; verify Android 14+ Foreground Service Types and Scoped Storage compliance.
- **Zero PII in telemetry (P0):** Crashlytics/Sentry/Analytics must strip emails, phones, tokens, national IDs, and message bodies.

## 4. App Store & Google Play Rejection Prevention Checklist
- **Account Deletion (P1 — App Store 5.1.1(v) & Google Play):** If users can create accounts, an in-app Account Deletion flow (not just "email support") is mandatory.
- **Sign in with Apple (P1 — App Store 4.8):** On iOS, if any third-party social login (Google, Facebook, etc.) is offered, Sign in with Apple is mandatory.
- **IAP & Subscriptions (P1 — App Store 3.1.1 / Play Billing):** Digital goods must use StoreKit / Google Play Billing, provide a working **Restore Purchases** action, clearly disclose price, billing cycle, trial end, and cancellation path, and validate receipts server-side.
- **Guest Access & Completeness (App Store 2.1 / 4.2 / 5.1.1):** Allow browsing non-account features before forcing login; zero placeholder copy ("Lorem ipsum", "Coming soon"), zero dead buttons, IPv6-only network compatibility, and demo credentials ready for reviewers.
- **OS & Target SDK Readiness:** Android `targetSdk >= 34/35`, Edge-to-Edge insets, and **16KB native page size** alignment (Android 15+); iOS built with Apple's currently required Xcode SDK.
