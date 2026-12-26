# 16 · Release Binary Hardening, R8/ProGuard, iOS Strip/dSYM & Packaging

Load for `--focus release-binary` (or `release` / `full`). Audits the actual obfuscated/optimized production binaries that ship to Google Play and the App Store — catching silent release-only crashes, broken symbolication, debug framework leaks, and misconfigured release secrets/flags.

## 1. Android R8 / ProGuard & Consumer Rules Audit
- **Minify & Shrink Enabled (`P1`):** Release (and staging/release-like) build types MUST enable `isMinifyEnabled = true`, `isShrinkResources = true`, and `proguard-android-optimize.txt`. Never disable minify to silence a missing keep rule.
- **No Blanket Keeps (`P1`):** Flag `-keep class <app.pkg>.**`, `-keep class androidx.compose.runtime.**`, `-dontobfuscate`, or `-dontshrink` in release rules — they defeat obfuscation, inflate APK/AAB size, and hide real missing rules.
- **Owning-Module `consumer-rules.pro` Discipline (`P1`/`P2`):** In multi-module Android/KMP projects, each library module (`:common:core:*`, `:common:feature:*`) MUST publish narrow keep rules via `optimization.consumerKeepRules` for its own reflection/serialization surface:
  - `kotlinx.serialization` (`@Serializable`, `Companion`, `$$serializer`)
  - Room `@Entity`, DAOs, `RoomDatabase`, `RoomDatabaseConstructor`, and `BundledSQLiteDriver`
  - Navigation 3 `@Serializable NavKey` hierarchies and Koin named qualifiers
  - WorkManager workers, Glance widgets, Play Billing, and Google Mobile Ads callbacks
  - Delete obsolete library rules (e.g., `retrofit2.*` after migrating to Ktor).
- **Crash Symbolication & Mapping Upload (`P1`):** Retain `-keepattributes SourceFile,LineNumberTable` (plus `-renamesourcefileattribute SourceFile`) and wire automatic `mapping.txt` upload (Sentry/Crashlytics/Play Console) gated strictly on CI env vars — zero hardcoded tokens or committed keystores.
- **Native Packaging & Play Compliance (`P1`/`P2`):** Ship Android App Bundle (`AAB`), verify ABI splits/size budget, and verify **16KB native page size** alignment for JNI / `.so` / ONNX / Sherpa / SQLite native binaries (Android 15+).

## 2. iOS Release Binary Strip, `dSYM` Preservation & KMP Framework Verification
- **Xcode `Release` Target Strip Settings (`P1`/`P2`):** Audit `project.pbxproj` / `.xcconfig` Release blocks (main app AND extensions/widgets):
  - Set `DEAD_CODE_STRIPPING = YES`, `STRIP_INSTALLED_PRODUCT = YES`, `STRIP_STYLE = all` (or `non-global` if dynamic frameworks require it), `DEPLOYMENT_POSTPROCESSING = YES`, `ENABLE_NS_ASSERTIONS = NO`, `SWIFT_OPTIMIZATION_LEVEL = -O`, and `SWIFT_COMPILATION_MODE = wholemodule`.
  - **CRITICAL Symbolication Guard (`P1`):** Keep **`COPY_PHASE_STRIP = NO`** and **`DEBUG_INFORMATION_FORMAT = dwarf-with-dsym`** on Release so Xcode archives produce complete `.dSYM` bundles for Sentry/Crashlytics symbolication (`dwarfdump --uuid`). Never discard `.dSYM` files or add third-party binary obfuscators that break App Store validation.
- **KMP / Kotlin-Native Release Framework (`P0`/`P1`):** Verify Xcode `Release` archives link the Release device framework (`linkReleaseFrameworkIosArm64` via `embedAndSignAppleFrameworkForXcode`), NEVER the Debug framework; verify CI compiles/links the Release iOS framework on PRs or release tags.

## 3. Release Config & Environment Parity Guards
- **Zero Debug/Test Artifacts in Release (`P0`/`P1`):** Fail Release CI if any Release config contains:
  - Google AdMob test App/Unit IDs (`ca-app-pub-3940256099942544*`)
  - Empty TLS SPKI pins or development Ed25519/offline-pack public keys
  - `aps-environment = development` in Release `.entitlements` (must use `production`) or leftover social-auth entitlements (`com.apple.developer.applesignin`) when OAuth is removed
  - Exposed debug environment picker, Watchtower/Chucker HTTP inspector, or `allowBackup="true"` leaking encrypted prefs/tokens.
- **Mandatory Obfuscated Smoke Proof:** Before sign-off, install the actual minified Android Release APK/AAB and stripped iOS Release build and prove: Login, one local DB read, one live/staging network call, and Store/Ads initialization succeed without runtime reflection/serialization crashes.
