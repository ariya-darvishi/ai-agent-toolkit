# 10 · Accessibility (WCAG), i18n, RTL & Persian/BiDi Standards

Load for `--focus a11y-rtl` (or `design` / `quick` / `full`).

## 1. Mobile Accessibility (WCAG 2.1/2.2 AA)
- **Color contrast (P1):** Minimum `4.5:1` for normal body text, `3:1` for large text (`>=18pt` / `14pt Bold`) and interactive icons/borders — check BOTH Light and Dark Mode. Never use color alone to convey errors, active states, or statuses.
- **Screen Readers (TalkBack & VoiceOver):**
  - Every interactive button/icon/input has a concise, localized `contentDescription` / `.accessibilityLabel` (without redundant "button" suffix — OS adds role).
  - Decorative images/icons next to text are hidden (`contentDescription = null` / `.accessibilityHidden(true)`).
  - Logical top-to-bottom / directional focus order; group composite cards (`mergeDescendants` / `.accessibilityElement(children: .combine)`) so users don't swipe 6 times per card.
  - Announce dynamic errors/state updates via `liveRegion` / `UIAccessibility.post(notification: .announcement)`.
- **Dynamic Type & Font Scaling (P1):** Verify UI at `150%` and `200%` text size — flag fixed container heights (`height(36.dp)` / `.frame(height: 36)`) wrapping text, overlapping labels, or non-scrollable modals that trap buttons off-screen.
- **Motion & visual sensitivity:** Honor `Reduce Motion` / `Animator Duration Scale` (disable intense parallax/bouncing animations) and test color-blind safety (Deuteranopia / Protanopia / Tritanopia).

## 2. Internationalization (i18n) & RTL Layout Safety
- **Zero hardcoded UI strings:** All user-facing copy lives in `strings.xml` / Compose Resources / `.xcstrings` / `.strings` with proper pluralization (`plurals.xml` / String Catalogs) and `+30%` text-expansion headroom.
- **Logical directionality (P1 in RTL apps):** Always use `Start`/`End` (Android/Compose) and `.leading`/`.trailing`/`.natural` (iOS/SwiftUI) — flag physical `Left`/`Right` padding, alignment, `TextAlign`, or constraints.
- **RTL Icon Mirroring:** Cross-check `references/06-iconography.md` (mirror Back/Forward/Chevron/Send/Reply/Exit; NEVER mirror Clock/Check/Lock/Media/Logos).

## 3. Persian / Arabic & Bidirectional (BiDi) Deep Checks
- **BiDi Isolation (P1):** Inline LTR values inside Persian/Arabic prose — **phone numbers (`+98 912...`), emails, URLs, tracking codes, negative prices (`-50,000`), version numbers (`v2.4.1`)** — MUST use LTR directional isolation (`BidiFormatter` / Unicode LRI/PDI / `.environment(\.layoutDirection, .leftToRight)` on the numeric token) so characters/signs never scramble.
- **Persian/Arabic Digit Normalization (P1):** Automatically normalize user-typed Persian/Arabic digits (`۰-۹`, `٠-٩`) to ASCII `0-9` on OTP, phone, amount, and card inputs before validation or API submission!
- **Typography, Calendar & Locale:** Use Persian-capable fonts with generous line-height (`1.5x–1.7x`), consistent digit rendering across screens, accurate Jalali/Gregorian calendar conversion (including leap years), and proper Timezone/DST handling.
