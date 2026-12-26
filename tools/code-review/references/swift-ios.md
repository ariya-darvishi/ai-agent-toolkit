# Swift & iOS Review Checklist

Load when the diff touches `.swift`, `Info.plist`, `PrivacyInfo.xcprivacy`, `Package.swift`, `*.xcodeproj`, SwiftUI, or UIKit.

## Mandatory Scans (Content-Changed Lines Only)
1. **Force-unwraps & traps (`!`, `try!`, `as!`, `fatalError`, `preconditionFailure`):** Flag any force-unwrap or trap reachable on external/network/user/persistence input in production code (P0/P1). Justify only mathematically invariant cases or test code.
2. **ARC retain cycles:** Check every escaping closure (`Task`, Combine `.sink`, `NotificationCenter`, delegate properties, timers, UIKit/AppKit callbacks) capturing `self` strongly; verify delegates are `weak var`.
3. **Main-actor / UI thread safety:** Flag UI updates (`UIKit`, `@Published`, `@Observable` UI mutations) triggered from non-`@MainActor` background contexts or detached tasks.

## Swift 6 Concurrency & Structured Tasks
- **Actor reentrancy (subtle P1 bug!):** Across any `await` inside an `actor`, actor state can change! Flag check-then-act patterns split across an `await` (e.g., checking cache/balance before `await`, then mutating without re-validating or deduplicating in-flight `Task`).
- **`Task` cancellation & leaks:** Long-lived `Task { ... }` created in Views/ViewModels must be stored and cancelled in `onDisappear`/`deinit` (or scoped via SwiftUI `.task(id:)`). Inside loops, check `Task.isCancelled` / `try Task.checkCancellation()`.
- **`Task.detached` & `nonisolated(unsafe)` / `@unchecked Sendable`:** Flag unless strictly justified with documented thread-safety invariants (lock/actor protection).
- **Blocking the cooperative thread pool (P0/P1):** NEVER call `DispatchSemaphore.wait()`, `Thread.sleep`, synchronous file/network I/O, or blocking locks inside Swift concurrency `async` functions (starves the finite cooperative pool and causes deadlocks/freezes).
- **Continuations (`withCheckedContinuation`):** Verify every branch resumes the continuation **exactly once** (resuming 0 times leaks forever; resuming twice crashes!).

## SwiftUI & UIKit Correctness
- **State ownership (`@State` vs `@ObservedObject` / `@StateObject`):** Creating a reference object inside `@ObservedObject` (instead of `@StateObject` or `@State` with `@Observable`) recreates it on every parent redraw and loses state!
- **View identity & `ForEach`:** Using `.indices` or `UUID()` generated inline inside `ForEach` breaks diffing, animations, and state preservation; use stable model IDs.
- **Heavy work in `body`:** Flag sorting, formatting (`DateFormatter` allocation), regex compilation, or network triggers inside `var body: some View`.
- **RTL & Dynamic Type / Localization:** Use `.leading`/`.trailing` (never `.left`/`.right`), `String(localized:)` / localized string catalogs (no hardcoded production copy), and support Dynamic Type without clipping.
- **UIKit:** Ensure `UITableView`/`UICollectionView` cell reuse resets stale async images/state (`prepareForReuse` + task cancellation).

## Persistence, Networking & iOS Platform
- **CoreData / SwiftData threading:** Never pass `NSManagedObject` / `ModelContext` instances across threads/actors; pass `NSManagedObjectID` / `PersistentIdentifier` instead.
- **URLSession & decoding:** Enforce reasonable timeouts, check HTTP status codes explicitly (`200..<300` — `URLSession` does NOT throw on 4xx/5xx!), and handle `Codable` schema evolution gracefully (`decodeIfPresent` / unknown enum fallback).
- **KMP / ObjC interop (when bridging Kotlin):** Check `Task` cancellation of collected Kotlin Flows, handle `NSError` bridging from `@Throws`, and verify ObjC delegate references don't create Kotlin↔Swift retain cycles.

## iOS Security & Privacy (Cross-check `references/security.md`)
- **Keychain vs `UserDefaults`:** Tokens, credentials, and keys MUST use Keychain (never `UserDefaults` or unencrypted files), with proper accessibility (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly` or stricter) and cleared on fresh install/logout as appropriate.
- **ATS & TLS:** Flag `NSAllowsArbitraryLoads = true` in `Info.plist` or bypassed `URLSessionDelegate` server trust challenges.
- **URL schemes & Universal Links:** Validate incoming deep-link hosts, paths, and parameters before routing or executing sensitive actions.
- **Logging & Privacy Manifest:** Use `Logger`/`OSLog` with explicit `.private` redaction for user data (never `print()` PII in prod); ensure required-reason APIs (`UserDefaults`, file timestamps, disk space) are declared in `PrivacyInfo.xcprivacy`.
