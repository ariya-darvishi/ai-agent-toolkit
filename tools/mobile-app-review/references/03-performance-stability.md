# 03 · Performance, Hardware Resources, Stability & Release Readiness

Load for `--focus performance` (or `tech` / `release` / `quick` / `full`).

## 1. App Startup (TTID / TTFD)
- **Cold / Warm / Hot Start:** Audit `Application.onCreate` / `AppDelegate.didFinishLaunchingWithOptions` / `@main App.init` for blocking main-thread work (synchronous disk/Keychain/DB migrations, eager SDK initializers, heavy DI graphs, reflection).
- **Deferral & profiles:** Defer non-critical SDKs (analytics, crash reporting extras, remote config) off the critical first-frame path. On Android, check for **Baseline Profiles** (`baseline-prof.txt`) on startup and core scroll journeys.

## 2. Rendering, 60/120fps Smoothness & UI Thrashing
- **Frame budgets:** Target `<16.6ms` (60Hz) and `<8.3ms` (120Hz ProMotion/LTPO).
- **Compose / CMP:** Flag unnecessary recomposition scopes, unkeyed `LazyColumn`/`LazyRow` `items(...)`, reading fast-changing scroll/animation state outside lambda modifiers (`offset { }`, `drawBehind { }`), and heavy bitmap/JSON work inside composables.
- **SwiftUI / UIKit:** Flag `DateFormatter`/`NumberFormatter`/regex allocation inside `var body`, unstable `ForEach` IDs (`.indices`, `UUID()`), complex unrasterized shadows/blurs inside scrolling lists, and blocking main-thread layout passes.
- **Image & media pipeline:** Enforce downsampling to display bounds (Coil/Glide/Kingfisher `size`/`DownsamplingImageProcessor`), disk+memory cache limits, cancellation on cell/item exit, and avoiding raw multi-MB bitmaps in RAM.

## 3. Memory, Leaks, Battery & Thermal
- **Leak vectors:**
  - **Android:** Static/Singleton references to `Activity`/`View`/`Context`, unclosed `Cursor`/`Stream`, uncancelled listeners/BroadcastReceivers, leaking `ViewBinding` in Fragments (`_binding = null` in `onDestroyView`).
  - **iOS:** Strong capture of `self` in closures/`Task`/Combine/`NotificationCenter`/`Timer`, non-`weak` delegates, retained `WKWebView` message handlers.
- **Low-RAM resilience:** Respond to `onTrimMemory` / `didReceiveMemoryWarning` by evicting in-memory image/data caches; avoid holding full video/audio buffers in RAM.
- **Battery & background efficiency:** Flag unbatched network polling, continuous high-accuracy GPS/location updates without stopping, un-released WakeLocks, and background work outside `WorkManager` constraints (Android) or `BGTaskScheduler` (iOS).

## 4. Network & Disk Efficiency
- **Payloads & requests:** Flag N+1 API calls inside lists, over-fetching unpaginated endpoints, missing gzip/brotli or HTTP ETag/Cache-Control support, missing request cancellation when navigating away, and retry loops lacking **Exponential Backoff + Jitter**.
- **App binary & storage budget:** Check for unused fonts, large uncompressed PNGs/WAVs (prefer Vector/WebP/AVIF/HEIC), ABI splits / App Bundle (`AAB`) / Bitcode-free slim binaries, and explicit **disk cache size caps + eviction** so the app never bloats to gigabytes on user devices.

## 5. Observability & Safe Release Controls
- **Reliability SLOs:** Track `Crash-free users > 99.5%`, Android Vitals `ANR < 0.47%`, iOS Watchdog terminations, and non-fatal network/decoding error rates.
- **Symbolication:** Verify CI automatically uploads `R8/ProGuard mapping.txt` (Android) and `dSYM` (iOS).
- **Safety valves:** Verify **Force Update** (hard block for critical security/breaking API) vs **Soft Update** banner, **Kill Switches / Feature Flags** for risky flows, and Staged Rollout readiness.
