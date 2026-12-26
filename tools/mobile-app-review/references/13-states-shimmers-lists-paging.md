# 13 · Screen/Sheet States, Shimmers, Lists, Paging & 120Hz Rendering (Android + iOS)

Load for `--focus states-lists` (or `tech` / `design` / `full`). Performs a full inventory audit across **every Screen, Sheet, Dialog, Activity, Fragment, SwiftUI View, and UIViewController** in the app.

## 1. Exhaustive Per-Screen & Sheet State Matrix
Audit EVERY async/data-driven screen and bottom sheet against all 7 required UX states (never skip modal sheets or secondary tabs!):

| State | Required Standard | Flag When Missing / Broken |
| --- | --- | --- |
| **Loading (`L`)** | Fast initial visual feedback (`<150ms`) with zero layout jump | Blank white/dark screen during fetch or blocking fullscreen modal dialog |
| **Shimmer / Skeleton (`S`)** | Geometry-matched Skeleton/Shimmer for cards, feeds, profiles, and lists | Raw centered `CircularProgressIndicator`/`ProgressView` for structured feeds |
| **Empty (`E`)** | Contextual icon/illustration + plain human explanation + constructive CTA | Blank list, infinite shimmer, or dead end with no action |
| **Error (`R`)** | Human-readable explanation distinguishing network vs server error | Raw exception text (`HTTP 500`, `UnknownHostException`), silent failure, or stuck loader |
| **Offline / Stale (`O`)** | Show cached content + non-blocking offline banner (or explicit offline empty state) | Wiping cached data when offline or treating offline like a fatal crash |
| **Pull-to-Refresh (`F`)** | Native `PullToRefreshBox`/SwipeRefresh (Android) or `.refreshable` (iOS) on feeds/lists | Stale feed with no manual refresh gesture (or refresh spinner stuck forever on error) |
| **Retry (`T`)** | Explicit one-tap `Retry` CTA (debounced, resetting error state cleanly) | Error screen with no recovery button forcing app restart |

## 2. Lists, Paging Architecture & Compose Stability (Android / CMP)
- **Lazy List identity & reuse (`P1`/`P2`):**
  - EVERY dynamic `LazyColumn` / `LazyRow` / `LazyVerticalGrid` `items(...)` call MUST provide a stable unique `key = { it.id }` (prevents animation glitches, state swap, and redundant recomposition).
  - Mixed-item feeds (headers, banners, cards, ads, footers) MUST provide `contentType = { ... }` so Compose reuses compositions cleanly across scroll.
- **Compose Stability & Recomposition Hygiene:**
  - Annotate UI models with `@Immutable` / `@Stable` or use `kotlinx.collections.immutable` (`ImmutableList`) to avoid skipping failures on standard `List<T>` / `Map<K,V>`.
  - Hoist lambdas (`remember`) or use method references; avoid allocating modifiers, formatters, or derived filtered lists inside item composables (`derivedStateOf` for scroll thresholds like "scroll-to-top FAB").
- **Paging 3 / Custom Pagination Completeness (`P1`):**
  - Handle all 3 `LoadState` axes (`refresh`, `append`, `prepend`) cleanly:
    - `refresh == Loading` → Skeleton/Shimmer
    - `refresh == Error` → Fullscreen Retry state (or Snackbar if cached items exist)
    - `append == Loading` → Compact bottom footer spinner
    - `append == Error` → Inline bottom **Retry** footer row (never wipe already-loaded pages!)
    - `endOfPaginationReached` → Graceful end state (zero infinite bottom spinner!)
  - Guard custom page triggers against duplicate concurrent requests for the same cursor/page.

## 3. Image Loading Pipeline & iOS 120Hz ProMotion Rendering
- **Image Loading (Coil 3 / Glide / Kamel / Kingfisher / Nuke):**
  - Enforce explicit `placeholder` (shimmer/BlurHash) and `error` fallback (never raw empty jump or broken icon).
  - Enforce target-size downsampling (`Size`, `DownsamplingImageProcessor`, `crossfade`) + bounded memory/disk cache so high-res camera/CDN images don't spike RAM or trigger GC jank during fast fling scrolls.
  - Cancel off-screen loads automatically on reuse/disposal.
- **iOS / ProMotion 120Hz (`<8.3ms` frame budget) & Skiko CMP iOS:**
  - **SwiftUI:** Never use `.indices` or inline `UUID()` in `ForEach`; prefer `LazyVStack`/`List` for large collections; avoid heavy `.shadow`/`.blur` recalculations on scrolling rows; prefetch next page smoothly before the final cell hits screen.
  - **CMP / Skiko on iOS:** Keep `LazyColumn` item layouts shallow, avoid nested scrollable containers of the same axis, pre-warm or cache vector/image decodes off the main thread, and verify smooth 120Hz fling deceleration without frame drops.
