# 05 · Component Selection & Screen Placement Matrix (Mobile Ergonomics)

Load for `--focus components` (or `design` / `full`). Audits WHETHER the right view/component was chosen, WHERE it is placed on screen, and HOW it behaves.

## 1. Mobile Thumb Zone & Attention Placement Rules
- **Bottom third (Natural / Easy Thumb Zone):** Place frequent primary actions here — Bottom Nav / Tab Bar, Sticky Primary CTA, Bottom Sheets, search/filter trigger bars, media/chat controls.
- **Middle third (Viewing / Stretch Zone):** Core reading/scanning content — feeds, cards, forms, lists, charts, galleries.
- **Top third (Hard-to-Reach / Status & Low-Frequency Zone):** Page title, Back/Close, secondary overflow menu (`⋮`/`⋯`), profile/settings, and **destructive/infrequent actions** (deliberately away from accidental thumb taps!).
- **Single Primary CTA Rule:** At most **ONE** high-emphasis Primary CTA per viewport. Never place two identical-weight filled primary buttons side-by-side or place a destructive button right next to the primary CTA without clear visual & spatial separation (`>=8dp/pt`).

## 2. Component Decision Matrix (What · Where · Anti-Patterns)

| User Task | Best Component | Correct Placement & Pattern | Flag as Anti-Pattern When |
| --- | --- | --- | --- |
| **3–5 top-level destinations** | Bottom Nav / Tab Bar | Pinned bottom on root screens; icon + 1-word label; preserves tab back-stack | >5 tabs, scrollable bottom bar, or hiding primary nav in a Hamburger Drawer |
| **Sub-views within one context** | Top Tabs (2–5) / Segmented Control (2–4) | Top below App Bar | Combining swipeable Top Tabs with horizontal Carousels causing gesture conflict |
| **Filters, quick pickers, share, quick details** | `Modal Bottom Sheet` | Bottom-up with drag handle, rounded top corners, swipe-to-dismiss, safe-area padding | Multi-step long forms crammed into a cramped half-height sheet |
| **Irreversible / destructive decision** | `Alert Dialog` / iOS `ActionSheet` | Centered (or bottom ActionSheet); max 2 buttons with **explicit verb** ("Delete Account", never generic "Yes/No") | Used for routine info, form errors, or annoying promotional popups |
| **Long form, checkout, content creation** | Full-Screen Modal / Push Screen | Full screen with clear Close/Back top + sticky CTA bottom above keyboard | Stuffing 8+ inputs into a small modal dialog |
| **Primary screen completion action** | `Sticky Bottom Primary CTA` | Fixed bottom with subtle surface/elevation separation & Home Indicator inset | Buried below a long fold with no indication, or hidden behind the keyboard |
| **Single primary create action (Android)** | `FAB` / `Extended FAB` | Bottom-end; add bottom padding to scrolling lists so last row is never covered | Multiple competing FABs, or FAB blocking list item buttons/prices |
| **Transient action result + Undo** | `Snackbar` | Bottom (above Bottom Bar/CTA), 3–5s duration, optional `Undo` action | Used for persistent/critical errors users need time to read or copy |
| **Persistent system status (Offline/Expiry)** | `Top / Inline Banner` | Top of content, non-blocking, status icon + direct action CTA | Using auto-dismissing Toast for ongoing offline/account-blocked state |
| **Field validation error** | `Inline Helper / Error Text` | Directly beneath the offending field + red border + error icon + auto-scroll to first error | Generic top Alert ("Check your inputs") without highlighting which field failed |
| **Instant on/off preference** | `Switch / Toggle` | Trailing edge of row; applies **immediately** without Save button | Using Switch inside a form that requires tapping Save (use `Checkbox` instead!) |
| **Choose 1 of 2–5 options** | `Radio` / `Selectable Cards` / `Chips` | Visible inline without extra tap | Hiding 3 simple options inside a Dropdown requiring 2 unnecessary taps |
| **Choose 1 of 7+ options (Country/City)** | `Searchable Bottom Sheet Picker` | Search input at top + recent/popular suggestions first | Endless unsearchable dropdown or 50-item wheel picker |
| **Quick list shortcuts (Archive/Delete)** | `Swipe Actions` (supplemental only) | Swipe row with color + icon + haptic feedback | Making Swipe the **only** way to access a feature (fails discoverability & a11y!) |
| **Initial content load** | `Skeleton / Shimmer` | Matches final layout geometry to prevent Layout Shift | Full-screen white spinner for structured feeds or blocking modal loader |
| **Button submission load** | `Inline Button Spinner` | Inside button while keeping width constant + disabling double-tap | Resizing button jitter or launching a full-screen dialog for a fast API call |
| **Multi-step / upload progress** | `Determinate Progress / Stepper` | Top step indicator ("Step 2 of 4") or percentage bar with Cancel | Indeterminate spinner when total steps/bytes are known |
| **Scannable homogeneous items** | `List Row` | Full-width uniform layout (settings, transactions, messages) | Bloated oversized cards for simple 1-line settings |
| **Rich heterogeneous media + actions** | `Card` | Image + title + max 2–3 metadata points + 1 clear action | Overloaded cards with 6 badges, 5 icons, and 3 competing buttons |
| **Discovery shelves** | `Horizontal Carousel` | Always show **edge peek** of next card so scrollability is obvious | Hiding essential content deep in a horizontal scroll with no peek cue |

## 3. Screen State & Empty/Error Completeness Audit
- Inspect `screenInventory` from `mobile-review-prep`: flag any data-driven screen that handles `Loading` without explicit `Empty` (icon/illustration + plain explanation + constructive CTA) or `Error` (human message + `Retry` CTA).
