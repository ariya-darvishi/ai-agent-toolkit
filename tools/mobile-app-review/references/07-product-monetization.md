# 07 · Product, User Journeys, Monetization & Retention

Load for `--focus product` (or `growth` / `full`).

## 1. Critical User Journeys & Time-to-Value (TTV)
- **Onboarding friction:** Count taps/screens from first launch to first core value (`Aha! Moment`). Flag forced signup walls before users understand the app (unless strictly account-bound); recommend Guest/Preview mode and Deferred Auth.
- **No dead ends:** Every terminal screen (Empty State, Error State, Completed Flow, Expired Content) must offer a clear next action.
- **Unhappy & interrupted business paths:** Audit cancellation mid-checkout, returning from external bank/payment gateway with ambiguous status (verify server polling/reconciliation, never assume failure = unpaid or success = paid without server confirmation), expired sessions, zero inventory, and multi-device sync conflicts.

## 2. Monetization, Paywall & Billing (`StoreKit 2` / `Play Billing`)
- **Server-side verification (P0/P1):** Entitlements MUST be verified server-side via receipts/webhooks — never unlock paid features solely from client-side boolean flags or editable local prefs.
- **Full subscription lifecycle:** Verify Purchase, Cancel, Auto-Renewal, Free Trial, Intro/Promo Offers, Upgrade/Downgrade (Proration), Grace Period, Account Hold, Billing Retry, Refund revocation, and **Restore Purchases** (`AppStore.sync()` / `queryPurchasesAsync()`).
- **Paywall clarity:** Show Paywall *after* delivering value; clearly state recurring price, period, trial end date, and easy dismissal (`×`). Avoid double-charging on rapid tap (idempotency + disable button while processing).

## 3. Engagement, Notifications & Trust
- **Permission priming:** Ask for Push Notification permission at a contextual high-intent moment (e.g., after first order/lesson) with a pre-prompt explaining value — never on splash screen.
- **Notification hygiene:** Use proper Android **Notification Channels** (separating transactional vs marketing so users don't mute everything), deep-link every notification to the exact relevant screen, and cap marketing frequency.
- **Native engagement hooks & support:** Check Widgets, Live Activities / Dynamic Island (iOS), Shortcuts, and reachable in-app Help/Support that auto-attaches non-sensitive diagnostics (app version, OS, device model).
