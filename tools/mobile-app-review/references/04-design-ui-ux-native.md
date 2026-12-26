# 04 · Design System, UI/UX Craft & Native Platform Idioms (Material 3 vs HIG)

Load for `--focus ui-ux` (or `design` / `full`). Use for both L1 code checks (Compose/XML/SwiftUI/UIKit) and L2 visual screenshot reviews.

## 1. Visual Hierarchy, Grid & Design System Discipline
- **Spacing & grid rhythm:** Enforce a consistent `4pt/8pt` spacing scale and uniform screen margins (`16dp/pt` or `20dp/pt`); check optical alignment on asymmetric icons and buttons.
- **Safe Areas & Edge-to-Edge:** Content, headers, FABs, and sticky bottom CTAs must respect Status Bar, Notch, Dynamic Island, Home Indicator, Android gesture nav bar (`windowInsetsPadding`/`safeAreaInset`), and rounded display corners.
- **Typography:** Limit to 2–3 clear hierarchy tiers per viewport; readable line-height (`1.4x–1.5x` Latin; `1.5x–1.7x` Persian/Arabic to avoid diacritic/dot collisions); never truncate primary CTAs, prices, or critical labels with ugly `...`.
- **Color & Dark Mode:** Use semantic tokens (`surface`, `onSurface`, `primary`, `error`) — NEVER raw `Color(0x...)` / `UIColor(red:)` scattered in feature views. Dark Mode must use proper surface elevation & contrast (not naive color inversion or harsh unreadability).
- **Media hygiene:** Prevent aspect-ratio distortion, pixelation, layout shift on load (reserve bounds + BlurHash/placeholder), and missing fallback avatars/thumbnails.

## 2. Native Platform Idioms (Android Material 3 vs iOS HIG)
Especially critical in **KMP / Compose Multiplatform** and **Swift-Android (Skip)** — never blindly force one OS's conventions onto the other!

| Aspect | Android (Material 3) | iOS (Apple HIG) | Flag When Violated |
| --- | --- | --- | --- |
| **Back Navigation** | System Back + Predictive Back + Top Up arrow | Leading-edge Swipe-Back + Top Back button (with chevron) | Disabling iOS edge-swipe back or putting iOS-style `< Back` text inside Android |
| **Primary Navigation** | Navigation Bar (3–5 tabs, pill indicator) | Tab Bar (3–5 tabs, translucent/safe-area aware) | >5 tabs, horizontal scrolling bottom tabs, or Hamburger Drawer in iOS |
| **Primary Creation CTA** | FAB (bottom-end) is idiomatic | `+` in Nav Bar or Bottom Toolbar (FAB feels foreign unless brand-justified) | Unadapted FAB in CMP on iOS, or FAB overlapping last list item |
| **Alerts & Sheets** | Material `AlertDialog` / `ModalBottomSheet` | `UIAlertController` / `ActionSheet` / Sheet detents | Swapped destructive/cancel button habits or non-native clunky dialogs |
| **Pickers** | Material Date/Time Picker | Native Compact/Inline/Wheel Picker | Slow custom pickers duplicating OS behavior poorly |
| **Feedback & Physics** | Ripple + subtle Haptic + Overscroll Stretch | Highlight/Scale + `UIImpactFeedbackGenerator` + Rubber-band Bounce | Dead/silent taps with zero visual or haptic response |
| **Min Touch Target** | `48×48dp` | `44×44pt` (`48dp` if shared Swift-Android!) | Interactive targets `<44pt`/`<48dp` or `<8dp` gap between adjacent buttons |

## 3. Keyboard, Forms & Interaction Ergonomics
- **Right keyboard & autofill:** Match `KeyboardType` / `keyboardType` (`email`, `phone`, `number`, `decimal`), set `imeAction` (`Next`, `Done`, `Search`), enable password/credit-card autofill and **OTP SMS Auto-Fill** (`OneTimeCode` / SMS Retriever).
- **Zero keyboard occlusion:** Active input and primary submit CTA must stay visible above the soft keyboard (`imePadding` / `KeyboardAvoiding`).
- **Polite validation ("Reward Early, Punish Late"):** Show field errors on blur or submit — NOT on the first typed character — and clear errors in real time as soon as the user fixes them. NEVER wipe user-entered form data on validation/network error.
- **Gesture safety:** Horizontal carousels/swipers must not fight iOS edge-swipe-back or Android Predictive Back.
- **Perceived performance:** Respond visually in `<100ms`; use Optimistic UI for low-risk toggles (like/bookmark) with clean rollback on failure.

## 4. Nielsen's 10 Usability Heuristics (Mobile Check)
Verify: (1) Visibility of system status, (2) Real-world language, (3) Undo & safe exit, (4) Cross-screen consistency, (5) Error prevention before error messages, (6) Recognition over recall, (7) Shortcuts without hiding core actions, (8) Minimalism (signal-to-noise), (9) Actionable error recovery, (10) Contextual help where complex.
