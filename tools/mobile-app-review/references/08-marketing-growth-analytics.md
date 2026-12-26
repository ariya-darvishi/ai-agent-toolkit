# 08 · Marketing, Growth, Analytics QA, ASO & Microcopy

Load for `--focus marketing` (or `growth` / `release` / `full`).

## 1. Analytics & Event Tracking QA (High Business Risk)
- **Fire-once accuracy (P1):** Verify screen-view and conversion events fire **exactly once** — flag events fired directly in Compose body (re-fires on recomposition!) or unconditionally in `onAppear`/`viewWillAppear` on back-navigation.
- **Cross-platform schema consistency:** Event names and parameter keys MUST follow one naming convention (e.g., `snake_case`: `purchase_completed`) identically across Android and iOS.
- **Complete funnel coverage:** Verify `app_open` → `onboarding_step` → `sign_up` → `core_activation` → `paywall_viewed` → `checkout_started` → `purchase_completed` (with exact numeric `price`, `currency`, `product_id`).
- **Bounded Funnel Attribution QA (`P1`/`P2`):** Verify paywall, checkout, purchase, rewarded-ad, and loyalty/club redemption events attach a bounded `source` enum (`home`, `limit_sheet`, `profile`, `member_club`, `deep_link`, etc.) stored as **append-only event history** — NEVER a single overwritable `users.last_funnel_source` column and NEVER unbounded free-text/PII strings that explode analytics cardinality. In KMP/modular apps that duplicate `IProductAnalytics` per feature module, verify all interface copies stay signature-synchronized in lockstep.
- **Identity stitching & privacy (P0):** Link anonymous pre-login sessions to `user_id` on login, reset identity on logout, and NEVER log PII (`email`, `phone`, `national_id`, `token`, user messages) in analytics or crash logs.

## 2. Attribution, Deep Linking & Viral Loops
- **Deep Link & Campaign QA:** Verify `App Links` (`assetlinks.json`), `Universal Links` (`apple-app-site-association`), custom schemes, UTM/Adjust/AppsFlyer/Branch parameters in Cold Start, Warm Start, and **Deferred Deep Link** (fresh install) flows.
- **Referral & sharing:** Verify rich link previews (Open Graph tags), frictionless referral code copy/auto-apply, and transparent two-sided reward tracking.

## 3. ASO, In-App Review, Experimentation & Microcopy
- **Store metadata readiness (`fastlane/metadata/`):** Check readable app icon (no tiny text), value-driven first 3 screenshots matching real UI, localized title/subtitle/keywords, and human Release Notes (not generic "Bug fixes").
- **In-App Review prompt:** Use native `SKStoreReviewController` / Google Play In-App Review API ONLY after a positive Peak-End achievement, with strict cooldowns and zero Apple-prohibited review gating.
- **A/B Testing & Remote Config:** Enforce safe offline defaults, zero visual flicker when configs load, accurate `experiment_exposure` logging only when the user actually sees the variant, and cleanup of stale flags.
- **UX Writing & Microcopy:** Consistent tone of voice, action-oriented CTA verbs ("Start 7-Day Free Trial" vs "OK"), and human, solution-oriented error messages (never raw `HTTP 500` or `NullPointerException`).
