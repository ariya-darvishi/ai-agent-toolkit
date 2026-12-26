# 01 · Engineering, Architecture, Concurrency & Cross-Platform Interop

Load for `--focus engineering` (or `tech` / `quick` / `full`). Apply ONLY sections matching detected `codeStacks` and `targetPlatforms`.

## 1. Architecture, Modularity & State Machine Completeness
- **Layer boundaries:** Respect repo architecture (`MVVM`, `MVI`, `TCA`, `Clean`). Flag View/Composable/SwiftUI views importing repositories, executing price/auth business math, or mutating persistence directly.
- **Unidirectional Data Flow (UDF):** Immutable UI state exposed via `StateFlow`/`@Observable` + explicit intents/actions. Avoid bi-directional mutable bindings leaking across modules.
- **Complete screen state machine:** Every async screen MUST handle `Idle`, `Loading`, `Refreshing`, `Content`, `Empty`, `Error (Retryable/Fatal)`, `Offline/Stale`, and `Paginating (End/Page Error)`.
- **Idempotency & race safety:** Guard payment/submit/navigation buttons against double-taps; cancel or discard stale search/filter responses so older responses never overwrite newer state.

## 2. Kotlin, Android & Jetpack Compose (when `kotlin-android` or `kmp`)
- **Structured concurrency:** Flag `GlobalScope`, uncancelled `CoroutineScope(...)`, `runBlocking` in production code, and swallowing `CancellationException` inside `catch (e: Exception)` in `suspend` functions.
- **Lifecycle-safe collection:** Prefer `collectAsStateWithLifecycle()` / `repeatOnLifecycle(STARTED)` over raw `collectAsState()` / `launchWhenStarted` on Android. Use `MutableStateFlow.update { it.copy(...) }` for atomic updates.
- **Compose stability & side effects:** Supply stable `key = { it.id }` and `contentType` in `LazyColumn`/`LazyRow`; verify `LaunchedEffect`/`DisposableEffect`/`remember` keys; avoid unstable collections or heavy allocations during composition.
- **Process death & config changes:** Persist critical form/navigation state across process death (`SavedStateHandle`, `rememberSaveable`); handle rotation, foldable resize, locale, and dark-mode changes cleanly.
- **Persistence migrations:** Never ship `fallbackToDestructiveMigration()` in production (P0 data loss!); test every Room/SQLDelight schema upgrade.

## 3. Swift, iOS & SwiftUI / UIKit (when `swift-ios` or `swift-android`)
- **Safety & ARC:** Flag force traps (`!`, `try!`, `as!`, `fatalError`) on external/network/user input; check escaping closures (`Task`, Combine `.sink`, delegates, timers) for strong `self` retain cycles (`[weak self]`, `weak var delegate`).
- **Swift 6 Concurrency:** Enforce `@MainActor` for UI state; NEVER call `DispatchSemaphore.wait()`, `Thread.sleep()`, or sync I/O inside `async` (blocks cooperative pool — P0!); watch actor reentrancy across `await`; cancel stored `Task`s in `deinit`/`onDisappear` or use `.task(id:)`; ensure `withCheckedContinuation` resumes every path exactly once.
- **SwiftUI ownership & identity:** Never instantiate a model inside `@ObservedObject var vm = VM()` (recreated on redraw — use `@StateObject` or `@State` with `@Observable`); avoid `.indices` or inline `UUID()` in `ForEach`; keep `var body` free of formatters/sorting/network work.
- **UIKit & persistence:** Reset reused cells in `prepareForReuse()` + cancel in-flight image loads; never pass `NSManagedObject`/`ModelContext` across actors (pass `NSManagedObjectID`/`PersistentIdentifier`).

## 4. Kotlin Multiplatform & Compose Multiplatform (when `kmp` / `compose-multiplatform`)
- **`commonMain` purity (P0):** Zero `android.*`, `java.*`, non-CMP `androidx.*`, or `platform.UIKit`/`Foundation` imports in `commonMain`. Isolate platform SDKs (billing, push, biometrics, analytics, crypto) behind common ports or `expect/actual`.
- **`expect`/`actual` completeness:** Every `expect` declaration must have matching `actual` implementations across all declared targets (`androidMain`, `iosMain`).
- **Swift/ObjC interop:** Expose `suspend`/Flow cleanly (SKIE / KMP-NativeCoroutines); annotate throwing Kotlin functions with `@Throws` so iOS doesn't abort on unchecked exceptions; ensure Swift Flow collection cancels Kotlin jobs on view deallocation.

## 5. Swift on Android — Skip / Swift Android SDK (when `swift-android`)
- **Platform guards (P1):** Every iOS-only framework (`UIKit`, `StoreKit`, `WidgetKit`, `CoreHaptics`, `MapKit`, `HealthKit`, `ActivityKit`) MUST be wrapped in `#if os(iOS)` / `#if !os(Android)` / `#if !SKIP` / `#if canImport(...)` with an Android fallback or explicit feature gate.
- **JNI & Skip bridge safety:** Validate nullability, UTF-8/threading boundaries, and lifecycle ownership across Kotlin/Android bridges; avoid assuming Apple-only `FileManager` paths, Keychain availability, or `DispatchQueue.main` quirks without Android verification.
- **Android manifest & Gradle parity:** Verify generated/wrapped Android module declares correct permissions, `targetSdk`, ProGuard/R8 rules, and back-navigation handling.

## 6. Testing Pyramid & Contract Compatibility
- Verify unit tests cover domain/reducers/edge values (0, negative, huge, empty, emoji/RTL), DB migration tests exist, API DTOs tolerate unknown enum values & missing optional fields (backward compatibility), and tests are NOT tautological (mocking the system under test).
