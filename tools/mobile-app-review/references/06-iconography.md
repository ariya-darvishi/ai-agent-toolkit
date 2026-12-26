# 06 · Iconography & Visual Signifiers Framework

Load for `--focus icons` (or `design` / `full`). Evaluates **which parameters should/should not have icons**, semantic clarity, platform consistency, RTL mirroring, and accessibility.

## 1. Golden Rules of Mobile Iconography
- **Clarity over decoration:** Icons accelerate visual scanning, compress repeated metadata, and ensure color-blind accessibility. If a user cannot guess a standalone icon's meaning in **<5 seconds**, it MUST carry a text label — or be removed.
- **Icon + Label default:** Only ~10 universally recognized icons (Back, Close `×`, Search, Share, More `⋮`/`⋯`, Favorite/Heart, Bookmark, Settings, Filter, Add `+`) are safe icon-only. Domain-specific actions ALWAYS need labels.

## 2. Parameter-to-Icon Decision Matrix (When to Use / Avoid Icons)

| Parameter / UI Element | Icon Needed? | With Text? | Audit Criteria & Examples |
| --- | --- | --- | --- |
| **Bottom Nav / Tab Bar items** | **Mandatory** | **Yes** (1-word label) | Filled icon for active tab, Outlined for inactive tab (clear dual-cue state) |
| **Top App Bar global actions** | **Mandatory** | Usually icon-only | Back, Close, Search, Filter, Sort, Share, Overflow (`⋮`/`⋯`), Notifications |
| **Status, validation & alerts** | **Mandatory (a11y)** | **Yes** (icon + color + text) | `✓` success, `!` warning, `✕` error, `i` info — **NEVER convey status by color alone** |
| **Interactive trailing input icons** | **Mandatory** | Icon + a11y label | Password visibility (`👁`), Clear (`⊗`), Date/picker chevron (`⌄`), Scanner, Mic |
| **High-frequency scannable card metadata** | **Recommended (max 3–4/card)** | Icon + short value | Rating (`★ 4.8`), Duration (`⏱ 12m`), Location/Distance (`📍 2km`), Lock/Premium (`🔒`), Comments/Likes |
| **Settings & profile rows** | **Recommended** | **Yes** (Leading + Title + Chevron) | Distinct category icon + trailing `Chevron` for drill-down + `↗` for external links |
| **Badges & indicators** | **Recommended** | Dot / count / micro-icon | Unread red dot, cart count badge, verified checkmark, downloaded/offline indicator |
| **Form field leading icons** | **Conditional** | With visible label | Helpful on Search, Email, Phone, Password; **avoid** slapping leading icons on every field of a 10-field form (visual clutter) |
| **Primary CTA buttons** | **Conditional** | **Yes** | Useful for Social Login, Share, Download, Add-to-Cart; unnecessary on plain "Continue"/"Save" buttons |
| **Empty / Error / Onboarding states** | **Recommended** | Large icon/illustration + CTA | Softens failure states and anchors context quickly |
| **Abstract concepts lacking universal metaphor** | **Forbidden (P2)** | Text only | e.g., "Pending settlement", "Tax policy", "Terms" — random decorative icons increase cognitive load |
| **Identical icon repeated on every row of a table** | **Forbidden (P2)** | Header only or none | Repetitive visual noise hides real differences between rows |

## 3. Technical, Optical & Platform Standards
- **Single coherent icon family:** Use **SF Symbols** (iOS) / **Material Symbols** (Android), or one unified vector brand set (e.g., Lucide/Phosphor) with consistent stroke weight (`1.5–2px`) and corner radius matching typography. Never mix filled, duotone, thin, and chunky styles in the same bar.
- **Vector & Dark Mode tinting:** Flag raster `.png` icon assets (`ic_*.png`) where `VectorDrawable` / SF Symbols / SVG template assets belong. Icons must tint via semantic color tokens (never hardcoded dark colors invisible in Dark Mode).
- **Visual size vs Touch Target (P1):** Visual icon is typically `20–24dp/pt`, while its clickable hit box MUST be at least `48×48dp` (Android) / `44×44pt` (iOS).
- **RTL Mirroring (P1 for RTL/Persian/Arabic apps!):**
  - **MUST mirror (directional):** Back/Forward arrows (`Icons.AutoMirrored.*` in Compose; `.backward`/`.forward` or `.flipsForRightToLeftLayoutDirection(true)` in iOS), Chevrons, Send, Reply, Undo/Redo, Logout/Exit, List bullets, Sliders/Progress, Chat bubble tails.
  - **MUST NOT mirror (non-directional/universal):** Clock (`🕒`), Checkmark (`✓`), Lock (`🔒`), Magnifying glass, Media playback (`Play`/`Pause`/`Next`), Brand logos.
- **Accessibility labeling (P1):**
  - Interactive icon-only controls MUST have a localized `contentDescription` / `.accessibilityLabel(...)`.
  - Decorative icons sitting next to descriptive text (e.g., phone icon beside "Call Support") MUST be hidden from screen readers (`contentDescription = null` / `.accessibilityHidden(true)`) so TalkBack/VoiceOver does not read duplicates!
