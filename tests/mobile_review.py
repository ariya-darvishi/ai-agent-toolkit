#!/usr/bin/env python3
"""Offline integration tests for `mobile-app-review` across all 4 mobile topologies & clients."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
SCRIPT = ROOT / "tools/mobile-app-review/scripts/mobile-review-prep.py"


def main():
    with tempfile.TemporaryDirectory(prefix="mobile-review-tests-") as tmp:
        home = Path(tmp).resolve()
        env = dict(
            HOME=str(home),
            PATH=str(Path(PY).parent) + os.pathsep + os.environ["PATH"],
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
            NO_COLOR="1",
        )

        def run(*cmd, expect_rc=0, cwd=ROOT):
            p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
            if p.returncode != expect_rc or "Traceback" in p.stderr:
                raise AssertionError((cmd, p.returncode, p.stdout, p.stderr))
            return p.stdout

        # 0. Version, missing-dir guard & offline terminal --checklist
        assert run(PY, SCRIPT, "--version").strip() == "mobile-review-prep 1.3.1"
        run(PY, SCRIPT, "--dir", home / "does-not-exist", expect_rc=1)
        chk = run(PY, SCRIPT, "--checklist", "icons")
        assert "Parameter-to-Icon Decision Matrix" in chk and "RTL Mirroring" in chk
        assert "Skiko iOS" in run(PY, SCRIPT, "--checklist", "motion")
        assert "Migration Safety" in run(PY, SCRIPT, "--checklist", "database")
        assert "Exhaustive Per-Screen" in run(PY, SCRIPT, "--checklist", "states-lists")
        assert "R8 / ProGuard" in run(PY, SCRIPT, "--checklist", "release-binary")
        assert "Real-Device" in run(PY, SCRIPT, "--checklist", "testing-qa") or "RISK_REGISTER" in run(PY, SCRIPT, "--checklist", "testing-qa")

        # 1. Topology 1: Pure Kotlin Android (Compose + Manifest + Persian RTL + Icons + Components)
        kt_app = home / "kotlin-android-app"
        (kt_app / "app/src/main/java/demo").mkdir(parents=True)
        (kt_app / "app/src/main/res/values").mkdir(parents=True)
        (kt_app / "app/src/main/res/values-fa").mkdir(parents=True)
        (kt_app / "app/src/main/res/drawable").mkdir(parents=True)
        (kt_app / "app/src/main/res/drawable/ic_wallet.png").write_bytes(b"\x89PNG\r\n")
        (kt_app / "app/build.gradle.kts").write_text(
            'plugins { id("com.android.application") }\n'
            'android { defaultConfig { targetSdk = 33 } buildFeatures { compose = true } }\n'
            'dependencies { implementation("androidx.compose.material3:material3:1.2.0") }\n',
            encoding="utf-8",
        )
        (kt_app / "app/src/main/AndroidManifest.xml").write_text(
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '  <uses-permission android:name="android.permission.CAMERA"/>\n'
            '  <application android:usesCleartextTraffic="true">\n'
            '    <activity android:name=".PayActivity" android:exported="true">\n'
            '      <intent-filter><data android:scheme="demoapp" android:host="pay"/></intent-filter>\n'
            '    </activity>\n'
            '  </application>\n'
            '</manifest>\n',
            encoding="utf-8",
        )
        (kt_app / "app/src/main/res/values/strings.xml").write_text(
            '<resources><string name="pay_now">Pay</string><string name="only_android">OnlyA</string></resources>\n',
            encoding="utf-8",
        )
        (kt_app / "app/src/main/res/values-fa/strings.xml").write_text(
            '<resources><string name="pay_now">پرداخت</string></resources>\n',
            encoding="utf-8",
        )
        (kt_app / "app/src/main/java/demo/WalletScreen.kt").write_text(
            'package demo\n'
            'import androidx.compose.runtime.Composable\n'
            '@Composable\n'
            'fun WalletScreen(isLoading: Boolean) {\n'
            '  logEvent("purchase_success", mapOf("email" to userEmail))\n'
            '  val back = Icons.Default.ArrowBack\n'
            '  IconButton(onClick = {}, modifier = Modifier.size(32.dp)) {\n'
            '    Icon(back, contentDescription = null)\n'
            '  }\n'
            '  Text("پرداخت سریع", textAlign = TextAlign.Left, color = Color(0xFF123456))\n'
            '}\n',
            encoding="utf-8",
        )
        (kt_app / ".mobile-review.json").write_text(
            json.dumps({"domain": "fintech", "hasAuth": True}), encoding="utf-8"
        )

        kt_full = json.loads(run(PY, SCRIPT, "--dir", kt_app, "--json"))
        assert kt_full["topology"]["topology"] == "kotlin-android"
        assert kt_full["topology"]["targetPlatforms"] == ["android"]
        assert "jetpack-compose" in kt_full["topology"]["uiFrameworks"]
        assert kt_full["rtlActive"] is True and kt_full["persianActive"] is True
        kt_rules = {f["rule"] for f in kt_full["findings"]}
        assert {
            "android_cleartext_traffic",
            "android_exported_no_perm",
            "android_missing_flag_secure",
            "android_outdated_target_sdk",
            "directional_icon_no_rtl_mirror",
            "icon_missing_a11y_label",
            "icon_png_raster_assets",
            "touch_target_too_small",
            "physical_direction_layout",
            "analytics_pii_leak",
            "screen_incomplete_states",
        } <= kt_rules
        # Surgical single-domain --focus icons must return ONLY icons module findings!
        kt_icons = json.loads(run(PY, SCRIPT, "--dir", kt_app, "--focus", "icons", "--json"))
        assert kt_icons["activeModules"] == ["icons"]
        assert kt_icons["recommendedReferences"] == ["06-iconography.md"]
        assert kt_icons["findings"] and all(f["module"] == "icons" for f in kt_icons["findings"])
        # CI gate --fail-on p0 must exit 2
        run(PY, SCRIPT, "--dir", kt_app, "--fail-on", "p0", expect_rc=2)
        # Standalone Markdown & Terminal outputs work cleanly without an AI agent
        md_out = run(PY, SCRIPT, "--dir", kt_app, "--format", "markdown")
        assert "# Mobile App Review Report (kotlin-android)" in md_out
        term_out = run(PY, SCRIPT, "--dir", kt_app)
        assert "Mobile App Review Prep (360°)" in term_out and "4-Team" not in term_out and "Team Scorecard" in term_out

        # 2. Topology 2: Pure Swift iOS (SwiftUI + Info.plist + StoreKit/Auth checks)
        ios_app = home / "swift-ios-app"
        (ios_app / "Sources").mkdir(parents=True)
        (ios_app / "Resources/en.lproj").mkdir(parents=True)
        (ios_app / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<plist version="1.0"><dict>\n'
            '<key>NSAppTransportSecurity</key><dict><key>NSAllowsArbitraryLoads</key><true/></dict>\n'
            '<key>NSCameraUsageDescription</key><string>Cam</string>\n'
            '<key>CFBundleURLTypes</key><array><dict><key>CFBundleURLSchemes</key><array><string>otherapp</string></array></dict></array>\n'
            '</dict></plist>\n',
            encoding="utf-8",
        )
        (ios_app / "Resources/en.lproj/Localizable.strings").write_text(
            '"pay_now" = "Pay";\n"only_ios" = "OnlyI";\n', encoding="utf-8"
        )
        (ios_app / "Sources/CheckoutView.swift").write_text(
            'import SwiftUI\n'
            'import StoreKit\n'
            'struct CheckoutView: View {\n'
            '  @ObservedObject var vm = CheckoutVM()\n'
            '  var body: some View {\n'
            '    let _ = DateFormatter()\n'
            '    let _ = GIDSignIn.sharedInstance\n'
            '    let _ = UserDefaults.standard.set(token, forKey: "auth_token")\n'
            '    let _ = track("purchaseSuccess")\n'
            '    Button { } label: { Image(systemName: "arrow.right") }.frame(width: 30, height: 30)\n'
            '  }\n'
            '}\n',
            encoding="utf-8",
        )
        ios_full = json.loads(run(PY, SCRIPT, "--dir", ios_app, "--json"))
        assert ios_full["topology"]["topology"] == "swift-ios"
        assert ios_full["topology"]["targetPlatforms"] == ["ios"]
        ios_rules = {f["rule"] for f in ios_full["findings"]}
        assert {
            "swift_observed_object_init",
            "swiftui_formatter_in_body",
            "ios_ats_arbitrary_loads",
            "ios_userdefaults_secret",
            "ios_missing_privacy_manifest",
            "store_social_without_apple_signin",
            "store_iap_without_restore",
            "touch_target_too_small",
            "icon_missing_a11y_label",
        } <= ios_rules

        # 3. Dual-repo Parity Check (Android <-> iOS)
        par = json.loads(run(PY, SCRIPT, "--android", kt_app, "--ios", ios_app, "--mode", "parity", "--json"))
        par_rules = {f["rule"] for f in par["findings"]}
        assert "parity_analytics_naming_drift" in par_rules
        assert "parity_deeplink_mismatch" in par_rules
        assert "parity_l10n_keys_mismatch" in par_rules
        assert ["purchase_success", "purchaseSuccess"] in par["parity"]["analytics"]["casingDrift"]

        # 4. Topology 3: KMP / Compose Multiplatform (Android + iOS)
        kmp_app = home / "kmp-cmp-app"
        for sub in ("composeApp/src/commonMain/kotlin", "composeApp/src/androidMain/kotlin", "composeApp/src/iosMain/kotlin"):
            (kmp_app / sub).mkdir(parents=True)
        (kmp_app / "composeApp/build.gradle.kts").write_text(
            'plugins { kotlin("multiplatform"); id("org.jetbrains.compose"); id("com.android.application") }\n'
            'kotlin { iosArm64(); iosSimulatorArm64() }\n',
            encoding="utf-8",
        )
        (kmp_app / "composeApp/src/commonMain/kotlin/SharedScreen.kt").write_text(
            'import android.util.Log\n'
            'expect fun platformName(): String\n'
            '@Composable fun HomeScreen() { FloatingActionButton(onClick = {}) {}; logEvent("shared_open") }\n',
            encoding="utf-8",
        )
        (kmp_app / "composeApp/src/androidMain/kotlin/Platform.android.kt").write_text(
            'actual fun platformName(): String = "Android"\n', encoding="utf-8"
        )
        kmp_full = json.loads(run(PY, SCRIPT, "--dir", kmp_app, "--json"))
        assert kmp_full["topology"]["topology"] == "kmp-multiplatform"
        assert kmp_full["topology"]["targetPlatforms"] == ["android", "ios"]
        assert "compose-multiplatform" in kmp_full["topology"]["uiFrameworks"]
        kmp_rules = {f["rule"] for f in kmp_full["findings"]}
        assert {"kmp_common_platform_import", "kmp_expect_without_actual", "cmp_android_idiom_on_ios"} <= kmp_rules
        # Shared commonMain analytics must NOT trigger false parity mismatch
        assert kmp_full["parity"]["analytics"]["sharedCount"] == 1
        assert "parity_analytics_missing" not in kmp_rules

        # 5. Topology 4: Swift on Android (Skip / Swift Android SDK)
        skip_app = home / "swift-android-app"
        (skip_app / "Sources/DemoApp").mkdir(parents=True)
        (skip_app / "Sources/DemoApp/Skip").mkdir(parents=True)
        (skip_app / "Sources/DemoApp/Skip/skip.yml").write_text("skip:\n  mode: 'transpiled'\n", encoding="utf-8")
        (skip_app / "Package.swift").write_text(
            '// swift-tools-version: 5.9\nlet deps = ["skip", "skip-ui"]\n', encoding="utf-8"
        )
        (skip_app / "Sources/DemoApp/MainView.swift").write_text(
            'import SwiftUI\n'
            'import UIKit\n'
            'struct MainView: View { var body: some View { Text("Hello") } }\n',
            encoding="utf-8",
        )
        skip_full = json.loads(run(PY, SCRIPT, "--dir", skip_app, "--json"))
        assert skip_full["topology"]["topology"] == "swift-android"
        assert skip_full["topology"]["targetPlatforms"] == ["android", "ios"]
        assert "swift-android" in skip_full["topology"]["codeStacks"]
        assert any(f["rule"] == "swift_android_unguarded_ios_api" for f in skip_full["findings"])

        # 6. Screenshots indexing, SARIF / Lint XML / JUnit ingestion, Baseline delta & Deterministic --score
        ss_dir = home / "shots"
        ss_dir.mkdir()
        (ss_dir / "home_android_dark_rtl.png").write_bytes(b"\x89PNG\r\n")
        (ss_dir / "home_ios_dark_rtl.png").write_bytes(b"\x89PNG\r\n")
        sarif_f = home / "sample.sarif"
        sarif_f.write_text(json.dumps({
            "runs": [{"tool": {"driver": {"name": "Detekt"}}, "results": [{"ruleId": "MagicNumber", "level": "warning", "message": {"text": "Avoid magic number"}, "locations": [{"physicalLocation": {"artifactLocation": {"uri": "WalletScreen.kt"}, "region": {"startLine": 7}}}]}]}]
        }), encoding="utf-8")
        lint_f = home / "lint.xml"
        lint_f.write_text('<issues><issue id="UnusedResources" severity="Warning" message="Unused"><location file="strings.xml" line="1"/></issue></issues>', encoding="utf-8")
        junit_f = home / "junit.xml"
        junit_f.write_text('<testsuite tests="10" failures="1" errors="0" skipped="0"/>', encoding="utf-8")
        base_f = home / "baseline.json"
        base_f.write_text(json.dumps(kt_full), encoding="utf-8")

        rich = json.loads(run(
            PY, SCRIPT, "--dir", kt_app,
            "--screenshots", ss_dir, "--sarif", sarif_f, "--lint-xml", lint_f, "--junit", junit_f,
            "--baseline", base_f, "--json"
        ))
        assert rich["screenshots"]["count"] == 2 and rich["screenshots"]["pairedScreens"] == ["home"]
        assert rich["externalReports"]["findingsCount"] == 2 and rich["externalReports"]["junit"]["failures"] == 1
        assert rich["baseline"]["scoreDelta"] == 0 and rich["baseline"]["resolvedCount"] == 0

        graded = json.loads(run(
            PY, SCRIPT, "--score", json.dumps({"engineering": 92, "icons": 84, "product": None}),
            "--majors", '["icons"]', "--json"
        ))
        assert graded["dimensions"]["icons"] == 69 and "product" in graded["naDimensions"]
        assert graded["qualityIndex"] == 70 and graded["gateApplied"] is True

        # 6b. Security regression: symlinks escaping project root must be skipped & never read
        outside_secret = home / "outside_secret.kt"
        outside_secret.write_text('val apiKey = "sk_live_ESCAPE_TEST_SECRET_1234567890"\n', encoding="utf-8")
        escape_link = kt_app / "app/src/main/java/demo/LeakLink.kt"
        escape_link.symlink_to(outside_secret)
        sec_check = json.loads(run(PY, SCRIPT, "--dir", kt_app, "--focus", "security-store", "--json"))
        assert "ESCAPE_TEST_SECRET" not in json.dumps(sec_check)
        escape_link.unlink()

        # 6c. New v1.1.0 modules: states-lists, motion (Compose/CMP Skiko + SwiftUI), and database (Room + SQLDelight + SwiftData)
        deep_app = home / "deep-mobile-app"
        for sub in ("composeApp/src/commonMain/kotlin", "composeApp/src/commonMain/sqldelight/demo", "composeApp/src/androidMain", "iosApp/Sources"):
            (deep_app / sub).mkdir(parents=True)
        (deep_app / "composeApp/build.gradle.kts").write_text(
            'plugins { kotlin("multiplatform"); id("org.jetbrains.compose"); id("com.android.application"); id("app.cash.sqldelight") }\n'
            'kotlin { iosArm64() }\n',
            encoding="utf-8",
        )
        (deep_app / "composeApp/src/androidMain/AndroidManifest.xml").write_text('<manifest><application/></manifest>\n', encoding="utf-8")
        (deep_app / "composeApp/src/commonMain/kotlin/FeedScreen.kt").write_text(
            'package demo\n'
            '@Composable\n'
            'fun FeedScreen(isLoading: Boolean, isError: Boolean, items: LazyPagingItems<String>) {\n'
            '  val inf = rememberInfiniteTransition()\n'
            '  val shimmerBrush = Brush.linearGradient(listOf(Color.Gray, Color.White))\n'
            '  Box(Modifier.offset(x = animatedOffset).alpha(animatedAlpha))\n'
            '  val trans = AnimatedContentTransitionScope.SlideDirection.Left\n'
            '  LazyColumn {\n'
            '    items(list) { AsyncImage(model = it, contentDescription = null) }\n'
            '  }\n'
            '}\n'
            '@Entity(tableName = "orders", foreignKeys = [ForeignKey(entity = User::class, parentColumns = ["id"], childColumns = ["userId"])])\n'
            'data class OrderEntity(val id: Long, val userId: Long, val totalPrice: Double, val avatarImage: ByteArray)\n'
            '@Database(entities = [OrderEntity::class], version = 2, exportSchema = false)\n'
            'abstract class AppDb { fun build() { allowMainThreadQueries(); fallbackToDestructiveMigration() } }\n',
            encoding="utf-8",
        )
        (deep_app / "composeApp/src/commonMain/sqldelight/demo/1.sqm").write_text(
            'CREATE TABLE wallet_tx (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), amount REAL);\n'
            'ALTER TABLE wallet_tx ADD COLUMN currency TEXT NOT NULL;\n',
            encoding="utf-8",
        )
        (deep_app / "iosApp/Sources/FeedSwiftView.swift").write_text(
            'import SwiftUI\n'
            'import SwiftData\n'
            '@Model class SavedOrder { var id: String = ""; var totalAmount: Double = 0; var photoData: Data = Data() }\n'
            'struct FeedSwiftView: View {\n'
            '  var body: some View {\n'
            '    LazyVStack {\n'
            '      ForEach(items) { item in Text(item).shadow(radius: 4) }\n'
            '    }.animation(.easeInOut)\n'
            '    Circle().animation(.linear.repeatForever(autoreverses: false), value: flag)\n'
            '  }\n'
            '}\n',
            encoding="utf-8",
        )
        sl_res = json.loads(run(PY, SCRIPT, "--dir", deep_app, "--focus", "states-lists", "--json"))
        sl_rules = {f["rule"] for f in sl_res["findings"]}
        assert {"list_missing_content_type", "paging_incomplete_load_state", "image_missing_placeholder_error", "screen_error_missing_retry", "screen_missing_pull_to_refresh"} <= sl_rules
        assert sl_res["screenInventory"] and sl_res["screenInventory"][0]["hasListPaging"] is True

        mo_res = json.loads(run(PY, SCRIPT, "--dir", deep_app, "--focus", "motion", "--json"))
        mo_rules = {f["rule"] for f in mo_res["findings"]}
        assert {
            "motion_infinite_transition_leak",
            "motion_offset_recomposition",
            "motion_alpha_scale_recomposition",
            "motion_shimmer_brush_alloc",
            "motion_rtl_physical_slide",
            "motion_missing_reduce_motion",
            "motion_missing_predictive_back",
            "swiftui_deprecated_implicit_animation",
            "swiftui_repeat_forever_leak",
            "swiftui_blur_shadow_in_list",
        } <= mo_rules

        db_res = json.loads(run(PY, SCRIPT, "--dir", deep_app, "--focus", "database", "--json"))
        db_rules = {f["rule"] for f in db_res["findings"]}
        assert {
            "db_destructive_migration",
            "db_room_main_thread_queries",
            "db_export_schema_false",
            "db_foreign_key_unindexed",
            "db_float_money_column",
            "db_blob_media_column",
            "db_alter_not_null_no_default",
            "db_swiftdata_unversioned_model",
            "db_sqldelight_missing_verify",
        } <= db_rules
        assert len(db_res["dbInventory"]["tables"]) >= 3 and len(db_res["dbInventory"]["migrations"]) >= 1

        # 6d. v1.2.0 OSS integrations: --auto-reports (ComposeMetrics, Gitleaks, Trivy, MobSF, SARIF, Lint, JUnit, Snapshots), --doctor & safe --run-tools
        oss_app = home / "oss-integration-app"
        for sub in (
            "app/src/main/java/demo",
            "build/reports/compose_metrics",
            "reports",
            "app/src/test/snapshots",
        ):
            (oss_app / sub).mkdir(parents=True)
        (oss_app / "app/build.gradle.kts").write_text('plugins { id("com.android.application") }\n', encoding="utf-8")
        (oss_app / "app/src/main/java/demo/Clean.kt").write_text("package demo\nfun ok() = 1\n", encoding="utf-8")
        (oss_app / "app/src/test/snapshots/feed_android_dark.png").write_bytes(b"\x89PNG\r\n")
        (oss_app / "build/reports/compose_metrics/app-classes.txt").write_text(
            "unstable class FeedUiState {\n  unstable val items: List<String>\n}\n", encoding="utf-8"
        )
        (oss_app / "build/reports/compose_metrics/app-composables.txt").write_text(
            "restartable fun FeedRow(\n  unstable state: FeedUiState\n)\n", encoding="utf-8"
        )
        (oss_app / "reports/gitleaks.json").write_text(
            json.dumps([{"RuleID": "generic-api-key", "File": "Config.kt", "StartLine": 12, "Description": "Generic API Key"}]),
            encoding="utf-8",
        )
        (oss_app / "reports/trivy.json").write_text(
            json.dumps({"Results": [{"Target": "gradle.lockfile", "Vulnerabilities": [{"VulnerabilityID": "CVE-2026-0001", "PkgName": "demo-lib", "InstalledVersion": "1.0.0", "FixedVersion": "1.0.2", "Severity": "HIGH"}]}]}),
            encoding="utf-8",
        )
        (oss_app / "reports/mobsf.json").write_text(
            json.dumps({"manifest_analysis": [{"rule": "android_debug", "severity": "warning", "title": "Backup enabled"}]}),
            encoding="utf-8",
        )
        (oss_app / "reports/detekt.sarif").write_text(
            json.dumps({"runs": [{"tool": {"driver": {"name": "Detekt"}}, "results": [{"ruleId": "LongMethod", "level": "warning", "message": {"text": "Too long"}, "locations": [{"physicalLocation": {"artifactLocation": {"uri": "Clean.kt"}, "region": {"startLine": 2}}}]}]}]}),
            encoding="utf-8",
        )
        auto_res = json.loads(run(PY, SCRIPT, "--dir", oss_app, "--auto-reports", "--json"))
        ext_r = auto_res["externalReports"]
        assert auto_res["screenshots"]["count"] == 1
        assert ext_r["composeMetrics"]["unstableClasses"] == ["FeedUiState"]
        assert ext_r["composeMetrics"]["nonSkippableComposables"] == ["FeedRow"]
        assert {"ComposeMetrics", "Gitleaks", "Trivy", "MobSF", "Detekt"} <= set(ext_r["tools"].keys())
        # --fail-on p0 must trigger on external Gitleaks P0 even when built-in static findings are 0
        run(PY, SCRIPT, "--dir", oss_app, "--auto-reports", "--fail-on", "p0", expect_rc=2)
        oss_term = run(PY, SCRIPT, "--dir", oss_app, "--auto-reports")
        assert "OSS & External Reports" in oss_term and "1 unstable class(es)" in oss_term
        oss_md = run(PY, SCRIPT, "--dir", oss_app, "--auto-reports", "--format", "markdown")
        assert "## OSS & External Reports" in oss_md and "Compose Compiler Metrics" in oss_md

        # --doctor card & JSON (Android-only topology excludes iOS-only swiftlint/periphery)
        doc_json = json.loads(run(PY, SCRIPT, "--dir", oss_app, "--doctor", "--json"))
        doc_ids = {t["id"] for t in doc_json["tools"]}
        assert "detekt" in doc_ids and "gitleaks" in doc_ids and "periphery" not in doc_ids
        doc_term = run(PY, SCRIPT, "--dir", oss_app, "--doctor")
        assert "Mobile Review · OSS Tool Doctor" in doc_term

        # --run-tools: unknown tool rejected; mock allowlisted binary executed safely with shell=False
        run(PY, SCRIPT, "--dir", oss_app, "--run-tools", "rm -rf /", expect_rc=1)
        fake_bin = home / "fake-bin"
        fake_bin.mkdir()
        fake_gl = fake_bin / "gitleaks"
        fake_gl.write_text(
            "#!/bin/sh\n"
            "out=''\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = '--report-path' ]; then out=\"$2\"; shift 2; else shift; fi\n"
            "done\n"
            "printf '[{\"RuleID\":\"mock-secret\",\"File\":\"A.kt\",\"StartLine\":1,\"Description\":\"Mock leak\"}]' > \"$out\"\n",
            encoding="utf-8",
        )
        fake_gl.chmod(0o755)
        rt_env = dict(env)
        rt_env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
        p_rt = subprocess.run(
            [PY, str(SCRIPT), "--dir", str(oss_app), "--run-tools", "gitleaks", "--json"],
            cwd=ROOT, env=rt_env, capture_output=True, text=True, timeout=60,
        )
        assert p_rt.returncode == 0, p_rt.stderr
        rt_data = json.loads(p_rt.stdout)
        assert rt_data["externalReports"]["runTools"][0]["status"] == "ok"
        assert any(f["rule"] == "mock-secret" for f in rt_data["externalReports"]["findings"])

        # 6b. Release binary hardening (`release-binary`) & Testing/QA gate (`testing-qa`)
        rel_app = home / "release-hardening-app"
        (rel_app / "app/src/main/kotlin/demo").mkdir(parents=True)
        (rel_app / "iosApp/iosApp.xcodeproj").mkdir(parents=True)
        (rel_app / "app/build.gradle.kts").write_text(
            'plugins { id("com.android.application") }\n'
            'android { buildTypes { release { isMinifyEnabled = true } } }\n',
            encoding="utf-8",
        )
        (rel_app / "app/proguard-rules.pro").write_text(
            "-dontobfuscate\n-keep class com.demo.** { *; }\n",
            encoding="utf-8",
        )
        (rel_app / "iosApp/iosApp.xcodeproj/project.pbxproj").write_text(
            '0123456789ABCDEF01234567 /* Release */ = {\n'
            '  isa = XCBuildConfiguration;\n'
            '  buildSettings = {\n'
            '    COPY_PHASE_STRIP = YES;\n'
            '    DEBUG_INFORMATION_FORMAT = dwarf;\n'
            '  };\n'
            '  name = Release;\n'
            '};\n',
            encoding="utf-8",
        )
        (rel_app / "app/src/main/kotlin/demo/Main.kt").write_text("package demo\nfun main() {}\n", encoding="utf-8")
        rel_res = json.loads(run(PY, SCRIPT, "--dir", rel_app, "--focus", "release-binary,testing-qa", "--json"))
        rel_rules = {f["rule"] for f in rel_res["findings"]}
        assert "r8_dontobfuscate" in rel_rules
        assert "ios_release_copy_phase_strip_on" in rel_rules
        assert "ios_release_no_dsym" in rel_rules
        assert "qa_no_unit_tests" in rel_rules

        # 7. Standalone `cli`-only install (no AI agents) + root `--clients cli` + full 4-client install
        run("sh", "install.sh", "--only", "mobile-app-review", "--clients", "cli")
        cli_bin = home / ".local/bin/mobile-review-prep"
        assert cli_bin.exists()
        assert run(str(cli_bin), "--version").strip() == "mobile-review-prep 1.3.1"
        assert "RTL Mirroring" in run(str(cli_bin), "--checklist", "icons")
        assert not (home / ".gemini/config/skills/mobile-app-review").exists()
        assert not (home / ".cursor/skills/mobile-app-review").exists()

        run("sh", "install.sh", "--only", "mobile-app-review", "--clients", "all", "--force")
        for skill_root in (
            home / ".gemini/config/skills/mobile-app-review",
            home / ".cursor/skills/mobile-app-review",
            home / ".agents/skills/mobile-app-review",
            home / ".claude/skills/mobile-app-review",
        ):
            assert (skill_root / "SKILL.md").is_file()
            assert len(list((skill_root / "references").glob("*.md"))) == 17
            assert (skill_root / "scripts/mobile-review-prep.py").is_file()

        print("OK  mobile-app-review v1.3.1 (4 topologies, 17 modules incl. release-binary & testing-qa, --auto-reports, ComposeMetrics/Gitleaks/Trivy/MobSF, --doctor, --run-tools, parity, symlink & missing-dir guards)")


if __name__ == "__main__":
    main()
