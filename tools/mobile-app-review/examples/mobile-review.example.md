# Mobile App Review Rules (Example `.mobile-review.md`)

- **App Domain:** Subscription learning & fintech wallet (RTL Persian + English).
- **Architecture:** KMP shared domain/data (`commonMain`) + Jetpack Compose (`androidMain`) + SwiftUI (`iosApp`).
- **Design System:**
  - All CTAs must use `AppPrimaryButton` / `AppSecondaryButton`; avoid raw `Color(0x...)`.
  - Directional icons must use `Icons.AutoMirrored.*` (Android) or `.backward`/`.forward` SF Symbols (iOS).
- **Analytics Contract:** All event names MUST use `snake_case` identically on Android and iOS.
- **Blocking Release Rules:** Missing `PrivacyInfo.xcprivacy`, missing Account Deletion, missing Restore Purchases, or Persian digits breaking OTP validation are release blockers (`P1`).
