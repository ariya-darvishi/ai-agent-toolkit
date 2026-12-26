# Kotlin, Java, Android, Compose & KMP (Android + iOS) Review Checklist

Load when the diff touches `.kt`, `.kts`, `.java`, Gradle configs, `AndroidManifest.xml`, Compose UI, or KMP (`commonMain`/`androidMain`/`iosMain`).

## Mandatory Scans (Content-Changed Lines Only)
1. **Null-safety (`!!` in Kotlin / unchecked nulls in Java):** Flag unjustified or redundant `!!` (P0/P1 if crashable in prod), platform-type (`T!`) leakage from Java into Kotlin without null checks, or unguarded `Optional.get()`.
2. **Unstructured concurrency (`GlobalScope` / leaked threads):** Flag `GlobalScope.launch`, raw `CoroutineScope(...)` without lifecycle cancellation, or `ExecutorService` never shut down.
3. **Main-thread blocking:** Flag `runBlocking`, disk/DB I/O, synchronous network, heavy JSON parsing, or crypto on `Dispatchers.Main` / UI thread.
4. **KMP `commonMain` purity (when KMP):** Flag `android.*`, `java.*`, non-CMP `androidx.*`, or `platform.UIKit`/`Foundation` imports in `commonMain`; verify every `expect` has matching `actual`s across declared targets (`android`, `ios`, etc.).
5. **Compose i18n & RTL (when UI changed):** Flag inline hardcoded production UI strings (exempt `@Preview`, `contentDescription`, named `const val` tags/routes); flag physical `Left`/`Right` padding/alignment/arrangement where logical `Start`/`End` is needed for RTL.

## Coroutines, Flow & Structured Concurrency
- **`CancellationException` swallowing (P0/P1):** Catching generic `Exception` or `Throwable` inside a `suspend` function without rethrowing `CancellationException` breaks structured cancellation and causes zombie work/leaks! Always rethrow `CancellationException` (`if (e is CancellationException) throw e`).
- **Dispatcher injection:** Avoid hardcoding `Dispatchers.IO`/`Default` when tests need injectable dispatchers; never switch to `Main` unnecessarily inside data/domain layers.
- **Flow collection lifecycle (Android/Compose):** Use `collectAsStateWithLifecycle()` (Android) or lifecycle-aware `repeatOnLifecycle(STARTED)` instead of raw `launchWhenStarted` or `lifecycleScope.launch { flow.collect }` (which leaks/burns CPU in background).
- **Hot vs Cold Flows:** `SharedFlow` without replay/buffer can drop one-shot UI events; prefer state-backed UI events or buffered `Channel(BUFFERED)` consumed via `LaunchedEffect`. Avoid recreating `Flow` pipelines inside composable bodies.
- **State mutation atomicity:** Use `MutableStateFlow.update { it.copy(...) }` instead of `_state.value = _state.value.copy(...)` under concurrent updates (prevents lost updates).

## Jetpack Compose & Compose Multiplatform (CMP)
- **Recomposition & stability:** Avoid allocating lambdas/lists/objects in hot paths, passing unstable collections (`List<T>` vs `ImmutableList` or `@Immutable`/`@Stable` data classes), or reading fast-changing state (`scrollState.value`) in high parent scopes instead of lambda-based modifiers (`offset { ... }`, `drawBehind { ... }`) or `derivedStateOf`.
- **Side effects & keys:** Verify `remember(key)`, `LaunchedEffect(key)`, and `DisposableEffect(key)` specify every external dependency key so effects neither stale-capture nor restart every recomposition. Clean up listeners in `DisposableEffect.onDispose`.
- **Lazy lists:** Always supply stable unique `key = { ... }` and `contentType` for dynamic lists so item state and animations don't corrupt on insert/delete.
- **State hoisting & layering:** Composables must not hold repositories, perform business/price math, or trigger side effects directly during composition. Keep callbacks pure (`onClick: () -> Unit` where appropriate).
- **Accessibility & theming:** Use design-system tokens (no raw `Color(0x...)` or unexplained magic `.dp`), proper `Role`, minimum touch targets (`48.dp`), and stable `testTag`s.

## KMP (Android + iOS) Specific Traps
- **iOS interop & Swift bridging:**
  - `suspend` functions exposed directly to Swift without SKIE/KMP-NativeCoroutines lose cancellation safety or force completion-handler boilerplate; avoid throwing unchecked Kotlin exceptions across ObjC/Swift boundaries (crashes iOS unless declared `@Throws`).
  - Kotlin `Flow` collected from Swift must cancel its job when the Swift view/task deallocates (retain cycle / leak risk).
  - Avoid exposing Kotlin-only generics, inline/value classes, default parameters, or sealed classes with heavy variance directly to ObjC without Swift-friendly wrappers.
- **Threading & memory on Kotlin/Native (iOS):** No Android-only `ThreadLocal`/`Looper`/`Handler`; watch cyclic references between Kotlin lambdas captured by Swift/ObjC delegates (`NSObject` delegates).
- **Multiplatform resources & locales:** Verify new string keys are mirrored across all project locale XMLs (`values*/strings.xml`) with identical format specifiers (`%1$s`, `%1$d`) and valid XML escaping.
- **Platform SDK isolation:** Crashlytics, analytics, push, billing, and biometrics must live behind common capability interfaces (`ports`), never imported directly in shared feature modules.

## Java-Specific Pitfalls
- **Nullability & contracts:** Missing `@Nullable`/`@NonNull` annotations on public APIs consumed from Kotlin; `equals`/`hashCode` contract mismatch (or mutating keys in `HashMap`/`HashSet`).
- **Resource leaks:** Streams, DB connections, `Cursor`, `Closeable` not wrapped in `try-with-resources`.
- **Concurrency:** Unsynchronized shared mutable fields, broken double-checked locking without `volatile`, `SimpleDateFormat` shared across threads (not thread-safe — use `java.time`).
- **Equality & numbers:** Comparing boxed `Integer`/`Long`/`String` with `==` instead of `.equals()`; `BigDecimal(double)` instead of `BigDecimal.valueOf(...)` or string constructor.

## Android Platform, Persistence & Build
- **Lifecycle & memory leaks:** Holding `Activity`/`View`/`Context` references in ViewModels, singletons, or long-lived callbacks (use `applicationContext` where needed).
- **Room / SQLDelight migrations:** Schema version bump without tested `Migration` (or `fallbackToDestructiveMigration()` in prod wiping user data — P0!); missing indices on foreign keys / frequent `WHERE` columns.
- **ProGuard / R8:** Reflective/Gson/Moshi/Ktor/Retrofit DTOs missing `@Keep` or `@Serializable` rules causing release-only crashes.
- **Android Security:** Cross-check `references/security.md` (exported components, intents, WebView, cleartext, Keystore, backup).
