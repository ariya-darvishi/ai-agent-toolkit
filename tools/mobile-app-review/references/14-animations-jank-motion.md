# 14 · Animations, Jank, Shimmer Engine, Skiko iOS Battery & Motion Design

Load for `--focus motion` (or `design` / `full`). Audits rendering phases (Composition / Layout / Draw), Skiko iOS battery drain, RTL Persian transitions, Reduce Motion, Predictive Back, and produces an actionable **Motion Roadmap (Fix / Improve / Add)**.

## 1. Animation Rendering Phases (Composition vs Layout vs Draw — Zero-Jank Rules)
Always push frame-by-frame animation state reads to the **cheapest possible phase**:

| Anti-Pattern (Triggers Full Recomposition / Relayout!) | Zero-Jank Best Practice (Layout / Draw Phase) | Severity |
| --- | --- | :---: |
| `Modifier.offset(x = animatedDp)` | `Modifier.offset { IntOffset(animatedPx.roundToInt(), 0) }` | `P1` |
| `Modifier.alpha(animatedFloat)` / `.scale(...)` / `.rotate(...)` | `Modifier.graphicsLayer { alpha = animatedState.value }` | `P2` |
| `Modifier.background(animatedColor)` | `Modifier.drawBehind { drawRect(animatedColor.value) }` | `P2` |
| Reading `scrollState.value` / `lazyListState.firstVisibleItemScrollOffset` in composable body | Read inside `graphicsLayer { }`, `offset { }`, or `derivedStateOf { }` | `P1` |
| Allocating `Brush.linearGradient(...)` inside `onDraw` or per-frame recomposition | Use `Modifier.drawWithCache { ... }` + translate/shader transform in Draw phase | `P2` |
| SwiftUI `.animation(.easeInOut)` (deprecated, missing `value:`) | `.animation(.spring(...), value: trigger)` or explicit `withAnimation` | `P1` |
| SwiftUI `.blur()` / `.shadow()` inside `List` / `LazyVStack` cells | Cache/flatten with `.drawingGroup()` or pre-baked shadows/borders | `P2` |

## 2. Shimmer Engine, `InfiniteTransition` Leaks & Skiko iOS Battery Drain (CRITICAL!)
- **Lifecycle & visibility gating (`P1`):**
  - **`rememberInfiniteTransition()` (Compose / CMP):** Running an infinite transition when the shimmer is off-screen, covered by another route/modal, or backgrounded keeps **Skiko/Metal `CADisplayLink` ticking at 60/120Hz** on iOS — draining battery and causing thermal throttling!
  - Always gate infinite animations on `isVisible` / lifecycle (`STARTED` / `ScenePhase == .active`), stop/remove the shimmer composable cleanly once content loads (do NOT merely set `alpha = 0f` while leaving `rememberInfiniteTransition` running!).
  - Share a **single synchronized shimmer clock/phase** across sibling skeleton items on a screen instead of spawning 20 independent `InfiniteTransition` + gradient allocations!
- **SwiftUI `.repeatForever()` & `TimelineView`:** Pause or detach repeating animations when `scenePhase != .active` or view disappears (`onDisappear`).

## 3. RTL / Persian Directional Transitions & Predictive Back
- **RTL-Aware Navigation Transitions (`P1` in Persian/Arabic apps!):**
  - In RTL, forward navigation pushes from **Start (Left)** and pops toward **End (Right)** — the exact mirror of LTR!
  - **Compose / CMP:** Use `AnimatedContentTransitionScope.SlideDirection.Start` / `SlideDirection.End` (or multiply `initialOffsetX` by `if (layoutDirection == LayoutDirection.Rtl) -1 else 1`). Flag hardcoded `SlideDirection.Left` / `SlideDirection.Right` or fixed `+fullWidth`/`-fullWidth`!
  - **iOS:** Standard `NavigationStack` / `UINavigationController` mirrors automatically; audit custom `AnyTransition.move(edge: .trailing)` vs `.leading` and custom sheet/carousel transitions in RTL.
- **Predictive Back (Android 14/15+) & iOS Interactive Pop (`P2`):**
  - Verify `android:enableOnBackInvokedCallback="true"` in `AndroidManifest.xml` (or Activity-level opt-in) and smooth predictive-back scale/peek transitions instead of abrupt hard cuts.
  - Ensure custom gesture handlers never break iOS interactive edge-swipe back.

## 4. Reduce Motion Accessibility (`P1`)
- **Android / CMP:** Check `Settings.Global.ANIMATOR_DURATION_SCALE == 0f` / `LocalMotionDurationScale` (or a shared KMP `rememberPrefersReducedMotion()` state).
- **iOS / SwiftUI:** Check `@Environment(\.accessibilityReduceMotion)` / `UIAccessibility.isReduceMotionEnabled`.
- **Expected degradation:** Replace large slides, bounces, parallax, and moving shimmers with subtle static placeholders or gentle short opacity fades (`150ms`).

## 5. Mandatory Report Section: Professional Motion Roadmap (Fix · Improve · Add)
When `--focus motion` is active, always conclude with a 3-bucket action map:
1. **🔴 Fix (Jank / Battery / RTL / Reduce Motion):** Exact `file:line` bugs causing dropped frames, Skiko battery drain, backwards Persian transitions, or ignored Reduce Motion.
2. **🟡 Improve (Physics & Timing Polish):** Linear robotic curves → natural spring physics (`dampingRatio = 0.85–1.0`, `stiffness = 300–500`), shorter exit than enter durations (`200–300ms` enter / `150–200ms` exit), deferring reads to `graphicsLayer`/`drawWithCache`.
3. **🟢 Add (High-Impact Signature Micro-Interactions):** Skeleton→content smooth crossfade, subtle tactile press scale (`0.97f`) + haptic, shared-element hero transitions (list card → detail), animated numeric counters/progress bars, Peak-End completion celebrations, and smooth list item add/remove/reorder animations (`animateItem()`).
