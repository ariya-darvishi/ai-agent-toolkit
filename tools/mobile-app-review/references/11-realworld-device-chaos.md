# 11 · Real-World Environment, Device Matrix & Chaos Resilience

Load for `--focus chaos` (or `tech` / `release` / `full`). Audits resilience outside the clean office Wi-Fi & flagship simulator.

## 1. Hardware & Form-Factor Matrix
- **Compact & Large screens:** Verify no clipping, overlap, or unreachable CTAs on compact phones (`360dp` Android / iPhone SE) up to Ultra / Pro Max displays.
- **Foldables, Tablets & Multi-window:** Verify folding/unfolding mid-session, Landscape rotation, Android Split-Screen / Picture-in-Picture, and iPad Split View / Slide Over without losing scroll position, form state, or crashing.
- **OS & Low-End Envelope:** Verify compatibility on `minSdk` / iOS Deployment Target, latest OS beta, and 2–4GB RAM budget Android devices (OOM & Jank).

## 2. Network Chaos & Failure Modes
- **Offline & Degraded Links:** Test Airplane mode, 2G/3G high latency + packet loss, mid-upload/download handoff (Wi-Fi ↔ 5G), and VPN/DNS latency. Verify explicit timeouts (`connect`/`read`/`request`) so requests never hang forever.
- **Captive Portals (P1/P2):** Public Wi-Fi returning HTTP `200` with an HTML login page instead of JSON MUST NOT crash JSON parsers or falsely clear user session/cache!
- **Server Error Storms:** Handle concurrent `401` responses with single-flight token refresh (avoiding logout race), `403`, `429 Rate Limit` (respect `Retry-After`), `500/502/503`, Maintenance Mode banners, and partial/malformed payloads gracefully.

## 3. OS Lifecycle, Interruptions & Resource Starvation
- **Process Death (Android `Don't keep activities`):** Background the app, kill the process, and restore — verify `SavedStateHandle` / `rememberSaveable` restores critical checkout/form/auth flow instead of crashing on empty singletons or resetting user work.
- **Permission Revocation in Background:** Revoke Camera/Location/Photos in OS Settings while the app is open — returning to the app must recover cleanly without crashing.
- **Interruptions & Edge States:** Incoming phone call during recording/payment, SMS/OTP arrival, Low Power / Battery Saver Mode, near-full device storage (**Disk Full** during SQLite/cache write), and manual device **Clock Skew** (wrong local time breaking TOTP/JWT expiry or cache TTLs).
