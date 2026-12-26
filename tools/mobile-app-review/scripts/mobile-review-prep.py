#!/usr/bin/env python3
"""Zero-dependency 360-degree Mobile App Review CLI (Android, iOS, KMP/CMP & Swift-Android).

Works standalone in any terminal or CI pipeline (no AI agent required) AND as the
zero-token pre-scanner & deterministic grader for the `mobile-app-review` Agent Skill.
Python 3.9+ standard library only. Strictly offline & read-only.
"""

__version__ = "1.3.1"

import argparse
from collections import Counter, defaultdict
import fnmatch
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# --- Focus Modules (11 Core Domains + Cross-Platform Parity) ---

FOCUS_MODULES = {
    "engineering": {
        "ref": "01-engineering-architecture.md",
        "team": "engineering",
        "weight": 15,
        "title": "Engineering & Architecture",
    },
    "security-store": {
        "ref": "02-security-privacy-store.md",
        "team": "security_store",
        "weight": 18,
        "title": "Security, Privacy & Store Compliance",
    },
    "performance": {
        "ref": "03-performance-stability.md",
        "team": "engineering",
        "weight": 10,
        "title": "Performance & Stability",
    },
    "ui-ux": {
        "ref": "04-design-ui-ux-native.md",
        "team": "design_ux",
        "weight": 10,
        "title": "UI/UX & Native Idioms",
    },
    "components": {
        "ref": "05-components-placement.md",
        "team": "design_ux",
        "weight": 9,
        "title": "Components & Placement",
    },
    "icons": {
        "ref": "06-iconography.md",
        "team": "design_ux",
        "weight": 6,
        "title": "Iconography & Signifiers",
    },
    "product": {
        "ref": "07-product-monetization.md",
        "team": "product_growth",
        "weight": 8,
        "title": "Product & Monetization",
    },
    "marketing": {
        "ref": "08-marketing-growth-analytics.md",
        "team": "product_growth",
        "weight": 7,
        "title": "Marketing, Growth & Analytics",
    },
    "psychology": {
        "ref": "09-psychology-ethics.md",
        "team": "product_growth",
        "weight": 6,
        "title": "UX Psychology & Ethics",
    },
    "a11y-rtl": {
        "ref": "10-accessibility-rtl-l10n.md",
        "team": "design_ux",
        "weight": 7,
        "title": "Accessibility, i18n & RTL",
    },
    "chaos": {
        "ref": "11-realworld-device-chaos.md",
        "team": "engineering",
        "weight": 4,
        "title": "Real-World & Chaos Resilience",
    },
    "states-lists": {
        "ref": "13-states-shimmers-lists-paging.md",
        "team": "engineering",
        "weight": 8,
        "title": "Screen States, Shimmers, Lists & Paging",
    },
    "motion": {
        "ref": "14-animations-jank-motion.md",
        "team": "design_ux",
        "weight": 7,
        "title": "Animations, Jank & Motion Design",
    },
    "database": {
        "ref": "15-database-tables-migrations.md",
        "team": "engineering",
        "weight": 8,
        "title": "Database Tables & Migrations",
    },
    "release-binary": {
        "ref": "16-release-binary-packaging.md",
        "team": "security_store",
        "weight": 9,
        "title": "Release Binary & Packaging (R8 / iOS Strip)",
    },
    "testing-qa": {
        "ref": "17-testing-architecture-and-device-qa.md",
        "team": "engineering",
        "weight": 8,
        "title": "Testing, Arch Guards & Device QA",
    },
    "parity": {
        "ref": "12-cross-platform-parity.md",
        "team": "product_growth",
        "weight": 0,  # Included dynamically when dual-platform parity is scored
        "title": "Cross-Platform Parity (Android <-> iOS)",
    },
}

MODULE_ORDER = list(FOCUS_MODULES.keys())

TEAM_LABELS = {
    "engineering": "Engineering & Performance",
    "security_store": "Security, Privacy & Store",
    "design_ux": "Design, UI/UX, Icons & a11y",
    "product_growth": "Product, Growth & Psychology",
}

PRESET_MODES = {
    "quick": ["engineering", "security-store", "performance", "database", "a11y-rtl"],
    "tech": ["engineering", "security-store", "performance", "states-lists", "database", "chaos", "testing-qa"],
    "design": ["ui-ux", "components", "icons", "motion", "states-lists", "a11y-rtl"],
    "growth": ["product", "marketing", "psychology"],
    "release": ["security-store", "performance", "states-lists", "database", "marketing", "chaos", "release-binary", "testing-qa"],
    "parity": ["parity"],
    "full": [m for m in MODULE_ORDER if m != "parity"],
}

DEDUCTION_BLOCKER = 35
DEDUCTION_MAJOR = 15
DEDUCTION_MINOR = 5
DEDUCTION_NIT = 1
SEV_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

IGNORED_DIRS = {
    ".git",
    ".gradle",
    ".idea",
    ".kotlin",
    ".build",
    ".swiftpm",
    ".skip",
    ".venv",
    "venv",
    "node_modules",
    "build",
    "DerivedData",
    "Pods",
    "Carthage",
    "dist",
    "target",
    "__pycache__",
    "graphify-out",
    ".handoffs",
}

SOURCE_EXTS = {".kt", ".kts", ".java", ".swift", ".m", ".mm", ".h", ".xml", ".plist", ".xcprivacy", ".strings", ".xcstrings", ".entitlements", ".yml", ".yaml", ".env", ".json", ".gradle", ".sq", ".sqm", ".sql", ".pro", ".pbxproj", ".xcconfig"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_SCAN_BYTES = 512 * 1024
MAX_REPORT_BYTES = 20 * 1024 * 1024
MAX_CACHE_BYTES = 32 * 1024 * 1024
_TEXT_CACHE = {}
_TEXT_CACHE_BYTES = 0

PERSIAN_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# --- Styling & ANSI Box Helpers ---


class Style:
    def __init__(self, enabled):
        self.enabled = enabled

    def _w(self, code, text):
        return f"\x1b[{code}m{text}\x1b[0m" if self.enabled else str(text)

    def bold(self, t): return self._w("1", t)
    def dim(self, t): return self._w("2", t)
    def red(self, t): return self._w("1;31", t)
    def green(self, t): return self._w("1;32", t)
    def yellow(self, t): return self._w("1;33", t)
    def cyan(self, t): return self._w("1;36", t)
    def white(self, t): return self._w("1;37", t)
    def gray(self, t): return self._w("90", t)


def make_style(color_mode="auto"):
    if color_mode == "always":
        return Style(True)
    if color_mode == "never" or os.environ.get("NO_COLOR") is not None:
        return Style(False)
    return Style(sys.stdout.isatty())


def vis_len(text):
    clean = ANSI_RE.sub("", str(text))
    # Approximate wide glyphs (emojis) as 2 columns for neat card borders
    w = 0
    for ch in clean:
        w += 2 if ord(ch) > 0x1F000 else 1
    return w


def card_top(title, right_text, st, width=82):
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title, st, width=82):
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_row(label, value, st, label_w=13):
    return f"{st.gray('│')}  {st.dim(f'{label:<{label_w}}')} {value}"


def card_line(text, st):
    return f"{st.gray('│')}  {text}"


def card_end(text, st):
    return f"{st.gray('╰─')} {text}"


def render_bar(score, width, st):
    filled = max(0, min(width, round(score / 100.0 * width)))
    bar = "█" * filled + "░" * (width - filled)
    col = st.green if score >= 85 else (st.yellow if score >= 65 else st.red)
    return f"{st.gray('[')}{col(bar)}{st.gray(']')}"


# --- Config & File Collection ---


def load_project_config(root, config_path=None, disabled=False):
    cfg = {
        "present": False,
        "path": None,
        "hasMd": (root / ".mobile-review.md").is_file(),
        "domain": "general",
        "rtlSupport": "auto",
        "persianDigits": "auto",
        "hasIap": "auto",
        "hasAuth": "auto",
        "hasAds": "auto",
        "designSystem": {},
        "analyticsWrappers": [],
        "ignorePaths": [],
        "ignoreRules": [],
        "warning": None,
    }
    if disabled:
        return cfg
    cpath = Path(config_path) if config_path else (root / ".mobile-review.json")
    if not cpath.is_file():
        return cfg
    cfg["present"] = True
    cfg["path"] = str(cpath.name)
    try:
        raw = json.loads(cpath.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(raw, dict):
            cfg["warning"] = "Config must be a JSON object"
            return cfg
        for key in ("domain", "rtlSupport", "persianDigits", "hasIap", "hasAuth", "hasAds"):
            if key in raw:
                cfg[key] = raw[key]
        if isinstance(raw.get("designSystem"), dict):
            cfg["designSystem"] = raw["designSystem"]
        for lkey in ("analyticsWrappers", "ignorePaths", "ignoreRules"):
            if isinstance(raw.get(lkey), list):
                cfg[lkey] = [str(x) for x in raw[lkey]]
    except Exception as exc:
        cfg["warning"] = f"Failed to parse {cpath.name}: {exc}"
    return cfg


def is_ignored_path(rel_posix, ignore_globs):
    for pat in ignore_globs:
        if fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(Path(rel_posix).name, pat):
            return True
    return False


def is_test_path(rel_posix):
    low = rel_posix.lower()
    parts = set(low.split("/"))
    if parts & {"test", "tests", "androidtest", "androidhosttest", "androidunittest", "commontest", "iostest", "uitests", "unittests", "fixtures", "mocks"}:
        return True
    name = Path(low).name
    return any(name.endswith(s) for s in ("test.kt", "tests.kt", "spec.kt", "test.swift", "tests.swift", "spec.swift", "test.java"))


def _is_within_root(path_obj, root_resolved):
    try:
        resolved = path_obj.resolve()
        return resolved == root_resolved or root_resolved in resolved.parents
    except OSError:
        return False


def walk_project_files(root, path_filters=None, ignore_globs=None):
    root = Path(root).resolve()
    ignore_globs = ignore_globs or []
    files = []
    skipped_ignored = 0
    if not root.exists():
        return files, skipped_ignored

    if path_filters:
        candidates = []
        for pf in path_filters:
            p = Path(pf)
            if not p.is_absolute():
                p = root / pf
            if p.is_symlink() or not _is_within_root(p, root):
                continue
            p = p.resolve()
            if p.is_file():
                candidates.append(p)
            elif p.is_dir():
                for dp, dns, fns in os.walk(p):
                    dns[:] = [d for d in dns if d not in IGNORED_DIRS and not (Path(dp) / d).is_symlink()]
                    for fn in fns:
                        fp = Path(dp) / fn
                        if not fp.is_symlink() and _is_within_root(fp, root):
                            candidates.append(fp)
        seen = set()
        for fp in candidates:
            if fp in seen:
                continue
            seen.add(fp)
            try:
                rel = fp.relative_to(root).as_posix()
            except ValueError:
                rel = fp.name
            if is_ignored_path(rel, ignore_globs):
                skipped_ignored += 1
                continue
            files.append((fp, rel))
        return files, skipped_ignored

    for dp, dns, fns in os.walk(root):
        dp_path = Path(dp)
        # Record .xcodeproj/.xcworkspace markers from `dns` without extra os.listdir()
        next_dns = []
        for d in sorted(dns):
            if d in IGNORED_DIRS:
                continue
            d_path = dp_path / d
            if d_path.is_symlink():
                continue
            if d.endswith(".xcodeproj") or d.endswith(".xcworkspace"):
                rel_m = d_path.relative_to(root).as_posix()
                files.append((d_path, rel_m))
                if d.endswith(".xcodeproj"):
                    pbx = d_path / "project.pbxproj"
                    if pbx.is_file() and not pbx.is_symlink() and _is_within_root(pbx, root):
                        rel_pbx = pbx.relative_to(root).as_posix()
                        if not is_ignored_path(rel_pbx, ignore_globs):
                            files.append((pbx, rel_pbx))
            else:
                next_dns.append(d)
        dns[:] = next_dns
        for fn in sorted(fns):
            fp = dp_path / fn
            if fp.is_symlink() or not _is_within_root(fp, root):
                continue
            rel = fp.relative_to(root).as_posix()
            if is_ignored_path(rel, ignore_globs):
                skipped_ignored += 1
                continue
            files.append((fp, rel))
    return files, skipped_ignored


def read_text_safe(path):
    global _TEXT_CACHE_BYTES
    key = str(path)
    if key in _TEXT_CACHE:
        return _TEXT_CACHE[key]
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        sz = path.stat().st_size
        if sz > MAX_SCAN_BYTES:
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
        if _TEXT_CACHE_BYTES + sz <= MAX_CACHE_BYTES:
            _TEXT_CACHE[key] = text
            _TEXT_CACHE_BYTES += sz
        return text
    except OSError:
        return ""


def strip_line_comment(line, ext):
    s = line.strip()
    if ext in {".kt", ".kts", ".java", ".swift", ".m", ".mm", ".h", ".gradle"}:
        if s.startswith("//") or s.startswith("/*") or s.startswith("*"):
            return ""
    elif ext in {".xml", ".plist", ".xcprivacy", ".entitlements"}:
        if s.startswith("<!--"):
            return ""
    return line


# --- Orthogonal 3-Axis Topology Detection ---


def detect_topology(roots_info):
    """Decouple targetPlatforms, codeStacks, and uiFrameworks across all 4 mobile topologies."""
    target_platforms = set()
    code_stacks = set()
    ui_frameworks = set()
    has_persian_arabic = False
    has_iap_signal = False
    has_auth_signal = False
    has_ads_signal = False
    has_fastlane_meta = False
    has_privacy_manifest = False

    for entry in roots_info:
        hint_platform = entry.get("hint")  # "android", "ios", or None
        if hint_platform in ("android", "ios"):
            target_platforms.add(hint_platform)
        for fp, rel in entry["files"]:
            low = rel.lower()
            name = fp.name
            ext = fp.suffix.lower()

            if "fastlane/metadata/" in low:
                has_fastlane_meta = True
            if name == "AndroidManifest.xml":
                target_platforms.add("android")
            if name == "Info.plist" or name.endswith(".xcodeproj") or name.endswith(".xcworkspace"):
                target_platforms.add("ios")
            if name == "PrivacyInfo.xcprivacy":
                target_platforms.add("ios")
                has_privacy_manifest = True
            if name in ("skip.yml", "Skip.env"):
                code_stacks.add("swift-android")
                target_platforms.add("android")
                target_platforms.add("ios")
            if "/commonmain/" in f"/{low}" or "/iosmain/" in f"/{low}" or "/applemain/" in f"/{low}":
                code_stacks.add("kmp")
                if "/iosmain/" in f"/{low}" or "/applemain/" in f"/{low}":
                    target_platforms.add("ios")
            if "/androidmain/" in f"/{low}":
                code_stacks.add("kmp")
                target_platforms.add("android")
            if "/res/layout/" in f"/{low}" and ext == ".xml":
                ui_frameworks.add("android-views-xml")
                target_platforms.add("android")

            if ext not in SOURCE_EXTS or not fp.is_file():
                continue
            text = read_text_safe(fp)
            if not text:
                continue

            if not has_persian_arabic and PERSIAN_ARABIC_RE.search(text):
                has_persian_arabic = True

            if ext in (".gradle", ".kts"):
                if re.search(r"com\.android\.(application|library)", text):
                    target_platforms.add("android")
                if re.search(r'kotlin\s*\(\s*["\']multiplatform["\']\s*\)|org\.jetbrains\.kotlin\.multiplatform', text):
                    code_stacks.add("kmp")
                if re.search(r"iosX64|iosArm64|iosSimulatorArm64|cocoapods", text):
                    target_platforms.add("ios")
                if "org.jetbrains.compose" in text or "compose.multiplatform" in text:
                    code_stacks.add("compose-multiplatform")
                    ui_frameworks.add("compose-multiplatform")
                if "androidx.compose" in text or "compose = true" in text:
                    ui_frameworks.add("jetpack-compose")
                    target_platforms.add("android")

            if name == "Package.swift":
                if re.search(r"skip|skip-ui|skip-fuse|swift-android|Android", text):
                    code_stacks.add("swift-android")
                    target_platforms.add("android")
                if re.search(r"\.iOS\(", text):
                    target_platforms.add("ios")

            if ext in (".kt", ".java"):
                if "/commonmain/" not in f"/{low}" and "/iosmain/" not in f"/{low}":
                    code_stacks.add("kotlin-android")
                if "@Composable" in text:
                    if "/commonmain/" in f"/{low}" or "org.jetbrains.compose" in text:
                        ui_frameworks.add("compose-multiplatform")
                    else:
                        ui_frameworks.add("jetpack-compose")
                if re.search(r"BillingClient|com\.android\.billingclient|PurchaseUpdatedListener", text):
                    has_iap_signal = True
                if re.search(r"GoogleSignIn|FirebaseAuth|SignIn|LoginScreen|AuthRepository|signUp|registerAccount", text):
                    has_auth_signal = True
                if re.search(r"com\.google\.android\.gms\.ads|AdView|InterstitialAd", text):
                    has_ads_signal = True

            if ext == ".swift":
                if re.search(r"#if\s+os\(Android\)|#if\s+SKIP|import\s+SkipUI|import\s+SkipFuse|import\s+AndroidLogging", text):
                    code_stacks.add("swift-android")
                    target_platforms.add("android")
                    if "import SkipUI" in text or "#if SKIP" in text:
                        ui_frameworks.add("skipui")
                if "import SwiftUI" in text:
                    ui_frameworks.add("swiftui")
                if "import UIKit" in text:
                    ui_frameworks.add("uikit")
                if "swift-android" not in code_stacks or re.search(r"import\s+(SwiftUI|UIKit|StoreKit|Foundation)", text):
                    code_stacks.add("swift-ios")
                if re.search(r"import\s+StoreKit|SKPaymentQueue|Product\.products|Transaction\.updates", text):
                    has_iap_signal = True
                if re.search(r"ASAuthorizationAppleID|GIDSignIn|AuthView|LoginView|signIn|signUp", text):
                    has_auth_signal = True
                if re.search(r"import\s+GoogleMobileAds|GADBannerView", text):
                    has_ads_signal = True

    # Fallback target inference when manifests are absent (e.g. --paths on source files)
    if not target_platforms:
        if "kotlin-android" in code_stacks or "jetpack-compose" in ui_frameworks:
            target_platforms.add("android")
        if "swift-ios" in code_stacks or "swiftui" in ui_frameworks or "uikit" in ui_frameworks:
            target_platforms.add("ios")
        if "kmp" in code_stacks or "compose-multiplatform" in code_stacks:
            target_platforms.update({"android", "ios"})
        if "swift-android" in code_stacks:
            target_platforms.update({"android", "ios"})

    # Refine kotlin-android presence if purely KMP
    if "kmp" in code_stacks and "android" in target_platforms:
        code_stacks.add("kotlin-android")

    if "kmp" in code_stacks or "compose-multiplatform" in code_stacks:
        topology = "kmp-multiplatform"
    elif "swift-android" in code_stacks:
        topology = "swift-android"
    elif target_platforms == {"android", "ios"}:
        topology = "dual-native"
    elif "android" in target_platforms:
        topology = "kotlin-android"
    elif "ios" in target_platforms:
        topology = "swift-ios"
    else:
        topology = "unknown"

    return {
        "topology": topology,
        "targetPlatforms": sorted(target_platforms),
        "codeStacks": sorted(code_stacks),
        "uiFrameworks": sorted(ui_frameworks),
        "signals": {
            "persianOrArabicText": has_persian_arabic,
            "iap": has_iap_signal,
            "auth": has_auth_signal,
            "ads": has_ads_signal,
            "fastlaneMetadata": has_fastlane_meta,
            "privacyManifest": has_privacy_manifest,
        },
    }


# --- Static Rule Engine ---


def classify_file_role(rel_posix, topo, hint_platform=None):
    low = f"/{rel_posix.lower()}"
    if "/commonmain/" in low:
        return "kmp_common"
    if "/iosmain/" in low or "/applemain/" in low or "/iosapp/" in low:
        return "ios"
    if "/androidmain/" in low:
        return "android"
    if hint_platform in ("android", "ios"):
        return hint_platform
    ext = Path(low).suffix
    if ext in (".kt", ".java", ".gradle", ".kts", ".pro") or rel_posix.endswith("AndroidManifest.xml"):
        return "android"
    if ext in (".swift", ".m", ".mm", ".plist", ".xcprivacy", ".strings", ".xcstrings", ".entitlements", ".pbxproj", ".xcconfig"):
        if "swift-android" in topo["codeStacks"] and "/ios/" not in low and not rel_posix.endswith(("Info.plist", "PrivacyInfo.xcprivacy")):
            return "swift_shared"
        return "ios"
    return "shared"


def run_static_scans(roots_info, topo, active_modules, cfg):
    findings = []
    screen_inventory = []
    analytics_events = {"android": defaultdict(set), "ios": defaultdict(set), "shared": defaultdict(set)}
    l10n_keys = {"android": {}, "ios": {}, "android_fa": set(), "ios_fa": set()}
    deeplinks = {"android": set(), "ios": set()}
    permissions = {"android": set(), "ios": set()}
    feature_flags = {"android": set(), "ios": set(), "shared": set()}

    ignore_rules = set(cfg.get("ignoreRules", []))
    rtl_active = (
        cfg["rtlSupport"] is True
        or (cfg["rtlSupport"] == "auto" and topo["signals"]["persianOrArabicText"])
    )
    persian_active = (
        cfg["persianDigits"] is True
        or (cfg["persianDigits"] == "auto" and topo["signals"]["persianOrArabicText"])
    )
    domain = str(cfg.get("domain", "general")).lower()
    has_iap = cfg["hasIap"] is True or (cfg["hasIap"] == "auto" and topo["signals"]["iap"])
    has_auth = cfg["hasAuth"] is True or (cfg["hasAuth"] == "auto" and topo["signals"]["auth"])

    custom_wrappers = [re.escape(w) for w in cfg.get("analyticsWrappers", []) if w]
    analytics_fn_pat = "|".join(["logEvent", "trackEvent", "track", "capture", "sendEvent", "recordEvent"] + custom_wrappers)
    analytics_call_re = re.compile(rf"\b(?:{analytics_fn_pat})\s*\(\s*[\"']([A-Za-z0-9_.\-]+)[\"']")

    # Aggregate project-level signals for cross-file checks
    agg = {
        "has_apple_signin": False,
        "has_social_login_ios": False,
        "has_restore_purchase": False,
        "has_delete_account": False,
        "has_flag_secure": False,
        "has_ios_required_reason_api": False,
        "has_persian_digit_helper": False,
        "has_review_prompt": False,
        "android_target_sdk": None,
        "expect_decls": set(),
        "actual_decls": set(),
        "icon_png_files": [],
        "has_animations": False,
        "has_reduce_motion": False,
        "has_predictive_back": False,
        "motion_inventory": [],
        "db_tables": [],
        "db_migrations": [],
        "has_swiftdata_model": False,
        "has_swiftdata_versioned_schema": False,
        "has_sqldelight": False,
        "has_sqldelight_verify": False,
        "uses_ktor": False,
        "uses_retrofit": False,
        "proguard_retrofit_hits": [],
        "proguard_app_files": [],
        "has_proguard_line_numbers": False,
        "room_android_mig_versions": set(),
        "room_ios_mig_versions": set(),
        "analytics_interfaces": {},
        "qa_inventory": {
            "unitTests": 0,
            "archTests": 0,
            "migrationTests": 0,
            "snapshotTests": 0,
            "disabledTests": 0,
            "riskRegister": None,
            "crashScenarios": None,
        },
    }

    def add_finding(rule, module, severity, file_rel, line, snippet, fix, platform=None, is_test=False):
        if rule in ignore_rules:
            return
        if module not in active_modules:
            return
        findings.append({
            "rule": rule,
            "module": module,
            "severity": severity,
            "file": file_rel,
            "line": line,
            "snippet": snippet.strip()[:140],
            "fix": fix,
            "platform": platform or "shared",
            "isTest": is_test,
        })

    active = set(active_modules)
    need_parity = "parity" in active
    need_analytics = "marketing" in active or "product" in active or need_parity

    for entry in roots_info:
        hint_platform = entry.get("hint")
        prefix = f"{entry['label']}/" if entry.get("label") else ""
        for fp, rel in entry["files"]:
            rel_disp = f"{prefix}{rel}"
            low = rel.lower()
            ext = fp.suffix.lower()
            name = fp.name
            is_test = is_test_path(rel)
            role = classify_file_role(rel, topo, hint_platform)

            # Icon raster asset check (PNG icons instead of vector)
            if ext == ".png" and ("icons" in active):
                bn = name.lower()
                if (bn.startswith("ic_") or "icon" in bn) and "launcher" not in bn and "appicon" not in low and "mipmap" not in low and not is_test:
                    agg["icon_png_files"].append(rel_disp)

            # QA documentation discovery (RISK_REGISTER.md / CRASH_SCENARIOS.md)
            if ext == ".md":
                bn_md = name.lower()
                if bn_md == "risk_register.md" and not agg["qa_inventory"]["riskRegister"]:
                    agg["qa_inventory"]["riskRegister"] = rel_disp
                elif bn_md == "crash_scenarios.md" and not agg["qa_inventory"]["crashScenarios"]:
                    agg["qa_inventory"]["crashScenarios"] = rel_disp
                continue

            if ext not in SOURCE_EXTS or not fp.is_file():
                continue
            text = read_text_safe(fp)
            if not text:
                continue
            lines = text.splitlines()

            # --- Test & Architecture Guard Inventory (`testing-qa`) ---
            if is_test and ext in (".kt", ".java", ".swift"):
                agg["qa_inventory"]["unitTests"] += 1
                if re.search(r"konsist|archunit|architecture", low):
                    agg["qa_inventory"]["archTests"] += 1
                if re.search(r"migration|freshinstall.*schema|room.*schema", low):
                    agg["qa_inventory"]["migrationTests"] += 1
                if re.search(r"snapshot|roborazzi|paparazzi", low):
                    agg["qa_inventory"]["snapshotTests"] += 1
                if "testing-qa" in active:
                    for t_idx, t_raw in enumerate(lines, 1):
                        t_ln = strip_line_comment(t_raw, ext)
                        if re.search(r"@Ignore\b|@Disabled\b|\bXCTSkip\s*\(", t_ln):
                            agg["qa_inventory"]["disabledTests"] += 1
                            add_finding("qa_disabled_test", "testing-qa", "P3", rel_disp, t_idx, t_ln, "Re-enable skipped/ignored test or track with an explicit issue link instead of leaving dead tests", role, is_test=False)

            # --- Cross-file signal collection ---
            if re.search(r"ASAuthorizationAppleID|SignInWithAppleButton", text):
                agg["has_apple_signin"] = True
            if role in ("ios", "swift_shared") and re.search(r"GIDSignIn|GoogleSignIn|FBSDKLogin|LoginManager", text):
                agg["has_social_login_ios"] = True
            if re.search(r"restorePurchases|AppStore\.sync|queryPurchasesAsync", text, re.I):
                agg["has_restore_purchase"] = True
            if re.search(r"deleteAccount|delete_account|removeAccount|حذف حساب", text, re.I):
                agg["has_delete_account"] = True
            if "FLAG_SECURE" in text:
                agg["has_flag_secure"] = True
            if role in ("ios", "swift_shared") and re.search(r"UserDefaults|fileModificationDate|volumeAvailableCapacity|systemUptime", text):
                agg["has_ios_required_reason_api"] = True
            if re.search(r"persianToEnglish|toEnglishDigits|normalizeDigits|۰|٠", text) and re.search(r"replace|map|translate|Character", text):
                agg["has_persian_digit_helper"] = True
            if re.search(r"SKStoreReviewController|requestReview|ReviewManagerFactory|launchReviewFlow", text):
                agg["has_review_prompt"] = True
            if re.search(r"rememberInfiniteTransition|animateFloatAsState|animateDpAsState|AnimatedVisibility|AnimatedContent|withAnimation|\.transition\(|repeatForever|TimelineView|CADisplayLink", text):
                agg["has_animations"] = True
            if re.search(r"accessibilityReduceMotion|isReduceMotionEnabled|ANIMATOR_DURATION_SCALE|reduceMotion|prefersReducedMotion|LocalMotionDurationScale", text, re.I):
                agg["has_reduce_motion"] = True
            if 'enableOnBackInvokedCallback="true"' in text:
                agg["has_predictive_back"] = True
            if "@Model" in text and ext == ".swift":
                agg["has_swiftdata_model"] = True
            if re.search(r"VersionedSchema|SchemaMigrationPlan", text):
                agg["has_swiftdata_versioned_schema"] = True
            if "sqldelight" in text.lower() and ext in (".gradle", ".kts"):
                agg["has_sqldelight"] = True
                if "verifyMigrations" in text:
                    agg["has_sqldelight_verify"] = True

            # --- ProGuard / R8 rule files (.pro) ---
            if ext == ".pro" and ("release-binary" in active) and not is_test:
                _scan_proguard_file(text, rel_disp, active, add_finding, agg)
                continue

            # --- Xcode project / xcconfig Release binary hardening (.pbxproj / .xcconfig) ---
            if ext in (".pbxproj", ".xcconfig") and ("release-binary" in active) and not is_test:
                _scan_ios_release_build_config(text, rel_disp, ext, add_finding)
                continue

            # --- Database SQL / SQLDelight (.sq / .sqm / .sql) scans ---
            if ext in (".sq", ".sqm", ".sql") and ("database" in active) and not is_test:
                _scan_sql_schema_file(text, rel_disp, ext, role, add_finding, agg)
                continue

            # --- AndroidManifest.xml checks & parity extraction ---
            if name == "AndroidManifest.xml":
                _scan_android_manifest(text, rel_disp, active, add_finding, deeplinks, permissions)
                continue

            # --- Info.plist / Entitlements checks & parity extraction ---
            if name == "Info.plist" or ext == ".entitlements":
                _scan_ios_plist(fp, text, rel_disp, active, add_finding, deeplinks, permissions)
                continue

            # --- Localization extraction for Parity ---
            if need_parity or "a11y-rtl" in active:
                if name == "strings.xml":
                    _extract_android_strings(text, low, l10n_keys)
                elif ext == ".strings":
                    _extract_ios_strings(text, low, l10n_keys)
                elif ext == ".xcstrings":
                    _extract_ios_xcstrings(text, l10n_keys)

            # --- Gradle checks ---
            if ext in (".gradle", ".kts"):
                if re.search(r"ktor[-.]client|io\.ktor", text, re.I):
                    agg["uses_ktor"] = True
                if re.search(r"retrofit2|libs\.retrofit|com\.squareup\.retrofit2", text, re.I):
                    agg["uses_retrofit"] = True
                m_sdk = re.search(r"targetSdk(?:Version)?\s*[=\s]\s*(\d+)", text)
                if m_sdk:
                    agg["android_target_sdk"] = int(m_sdk.group(1))
                if ("security-store" in active or "release-binary" in active) and re.search(r"isMinifyEnabled\s*=\s*false|minifyEnabled\s+false", text):
                    minify_mod = "security-store" if "security-store" in active else "release-binary"
                    for idx, ln in enumerate(lines, 1):
                        if re.search(r"isMinifyEnabled\s*=\s*false|minifyEnabled\s+false", ln) and "release" in "\n".join(lines[max(0, idx - 8):idx]).lower():
                            add_finding("android_release_minify_off", minify_mod, "P1", rel_disp, idx, ln, "Enable R8 minification/obfuscation in release builds", "android")
                if "release-binary" in active and "ca-app-pub-3940256099942544" in text:
                    for idx, ln in enumerate(lines, 1):
                        if "ca-app-pub-3940256099942544" in ln:
                            ctx_r = "\n".join(lines[max(0, idx - 8):idx]).lower()
                            if "release" in ctx_r and "takeunless" not in ctx_r and "debug" not in ctx_r:
                                add_finding("release_admob_test_id", "release-binary", "P1", rel_disp, idx, ln, "Never hardcode Google AdMob test IDs in Release build configuration", "android")
                continue

            # --- Per-module IProductAnalytics copy drift tracking (`marketing`) ---
            if "marketing" in active and not is_test and ext == ".kt" and re.search(r"\binterface\s+IProductAnalytics\b", text):
                agg["analytics_interfaces"][rel_disp] = len(re.findall(r"^\s*fun\s+track\w+\s*\(", text, re.M))

            # --- Screen Inventory (Compose / Android Views / SwiftUI / UIKit) ---
            if not is_test and ("components" in active or "ui-ux" in active or "product" in active or "states-lists" in active):
                _collect_screen_inventory(text, rel_disp, ext, role, screen_inventory)

            # --- Line-by-line scanners for Kotlin / Java / Swift ---
            is_theme_file = any(k in low for k in ("theme", "color", "palette", "tokens", "designsystem"))
            in_preview = False
            in_composable = False
            in_swift_body = False
            swift_android_guard_depth = 0
            for idx, raw_line in enumerate(lines, 1):
                ln = strip_line_comment(raw_line, ext)
                if not ln:
                    continue

                # Track preview / guard scopes lightly
                if "@Preview" in ln or "#Preview" in ln or "PreviewProvider" in ln:
                    in_preview = True
                elif in_preview and re.match(r"^(?:public |private |internal )?(?:fun |struct |class )", ln.strip()):
                    if "Preview" not in ln:
                        in_preview = False

                if ext == ".kt":
                    if "@Composable" in ln:
                        in_composable = True
                    elif re.match(r"^(?:class|object|interface)\s+", ln.strip()):
                        in_composable = False

                if ext == ".swift":
                    if re.search(r"#if\s+(?:os\(iOS\)|!os\(Android\)|!SKIP|canImport\()", ln):
                        swift_android_guard_depth += 1
                    elif ln.strip().startswith("#endif") and swift_android_guard_depth > 0:
                        swift_android_guard_depth -= 1
                    if re.search(r"\bvar\s+body\s*:\s*some\s+View", ln):
                        in_swift_body = True
                    elif in_swift_body and re.match(r"^(?:func |struct |class |extension )", ln.strip()):
                        in_swift_body = False

                # --- Analytics & Feature Flag extraction ---
                if need_analytics and not is_test:
                    for m in analytics_call_re.finditer(ln):
                        ev = m.group(1)
                        bucket = "shared" if role in ("kmp_common", "swift_shared") else ("android" if role == "android" else "ios")
                        analytics_events[bucket][ev].add(rel_disp)
                    if "marketing" in active and re.search(rf"\b(?:{analytics_fn_pat}|Log\.[dviwe]|print|NSLog)\s*\(", ln):
                        if re.search(r"\b(email|phone|mobile|password|token|secret|national_?id|ssn|credit_?card)\b", ln, re.I):
                            if not re.search(r"redact|mask|private|hash", ln, re.I):
                                add_finding("analytics_pii_leak", "marketing", "P0", rel_disp, idx, ln, "Remove or redact PII before logging or sending analytics events", role)
                    if ext == ".kt" and in_composable and "marketing" in active and analytics_call_re.search(ln):
                        ctx_prev = "\n".join(lines[max(0, idx - 5):idx])
                        if not re.search(r"LaunchedEffect|onClick|onValueChange|\{\s*$", ctx_prev):
                            add_finding("analytics_in_compose_body", "marketing", "P1", rel_disp, idx, ln, "Move screen-view analytics inside LaunchedEffect to prevent duplicate fires on recomposition", role)

                if need_parity and not is_test:
                    for fm in re.finditer(r'(?:getBoolean|getString|getLong|configValue|featureFlag|isEnabled)\s*\(\s*["\']([A-Za-z0-9_.\-]+)["\']', ln):
                        bucket = "shared" if role in ("kmp_common", "swift_shared") else ("android" if role == "android" else "ios")
                        feature_flags[bucket].add(fm.group(1))

                # --- Shared Secrets Scan (security-store) ---
                if "security-store" in active and not is_test:
                    if re.search(r'(?:api[_-]?key|secret[_-]?key|client[_-]?secret|bearer\s+[A-Za-z0-9_\-.]{16,}|AIza[0-9A-Za-z_\-]{20,}|sk_live_[0-9A-Za-z]+)', ln, re.I):
                        if not re.search(r"example|placeholder|dummy|mock|BuildConfig|ProcessInfo|getenv", ln, re.I):
                            add_finding("hardcoded_secret", "security-store", "P0", rel_disp, idx, ln, "Move secrets out of source code into secure backend proxy or build-time injection", role)

                # --- Kotlin / Android / KMP Scans ---
                if ext in (".kt", ".java"):
                    if "engineering" in active and not is_test:
                        if "GlobalScope." in ln:
                            add_finding("kt_global_scope", "engineering", "P1", rel_disp, idx, ln, "Use viewModelScope or structured CoroutineScope tied to lifecycle", role)
                        if "runBlocking" in ln:
                            add_finding("kt_run_blocking", "engineering", "P1", rel_disp, idx, ln, "Avoid runBlocking in production app code; use suspend functions", role)
                        if "fallbackToDestructiveMigration" in ln:
                            add_finding("kt_destructive_migration", "engineering", "P0", rel_disp, idx, ln, "Provide explicit Room Migration instead of wiping user database", role)
                        if re.search(r"catch\s*\(\s*\w+\s*:\s*(?:Exception|Throwable)\s*\)", ln):
                            blk = "\n".join(lines[idx:min(len(lines), idx + 6)])
                            if "CancellationException" not in blk and "suspend " in "\n".join(lines[max(0, idx - 20):idx]):
                                add_finding("kt_cancellation_swallow", "engineering", "P1", rel_disp, idx, ln, "Rethrow CancellationException inside suspend catch blocks", role)
                        if "collectAsState(" in ln and "collectAsStateWithLifecycle" not in ln and role == "android":
                            add_finding("kt_flow_no_lifecycle", "engineering", "P2", rel_disp, idx, ln, "Prefer collectAsStateWithLifecycle() on Android to stop upstream work in background", "android")
                        if re.search(r"\b\w+\s*!!", ln):
                            add_finding("kt_force_unwrap", "engineering", "P2", rel_disp, idx, ln, "Replace unsafe !! operator with safe call, Elvis fallback, or requireNotNull", role)
                        # KMP commonMain purity
                        if role == "kmp_common":
                            if re.match(r"^\s*import\s+(?:android\.|java\.|platform\.UIKit|platform\.Foundation)", ln):
                                add_finding("kmp_common_platform_import", "engineering", "P0", rel_disp, idx, ln, "Move platform-specific import out of commonMain behind expect/actual or interface", "kmp_common")
                            m_exp = re.search(r"\bexpect\s+(?:class|fun|object|val|interface)\s+(\w+)", ln)
                            if m_exp:
                                agg["expect_decls"].add(m_exp.group(1))
                        elif role in ("android", "ios"):
                            m_act = re.search(r"\bactual\s+(?:class|fun|object|val|interface)\s+(\w+)", ln)
                            if m_act:
                                agg["actual_decls"].add((role, m_act.group(1)))

                    if "database" in active and not is_test:
                        if "fallbackToDestructiveMigration" in ln:
                            add_finding("db_destructive_migration", "database", "P0", rel_disp, idx, ln, "Replace fallbackToDestructiveMigration() with explicit tested Room Migration(from, to)", role)
                        if "allowMainThreadQueries" in ln:
                            add_finding("db_room_main_thread_queries", "database", "P0", rel_disp, idx, ln, "Remove allowMainThreadQueries() in production; run DB queries on Dispatchers.IO/suspend", role)
                        if re.search(r"exportSchema\s*=\s*false", ln):
                            add_finding("db_export_schema_false", "database", "P1", rel_disp, idx, ln, "Set exportSchema = true in @Database so schema JSONs are tracked and migration-tested", role)
                        if "@Entity" in ln:
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 14)])
                            m_tbl = re.search(r'tableName\s*=\s*"([^"]+)"', blk)
                            m_cls = re.search(r"\bclass\s+([A-Z]\w*)", blk)
                            tname = m_tbl.group(1) if m_tbl else (m_cls.group(1) if m_cls else Path(rel_disp).stem)
                            agg["db_tables"].append({"name": tname, "kind": "Room @Entity", "file": rel_disp, "line": idx})
                            if "foreignKeys" in blk and "indices" not in blk:
                                add_finding("db_foreign_key_unindexed", "database", "P1", rel_disp, idx, ln, f"Add `indices = [Index(...)]` on Room @Entity `{tname}` for every foreign key column", role)
                        m_mig = re.search(r"\bobject\s+\w+\s*:\s*Migration\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)|\bMigration\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", ln)
                        if m_mig:
                            agg["db_migrations"].append({"kind": "Room Migration", "file": rel_disp, "line": idx, "snippet": ln.strip()[:80]})
                            to_v = int(m_mig.group(2) or m_mig.group(4))
                            if role == "ios" or "iosdatabase" in low:
                                agg["room_ios_mig_versions"].add(to_v)
                            elif role == "android" or "androiddatabase" in low or "databasemigrations" in low:
                                agg["room_android_mig_versions"].add(to_v)
                        if "@Entity" in text:
                            if re.search(r"\b(?:val|var)\s+\w*(?:price|amount|balance|cost|fee|total|salary)\w*\s*:\s*(?:Float|Double)\b", ln, re.I):
                                add_finding("db_float_money_column", "database", "P1", rel_disp, idx, ln, "Store monetary DB columns as Long minor units (cents/rials) or fixed-scale String, never Float/Double", role)
                            if re.search(r"\b(?:val|var)\s+\w*(?:image|photo|avatar|video|pdf|thumbnail)\w*\s*:\s*ByteArray\b", ln, re.I):
                                add_finding("db_blob_media_column", "database", "P2", rel_disp, idx, ln, "Store large media files on disk and persist file path/URI in DB instead of BLOB ByteArray", role)

                    if "security-store" in active and not is_test:
                        if re.search(r"getSharedPreferences|PreferenceManager\.getDefaultSharedPreferences", ln):
                            ctx = "\n".join(lines[max(0, idx - 2):min(len(lines), idx + 5)])
                            if re.search(r"token|secret|password|auth|session|jwt|pin", ctx, re.I) and "EncryptedSharedPreferences" not in ctx:
                                add_finding("shared_prefs_secret", "security-store", "P0", rel_disp, idx, ln, "Store tokens/secrets in Android Keystore / EncryptedSharedPreferences, never plain SharedPreferences", "android")
                        if "addJavascriptInterface" in ln or "setAllowFileAccess(true)" in ln or "allowFileAccess = true" in ln:
                            add_finding("android_webview_unsafe", "security-store", "P1", rel_disp, idx, ln, "Restrict WebView file access and audit @JavascriptInterface origin allowlist", "android")

                    if "performance" in active and not is_test:
                        if re.search(r"\bitems\s*\([^)]*\)\s*\{", ln) and "key" not in ln:
                            ctx_prev = "\n".join(lines[max(0, idx - 8):idx])
                            if "LazyColumn" in ctx_prev or "LazyRow" in ctx_prev or "LazyVerticalGrid" in ctx_prev:
                                add_finding("compose_lazy_no_key", "performance", "P2", rel_disp, idx, ln, "Supply stable key = { it.id } in Lazy lists to prevent state/animation bugs & recomposition", role)

                    if "states-lists" in active and not is_test and not in_preview:
                        if re.search(r"\bitems\s*\([^)]*\)\s*\{", ln) and "contentType" not in ln:
                            ctx_prev = "\n".join(lines[max(0, idx - 8):idx])
                            if "LazyColumn" in ctx_prev or "LazyRow" in ctx_prev or "LazyVerticalGrid" in ctx_prev:
                                add_finding("list_missing_content_type", "states-lists", "P2", rel_disp, idx, ln, "Provide contentType = { ... } in LazyColumn/LazyRow items for optimal composition reuse", role)
                        if "collectAsLazyPagingItems" in ln or "LazyPagingItems" in ln:
                            if "LoadState.Error" not in text or "loadState.append" not in text:
                                add_finding("paging_incomplete_load_state", "states-lists", "P1", rel_disp, idx, ln, "Handle refresh + append LoadState.Loading and LoadState.Error with inline footer Retry", role)
                        if re.search(r"\b(?:AsyncImage|SubcomposeAsyncImage|KamelImage)\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 6)])
                            if not re.search(r"\b(?:placeholder|error|loading|onLoading|onError|onFailure)\s*=", blk):
                                add_finding("image_missing_placeholder_error", "states-lists", "P2", rel_disp, idx, ln, "Add shimmer/placeholder & error fallback (plus target downsampling) on async images", role)

                    if "motion" in active and not is_test and not in_preview:
                        if "rememberInfiniteTransition" in ln:
                            agg["motion_inventory"].append({"kind": "InfiniteTransition", "file": rel_disp, "line": idx, "platform": role})
                            ctx_win = "\n".join(lines[max(0, idx - 6):min(len(lines), idx + 12)])
                            if not re.search(r"isVisible|active|STARTED|Lifecycle|reduceMotion|drawWithCache", ctx_win, re.I):
                                add_finding("motion_infinite_transition_leak", "motion", "P1", rel_disp, idx, ln, "Gate rememberInfiniteTransition() on lifecycle/visibility & drawWithCache to prevent 60/120Hz Skiko iOS battery drain", role)
                        if re.search(r"\.offset\s*\(\s*(?:x|y)\s*=", ln) and re.search(r"anim|progress|offset|scroll|shimmer|transition", ln, re.I):
                            add_finding("motion_offset_recomposition", "motion", "P1", rel_disp, idx, ln, "Use lambda Modifier.offset { IntOffset(...) } to defer animation reads from Composition to Layout phase", role)
                        if re.search(r"\.(?:alpha|scale|rotate)\s*\([^)]*(?:anim|progress|shimmer|transition)", ln, re.I):
                            add_finding("motion_alpha_scale_recomposition", "motion", "P2", rel_disp, idx, ln, "Use Modifier.graphicsLayer { alpha/scale/rotationZ = ... } to defer animation to Draw phase", role)
                        if "Brush.linearGradient" in ln and re.search(r"shimmer|skeleton|anim|transition|translate", text, re.I):
                            ctx_win = "\n".join(lines[max(0, idx - 8):min(len(lines), idx + 4)])
                            if "drawWithCache" not in ctx_win and "remember(" not in ctx_win:
                                add_finding("motion_shimmer_brush_alloc", "motion", "P2", rel_disp, idx, ln, "Cache shimmer Brush.linearGradient via Modifier.drawWithCache to avoid per-frame allocations", role)
                        if re.search(r"SlideDirection\.(?:Left|Right)\b", ln):
                            add_finding("motion_rtl_physical_slide", "motion", "P1" if rtl_active else "P2", rel_disp, idx, ln, "Use SlideDirection.Start / SlideDirection.End so page transitions mirror correctly in Persian/RTL", role)
                        if re.search(r"slide(?:In|Out)Horizontally\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 5)])
                            if rtl_active and "LayoutDirection" not in blk and "isRtl" not in blk and "Start" not in blk and "End" not in blk:
                                add_finding("motion_rtl_physical_slide", "motion", "P1", rel_disp, idx, ln, "Make slideInHorizontally/slideOutHorizontally RTL-aware via LocalLayoutDirection", role)

                    if "ui-ux" in active and not is_test and not in_preview:
                        if not is_theme_file and re.search(r"\bColor\s*\(\s*0x[0-9A-Fa-f]{6,8}\s*\)", ln):
                            add_finding("raw_hex_color", "ui-ux", "P2", rel_disp, idx, ln, "Use semantic MaterialTheme / design-system color tokens instead of raw Color(0x...) for Dark Mode safety", role)
                        if role == "kmp_common" and "FloatingActionButton(" in ln and "ios" in topo["targetPlatforms"]:
                            add_finding("cmp_android_idiom_on_ios", "ui-ux", "P2", rel_disp, idx, ln, "Verify FAB in Compose Multiplatform adapts cleanly to iOS HIG or uses adaptive toolbar action", "kmp_common")
                        if re.search(r"\b(?:Outlined)?TextField\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 10)])
                            if re.search(r"email|phone|mobile|otp|code|password", blk, re.I) and "KeyboardOptions" not in blk and "keyboardOptions" not in blk:
                                add_finding("form_missing_keyboard_type", "ui-ux", "P2", rel_disp, idx, ln, "Set explicit KeyboardOptions (keyboardType + imeAction) on phone/email/OTP/password fields", role)

                    if "components" in active and not is_test and not in_preview:
                        if re.search(r"\.clickable\b|IconButton\s*\(", ln):
                            blk = "\n".join(lines[max(0, idx - 3):min(len(lines), idx + 5)])
                            m_sz = re.search(r"\.(?:size|height|width)\s*\(\s*(\d+)\.dp\s*\)", blk)
                            if m_sz and int(m_sz.group(1)) < 44:
                                add_finding("touch_target_too_small", "components", "P1", rel_disp, idx, ln, f"Increase clickable touch target from {m_sz.group(1)}dp to at least 48.dp (Android) / 44pt (iOS)", role)

                    if "icons" in active and not is_test and not in_preview:
                        if re.search(r"Icons\.(?:Default|Filled|Outlined|Rounded|Sharp)\.(?:ArrowBack|ArrowForward|KeyboardArrowLeft|KeyboardArrowRight|Send|ExitToApp|Reply|List|ChevronLeft|ChevronRight)\b", ln):
                            add_finding("directional_icon_no_rtl_mirror", "icons", "P1" if rtl_active else "P2", rel_disp, idx, ln, "Use Icons.AutoMirrored.* so directional icons mirror automatically in RTL layouts", role)
                        if re.search(r"\bIcon\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 5)])
                            ctx_prev = "\n".join(lines[max(0, idx - 3):idx])
                            if "contentDescription = null" in blk and ("IconButton" in ctx_prev or ".clickable" in blk):
                                add_finding("icon_missing_a11y_label", "icons", "P1", rel_disp, idx, ln, "Interactive icons must provide a localized contentDescription for TalkBack/VoiceOver", role)

                    if "a11y-rtl" in active and not is_test and not in_preview:
                        if re.search(r"TextAlign\.Left|TextAlign\.Right|AbsoluteAlignment\.|padding\(\s*left\s*=|padding\(\s*right\s*=", ln):
                            add_finding("physical_direction_layout", "a11y-rtl", "P1" if rtl_active else "P2", rel_disp, idx, ln, "Use logical Start/End alignment & padding instead of physical Left/Right for RTL support", role)
                        if re.search(r'\bText\s*\(\s*(?:text\s*=\s*)?"[^"$]{3,}"', ln):
                            add_finding("hardcoded_ui_string", "a11y-rtl", "P2", rel_disp, idx, ln, "Extract user-facing Text strings to localized string resources", role)
                        if re.search(r"\.height\s*\(\s*(?:[1-3]\d|4[0-4])\.dp\s*\)", ln):
                            blk = "\n".join(lines[max(0, idx - 2):min(len(lines), idx + 4)])
                            if "Text(" in blk:
                                add_finding("fixed_height_text_clip", "a11y-rtl", "P2", rel_disp, idx, ln, "Use heightIn(min = ...) instead of fixed .height() so 200% font scaling does not clip text", role)

                    if "chaos" in active and not is_test:
                        if re.search(r"\bOkHttpClient\.Builder\(\)|\bHttpClient\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 10)])
                            if not re.search(r"Timeout|timeout|connectTimeout|readTimeout", blk):
                                add_finding("missing_timeout_config", "chaos", "P2", rel_disp, idx, ln, "Configure explicit connect/read/request timeouts so flaky networks cannot hang indefinitely", role)

                # --- Swift / iOS / Swift-Android Scans ---
                if ext == ".swift":
                    if "engineering" in active and not is_test:
                        if re.search(r"\btry!|\bas!|\bfatalError\s*\(", ln):
                            add_finding("swift_force_trap", "engineering", "P1", rel_disp, idx, ln, "Avoid try!/as!/fatalError in production paths; handle errors gracefully", role)
                        if re.search(r"DispatchSemaphore.*\.wait\(|Thread\.sleep\(", ln):
                            add_finding("swift_blocking_async", "engineering", "P0", rel_disp, idx, ln, "Never block threads or Swift cooperative concurrency pool; use async/await", role)
                        if re.search(r"@ObservedObject\s+(?:private\s+)?var\s+\w+\s*=\s*\w+\(", ln):
                            add_finding("swift_observed_object_init", "engineering", "P1", rel_disp, idx, ln, "Use @StateObject (or @State with @Observable) when instantiating a view-owned model", role)
                        if role == "swift_shared" and swift_android_guard_depth == 0:
                            m_ios_imp = re.match(r"^\s*import\s+(UIKit|StoreKit|WidgetKit|CoreHaptics|MapKit|HealthKit|ActivityKit)\b", ln)
                            if m_ios_imp:
                                add_finding("swift_android_unguarded_ios_api", "engineering", "P1", rel_disp, idx, ln, f"Guard iOS-only `import {m_ios_imp.group(1)}` with `#if os(iOS)` or `#if !SKIP` for Android target compatibility", "swift_shared")

                    if "database" in active and not is_test:
                        if "@Model" in ln:
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 6)])
                            m_cls = re.search(r"\bclass\s+([A-Z]\w*)", blk)
                            agg["db_tables"].append({"name": m_cls.group(1) if m_cls else Path(rel_disp).stem, "kind": "SwiftData @Model", "file": rel_disp, "line": idx})
                        if re.search(r"VersionedSchema|SchemaMigrationPlan|registerMigration\s*\(", ln):
                            agg["db_migrations"].append({"kind": "iOS Migration/Schema", "file": rel_disp, "line": idx, "snippet": ln.strip()[:80]})
                        if re.search(r"destroyPersistentStore|removeItem\(.*(?:\.sqlite|\.store|\.db)", ln, re.I):
                            add_finding("db_destructive_migration", "database", "P0", rel_disp, idx, ln, "Avoid wiping local SQLite/CoreData/SwiftData store on migration failure; write an explicit migration stage", role)
                        if "@Model" in text:
                            if re.search(r"\bvar\s+\w*(?:price|amount|balance|cost|fee|total|salary)\w*\s*:\s*(?:Float|Double)\b", ln, re.I):
                                add_finding("db_float_money_column", "database", "P1", rel_disp, idx, ln, "Use Decimal or Int64 minor units instead of Float/Double for monetary SwiftData/CoreData columns", role)
                            if re.search(r"\bvar\s+\w*(?:image|photo|avatar|video|pdf|thumbnail)\w*\s*:\s*Data\b", ln, re.I) and "@Attribute(.externalStorage)" not in "\n".join(lines[max(0, idx - 3):idx]):
                                add_finding("db_blob_media_column", "database", "P2", rel_disp, idx, ln, "Annotate large SwiftData binary fields with `@Attribute(.externalStorage)` or store file paths on disk", role)

                    if "security-store" in active and not is_test:
                        if "UserDefaults" in ln and re.search(r"token|secret|password|auth|session|jwt|pin", ln, re.I):
                            add_finding("ios_userdefaults_secret", "security-store", "P0", rel_disp, idx, ln, "Store sensitive tokens/credentials in Keychain, never UserDefaults", role)

                    if "performance" in active and not is_test:
                        if re.search(r"ForEach\s*\([^)]*(?:\.indices|id:\s*\\\.self|UUID\(\))", ln):
                            add_finding("swiftui_unstable_foreach_id", "performance", "P2", rel_disp, idx, ln, "Use stable Identifiable model IDs in ForEach instead of .indices or inline UUID()", role)
                        if in_swift_body and re.search(r"\b(?:DateFormatter|NumberFormatter|ISO8601DateFormatter)\s*\(\)", ln):
                            add_finding("swiftui_formatter_in_body", "performance", "P2", rel_disp, idx, ln, "Cache Formatter instances outside SwiftUI `var body` (or use FormatStyle) to avoid frame drops", role)

                    if "states-lists" in active and not is_test and not in_preview:
                        if re.search(r"\b(?:AsyncImage|KFImage|LazyImage)\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 8)])
                            if not re.search(r"placeholder|failure|error|Shimmer|ProgressView|EmptyView", blk, re.I):
                                add_finding("image_missing_placeholder_error", "states-lists", "P2", rel_disp, idx, ln, "Supply placeholder & error fallback views on AsyncImage/KFImage to prevent layout shift", role)

                    if "motion" in active and not is_test and not in_preview:
                        if re.search(r"\.animation\s*\([^)]+\)", ln) and "value:" not in ln:
                            add_finding("swiftui_deprecated_implicit_animation", "motion", "P1", rel_disp, idx, ln, "Pass explicit `value:` to `.animation(..., value:)` or use `withAnimation` to prevent unpredictable layout glitches", role)
                        if ".repeatForever(" in ln:
                            agg["motion_inventory"].append({"kind": "repeatForever", "file": rel_disp, "line": idx, "platform": role})
                            ctx_win = "\n".join(lines[max(0, idx - 8):min(len(lines), idx + 8)])
                            if not re.search(r"scenePhase|reduceMotion|onDisappear|isActive", ctx_win, re.I):
                                add_finding("swiftui_repeat_forever_leak", "motion", "P1", rel_disp, idx, ln, "Pause `.repeatForever` animations when backgrounded (`scenePhase`) and honor `accessibilityReduceMotion`", role)
                        if re.search(r"\.(?:blur|shadow)\s*\(", ln):
                            ctx_prev = "\n".join(lines[max(0, idx - 15):idx])
                            if re.search(r"\b(?:List|LazyVStack|LazyHStack|ForEach)\b", ctx_prev) and "drawingGroup" not in text:
                                add_finding("swiftui_blur_shadow_in_list", "motion", "P2", rel_disp, idx, ln, "Avoid per-cell dynamic `.blur`/`.shadow` in scrolling lists (or flatten with `.drawingGroup()`) for 120Hz ProMotion smoothness", role)
                        if re.search(r"AnyTransition\.move\s*\(\s*edge:\s*\.(?:leading|trailing)\s*\)", ln):
                            agg["motion_inventory"].append({"kind": "AnyTransition.move", "file": rel_disp, "line": idx, "platform": role})

                    if "ui-ux" in active and not is_test and not in_preview:
                        if not is_theme_file and re.search(r"\b(?:Color|UIColor)\s*\(\s*(?:red:|#?0x)", ln):
                            add_finding("raw_hex_color", "ui-ux", "P2", rel_disp, idx, ln, "Use Asset Catalog semantic colors / design tokens instead of inline RGB/hex for Dark Mode & High Contrast", role)
                        if re.search(r"\b(?:TextField|SecureField)\s*\(", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 8)])
                            if re.search(r"email|phone|otp|code|password", blk, re.I) and "keyboardType" not in blk and "textContentType" not in blk:
                                add_finding("form_missing_keyboard_type", "ui-ux", "P2", rel_disp, idx, ln, "Set `.keyboardType(...)` and `.textContentType(.oneTimeCode/.emailAddress/...)` on input fields", role)

                    if "components" in active and not is_test and not in_preview:
                        if re.search(r"\bButton\s*[({]|\.onTapGesture\b", ln):
                            blk = "\n".join(lines[max(0, idx - 2):min(len(lines), idx + 6)])
                            m_fr = re.search(r"\.frame\s*\([^)]*(?:width|height)\s*:\s*(\d+)", blk)
                            min_pt = 48 if role == "swift_shared" else 44
                            if m_fr and int(m_fr.group(1)) < 44:
                                add_finding("touch_target_too_small", "components", "P1", rel_disp, idx, ln, f"Ensure interactive frame/hit-area is at least {min_pt}pt (add .contentShape(Rectangle()))", role)

                    if "icons" in active and not is_test and not in_preview:
                        if re.search(r'Image\s*\(\s*systemName\s*:\s*"[^"]*(?:arrow\.left|arrow\.right|chevron\.left|chevron\.right|paperplane|arrowshape\.turn\.up\.left)[^"]*"', ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 4)])
                            if "flipsForRightToLeftLayoutDirection" not in blk and "backward" not in ln and "forward" not in ln:
                                add_finding("directional_icon_no_rtl_mirror", "icons", "P1" if rtl_active else "P2", rel_disp, idx, ln, "Use `.backward`/`.forward` SF Symbols or `.flipsForRightToLeftLayoutDirection(true)` for RTL", role)
                        if re.search(r"\bButton\s*[({]", ln):
                            blk = "\n".join(lines[idx - 1:min(len(lines), idx + 6)])
                            if "Image(" in blk and "Text(" not in blk and "Label(" not in blk and "accessibilityLabel" not in blk:
                                add_finding("icon_missing_a11y_label", "icons", "P1", rel_disp, idx, ln, "Add `.accessibilityLabel(...)` or use `Label(...)` for icon-only buttons", role)

                    if "a11y-rtl" in active and not is_test and not in_preview:
                        if re.search(r"NSTextAlignment\.left|NSTextAlignment\.right|edges:\s*\[\.left|edges:\s*\[\.right", ln):
                            add_finding("physical_direction_layout", "a11y-rtl", "P1" if rtl_active else "P2", rel_disp, idx, ln, "Use logical `.leading`/`.trailing`/`.natural` instead of `.left`/`.right`", role)
                        if re.search(r'\bText\s*\(\s*verbatim\s*:\s*"[^"]{3,}"', ln):
                            add_finding("hardcoded_ui_string", "a11y-rtl", "P2", rel_disp, idx, ln, "Replace `Text(verbatim:)` with localized String Catalog keys", role)
                        if re.search(r"\.frame\s*\([^)]*height\s*:\s*(?:[1-3]\d|4[0-4])\b", ln):
                            blk = "\n".join(lines[max(0, idx - 2):min(len(lines), idx + 4)])
                            if "Text(" in blk and "minHeight" not in ln:
                                add_finding("fixed_height_text_clip", "a11y-rtl", "P2", rel_disp, idx, ln, "Use `minHeight` instead of fixed `height` on Text containers to support Dynamic Type (200%)", role)

    # --- Project-Level Aggregate Checks ---
    if "engineering" in active and "kmp" in topo["codeStacks"] and agg["expect_decls"]:
        android_acts = {n for p, n in agg["actual_decls"] if p == "android"}
        ios_acts = {n for p, n in agg["actual_decls"] if p == "ios"}
        for decl in sorted(agg["expect_decls"]):
            missing = []
            if "android" in topo["targetPlatforms"] and decl not in android_acts:
                missing.append("androidMain")
            if "ios" in topo["targetPlatforms"] and decl not in ios_acts:
                missing.append("iosMain")
            if missing:
                add_finding("kmp_expect_without_actual", "engineering", "P1", "commonMain", 0, f"expect {decl} missing actual in {', '.join(missing)}", "Implement matching actual declarations for all declared KMP targets", "kmp_common")

    if "security-store" in active:
        if "ios" in topo["targetPlatforms"] and agg["has_ios_required_reason_api"] and not topo["signals"]["privacyManifest"]:
            add_finding("ios_missing_privacy_manifest", "security-store", "P1", "iOS project", 0, "Required-reason APIs detected without PrivacyInfo.xcprivacy", "Add PrivacyInfo.xcprivacy declaring NSPrivacyAccessedAPITypes before App Store submission", "ios")
        if "ios" in topo["targetPlatforms"] and agg["has_social_login_ios"] and not agg["has_apple_signin"]:
            add_finding("store_social_without_apple_signin", "security-store", "P1", "iOS auth", 0, "Third-party social sign-in detected without Sign in with Apple (Guideline 4.8)", "Implement Sign in with Apple alongside third-party social login options", "ios")
        if has_iap and not agg["has_restore_purchase"]:
            add_finding("store_iap_without_restore", "security-store", "P1", "Billing/Paywall", 0, "IAP/Subscription code detected without Restore Purchases signal", "Add an accessible Restore Purchases action (AppStore.sync / queryPurchasesAsync)", "shared")
        if has_auth and not agg["has_delete_account"]:
            add_finding("store_auth_without_delete_account", "security-store", "P1", "Account settings", 0, "Account creation/auth detected without in-app Account Deletion flow", "Provide an in-app Account Deletion flow required by App Store 5.1.1 & Google Play", "shared")
        if domain == "fintech" and "android" in topo["targetPlatforms"] and not agg["has_flag_secure"]:
            add_finding("android_missing_flag_secure", "security-store", "P1", "Android sensitive screens", 0, "Fintech profile enabled without FLAG_SECURE protection", "Apply WindowManager.LayoutParams.FLAG_SECURE on sensitive financial/PIN screens", "android")
        if agg["android_target_sdk"] is not None and agg["android_target_sdk"] < 34:
            add_finding("android_outdated_target_sdk", "security-store", "P1", "build.gradle", 0, f"targetSdk = {agg['android_target_sdk']} (< 34/35 required by Google Play)", "Upgrade targetSdk and verify Edge-to-Edge & 16KB page size readiness", "android")

    if "icons" in active and agg["icon_png_files"]:
        sample = ", ".join(agg["icon_png_files"][:4])
        extra = f" (+{len(agg['icon_png_files']) - 4})" if len(agg["icon_png_files"]) > 4 else ""
        add_finding("icon_png_raster_assets", "icons", "P2", agg["icon_png_files"][0], 0, f"Raster PNG icon assets detected: {sample}{extra}", "Prefer VectorDrawable / SF Symbols / SVG template assets for crisp scaling & Dark Mode tinting", "shared")

    if "a11y-rtl" in active and persian_active and not agg["has_persian_digit_helper"]:
        add_finding("persian_digits_normalization_missing", "a11y-rtl", "P2", "Project-wide", 0, "Persian/Arabic UI detected without an obvious Persian-to-Latin digit normalizer", "Normalize Persian/Arabic digits (۰-۹ / ٠-٩) to ASCII 0-9 on phone/OTP/numeric inputs before API calls", "shared")

    if "marketing" in active and topo["topology"] != "unknown" and not agg["has_review_prompt"]:
        add_finding("review_prompt_not_found", "marketing", "P3", "Project-wide", 0, "No native In-App Review API (SKStoreReviewController / ReviewManager) detected", "Trigger native in-app review prompt only after positive Peak-End moments", "shared")

    # Screen & Sheet state coverage checks (`components` and deep `states-lists`)
    if "components" in active or "states-lists" in active:
        target_mod = "states-lists" if "states-lists" in active else "components"
        for sc in screen_inventory:
            if sc["hasLoading"] and (not sc["hasEmpty"] or not sc["hasError"]):
                missing = [k for k, ok in (("Empty", sc["hasEmpty"]), ("Error", sc["hasError"])) if not ok]
                add_finding("screen_incomplete_states", target_mod, "P2", sc["file"], sc["line"], f"{sc['name']} handles Loading but appears missing {'/'.join(missing)} state", "Ensure every async screen/sheet handles Loading (Shimmer), Empty (with CTA), and Retryable Error states", sc["platform"])
            if "states-lists" in active:
                if sc["hasLoading"] and not sc["hasShimmer"] and sc["hasListPaging"]:
                    add_finding("screen_missing_shimmer", "states-lists", "P2", sc["file"], sc["line"], f"{sc['name']} uses spinner Loading on a list screen without Shimmer/Skeleton", "Replace raw loading spinner with a geometry-matched Shimmer/Skeleton placeholder", sc["platform"])
                if sc["hasError"] and not sc["hasRetry"]:
                    add_finding("screen_error_missing_retry", "states-lists", "P2", sc["file"], sc["line"], f"{sc['name']} shows Error state without an obvious Retry CTA", "Provide a debounced one-tap Retry action on error states", sc["platform"])
                if sc["hasListPaging"] and not sc["hasPullToRefresh"]:
                    add_finding("screen_missing_pull_to_refresh", "states-lists", "P3", sc["file"], sc["line"], f"{sc['name']} renders a list/feed without Pull-to-Refresh (`PullToRefreshBox` / `.refreshable`)", "Add native pull-to-refresh on feed/list screens where data can go stale", sc["platform"])

    # Project-level Database checks (`database`)
    if "database" in active:
        if agg["has_swiftdata_model"] and not agg["has_swiftdata_versioned_schema"]:
            add_finding("db_swiftdata_unversioned_model", "database", "P2", "SwiftData models", 0, "SwiftData @Model entities found without VersionedSchema / SchemaMigrationPlan", "Adopt VersionedSchema + SchemaMigrationPlan before shipping schema changes to production", "ios")
        if agg["has_sqldelight"] and not agg["has_sqldelight_verify"]:
            add_finding("db_sqldelight_missing_verify", "database", "P2", "build.gradle", 0, "SQLDelight detected without `verifyMigrations = true`", "Enable `verifyMigrations.set(true)` in SQLDelight Gradle config to catch broken .sqm upgrades at build time", "shared")
        if "kmp" in topo["codeStacks"] and agg["room_android_mig_versions"] and agg["room_ios_mig_versions"]:
            a_max, i_max = max(agg["room_android_mig_versions"]), max(agg["room_ios_mig_versions"])
            if a_max != i_max:
                add_finding("db_kmp_room_migration_drift", "database", "P1", "AndroidDatabase / IosDatabase", 0, f"KMP Room max migration target diverges: Android v{a_max} vs iOS v{i_max}", "Keep AndroidDatabase and IosDatabase Room migration chains in strict lockstep", "kmp_common")

    # Project-level Marketing analytics interface parity (`marketing`)
    if "marketing" in active and len(agg["analytics_interfaces"]) > 1:
        counts_map = agg["analytics_interfaces"]
        if len(set(counts_map.values())) > 1:
            summary_if = ", ".join(f"{Path(k).parent.parent.parent.name}:{v}" for k, v in list(counts_map.items())[:4])
            add_finding("analytics_interface_drift", "marketing", "P2", next(iter(counts_map)), 0, f"Copied IProductAnalytics interfaces diverge in track* method count ({summary_if})", "Update every feature module's IProductAnalytics copy in lockstep when adding funnel events/params", "kmp_common")

    # Project-level Release Binary checks (`release-binary`)
    if "release-binary" in active:
        if agg["proguard_app_files"] and not agg["has_proguard_line_numbers"]:
            add_finding("r8_missing_line_numbers", "release-binary", "P2", agg["proguard_app_files"][0], 1, "App proguard-rules.pro missing `-keepattributes SourceFile,LineNumberTable`", "Add `-keepattributes SourceFile,LineNumberTable` to the app module's proguard-rules.pro so Sentry/Crashlytics can de-obfuscate release crashes", "android")
        if agg["uses_ktor"] and not agg["uses_retrofit"] and agg["proguard_retrofit_hits"]:
            pf, pl, ps = agg["proguard_retrofit_hits"][0]
            add_finding("r8_obsolete_retrofit_rule", "release-binary", "P2", pf, pl, ps, "Remove obsolete retrofit2 keep rules when the project uses Ktor instead of Retrofit", "android")

    # Project-level Testing & QA Gate checks (`testing-qa`)
    if "testing-qa" in active and topo["topology"] != "unknown":
        qa = agg["qa_inventory"]
        if qa["unitTests"] == 0:
            add_finding("qa_no_unit_tests", "testing-qa", "P1", "Project-wide", 0, "No unit/host test files detected in repository", "Add deterministic unit tests (androidHostTest / commonTest / XCTest) for core domain & ViewModel flows", "shared")
        if agg["db_migrations"] and qa["migrationTests"] == 0:
            add_finding("qa_missing_db_migration_tests", "testing-qa", "P2", "Database tests", 0, f"{len(agg['db_migrations'])} DB migration(s) found without obvious migration or fresh-install schema tests", "Add Room/SQLDelight migration & fresh-install schema tests asserting PRAGMA foreign_key_check", "shared")
        if not qa["riskRegister"]:
            add_finding("qa_missing_risk_register", "testing-qa", "P3", "docs/qa/", 0, "No RISK_REGISTER.md found for pre-store real-device Release QA tracking", "Maintain a living RISK_REGISTER.md & CRASH_SCENARIOS.md verified on actual Release builds before store launch", "shared")

    # Project-level Motion checks (`motion`)
    if "motion" in active:
        if agg["has_animations"] and not agg["has_reduce_motion"]:
            add_finding("motion_missing_reduce_motion", "motion", "P1", "Project-wide", 0, "Animations/shimmers detected without Reduce Motion accessibility handling", "Honor `accessibilityReduceMotion` (iOS) and `ANIMATOR_DURATION_SCALE` / `LocalMotionDurationScale` (Android/CMP)", "shared")
        if "android" in topo["targetPlatforms"] and not agg["has_predictive_back"]:
            add_finding("motion_missing_predictive_back", "motion", "P2", "AndroidManifest.xml", 0, 'Android target lacks `android:enableOnBackInvokedCallback="true"` for Predictive Back', "Opt into Predictive Back in AndroidManifest.xml and verify gesture transitions", "android")

    # --- Cross-Platform Parity Analysis ---
    parity_report = None
    if need_parity or (set(topo["targetPlatforms"]) == {"android", "ios"} and "parity" in active):
        parity_report = compute_parity(topo, analytics_events, l10n_keys, deeplinks, permissions, feature_flags)
        for issue in parity_report.get("issues", []):
            add_finding(issue["rule"], "parity", issue["severity"], issue["scope"], 0, issue["summary"], issue["fix"], "parity")

    findings.sort(key=lambda x: (SEV_RANK.get(x["severity"], 9), x["module"], x["file"], x["line"]))

    return {
        "findings": findings,
        "screenInventory": screen_inventory,
        "motionInventory": agg["motion_inventory"],
        "dbInventory": {"tables": agg["db_tables"], "migrations": agg["db_migrations"]},
        "qaInventory": agg["qa_inventory"],
        "parity": parity_report,
        "analyticsSummary": {k: sorted(v.keys()) for k, v in analytics_events.items()},
        "rtlActive": rtl_active,
        "persianActive": persian_active,
    }


def _scan_proguard_file(text, rel_disp, active, add_finding, agg):
    lines = text.splitlines()
    low_rel = rel_disp.lower()
    if Path(low_rel).name == "proguard-rules.pro":
        parent = Path(low_rel).parent.name
        if parent in ("app", "androidapp", "composeapp", "mobile", ""):
            agg["proguard_app_files"].append(rel_disp)
    for idx, raw_line in enumerate(lines, 1):
        ln = raw_line.strip()
        if not ln or ln.startswith("#"):
            continue
        if re.search(r"^-keepattributes\b.*LineNumberTable", ln):
            agg["has_proguard_line_numbers"] = True
        if re.match(r"^-(?:dontobfuscate|dontshrink)\b", ln):
            add_finding("r8_dontobfuscate", "release-binary", "P1", rel_disp, idx, ln, "Remove -dontobfuscate/-dontshrink in release ProGuard rules; add narrow keep rules instead", "android")
        m_blanket = re.match(r"^-keep\s+class\s+([a-z0-9_.]+)\.\*\*\s*(\{\s*\*\s*;\s*\})?$", ln, re.I)
        if m_blanket and not re.search(r"(?:\$\$serializer|\.entity\.|\.dao\.|\.dto\.)", ln):
            pkg = m_blanket.group(1).lower()
            is_third_party_sdk = pkg.startswith(("com.google.", "com.android.", "com.squareup.", "org.bouncycastle."))
            sev = "P2" if is_third_party_sdk else "P1"
            add_finding("r8_blanket_package_keep", "release-binary", sev, rel_disp, idx, ln, "Replace blanket package -keep with narrow owning-module consumer-rules.pro keeps", "android")
        if "retrofit2." in ln:
            agg["proguard_retrofit_hits"].append((rel_disp, idx, ln))


def _scan_ios_release_build_config(text, rel_disp, ext, add_finding):
    if ext == ".xcconfig":
        if "release" not in rel_disp.lower():
            return
        for idx, ln in enumerate(text.splitlines(), 1):
            if re.match(r"^\s*COPY_PHASE_STRIP\s*=\s*YES\b", ln):
                add_finding("ios_release_copy_phase_strip_on", "release-binary", "P1", rel_disp, idx, ln, "Keep COPY_PHASE_STRIP = NO in Release so Xcode preserves full dSYM symbolication", "ios")
            if re.match(r"^\s*DEBUG_INFORMATION_FORMAT\s*=\s*dwarf\s*$", ln):
                add_finding("ios_release_no_dsym", "release-binary", "P1", rel_disp, idx, ln, 'Set DEBUG_INFORMATION_FORMAT = "dwarf-with-dsym" in Release for crash symbolication', "ios")
            if "ca-app-pub-3940256099942544" in ln:
                add_finding("release_admob_test_id", "release-binary", "P1", rel_disp, idx, ln, "Replace Google AdMob test ID with production Release App/Unit ID", "ios")
        return

    # Parse XCBuildConfiguration blocks for Release targets in project.pbxproj
    cfg_re = re.compile(r"([A-F0-9]{16,24})\s*/\*\s*Release\s*\*/\s*=\s*\{\s*isa\s*=\s*XCBuildConfiguration;\s*buildSettings\s*=\s*\{(.*?)\n\s*\};\s*name\s*=\s*Release;", re.S)
    for m in cfg_re.finditer(text):
        body = m.group(2)
        start_line = text[:m.start()].count("\n") + 1
        # Skip unit test targets
        if "TEST_HOST" in body or "Tests" in body:
            continue
        is_target_cfg = "PRODUCT_BUNDLE_IDENTIFIER" in body
        if re.search(r"COPY_PHASE_STRIP\s*=\s*YES\s*;", body):
            add_finding("ios_release_copy_phase_strip_on", "release-binary", "P1", rel_disp, start_line, "Release buildSettings sets COPY_PHASE_STRIP = YES", "Set COPY_PHASE_STRIP = NO on Release so archive dSYM bundles stay intact for Sentry/Crashlytics", "ios")
        if re.search(r'DEBUG_INFORMATION_FORMAT\s*=\s*"?dwarf"?\s*;', body) and "dwarf-with-dsym" not in body:
            add_finding("ios_release_no_dsym", "release-binary", "P1", rel_disp, start_line, "Release buildSettings uses dwarf instead of dwarf-with-dsym", 'Set DEBUG_INFORMATION_FORMAT = "dwarf-with-dsym" in Release to keep crash symbolication', "ios")
        if is_target_cfg and "SKIP_INSTALL = YES" not in body:
            missing_flags = [
                flag for flag, pat in (
                    ("DEAD_CODE_STRIPPING=YES", r"DEAD_CODE_STRIPPING\s*=\s*YES\s*;"),
                    ("STRIP_INSTALLED_PRODUCT=YES", r"STRIP_INSTALLED_PRODUCT\s*=\s*YES\s*;"),
                    ("DEPLOYMENT_POSTPROCESSING=YES", r"DEPLOYMENT_POSTPROCESSING\s*=\s*YES\s*;"),
                    ("SWIFT_OPTIMIZATION_LEVEL=-O", r'SWIFT_OPTIMIZATION_LEVEL\s*=\s*"?-O"?\s*;'),
                )
                if not re.search(pat, body)
            ]
            if missing_flags:
                add_finding("ios_release_strip_incomplete", "release-binary", "P2", rel_disp, start_line, f"iOS Release target missing optimization/strip flags: {', '.join(missing_flags)}", "Enable DEAD_CODE_STRIPPING, STRIP_INSTALLED_PRODUCT, DEPLOYMENT_POSTPROCESSING, and Swift -O on Release while keeping COPY_PHASE_STRIP=NO & dwarf-with-dsym", "ios")


def _scan_sql_schema_file(text, rel_disp, ext, role, add_finding, agg):
    lines = text.splitlines()
    if ext == ".sqm":
        agg["db_migrations"].append({"kind": "SQLDelight .sqm", "file": rel_disp, "line": 1, "snippet": Path(rel_disp).name})
    has_index_stmt = bool(re.search(r"CREATE\s+(?:UNIQUE\s+)?INDEX", text, re.I))
    for idx, raw_line in enumerate(lines, 1):
        ln = raw_line.strip()
        if not ln or ln.startswith("--"):
            continue
        m_ct = re.search(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"']?(\w+)[`\"']?", ln, re.I)
        if m_ct:
            agg["db_tables"].append({"name": m_ct.group(1), "kind": f"SQL ({ext})", "file": rel_disp, "line": idx})
        if re.search(r"ALTER\s+TABLE\s+\S+\s+ADD\s+(?:COLUMN\s+)?\S+.*\bNOT\s+NULL\b", ln, re.I) and not re.search(r"\bDEFAULT\b", ln, re.I):
            add_finding("db_alter_not_null_no_default", "database", "P0", rel_disp, idx, ln, "SQLite ALTER TABLE ADD COLUMN NOT NULL requires an explicit DEFAULT value or existing users will crash", role)
        if re.search(r"\b(?:FOREIGN\s+KEY|REFERENCES)\b", ln, re.I) and not has_index_stmt:
            add_finding("db_foreign_key_unindexed", "database", "P1", rel_disp, idx, ln, "Add explicit `CREATE INDEX` on foreign-key column to avoid full table scans on joins/cascades", role)
        if re.search(r"\b\w*(?:price|amount|balance|cost|fee|total|salary)\w*\s+(?:REAL|FLOAT|DOUBLE)\b", ln, re.I):
            add_finding("db_float_money_column", "database", "P1", rel_disp, idx, ln, "Store money columns as INTEGER minor units or TEXT fixed-decimal instead of REAL/FLOAT/DOUBLE", role)
        if re.search(r"\b\w*(?:image|photo|avatar|video|pdf|thumbnail)\w*\s+BLOB\b", ln, re.I):
            add_finding("db_blob_media_column", "database", "P2", rel_disp, idx, ln, "Avoid storing large media BLOBs in SQLite tables; persist file path and clean up on delete", role)


def _scan_android_manifest(text, rel_disp, active, add_finding, deeplinks, permissions):
    lines = text.splitlines()
    if "security-store" in active:
        for idx, ln in enumerate(lines, 1):
            if 'usesCleartextTraffic="true"' in ln:
                add_finding("android_cleartext_traffic", "security-store", "P0", rel_disp, idx, ln, 'Set android:usesCleartextTraffic="false" and enforce HTTPS', "android")
            if 'android:debuggable="true"' in ln:
                add_finding("android_debuggable_true", "security-store", "P0", rel_disp, idx, ln, "Never hardcode android:debuggable=true in AndroidManifest.xml", "android")
            if 'android:allowBackup="true"' in ln:
                add_finding("android_allow_backup", "security-store", "P2", rel_disp, idx, ln, "Disable allowBackup or configure strict dataExtractionRules excluding tokens/DB", "android")
            if 'android:exported="true"' in ln:
                blk = "\n".join(lines[max(0, idx - 2):min(len(lines), idx + 8)])
                if "MAIN" not in blk and "LAUNCHER" not in blk and "android:permission=" not in blk:
                    add_finding("android_exported_no_perm", "security-store", "P1", rel_disp, idx, ln, "Protect exported components with android:permission or set exported=false if internal", "android")
    # Parse XML safely for parity (permissions + deep links)
    try:
        root = ET.fromstring(text)
        ns = "{http://schemas.android.com/apk/res/android}"
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag == "uses-permission":
                pname = elem.attrib.get(f"{ns}name", "")
                canon = _canonical_permission(pname)
                if canon:
                    permissions["android"].add(canon)
            elif tag == "data":
                scheme = elem.attrib.get(f"{ns}scheme", "")
                host = elem.attrib.get(f"{ns}host", "")
                path = elem.attrib.get(f"{ns}pathPrefix") or elem.attrib.get(f"{ns}path") or ""
                if scheme or host:
                    deeplinks["android"].add(f"{scheme}://{host}{path}".rstrip(":/"))
    except ET.ParseError:
        pass


def _scan_ios_plist(fp, text, rel_disp, active, add_finding, deeplinks, permissions):
    lines = text.splitlines()
    if "security-store" in active and fp.name == "Info.plist":
        for idx, ln in enumerate(lines, 1):
            if "NSAllowsArbitraryLoads" in ln:
                blk = "\n".join(lines[idx - 1:min(len(lines), idx + 3)])
                if "<true/>" in blk:
                    add_finding("ios_ats_arbitrary_loads", "security-store", "P0", rel_disp, idx, ln, "Remove NSAllowsArbitraryLoads=true; enforce ATS/TLS", "ios")
    try:
        data = plistlib.loads(text.encode("utf-8"))
        if not isinstance(data, dict):
            return
        for k, v in data.items():
            if k.startswith("NS") and k.endswith("UsageDescription"):
                canon = _canonical_permission(k)
                if canon:
                    permissions["ios"].add(canon)
                if "security-store" in active and (not str(v).strip() or len(str(v).strip()) < 10):
                    add_finding("ios_weak_usage_desc", "security-store", "P1", rel_disp, 0, f"{k} is empty or too vague", "Write a clear user-facing purpose string explaining why the permission is needed", "ios")
        if "release-binary" in active and fp.suffix.lower() == ".entitlements" and "release" in rel_disp.lower():
            if str(data.get("aps-environment", "")).lower() == "development":
                add_finding("ios_release_debug_entitlements", "release-binary", "P1", rel_disp, 0, "Release entitlements specifies aps-environment = development", "Set aps-environment to production in Release entitlements", "ios")
        for url_type in data.get("CFBundleURLTypes", []) or []:
            if isinstance(url_type, dict):
                for s in url_type.get("CFBundleURLSchemes", []) or []:
                    deeplinks["ios"].add(f"{s}://")
        for dom in data.get("com.apple.developer.associated-domains", []) or []:
            if isinstance(dom, str) and dom.startswith("applinks:"):
                deeplinks["ios"].add(f"https://{dom.split(':', 1)[1]}")
    except Exception:
        pass


def _canonical_permission(raw):
    u = raw.upper()
    mapping = [
        ("CAMERA", "camera"),
        ("LOCATION", "location"),
        ("MICROPHONE", "microphone"),
        ("RECORD_AUDIO", "microphone"),
        ("CONTACTS", "contacts"),
        ("PHOTO", "photos"),
        ("READ_MEDIA_IMAGES", "photos"),
        ("READ_EXTERNAL_STORAGE", "photos"),
        ("NOTIFICATION", "notifications"),
        ("FACEID", "biometrics"),
        ("BIOMETRIC", "biometrics"),
        ("BLUETOOTH", "bluetooth"),
        ("TRACKING", "tracking_att"),
        ("CALENDAR", "calendar"),
    ]
    for needle, canon in mapping:
        if needle in u:
            return canon
    return None


def _extract_android_strings(text, low_rel, l10n_keys):
    is_fa = "values-fa" in low_rel or "values-ar" in low_rel
    try:
        root = ET.fromstring(text)
        for elem in root.findall("string"):
            k = elem.attrib.get("name")
            val = elem.text or ""
            if not k:
                continue
            placeholders = sorted(re.findall(r"%(?:\d+\$)?[sdfo]", val))
            if is_fa:
                l10n_keys["android_fa"].add(k)
            elif k not in l10n_keys["android"]:
                l10n_keys["android"][k] = placeholders
    except ET.ParseError:
        pass


def _extract_ios_strings(text, low_rel, l10n_keys):
    is_fa = "fa.lproj" in low_rel or "ar.lproj" in low_rel
    for m in re.finditer(r'^\s*"([^"]+)"\s*=\s*"([^"]*)"\s*;', text, re.M):
        k, val = m.group(1), m.group(2)
        placeholders = sorted(re.findall(r"%(?:\d+\$)?[@sdfo]", val))
        if is_fa:
            l10n_keys["ios_fa"].add(k)
        elif k not in l10n_keys["ios"]:
            l10n_keys["ios"][k] = placeholders


def _extract_ios_xcstrings(text, l10n_keys):
    try:
        data = json.loads(text)
        strings = data.get("strings", {})
        if not isinstance(strings, dict):
            return
        for k, meta in strings.items():
            locs = meta.get("localizations", {}) if isinstance(meta, dict) else {}
            base_val = ""
            if "en" in locs and isinstance(locs["en"], dict):
                base_val = locs["en"].get("stringUnit", {}).get("value", "")
            l10n_keys["ios"][k] = sorted(re.findall(r"%(?:\d+\$)?[@sdfo]", base_val))
            if "fa" in locs or "ar" in locs:
                l10n_keys["ios_fa"].add(k)
    except Exception:
        pass


def _collect_screen_inventory(text, rel_disp, ext, role, inventory):
    patterns = []
    if ext == ".kt":
        patterns = [re.compile(r"\bfun\s+([A-Z]\w*(?:Screen|Page|Sheet|Dialog|BottomSheet))\s*\("), re.compile(r"\bclass\s+([A-Z]\w*(?:Activity|Fragment))\b")]
    elif ext == ".swift":
        patterns = [re.compile(r"\bstruct\s+([A-Z]\w*(?:Screen|View|Sheet|Modal))\s*:\s*View\b"), re.compile(r"\bclass\s+([A-Z]\w*ViewController)\b")]
    lines = text.splitlines()
    has_loading = bool(re.search(r"isLoading|Loading|Shimmer|Skeleton|ProgressView|CircularProgressIndicator|LinearProgressIndicator", text))
    has_shimmer = bool(re.search(r"Shimmer|Skeleton|Placeholder|redacted\(reason:\s*\.placeholder\)", text, re.I))
    has_empty = bool(re.search(r"isEmpty|EmptyState|ContentUnavailableView|empty_state|NoResults|noItems", text, re.I))
    has_error = bool(re.search(r"ErrorState|errorMessage|isError|LoadState\.Error|\.failure\(|onError", text))
    has_offline = bool(re.search(r"isOffline|Offline|NoInternet|Connectivity|NetworkUnavailable|isConnected", text, re.I))
    has_ptr = bool(re.search(r"PullToRefresh|pullRefresh|SwipeRefresh|\.refreshable\b|UIRefreshControl|onRefresh", text))
    has_retry = bool(re.search(r"Retry|onRetry|retry\(|tryAgain|تلاش مجدد", text, re.I))
    has_list_paging = bool(re.search(r"LazyColumn|LazyRow|LazyVerticalGrid|LazyPagingItems|LazyVStack|List\s*\{|UITableView|UICollectionView", text))
    has_preview = "@Preview" in text or "#Preview" in text or "PreviewProvider" in text
    seen = set()
    for idx, ln in enumerate(lines, 1):
        for pat in patterns:
            m = pat.search(ln)
            if m:
                nm = m.group(1)
                if nm in seen or "Preview" in nm:
                    continue
                seen.add(nm)
                inventory.append({
                    "name": nm,
                    "file": rel_disp,
                    "line": idx,
                    "platform": role,
                    "hasLoading": has_loading,
                    "hasShimmer": has_shimmer,
                    "hasEmpty": has_empty,
                    "hasError": has_error,
                    "hasOffline": has_offline,
                    "hasPullToRefresh": has_ptr,
                    "hasRetry": has_retry,
                    "hasListPaging": has_list_paging,
                    "hasPreview": has_preview,
                })


def _norm_key(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def compute_parity(topo, analytics_events, l10n_keys, deeplinks, permissions, feature_flags):
    issues = []
    shared_note = None
    if "kmp" in topo["codeStacks"]:
        shared_note = "KMP shared commonMain code recognized (shared analytics/flags excluded from false mismatch)."
    elif "swift-android" in topo["codeStacks"]:
        shared_note = "Swift-Android shared code recognized (platform manifests/permissions/links still compared)."

    # 1. Analytics Parity
    a_ev = set(analytics_events["android"].keys())
    i_ev = set(analytics_events["ios"].keys())
    s_ev = set(analytics_events["shared"].keys())
    a_only = sorted(a_ev - i_ev)
    i_only = sorted(i_ev - a_ev)
    # Detect casing/naming drift (e.g., purchase_success vs purchaseSuccess)
    a_norm = {_norm_key(k): k for k in a_only}
    i_norm = {_norm_key(k): k for k in i_only}
    casing_drift = []
    for nk in sorted(set(a_norm) & set(i_norm)):
        casing_drift.append([a_norm[nk], i_norm[nk]])
        a_only.remove(a_norm[nk])
        i_only.remove(i_norm[nk])

    if casing_drift:
        issues.append({
            "rule": "parity_analytics_naming_drift",
            "severity": "P1",
            "scope": "Analytics Events",
            "summary": f"Event naming drift between Android & iOS: {', '.join(f'{a} vs {i}' for a, i in casing_drift[:5])}",
            "fix": "Unify analytics event naming convention across Android & iOS (or define once in KMP/shared schema)",
        })
    if a_only or i_only:
        issues.append({
            "rule": "parity_analytics_missing",
            "severity": "P2",
            "scope": "Analytics Events",
            "summary": f"Platform-only events: Android-only={len(a_only)} ({', '.join(a_only[:4])}), iOS-only={len(i_only)} ({', '.join(i_only[:4])})",
            "fix": "Verify funnel/activation events fire identically on both Android and iOS",
        })

    # 2. Localization Parity
    a_loc = set(l10n_keys["android"].keys())
    i_loc = set(l10n_keys["ios"].keys())
    loc_a_only = sorted(a_loc - i_loc) if (a_loc and i_loc) else []
    loc_i_only = sorted(i_loc - a_loc) if (a_loc and i_loc) else []
    if loc_a_only or loc_i_only:
        issues.append({
            "rule": "parity_l10n_keys_mismatch",
            "severity": "P2",
            "scope": "Localization",
            "summary": f"String keys diverge: Android-only={len(loc_a_only)}, iOS-only={len(loc_i_only)}",
            "fix": "Synchronize localization catalogs or centralize copy keys across platforms",
        })

    # 3. Deep Link Parity
    dl_a = sorted(deeplinks["android"] - deeplinks["ios"]) if (deeplinks["android"] or deeplinks["ios"]) else []
    dl_i = sorted(deeplinks["ios"] - deeplinks["android"]) if (deeplinks["android"] or deeplinks["ios"]) else []
    if (deeplinks["android"] or deeplinks["ios"]) and (dl_a or dl_i):
        issues.append({
            "rule": "parity_deeplink_mismatch",
            "severity": "P1",
            "scope": "Deep Links / Universal & App Links",
            "summary": f"Deep-link mismatch: Android-only={dl_a[:3]}, iOS-only={dl_i[:3]}",
            "fix": "Ensure marketing & notification deep-link schemes/hosts match in AndroidManifest.xml and Info.plist/entitlements",
        })

    # 4. Permissions Parity
    p_a = sorted(permissions["android"] - permissions["ios"]) if (permissions["android"] and permissions["ios"]) else []
    p_i = sorted(permissions["ios"] - permissions["android"]) if (permissions["android"] and permissions["ios"]) else []
    if p_a or p_i:
        issues.append({
            "rule": "parity_permissions_diff",
            "severity": "P2",
            "scope": "Permissions",
            "summary": f"Permission divergence: Android-only={p_a}, iOS-only={p_i}",
            "fix": "Confirm permission differences are intentional and privacy disclosures match both stores",
        })

    # 5. Feature Flag Parity
    ff_a = sorted(feature_flags["android"] - feature_flags["ios"]) if (feature_flags["android"] and feature_flags["ios"]) else []
    ff_i = sorted(feature_flags["ios"] - feature_flags["android"]) if (feature_flags["android"] and feature_flags["ios"]) else []
    if ff_a or ff_i:
        issues.append({
            "rule": "parity_feature_flags_diff",
            "severity": "P2",
            "scope": "Feature Flags / Remote Config",
            "summary": f"Feature flag keys differ: Android-only={ff_a[:4]}, iOS-only={ff_i[:4]}",
            "fix": "Align Remote Config / Feature Flag keys and default fallback values across both apps",
        })

    return {
        "sharedNote": shared_note,
        "analytics": {
            "sharedCount": len(s_ev),
            "matchedCount": len(a_ev & i_ev),
            "casingDrift": casing_drift,
            "androidOnly": a_only,
            "iosOnly": i_only,
        },
        "localization": {
            "androidKeys": len(a_loc),
            "iosKeys": len(i_loc),
            "androidOnly": loc_a_only[:20],
            "iosOnly": loc_i_only[:20],
        },
        "deeplinks": {
            "android": sorted(deeplinks["android"]),
            "ios": sorted(deeplinks["ios"]),
        },
        "permissions": {
            "android": sorted(permissions["android"]),
            "ios": sorted(permissions["ios"]),
        },
        "featureFlags": {
            "sharedCount": len(feature_flags["shared"]),
            "androidOnly": ff_a,
            "iosOnly": ff_i,
        },
        "issues": issues,
    }


# --- L2 Screenshot Indexing & L3 Optional External Reports ---


def index_screenshots(screenshot_dirs):
    items = []
    if not screenshot_dirs:
        return {"count": 0, "items": [], "pairedScreens": []}
    for sdir in screenshot_dirs:
        root = Path(sdir).resolve()
        if not root.exists():
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in IGNORED_DIRS and not (Path(dp) / d).is_symlink())
            for fn in sorted(fns):
                fp = Path(dp) / fn
                if fp.is_symlink() or not _is_within_root(fp, root) or fp.suffix.lower() not in IMAGE_EXTS:
                    continue
                rel = fp.relative_to(root).as_posix()
                low = rel.lower()
                platform = "android" if "android" in low else ("ios" if ("ios" in low or "iphone" in low or "ipad" in low) else "unknown")
                theme = "dark" if "dark" in low else ("light" if "light" in low else "unspecified")
                direction = "rtl" if ("rtl" in low or "_fa" in low or "-fa" in low or "/fa/" in low) else ("ltr" if "ltr" in low else "unspecified")
                stem = re.sub(r"(?:[_\-\.](?:android|ios|iphone|dark|light|rtl|ltr|fa|en))+$", "", fp.stem.lower())
                items.append({
                    "path": str(fp),
                    "rel": rel,
                    "screen": stem or fp.stem.lower(),
                    "platform": platform,
                    "theme": theme,
                    "direction": direction,
                })
    by_screen = defaultdict(set)
    for it in items:
        if it["platform"] in ("android", "ios"):
            by_screen[it["screen"]].add(it["platform"])
    paired = sorted(sc for sc, plats in by_screen.items() if plats == {"android", "ios"})
    return {"count": len(items), "items": items, "pairedScreens": paired}


def parse_external_reports(
    sarif_paths,
    lint_xml_paths,
    junit_paths,
    compose_metric_paths=None,
    gitleaks_paths=None,
    trivy_paths=None,
    mobsf_paths=None,
    discovered=None,
    run_tool_results=None,
):
    if not (sarif_paths or lint_xml_paths or junit_paths or compose_metric_paths or gitleaks_paths or trivy_paths or mobsf_paths or run_tool_results):
        return None
    findings = []
    tools = Counter()
    warnings = []
    test_summary = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    compose_metrics = {"unstableClasses": [], "nonSkippableComposables": [], "filesParsed": 0}

    for sp in sarif_paths or []:
        p = Path(sp)
        if not p.is_file():
            warnings.append(f"SARIF file not found: {sp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"SARIF file exceeds 20MB safety cap: {sp}")
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            for run in doc.get("runs", []) or []:
                tname = run.get("tool", {}).get("driver", {}).get("name", p.stem)
                for res in run.get("results", []) or []:
                    lvl = str(res.get("level", "warning")).lower()
                    sev = "P1" if lvl == "error" else ("P2" if lvl == "warning" else "P3")
                    locs = res.get("locations", []) or []
                    uri, line = "", 0
                    if locs:
                        pl = locs[0].get("physicalLocation", {})
                        uri = pl.get("artifactLocation", {}).get("uri", "")
                        line = int(pl.get("region", {}).get("startLine", 0) or 0)
                    msg = res.get("message", {}).get("text", "")
                    rule = res.get("ruleId", "sarif")
                    findings.append({"tool": tname, "rule": rule, "severity": sev, "file": uri, "line": line, "message": msg[:140]})
                    tools[tname] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse SARIF {sp}: {exc}")

    for lp in lint_xml_paths or []:
        p = Path(lp)
        if not p.is_file():
            warnings.append(f"Android Lint XML not found: {lp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"Android Lint XML exceeds 20MB safety cap: {lp}")
            continue
        try:
            root = ET.parse(p).getroot()
            for issue in root.findall(".//issue"):
                sev_raw = (issue.attrib.get("severity") or "Warning").lower()
                sev = "P0" if sev_raw == "fatal" else ("P1" if sev_raw == "error" else "P2")
                loc = issue.find("location")
                fpath = loc.attrib.get("file", "") if loc is not None else ""
                line = int(loc.attrib.get("line", "0") or 0) if loc is not None else 0
                findings.append({
                    "tool": "AndroidLint",
                    "rule": issue.attrib.get("id", "Lint"),
                    "severity": sev,
                    "file": fpath,
                    "line": line,
                    "message": (issue.attrib.get("message") or "")[:140],
                })
                tools["AndroidLint"] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse Lint XML {lp}: {exc}")

    for jp in junit_paths or []:
        p = Path(jp)
        if not p.is_file():
            warnings.append(f"JUnit XML not found: {jp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"JUnit XML exceeds 20MB safety cap: {jp}")
            continue
        try:
            root = ET.parse(p).getroot()
            suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
            for s in suites:
                test_summary["tests"] += int(s.attrib.get("tests", 0))
                test_summary["failures"] += int(s.attrib.get("failures", 0))
                test_summary["errors"] += int(s.attrib.get("errors", 0))
                test_summary["skipped"] += int(s.attrib.get("skipped", 0))
            tools["JUnit"] += len(suites)
        except Exception as exc:
            warnings.append(f"Failed to parse JUnit XML {jp}: {exc}")

    # Compose Compiler Metrics (*-classes.txt / *-composables.txt)
    cm_files = []
    for cp in compose_metric_paths or []:
        p = Path(cp)
        if p.is_dir():
            for fn in sorted(p.rglob("*.txt")):
                if fn.name.endswith(("-classes.txt", "-composables.txt")) and not fn.is_symlink():
                    cm_files.append(fn)
        elif p.is_file():
            cm_files.append(p)
        else:
            warnings.append(f"Compose metrics path not found: {cp}")
    for cf in cm_files:
        if cf.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"Compose metrics file exceeds 20MB cap: {cf.name}")
            continue
        try:
            txt = cf.read_text(encoding="utf-8", errors="replace")
            compose_metrics["filesParsed"] += 1
            if cf.name.endswith("-classes.txt"):
                for idx, ln in enumerate(txt.splitlines(), 1):
                    m = re.match(r"^\s*unstable\s+class\s+([A-Za-z0-9_$.<>]+)", ln)
                    if m:
                        cname = m.group(1)
                        compose_metrics["unstableClasses"].append(cname)
                        findings.append({
                            "tool": "ComposeMetrics",
                            "rule": "unstable_class",
                            "severity": "P2",
                            "file": cf.name,
                            "line": idx,
                            "message": f"Unstable Compose class `{cname}` causes extra recompositions; annotate @Immutable/@Stable or use ImmutableList",
                        })
                        tools["ComposeMetrics"] += 1
            elif cf.name.endswith("-composables.txt"):
                for idx, ln in enumerate(txt.splitlines(), 1):
                    m = re.match(r"^\s*restartable\s+fun\s+([A-Za-z0-9_]+)\s*\(", ln)
                    if m and "skippable" not in ln.split("fun", 1)[0]:
                        fname = m.group(1)
                        compose_metrics["nonSkippableComposables"].append(fname)
                        findings.append({
                            "tool": "ComposeMetrics",
                            "rule": "non_skippable_composable",
                            "severity": "P2",
                            "file": cf.name,
                            "line": idx,
                            "message": f"Restartable non-skippable composable `{fname}` (unstable param prevents skipping)",
                        })
                        tools["ComposeMetrics"] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse Compose metrics {cf.name}: {exc}")

    # Gitleaks JSON reports (never echo raw secret values!)
    for gp in gitleaks_paths or []:
        p = Path(gp)
        if not p.is_file():
            warnings.append(f"Gitleaks JSON not found: {gp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"Gitleaks JSON exceeds 20MB cap: {gp}")
            continue
        try:
            items = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    rule_id = str(it.get("RuleID") or it.get("ruleID") or "secret")
                    fpath = str(it.get("File") or it.get("file") or "")
                    line = int(it.get("StartLine") or it.get("startLine") or 0)
                    desc = str(it.get("Description") or "Potential hardcoded secret detected (redacted)")
                    findings.append({
                        "tool": "Gitleaks",
                        "rule": rule_id,
                        "severity": "P0",
                        "file": fpath,
                        "line": line,
                        "message": desc[:140],
                    })
                    tools["Gitleaks"] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse Gitleaks JSON {gp}: {exc}")

    # Trivy JSON reports (CVEs & secrets)
    for tp in trivy_paths or []:
        p = Path(tp)
        if not p.is_file():
            warnings.append(f"Trivy JSON not found: {tp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"Trivy JSON exceeds 20MB cap: {tp}")
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            for res in (doc.get("Results") or []):
                target = str(res.get("Target") or p.name)
                for v in (res.get("Vulnerabilities") or []):
                    sev_raw = str(v.get("Severity") or "MEDIUM").upper()
                    sev = "P0" if sev_raw == "CRITICAL" else ("P1" if sev_raw == "HIGH" else "P2")
                    vid = str(v.get("VulnerabilityID") or "CVE")
                    pkg = str(v.get("PkgName") or "")
                    inst = str(v.get("InstalledVersion") or "")
                    fixv = str(v.get("FixedVersion") or "upgrade")
                    findings.append({
                        "tool": "Trivy",
                        "rule": vid,
                        "severity": sev,
                        "file": target,
                        "line": 0,
                        "message": f"{pkg} {inst} -> fix: {fixv}"[:140],
                    })
                    tools["Trivy"] += 1
                for sec in (res.get("Secrets") or []):
                    findings.append({
                        "tool": "Trivy",
                        "rule": str(sec.get("RuleID") or "secret"),
                        "severity": "P0",
                        "file": target,
                        "line": int(sec.get("StartLine") or 0),
                        "message": str(sec.get("Title") or "Secret detected by Trivy (redacted)")[:140],
                    })
                    tools["Trivy"] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse Trivy JSON {tp}: {exc}")

    # MobSF static analysis JSON reports
    for mp in mobsf_paths or []:
        p = Path(mp)
        if not p.is_file():
            warnings.append(f"MobSF JSON not found: {mp}")
            continue
        if p.stat().st_size > MAX_REPORT_BYTES:
            warnings.append(f"MobSF JSON exceeds 20MB cap: {mp}")
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            ma = doc.get("manifest_analysis")
            if isinstance(ma, dict):
                ma_items = ma.get("manifest_findings") or []
            elif isinstance(ma, list):
                ma_items = ma
            else:
                ma_items = []
            for item in ma_items:
                if not isinstance(item, dict):
                    continue
                sraw = str(item.get("severity") or "warning").lower()
                if sraw not in ("high", "warning", "error"):
                    continue
                sev = "P0" if sraw in ("high", "error") else "P1"
                findings.append({
                    "tool": "MobSF",
                    "rule": str(item.get("rule") or "manifest"),
                    "severity": sev,
                    "file": "AndroidManifest.xml / Info.plist",
                    "line": 0,
                    "message": str(item.get("title") or item.get("description") or "MobSF finding")[:140],
                })
                tools["MobSF"] += 1
            ca = doc.get("code_analysis")
            if isinstance(ca, dict):
                ca_map = ca.get("findings") if isinstance(ca.get("findings"), dict) else ca
                for rule_id, meta in ca_map.items():
                    if not isinstance(meta, dict):
                        continue
                    md = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else meta
                    sraw = str(md.get("severity") or "info").lower()
                    if sraw not in ("high", "warning"):
                        continue
                    sev = "P1" if sraw == "high" else "P2"
                    files_d = meta.get("files") if isinstance(meta.get("files"), dict) else {}
                    first_file = next(iter(files_d.keys()), "MobSF")
                    findings.append({
                        "tool": "MobSF",
                        "rule": str(rule_id),
                        "severity": sev,
                        "file": str(first_file),
                        "line": 0,
                        "message": str(md.get("description") or rule_id)[:140],
                    })
                    tools["MobSF"] += 1
        except Exception as exc:
            warnings.append(f"Failed to parse MobSF JSON {mp}: {exc}")

    findings.sort(key=lambda x: (SEV_RANK.get(x["severity"], 9), x["tool"], x["file"], x["line"]))
    return {
        "tools": dict(tools),
        "findingsCount": len(findings),
        "findings": findings,
        "junit": test_summary if junit_paths else None,
        "composeMetrics": compose_metrics if compose_metrics["filesParsed"] else None,
        "discovered": discovered,
        "runTools": run_tool_results,
        "warnings": warnings,
    }


# --- OSS Auto-Discovery, Tool Doctor & Safe Opt-in Runner ---

OSS_TOOL_CATALOG = [
    {"id": "detekt", "bin": "detekt", "cat": "Code & Compose", "platforms": ("android", "kmp"), "focus": "engineering,performance", "install": "brew install detekt", "run": "detekt --report sarif:build/reports/detekt.sarif", "runner": True},
    {"id": "swiftlint", "bin": "swiftlint", "cat": "Code & Compose", "platforms": ("ios", "swift-android"), "focus": "engineering,ui-ux", "install": "brew install swiftlint", "run": "swiftlint lint --reporter sarif > reports/swiftlint.sarif", "runner": True},
    {"id": "periphery", "bin": "periphery", "cat": "Code & Compose", "platforms": ("ios",), "focus": "engineering,performance", "install": "brew install peripheryapp/periphery/periphery", "run": "periphery scan --format json", "runner": True},
    {"id": "semgrep", "bin": "semgrep", "cat": "Security & Secrets", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "security-store", "install": "brew install semgrep", "run": "semgrep scan --config auto --sarif --output reports/semgrep.sarif", "runner": True},
    {"id": "gitleaks", "bin": "gitleaks", "cat": "Security & Secrets", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "security-store", "install": "brew install gitleaks", "run": "gitleaks detect --no-git -f json -r reports/gitleaks.json", "runner": True},
    {"id": "trivy", "bin": "trivy", "cat": "Security & Secrets", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "security-store", "install": "brew install trivy", "run": "trivy fs --scanners vuln,secret -f json -o reports/trivy.json .", "runner": True},
    {"id": "maestro", "bin": "maestro", "cat": "E2E, Snapshots & Chaos", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "states-lists,chaos", "install": "curl -Ls https://get.maestro.mobile.dev | bash", "run": "maestro test .maestro/ --format junit --output reports/maestro-junit.xml", "runner": False},
    {"id": "mitmproxy", "bin": "mitmproxy", "cat": "E2E, Snapshots & Chaos", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "chaos,security-store", "install": "brew install mitmproxy", "run": "mitmproxy -p 8080", "runner": False},
    {"id": "adb", "bin": "adb", "cat": "Platform & Release", "platforms": ("android", "kmp", "swift-android"), "focus": "performance,chaos", "install": "brew install --cask android-platform-tools", "run": "adb shell dumpsys gfxinfo <pkg> framestats", "runner": False},
    {"id": "xcrun", "bin": "xcrun", "cat": "Platform & Release", "platforms": ("ios", "kmp", "swift-android"), "focus": "performance,a11y-rtl", "install": "xcode-select --install", "run": "xcrun simctl io booted screenshot screenshots/screen_ios.png", "runner": False},
    {"id": "fastlane", "bin": "fastlane", "cat": "Platform & Release", "platforms": ("android", "ios", "kmp", "swift-android"), "focus": "marketing,security-store", "install": "brew install fastlane", "run": "fastlane precheck", "runner": False},
]

ALLOWED_RUN_TOOLS = {t["id"] for t in OSS_TOOL_CATALOG if t["runner"]}


def auto_discover_reports(root_dirs):
    """Discover standard OSS report artifacts & snapshot dirs safely (symlink-guarded, fail-open)."""
    found = {
        "sarif": [],
        "lint_xml": [],
        "junit": [],
        "compose_metrics": [],
        "gitleaks": [],
        "trivy": [],
        "mobsf": [],
        "screenshots": [],
    }
    report_walk_skip = {".git", "node_modules", ".gradle", ".idea", "DerivedData", "Pods", ".venv", "venv", "__pycache__"}
    seen = {k: set() for k in found}

    def add_unique(bucket, path_obj):
        s = str(path_obj)
        if s not in seen[bucket]:
            seen[bucket].add(s)
            found[bucket].append(s)

    for rdir in root_dirs:
        root = Path(rdir).resolve()
        if not root.is_dir():
            continue
        for dp, dns, fns in os.walk(root):
            dp_path = Path(dp)
            next_dns = []
            for d in sorted(dns):
                if d in report_walk_skip:
                    continue
                d_path = dp_path / d
                if d_path.is_symlink() or not _is_within_root(d_path, root):
                    continue
                dl = d.lower()
                if dl in ("snapshots", "roborazzi", "__snapshots__", "screenshots"):
                    add_unique("screenshots", d_path)
                    continue
                next_dns.append(d)
            dns[:] = next_dns
            rel_dir = dp_path.relative_to(root).as_posix().lower()
            in_report_dir = any(seg in rel_dir for seg in ("report", "test-results", "compose_metrics", "compose-reports", "metrics")) or rel_dir == "."
            if not in_report_dir:
                continue
            for fn in sorted(fns):
                fp = dp_path / fn
                if fp.is_symlink() or not _is_within_root(fp, root):
                    continue
                fl = fn.lower()
                if fl.endswith(".sarif"):
                    add_unique("sarif", fp)
                elif fl.startswith("lint-results") and fl.endswith(".xml"):
                    add_unique("lint_xml", fp)
                elif fl.endswith(".xml") and (fl.startswith("test-") or "junit" in fl or "maestro" in fl):
                    add_unique("junit", fp)
                elif fl.endswith(("-classes.txt", "-composables.txt")):
                    add_unique("compose_metrics", fp)
                elif fl.endswith(".json") and "gitleaks" in fl:
                    add_unique("gitleaks", fp)
                elif fl.endswith(".json") and "trivy" in fl:
                    add_unique("trivy", fp)
                elif fl.endswith(".json") and "mobsf" in fl:
                    add_unique("mobsf", fp)
    return found


def run_oss_doctor(topo):
    active_tags = set(topo.get("targetPlatforms") or []) | set(topo.get("codeStacks") or [])
    if not active_tags:
        active_tags = {"android", "ios"}
    items = []
    for t in OSS_TOOL_CATALOG:
        relevant = bool(active_tags & set(t["platforms"]))
        if not relevant:
            continue
        loc = shutil.which(t["bin"])
        items.append({
            "id": t["id"],
            "category": t["cat"],
            "installed": bool(loc),
            "path": loc,
            "focus": t["focus"],
            "canAutoRun": t["runner"],
            "install": t["install"],
            "run": t["run"],
        })
    installed_cnt = sum(1 for x in items if x["installed"])
    return {
        "topology": topo["topology"],
        "targetPlatforms": topo["targetPlatforms"],
        "installedCount": installed_cnt,
        "totalCount": len(items),
        "tools": items,
    }


def render_doctor_card(doc, st):
    w = 82
    inst, tot = doc["installedCount"], doc["totalCount"]
    ratio_badge = st.green(f"✓ {inst}/{tot} installed") if inst >= max(1, tot // 2) else st.yellow(f"● {inst}/{tot} installed")
    print(card_top("Mobile Review · OSS Tool Doctor", ratio_badge, st, width=w))
    plats = ", ".join(doc["targetPlatforms"]) or "android, ios"
    print(card_row("Topology", f"{st.white(doc['topology'])}  {st.dim('targets:')} {st.cyan(plats)}", st))
    by_cat = defaultdict(list)
    for t in doc["tools"]:
        by_cat[t["category"]].append(t)
    for cat, tlist in by_cat.items():
        print(card_sec(cat, st, width=w))
        for t in tlist:
            dot = st.green("●") if t["installed"] else st.gray("○")
            name_s = st.white(f"{t['id']:12s}") if t["installed"] else st.dim(f"{t['id']:12s}")
            auto_tag = st.cyan(" [auto-run]") if t["canAutoRun"] else st.dim(" [report]  ")
            if t["installed"]:
                detail = st.green("installed") + st.dim(f"  · focus: {t['focus']}")
            else:
                detail = st.dim(f"missing    · {t['install']}")
            print(card_line(f"{dot} {name_s}{auto_tag}  {detail}", st))
    print(card_sec("Quick Integration Commands", st, width=w))
    print(card_line(f"{st.cyan('Auto-ingest reports:')}  {st.white('mobile-review-prep --dir . --auto-reports')}", st))
    print(card_line(f"{st.cyan('Run installed OSS:  ')}  {st.white('mobile-review-prep --dir . --run-tools')}", st))
    print(card_line(f"{st.cyan('CI pipeline recipe: ')}  {st.dim('tools/mobile-app-review/examples/oss-pipeline.sh')}", st))
    print(card_end(st.dim("💡 All OSS integrations are 100% optional & fail-open; core CLI always runs with 0 deps."), st))


def run_allowlisted_tools(tool_spec, primary_root, topo, tmp_dir):
    """Opt-in, strict-allowlist, shell=False runner for fast local OSS analyzers."""
    root_s = str(Path(primary_root).resolve())
    tmp_p = Path(tmp_dir)
    if tool_spec == "auto":
        active_tags = set(topo.get("targetPlatforms") or []) | set(topo.get("codeStacks") or [])
        requested = [t["id"] for t in OSS_TOOL_CATALOG if t["runner"] and (not active_tags or (active_tags & set(t["platforms"]))) and t["id"] != "periphery"]
    else:
        requested = [x.strip().lower() for x in tool_spec.split(",") if x.strip()]
        invalid = [x for x in requested if x not in ALLOWED_RUN_TOOLS]
        if invalid:
            raise SystemExit(f"Unsupported --run-tools entry: {', '.join(invalid)}. Allowed: {', '.join(sorted(ALLOWED_RUN_TOOLS))}")

    generated = {"sarif": [], "gitleaks": [], "trivy": []}
    results = []
    for tid in requested:
        if not shutil.which(tid):
            results.append({"tool": tid, "status": "not_installed", "note": "binary not found in PATH"})
            continue
        try:
            if tid == "gitleaks":
                out_f = tmp_p / "gitleaks.json"
                proc = subprocess.run(
                    ["gitleaks", "detect", "--source", root_s, "--no-git", "--report-format", "json", "--report-path", str(out_f), "--exit-code", "0"],
                    shell=False, capture_output=True, text=True, timeout=120,
                )
                if out_f.is_file():
                    generated["gitleaks"].append(str(out_f))
                    results.append({"tool": tid, "status": "ok", "rc": proc.returncode})
                else:
                    results.append({"tool": tid, "status": "warn", "note": (proc.stderr or "no report produced").strip()[:100]})
            elif tid == "trivy":
                out_f = tmp_p / "trivy.json"
                proc = subprocess.run(
                    ["trivy", "fs", "--scanners", "vuln,secret", "--format", "json", "--output", str(out_f), "--quiet", root_s],
                    shell=False, capture_output=True, text=True, timeout=120,
                )
                if out_f.is_file():
                    generated["trivy"].append(str(out_f))
                    results.append({"tool": tid, "status": "ok", "rc": proc.returncode})
                else:
                    results.append({"tool": tid, "status": "warn", "note": (proc.stderr or "no report produced").strip()[:100]})
            elif tid == "semgrep":
                out_f = tmp_p / "semgrep.sarif"
                proc = subprocess.run(
                    ["semgrep", "scan", "--config", "auto", "--metrics=off", "--sarif", "--output", str(out_f), "--quiet", root_s],
                    shell=False, capture_output=True, text=True, timeout=120,
                )
                if out_f.is_file():
                    generated["sarif"].append(str(out_f))
                    results.append({"tool": tid, "status": "ok", "rc": proc.returncode})
                else:
                    results.append({"tool": tid, "status": "warn", "note": (proc.stderr or "semgrep skipped/offline").strip()[:100]})
            elif tid == "swiftlint":
                out_f = tmp_p / "swiftlint.sarif"
                proc = subprocess.run(
                    ["swiftlint", "lint", "--reporter", "sarif", "--quiet", root_s],
                    shell=False, capture_output=True, text=True, timeout=120,
                )
                if proc.stdout.strip().startswith("{"):
                    out_f.write_text(proc.stdout, encoding="utf-8")
                    generated["sarif"].append(str(out_f))
                    results.append({"tool": tid, "status": "ok", "rc": proc.returncode})
                else:
                    results.append({"tool": tid, "status": "warn", "note": (proc.stderr or "no SARIF output").strip()[:100]})
            elif tid == "detekt":
                out_f = tmp_p / "detekt.sarif"
                proc = subprocess.run(
                    ["detekt", "--input", root_s, "--report", f"sarif:{out_f}"],
                    shell=False, capture_output=True, text=True, timeout=120,
                )
                if out_f.is_file():
                    generated["sarif"].append(str(out_f))
                    results.append({"tool": tid, "status": "ok", "rc": proc.returncode})
                else:
                    results.append({"tool": tid, "status": "warn", "note": (proc.stderr or "no SARIF output").strip()[:100]})
            elif tid == "periphery":
                proc = subprocess.run(
                    ["periphery", "scan", "--format", "json", "--quiet"],
                    cwd=root_s, shell=False, capture_output=True, text=True, timeout=120,
                )
                results.append({"tool": tid, "status": "ok" if proc.returncode == 0 else "warn", "note": f"rc={proc.returncode}"})
        except subprocess.TimeoutExpired:
            results.append({"tool": tid, "status": "timeout", "note": "exceeded 120s safety timeout"})
        except OSError as exc:
            results.append({"tool": tid, "status": "warn", "note": str(exc)[:100]})
    return generated, results


# --- Deterministic Scoring, 4-Team Scorecard & Baseline Delta ---


def grade_letter(idx):
    if idx >= 95: return "A+"
    if idx >= 90: return "A"
    if idx >= 85: return "A-"
    if idx >= 80: return "B+"
    if idx >= 75: return "B"
    if idx >= 70: return "B-"
    if idx >= 60: return "C"
    if idx >= 50: return "D"
    return "F"


def evaluate_score(raw_scores, blockers=None, majors=None, minors=None, nits=None, block_release=False, label="Full 360° Audit"):
    blockers = list(blockers or [])
    majors = list(majors or [])
    minors = list(minors or [])
    nits = list(nits or [])
    b_cnt = Counter(blockers)
    m_cnt = Counter(majors)
    n_cnt = Counter(minors)
    t_cnt = Counter(nits)

    scored_dims = {}
    na_dims = []
    for mod in MODULE_ORDER:
        val = raw_scores.get(mod)
        if val is None or str(val).strip().upper() == "N/A":
            na_dims.append(mod)
            continue
        base = max(0, min(100, int(round(float(val)))))
        ded = (
            b_cnt.get(mod, 0) * DEDUCTION_BLOCKER
            + m_cnt.get(mod, 0) * DEDUCTION_MAJOR
            + n_cnt.get(mod, 0) * DEDUCTION_MINOR
            + t_cnt.get(mod, 0) * DEDUCTION_NIT
        )
        scored_dims[mod] = max(0, base - ded)

    if not scored_dims:
        weighted_idx = 0
    else:
        total_w = sum(max(1, FOCUS_MODULES[m]["weight"] or 8) for m in scored_dims)
        weighted_idx = round(sum(scored_dims[m] * max(1, FOCUS_MODULES[m]["weight"] or 8) for m in scored_dims) / total_w)

    idx = weighted_idx
    gate_applied = False
    gate_reason = None
    total_p0 = sum(b_cnt.values())
    total_p1 = sum(m_cnt.values())
    sec_p0 = b_cnt.get("security-store", 0) > 0

    if total_p0 > 0 and idx > 50:
        idx = 50
        gate_applied = True
        gate_reason = f"{total_p0} P0 blocker(s) -> max 50"
    elif total_p1 > 0 and idx > 70:
        idx = 70
        gate_applied = True
        gate_reason = f"{total_p1} P1 major(s) -> max 70"

    if block_release or sec_p0:
        readiness = "DO NOT RELEASE — SECURITY / STORE BLOCKER"
    elif total_p0 > 0:
        readiness = "DO NOT RELEASE — P0 BLOCKER"
    elif total_p1 > 0 or idx < 75:
        readiness = "FIX BEFORE RELEASE"
    elif sum(n_cnt.values()) > 0 or idx < 90:
        readiness = "RELEASE WITH MINOR NOTES"
    else:
        readiness = "READY FOR STORE RELEASE"

    # Compute 4-team scorecard
    team_scores = {}
    for team_key in TEAM_LABELS:
        mods = [m for m in scored_dims if FOCUS_MODULES[m]["team"] == team_key]
        if not mods:
            team_scores[team_key] = None
        else:
            tw = sum(max(1, FOCUS_MODULES[m]["weight"] or 8) for m in mods)
            team_scores[team_key] = round(sum(scored_dims[m] * max(1, FOCUS_MODULES[m]["weight"] or 8) for m in mods) / tw)

    return {
        "label": label,
        "qualityIndex": idx,
        "weightedIndex": weighted_idx,
        "grade": grade_letter(idx),
        "readiness": readiness,
        "gateApplied": gate_applied,
        "gateReason": gate_reason,
        "dimensions": scored_dims,
        "naDimensions": na_dims,
        "teamScores": team_scores,
        "blockerCounts": dict(b_cnt),
        "majorCounts": dict(m_cnt),
        "minorCounts": dict(n_cnt),
    }


def compute_static_score(active_modules, findings):
    """Auto-compute a deterministic static pre-audit score so terminal users get instant grading without an AI agent."""
    raw = {}
    blockers, majors, minors, nits = [], [], [], []
    # Only static-auditable modules get a static score; purely visual/human ones stay N/A unless findings exist
    static_capable = {"engineering", "security-store", "performance", "ui-ux", "components", "icons", "marketing", "a11y-rtl", "chaos", "states-lists", "motion", "database", "release-binary", "testing-qa", "parity"}
    f_mods = {f["module"] for f in findings if not f["isTest"]}
    for m in MODULE_ORDER:
        if m not in active_modules:
            raw[m] = None
        elif m in static_capable or m in f_mods:
            raw[m] = 100
        else:
            raw[m] = None
    for f in findings:
        if f["isTest"]:
            continue
        s, m = f["severity"], f["module"]
        if s == "P0": blockers.append(m)
        elif s == "P1": majors.append(m)
        elif s == "P2": minors.append(m)
        else: nits.append(m)
    return evaluate_score(raw, blockers=blockers, majors=majors, minors=minors, nits=nits, label="Static Pre-Audit Score")


def compare_baseline(current_data, baseline_path):
    p = Path(baseline_path)
    if not p.is_file():
        return {"warning": f"Baseline file not found: {baseline_path}"}
    if p.stat().st_size > MAX_REPORT_BYTES:
        return {"warning": f"Baseline file exceeds 20MB safety cap: {baseline_path}"}
    try:
        prev = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        prev_score = (prev.get("staticScore") or prev.get("score") or {}).get("qualityIndex")
        cur_score = (current_data.get("staticScore") or {}).get("qualityIndex")
        prev_keys = {(f["rule"], f["file"], f["line"]) for f in prev.get("findings", [])}
        cur_keys = {(f["rule"], f["file"], f["line"]) for f in current_data.get("findings", [])}
        return {
            "baselineFile": str(p.name),
            "previousScore": prev_score,
            "currentScore": cur_score,
            "scoreDelta": (cur_score - prev_score) if (prev_score is not None and cur_score is not None) else None,
            "resolvedCount": len(prev_keys - cur_keys),
            "newCount": len(cur_keys - prev_keys),
            "unchangedCount": len(prev_keys & cur_keys),
        }
    except Exception as exc:
        return {"warning": f"Failed to parse baseline {baseline_path}: {exc}"}


# --- Output Renderers (Terminal Card + Standalone Markdown) ---


def render_terminal_report(data, st):
    w = 82
    topo = data["topology"]
    sc = data["staticScore"]
    r = sc["readiness"]
    badge = (
        st.red("🔴 " + r) if r.startswith("DO NOT")
        else (st.yellow("🟠 " + r) if r.startswith("FIX")
        else (st.yellow("🟡 " + r) if r.startswith("RELEASE WITH") else st.green("🟢 " + r)))
    )
    print(card_top("Mobile App Review Prep (360°)", badge, st, width=w))
    print(card_row("Topology", f"{st.white(topo['topology'])}  {st.dim('targets:')} {st.cyan(', '.join(topo['targetPlatforms']) or 'unknown')}  {st.dim('stacks:')} {', '.join(topo['codeStacks']) or 'unknown'}", st))
    if topo["uiFrameworks"]:
        print(card_row("UI Stack", st.cyan(", ".join(topo["uiFrameworks"])), st))
    cfg = data["config"]
    cfg_s = st.green(f"✓ {cfg['path']}") if cfg["present"] else st.dim("default profile")
    if cfg.get("warning"):
        cfg_s = st.yellow(f"⚠ {cfg['warning']}")
    flags = f"domain={cfg['domain']} · rtl={'on' if data['rtlActive'] else 'off'} · persian={'on' if data['persianActive'] else 'off'}"
    print(card_row("Profile", f"{cfg_s}  {st.dim('(' + flags + ')')}", st))
    mode_tag = f"(mode={data['mode']})"
    print(card_row("Focus", f"{st.cyan(', '.join(data['activeModules']))}  {st.dim(mode_tag)}", st))
    refs = ", ".join(st.cyan(f"references/{FOCUS_MODULES[m]['ref']}") for m in data["activeModules"])
    print(card_row("Load Refs", refs, st))

    idx = sc["qualityIndex"]
    g = sc["grade"]
    col = st.green if idx >= 85 else (st.yellow if idx >= 65 else st.red)
    gate_s = st.yellow(f"  ({sc['gateReason']})") if sc["gateApplied"] else ""
    print(card_row("Static Grade", f"{col(f'Grade {g}')}  {render_bar(idx, 12, st)} {col(f'{idx:3d}/100')}{gate_s}", st))

    if data.get("baseline"):
        b = data["baseline"]
        if b.get("warning"):
            print(card_row("Baseline", st.yellow(f"⚠ {b['warning']}"), st))
        else:
            delta = b.get("scoreDelta")
            d_str = (st.green(f"+{delta}") if delta > 0 else (st.red(str(delta)) if delta < 0 else st.dim("0"))) if delta is not None else "n/a"
            print(card_row("Baseline", f"Δ {d_str} pts · {st.green(str(b['resolvedCount']) + ' resolved')} · {st.red(str(b['newCount']) + ' new')}", st))

    # 4-Team Scorecard
    print(card_sec("Team Scorecard (Static Pre-Audit)", st, width=w))
    for tkey, tlabel in TEAM_LABELS.items():
        val = sc["teamScores"].get(tkey)
        if val is None:
            print(card_line(f"{st.dim(f'{tlabel:30s}')} {st.gray('[··········]')}  {st.dim('   N/A')}", st))
        else:
            tcol = st.green if val >= 85 else (st.yellow if val >= 65 else st.red)
            print(card_line(f"{st.white(f'{tlabel:30s}')} {render_bar(val, 10, st)} {tcol(f'{val:3d}/100')}", st))

    # Findings
    f_list = data["findings"]
    counts = Counter(f["severity"] for f in f_list)
    summary_c = f"P0:{counts['P0']} · P1:{counts['P1']} · P2:{counts['P2']} · P3:{counts['P3']}"
    print(card_sec(f"Static Findings ({len(f_list)} · {summary_c})", st, width=w))
    if not f_list:
        print(card_line(st.green("✓ Zero static findings in selected focus modules"), st))
    else:
        for f in f_list[:25]:
            s = f["severity"]
            s_col = st.red(s) if s == "P0" else (st.yellow(s) if s in ("P1", "P2") else st.dim(s))
            loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
            print(card_line(f"{s_col} {st.cyan('[' + f['module'] + ':' + f['rule'] + ']')} {st.white(loc)}", st))
            print(card_line(f"   {st.dim(f['snippet'][:96])}", st))
            print(card_line(f"   {st.green('Fix:')} {st.dim(f['fix'])}", st))
        if len(f_list) > 25:
            print(card_line(st.dim(f"... +{len(f_list) - 25} more findings (use --format json or --format markdown for full output)"), st))

    # Screen & Sheet State Inventory
    if data["screenInventory"]:
        inc = [s for s in data["screenInventory"] if s["hasLoading"] and (not s["hasEmpty"] or not s["hasError"])]
        print(card_sec(f"Screen & Sheet State Inventory ({len(data['screenInventory'])} total · {len(inc)} incomplete)", st, width=w))
        for s in data["screenInventory"][:16]:
            ld = st.green("L") if s["hasLoading"] else st.gray("·")
            sh = st.cyan("S") if s.get("hasShimmer") else st.gray("·")
            em = st.green("E") if s["hasEmpty"] else st.yellow("·")
            er = st.green("R") if s["hasError"] else st.yellow("·")
            of = st.green("O") if s.get("hasOffline") else st.gray("·")
            pf = st.green("F") if s.get("hasPullToRefresh") else st.gray("·")
            rt = st.green("T") if s.get("hasRetry") else st.gray("·")
            pv = st.cyan("P") if s["hasPreview"] else st.gray("·")
            sname = f"{s['name']:24s}"
            print(card_line(f"[{ld}{sh}{em}{er}{of}{pf}{rt}{pv}] {st.white(sname)} {st.dim(s['file'] + ':' + str(s['line']))}", st))
        if len(data["screenInventory"]) > 16:
            print(card_line(st.dim(f"... +{len(data['screenInventory']) - 16} more screens (use --format markdown or --json for complete table)"), st))
        print(card_line(st.dim("Legend: L=Load · S=Shimmer · E=Empty · R=Error · O=Offline · F=PTR · T=Retry · P=Preview"), st))

    # Database Tables & Migrations Inventory
    db_inv = data.get("dbInventory") or {}
    if db_inv.get("tables") or db_inv.get("migrations"):
        print(card_sec(f"Database Inventory ({len(db_inv.get('tables', []))} tables · {len(db_inv.get('migrations', []))} migrations)", st, width=w))
        for t in db_inv.get("tables", [])[:12]:
            tkind = f"[{t['kind']:16s}]"
            tname = f"{t['name']:24s}"
            print(card_line(f"{st.cyan(tkind)} {st.white(tname)} {st.dim(t['file'] + ':' + str(t['line']))}", st))
        for mg in db_inv.get("migrations", [])[:8]:
            print(card_line(f"{st.green('[Migration       ]')} {st.white(mg['kind'])}  {st.dim(mg['file'] + ':' + str(mg['line']))}", st))

    # Testing & Device QA Inventory
    qa_inv = data.get("qaInventory") or {}
    if "testing-qa" in data["activeModules"] and qa_inv:
        rr = st.green(qa_inv["riskRegister"]) if qa_inv.get("riskRegister") else st.yellow("missing")
        cs = st.green(qa_inv["crashScenarios"]) if qa_inv.get("crashScenarios") else st.dim("none yet")
        print(card_sec("Testing & Real-Device QA Inventory", st, width=w))
        print(card_line(f"Tests        unit={qa_inv.get('unitTests', 0)} · arch/Konsist={qa_inv.get('archTests', 0)} · migration={qa_inv.get('migrationTests', 0)} · snapshot={qa_inv.get('snapshotTests', 0)} · skipped={qa_inv.get('disabledTests', 0)}", st))
        print(card_line(f"QA Docs      Risk Register: {rr}  ·  Crash Scenarios: {cs}", st))

    # Parity Summary
    if data.get("parity"):
        par = data["parity"]
        print(card_sec("Cross-Platform Parity (Android <-> iOS)", st, width=w))
        if par.get("sharedNote"):
            print(card_line(st.cyan("ℹ " + par["sharedNote"]), st))
        an = par["analytics"]
        print(card_line(f"Analytics    matched={an['matchedCount']} · shared={an['sharedCount']} · drift={len(an['casingDrift'])} · A-only={len(an['androidOnly'])} · iOS-only={len(an['iosOnly'])}", st))
        lo = par["localization"]
        print(card_line(f"Localization Android={lo['androidKeys']} keys · iOS={lo['iosKeys']} keys · A-only={len(lo['androidOnly'])} · iOS-only={len(lo['iosOnly'])}", st))
        dl = par["deeplinks"]
        print(card_line(f"Deep Links   Android={len(dl['android'])} · iOS={len(dl['ios'])}", st))
        pm = par["permissions"]
        print(card_line(f"Permissions  Android={', '.join(pm['android']) or 'none'} | iOS={', '.join(pm['ios']) or 'none'}", st))

    # Screenshots & External Reports
    ss = data["screenshots"]
    if ss["count"]:
        print(card_sec(f"Screenshots Indexed ({ss['count']} · {len(ss['pairedScreens'])} paired A/iOS)", st, width=w))
        for it in ss["items"][:10]:
            ptag = f"[{it['platform']:7s}]"
            scname = f"{it['screen']:20s}"
            print(card_line(f"{st.cyan(ptag)} {st.white(scname)} {st.dim(it['theme'] + '/' + it['direction'])}  {st.dim(it['rel'])}", st))

    ext = data.get("externalReports")
    if ext:
        e_cnt = Counter(f["severity"] for f in ext["findings"])
        e_sum = f"P0:{e_cnt['P0']} · P1:{e_cnt['P1']} · P2:{e_cnt['P2']} · P3:{e_cnt['P3']}"
        print(card_sec(f"OSS & External Reports ({ext['findingsCount']} findings · {e_sum})", st, width=w))
        if ext.get("runTools"):
            rt_bits = []
            for rt in ext["runTools"]:
                if rt["status"] == "ok":
                    rt_bits.append(st.green(f"✓ {rt['tool']}"))
                elif rt["status"] == "not_installed":
                    rt_bits.append(st.dim(f"○ {rt['tool']}"))
                else:
                    rt_bits.append(st.yellow(f"⚠ {rt['tool']}"))
            print(card_line(f"{st.dim('RunTools:')}  " + "  ".join(rt_bits), st))
        t_bits = ", ".join(f"{k} ({v})" for k, v in sorted(ext["tools"].items()))
        if t_bits:
            print(card_line(f"{st.dim('Sources: ')}  {st.cyan(t_bits)}", st))
        if ext.get("composeMetrics"):
            cm = ext["composeMetrics"]
            u_cnt = len(cm["unstableClasses"])
            ns_cnt = len(cm["nonSkippableComposables"])
            u_col = st.yellow if u_cnt else st.green
            ns_col = st.yellow if ns_cnt else st.green
            print(card_line(f"{st.dim('Compose: ')}  {u_col(f'{u_cnt} unstable class(es)')} · {ns_col(f'{ns_cnt} non-skippable composable(s)')}", st))
        if ext.get("junit"):
            ju = ext["junit"]
            j_badge = st.red(f"✕ {ju['failures'] + ju['errors']} failed") if (ju["failures"] + ju["errors"]) else st.green("✓ all passed")
            j_meta = f"(tests={ju['tests']} · skipped={ju['skipped']})"
            print(card_line(f"{st.dim('Tests:   ')}  {j_badge} {st.dim(j_meta)}", st))
        for ef in ext["findings"][:12]:
            es = ef["severity"]
            ecol = st.red(es) if es == "P0" else (st.yellow(es) if es == "P1" else (st.cyan(es) if es == "P2" else st.dim(es)))
            eloc = f"{ef['file']}:{ef['line']}" if ef.get("line") else ef["file"]
            etag = f"[{ef['tool']}:{ef['rule']}]"
            print(card_line(f"{ecol} {st.cyan(etag)} {st.white(eloc)}  {st.gray('→')}  {st.dim(ef['message'][:78])}", st))
        if ext["findingsCount"] > 12:
            print(card_line(st.dim(f"... +{ext['findingsCount'] - 12} more external findings (use --format markdown or --json)"), st))
        for wmsg in ext.get("warnings", [])[:3]:
            print(card_line(st.yellow(f"⚠ {wmsg}"), st))

    print(card_end(st.dim("💡 Try `--doctor`, `--auto-reports`, `--checklist <module>`, or pair with `mobile-app-review` skill."), st))


def render_grade_card(res, st):
    w = 82
    r = res["readiness"]
    badge = (
        st.red("🔴 " + r) if r.startswith("DO NOT")
        else (st.yellow("🟠 " + r) if r.startswith("FIX")
        else (st.yellow("🟡 " + r) if r.startswith("RELEASE WITH") else st.green("🟢 " + r)))
    )
    print(card_top(f"Mobile App Review · {res['label']}", badge, st, width=w))
    idx = res["qualityIndex"]
    g = res["grade"]
    col = st.green if idx >= 85 else (st.yellow if idx >= 65 else st.red)
    gate_s = st.yellow(f"  (gated from {res['weightedIndex']} · {res['gateReason']})") if res["gateApplied"] else ""
    print(card_row("Grade", f"{col(f'Grade {g}')}  {render_bar(idx, 12, st)} {col(f'{idx:3d}/100')}{gate_s}", st, 11))
    print(card_sec("4-Team Executive Breakdown", st, width=w))
    for tkey, tlabel in TEAM_LABELS.items():
        val = res["teamScores"].get(tkey)
        if val is None:
            print(card_line(f"{st.dim(f'{tlabel:30s}')} {st.gray('[··········]')}  {st.dim('   N/A')}", st))
        else:
            tcol = st.green if val >= 85 else (st.yellow if val >= 65 else st.red)
            print(card_line(f"{st.white(f'{tlabel:30s}')} {render_bar(val, 10, st)} {tcol(f'{val:3d}/100')}", st))
    print(card_sec("Module Breakdown", st, width=w))
    for mod in MODULE_ORDER:
        if mod in res["dimensions"]:
            sc = res["dimensions"][mod]
            sc_col = st.green if sc >= 85 else (st.yellow if sc >= 65 else st.red)
            tags = []
            if res["blockerCounts"].get(mod): tags.append(st.red(f"✕ {res['blockerCounts'][mod]} P0"))
            if res["majorCounts"].get(mod): tags.append(st.yellow(f"⚠ {res['majorCounts'][mod]} P1"))
            if res["minorCounts"].get(mod): tags.append(st.dim(f"· {res['minorCounts'][mod]} P2"))
            tag_s = ("  " + " · ".join(tags)) if tags else ""
            print(card_line(f"{st.white(f'{mod:16s}')} {render_bar(sc, 10, st)} {sc_col(f'{sc:3d}/100')}{tag_s}", st))
        elif mod in res["naDimensions"]:
            print(card_line(f"{st.dim(f'{mod:16s}')} {st.gray('[··········]')}  {st.dim('   N/A')}", st))
    print(card_end(f"Release Readiness: {badge}", st))


def render_markdown_report(data):
    topo = data["topology"]
    sc = data["staticScore"]
    out = [
        f"# Mobile App Review Report ({topo['topology']})",
        "",
        f"> **Readiness:** `{sc['readiness']}` · **Static Grade:** `{sc['grade']} ({sc['qualityIndex']}/100)`",
        f"> **Targets:** `{', '.join(topo['targetPlatforms'])}` · **Stacks:** `{', '.join(topo['codeStacks'])}` · **UI:** `{', '.join(topo['uiFrameworks']) or 'n/a'}`",
        f"> **Focus Modules:** `{', '.join(data['activeModules'])}` · **RTL:** `{data['rtlActive']}` · **Persian Digits:** `{data['persianActive']}`",
        "",
        "## 4-Team Scorecard (Static Pre-Audit)",
        "| Team | Score |",
        "| --- | :---: |",
    ]
    for tk, tl in TEAM_LABELS.items():
        v = sc["teamScores"].get(tk)
        out.append(f"| {tl} | {'N/A' if v is None else f'{v}/100'} |")
    out += ["", f"## Static Findings ({len(data['findings'])})"]
    if not data["findings"]:
        out.append("- Zero static findings detected in active focus modules.")
    else:
        for f in data["findings"]:
            loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
            out.append(f"- **[{f['severity']} · {f['module']} · `{f['rule']}`]** `{loc}` — `{f['snippet']}`  \n  *Fix:* {f['fix']}")
    if data.get("screenInventory"):
        out += [
            "",
            f"## Screen & Sheet State Matrix ({len(data['screenInventory'])} screens/sheets)",
            "| Screen / Sheet | File | Load | Shimmer | Empty | Error | Offline | PTR | Retry | Preview |",
            "| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        yn = lambda b: "✓" if b else "—"
        for s in data["screenInventory"]:
            out.append(
                f"| `{s['name']}` | `{s['file']}:{s['line']}` | {yn(s['hasLoading'])} | {yn(s.get('hasShimmer'))} | {yn(s['hasEmpty'])} | {yn(s['hasError'])} | {yn(s.get('hasOffline'))} | {yn(s.get('hasPullToRefresh'))} | {yn(s.get('hasRetry'))} | {yn(s['hasPreview'])} |"
            )
    db_inv = data.get("dbInventory") or {}
    if db_inv.get("tables") or db_inv.get("migrations"):
        out += [
            "",
            f"## Database Tables & Migrations ({len(db_inv.get('tables', []))} tables · {len(db_inv.get('migrations', []))} migrations)",
        ]
        for t in db_inv.get("tables", []):
            out.append(f"- **Table `{t['name']}`** ({t['kind']}) — `{t['file']}:{t['line']}`")
        for mg in db_inv.get("migrations", []):
            out.append(f"- **Migration** ({mg['kind']}) — `{mg['file']}:{mg['line']}`")
    qa_inv = data.get("qaInventory") or {}
    if "testing-qa" in data["activeModules"] and qa_inv:
        out += [
            "",
            "## Testing & Real-Device QA Inventory",
            f"- **Test Files:** unit `{qa_inv.get('unitTests', 0)}` · arch/Konsist `{qa_inv.get('archTests', 0)}` · migration `{qa_inv.get('migrationTests', 0)}` · snapshot `{qa_inv.get('snapshotTests', 0)}` · skipped/ignored `{qa_inv.get('disabledTests', 0)}`",
            f"- **QA Docs:** Risk Register `{qa_inv.get('riskRegister') or 'missing'}` · Crash Scenarios `{qa_inv.get('crashScenarios') or 'none'}`",
        ]
    if data.get("parity"):
        par = data["parity"]
        out += [
            "",
            "## Cross-Platform Parity (Android <-> iOS)",
            f"- **Analytics:** matched `{par['analytics']['matchedCount']}`, shared `{par['analytics']['sharedCount']}`, naming drift `{len(par['analytics']['casingDrift'])}`, Android-only `{len(par['analytics']['androidOnly'])}`, iOS-only `{len(par['analytics']['iosOnly'])}`",
            f"- **Localization:** Android `{par['localization']['androidKeys']}` keys vs iOS `{par['localization']['iosKeys']}` keys",
            f"- **Deep Links:** Android `{len(par['deeplinks']['android'])}` vs iOS `{len(par['deeplinks']['ios'])}`",
            f"- **Permissions:** Android `{', '.join(par['permissions']['android']) or 'none'}` vs iOS `{', '.join(par['permissions']['ios']) or 'none'}`",
        ]
    ext = data.get("externalReports")
    if ext:
        out += ["", f"## OSS & External Reports ({ext['findingsCount']} findings)"]
        if ext.get("composeMetrics"):
            cm = ext["composeMetrics"]
            out.append(f"- **Compose Compiler Metrics:** `{len(cm['unstableClasses'])}` unstable classes, `{len(cm['nonSkippableComposables'])}` non-skippable composables")
        if ext.get("junit"):
            ju = ext["junit"]
            out.append(f"- **JUnit / E2E Tests:** `{ju['tests']}` tests, `{ju['failures']}` failures, `{ju['errors']}` errors, `{ju['skipped']}` skipped")
        for ef in ext["findings"]:
            eloc = f"{ef['file']}:{ef['line']}" if ef.get("line") else ef["file"]
            out.append(f"- **[{ef['severity']} · {ef['tool']} · `{ef['rule']}`]** `{eloc}` — {ef['message']}")
    return "\n".join(out)


def print_checklist(target):
    script_dir = Path(__file__).resolve().parent
    refs_dir = script_dir.parent / "references"
    if not refs_dir.is_dir():
        # Fallback when installed as standalone binary in ~/.local/bin without sibling references/
        for cand in (
            Path.home() / ".gemini/config/skills/mobile-app-review/references",
            Path.home() / ".cursor/skills/mobile-app-review/references",
            Path.home() / ".agents/skills/mobile-app-review/references",
            Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))) / "skills/mobile-app-review/references",
        ):
            if cand.is_dir():
                refs_dir = cand
                break
    if not refs_dir.is_dir():
        print("References directory not found. Install skill files or run from repo.", file=sys.stderr)
        return 1
    targets = MODULE_ORDER if target == "all" else [t.strip() for t in target.split(",") if t.strip()]
    for mod in targets:
        if mod not in FOCUS_MODULES:
            print(f"Unknown checklist module: {mod}. Choices: {', '.join(MODULE_ORDER)}, all", file=sys.stderr)
            return 1
        rf = refs_dir / FOCUS_MODULES[mod]["ref"]
        if not rf.is_file():
            print(f"Missing reference file: {rf}", file=sys.stderr)
            return 1
        print(rf.read_text(encoding="utf-8", errors="replace").rstrip())
        print("\n" + "=" * 72 + "\n")
    return 0


def resolve_focus_modules(mode, focus_arg, topo, dual_repos):
    if focus_arg:
        mods = []
        for raw in focus_arg.split(","):
            m = raw.strip().lower()
            if not m:
                continue
            if m == "all":
                return list(MODULE_ORDER)
            if m not in FOCUS_MODULES:
                raise SystemExit(f"Unknown --focus module '{m}'. Valid choices: {', '.join(MODULE_ORDER)}, all")
            if m not in mods:
                mods.append(m)
        return mods
    mods = list(PRESET_MODES[mode])
    if mode == "full" and (dual_repos or set(topo["targetPlatforms"]) == {"android", "ios"}):
        if "parity" not in mods:
            mods.append("parity")
    return mods


def main():
    p = argparse.ArgumentParser(
        description="Zero-dependency 360° Mobile App Review CLI (Kotlin Android, Swift iOS, KMP/CMP & Swift-Android)."
    )
    p.add_argument("-V", "--version", action="version", version=f"mobile-review-prep {__version__}")
    p.add_argument("--dir", default=".", help="Project root (single platform, KMP/CMP, Swift-Android/Skip, or monorepo)")
    p.add_argument("--android", help="Optional separate Android project directory (for dual-repo parity audit)")
    p.add_argument("--ios", help="Optional separate iOS project directory (for dual-repo parity audit)")
    p.add_argument("--paths", nargs="*", default=[], help="Optional subset of files/directories to audit")
    p.add_argument("--mode", choices=list(PRESET_MODES.keys()), default="full", help="Audit preset mode (default: full)")
    p.add_argument("--focus", help=f"Comma-separated specific module(s) overriding --mode: {', '.join(MODULE_ORDER)}, all")
    p.add_argument("--config", help="Optional path to .mobile-review.json")
    p.add_argument("--no-config", action="store_true", help="Ignore .mobile-review.json")
    p.add_argument("--screenshots", action="append", default=[], help="Optional screenshot or snapshot directory (repeatable)")
    p.add_argument("--sarif", action="append", default=[], help="Optional SARIF 2.1.0 report file (repeatable)")
    p.add_argument("--lint-xml", action="append", default=[], help="Optional Android Lint XML report (repeatable)")
    p.add_argument("--junit", action="append", default=[], help="Optional JUnit / Maestro / XCUITest XML test report (repeatable)")
    p.add_argument("--compose-metrics", action="append", default=[], help="Optional Compose Compiler Metrics file or directory (*-classes.txt / *-composables.txt)")
    p.add_argument("--gitleaks", action="append", default=[], help="Optional Gitleaks JSON report file (repeatable)")
    p.add_argument("--trivy", action="append", default=[], help="Optional Trivy JSON vulnerability/secret report file (repeatable)")
    p.add_argument("--mobsf", action="append", default=[], help="Optional MobSF static analysis JSON report file (repeatable)")
    p.add_argument("--auto-reports", action="store_true", help="Auto-discover standard OSS reports & snapshot dirs (Detekt/SwiftLint/Semgrep/Lint/JUnit/ComposeMetrics/Gitleaks/Trivy/MobSF)")
    p.add_argument("--doctor", action="store_true", help="Inspect installed local OSS mobile tools for this project's topology and print copy-paste recipes")
    p.add_argument("--run-tools", nargs="?", const="auto", default=None, help="Opt-in: safely run installed allowlisted OSS analyzers (default 'auto' or comma list: semgrep,gitleaks,trivy,swiftlint,detekt,periphery)")
    p.add_argument("--baseline", help="Optional previous --format json report to compute score & finding deltas")
    p.add_argument("--checklist", help="Print bundled offline checklist(s) directly in terminal (module name, comma list, or 'all')")
    p.add_argument("--score", help="Compute deterministic 360° Grade from JSON module map (supports null/'N/A')")
    p.add_argument("--blockers", default="[]", help="JSON list of module IDs with P0 Blocker findings")
    p.add_argument("--majors", default="[]", help="JSON list of module IDs with P1 Major findings")
    p.add_argument("--minors", default="[]", help="JSON list of module IDs with P2 Minor findings")
    p.add_argument("--block-release", action="store_true", help="Force DO NOT RELEASE status")
    p.add_argument("--format", choices=["terminal", "markdown", "json"], default="terminal", help="Output format (default: terminal)")
    p.add_argument("--json", action="store_true", help="Shortcut for --format json")
    p.add_argument("--fail-on", choices=["none", "p0", "p1", "p2"], default="none", help="Exit with code 2 if findings meet severity threshold (CI gate)")
    p.add_argument("--color", action="store_const", const="always", dest="color_mode", default="auto", help="Force ANSI colors")
    p.add_argument("--no-color", action="store_const", const="never", dest="color_mode", default="auto", help="Disable ANSI colors")
    a = p.parse_args()

    out_fmt = "json" if a.json else a.format
    st = make_style(a.color_mode)

    if a.checklist:
        sys.exit(print_checklist(a.checklist))

    if a.score:
        res = evaluate_score(
            json.loads(a.score),
            blockers=json.loads(a.blockers),
            majors=json.loads(a.majors),
            minors=json.loads(a.minors),
            block_release=a.block_release,
        )
        if out_fmt == "json":
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            render_grade_card(res, st)
        return

    dual_repos = bool(a.android or a.ios)
    check_dirs = [d for d in (a.android, a.ios) if d] if dual_repos else [a.dir]
    for chk_d in check_dirs:
        if not Path(chk_d).exists():
            raise SystemExit(f"Error: target directory not found: {chk_d}")
    primary_root = Path(a.android or a.ios or a.dir).resolve()
    cfg = load_project_config(primary_root, config_path=a.config, disabled=a.no_config)

    roots_info = []
    if dual_repos:
        if a.android:
            af, _ = walk_project_files(a.android, path_filters=a.paths, ignore_globs=cfg["ignorePaths"])
            roots_info.append({"root": str(Path(a.android).resolve()), "label": "android", "hint": "android", "files": af})
        if a.ios:
            ifiles, _ = walk_project_files(a.ios, path_filters=a.paths, ignore_globs=cfg["ignorePaths"])
            roots_info.append({"root": str(Path(a.ios).resolve()), "label": "ios", "hint": "ios", "files": ifiles})
    else:
        fl, _ = walk_project_files(a.dir, path_filters=a.paths, ignore_globs=cfg["ignorePaths"])
        roots_info.append({"root": str(Path(a.dir).resolve()), "label": "", "hint": None, "files": fl})

    topo = detect_topology(roots_info)
    if a.doctor:
        doc = run_oss_doctor(topo)
        if out_fmt == "json":
            print(json.dumps(doc, indent=2, ensure_ascii=False))
        else:
            render_doctor_card(doc, st)
        return

    active_modules = resolve_focus_modules(a.mode, a.focus, topo, dual_repos)
    scan = run_static_scans(roots_info, topo, active_modules, cfg)

    sarif_list = list(a.sarif)
    lint_list = list(a.lint_xml)
    junit_list = list(a.junit)
    cm_list = list(a.compose_metrics)
    gitleaks_list = list(a.gitleaks)
    trivy_list = list(a.trivy)
    mobsf_list = list(a.mobsf)
    ss_list = list(a.screenshots)
    discovered = None

    if a.auto_reports:
        root_dirs = [e["root"] for e in roots_info]
        discovered = auto_discover_reports(root_dirs)
        sarif_list.extend(discovered["sarif"])
        lint_list.extend(discovered["lint_xml"])
        junit_list.extend(discovered["junit"])
        cm_list.extend(discovered["compose_metrics"])
        gitleaks_list.extend(discovered["gitleaks"])
        trivy_list.extend(discovered["trivy"])
        mobsf_list.extend(discovered["mobsf"])
        ss_list.extend(discovered["screenshots"])

    screenshots = index_screenshots(ss_list)
    if a.run_tools:
        with tempfile.TemporaryDirectory(prefix="mobile-review-oss-") as oss_tmp:
            gen, rt_res = run_allowlisted_tools(a.run_tools, primary_root, topo, oss_tmp)
            sarif_list.extend(gen["sarif"])
            gitleaks_list.extend(gen["gitleaks"])
            trivy_list.extend(gen["trivy"])
            external = parse_external_reports(
                sarif_list, lint_list, junit_list,
                compose_metric_paths=cm_list, gitleaks_paths=gitleaks_list,
                trivy_paths=trivy_list, mobsf_paths=mobsf_list,
                discovered=discovered, run_tool_results=rt_res,
            )
    else:
        external = parse_external_reports(
            sarif_list, lint_list, junit_list,
            compose_metric_paths=cm_list, gitleaks_paths=gitleaks_list,
            trivy_paths=trivy_list, mobsf_paths=mobsf_list,
            discovered=discovered,
        )
    static_score = compute_static_score(active_modules, scan["findings"])

    data = {
        "version": __version__,
        "mode": a.mode,
        "activeModules": active_modules,
        "recommendedReferences": [FOCUS_MODULES[m]["ref"] for m in active_modules],
        "topology": topo,
        "config": cfg,
        "rtlActive": scan["rtlActive"],
        "persianActive": scan["persianActive"],
        "findingsCount": len(scan["findings"]),
        "findings": scan["findings"],
        "screenInventory": scan["screenInventory"],
        "motionInventory": scan["motionInventory"],
        "dbInventory": scan["dbInventory"],
        "qaInventory": scan["qaInventory"],
        "parity": scan["parity"],
        "screenshots": screenshots,
        "externalReports": external,
        "staticScore": static_score,
    }
    if a.baseline:
        data["baseline"] = compare_baseline(data, a.baseline)

    if out_fmt == "json":
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif out_fmt == "markdown":
        print(render_markdown_report(data))
    else:
        render_terminal_report(data, st)

    if a.fail_on != "none":
        max_rank = {"p0": 0, "p1": 1, "p2": 2}[a.fail_on]
        static_hit = any(SEV_RANK.get(f["severity"], 9) <= max_rank and not f["isTest"] for f in scan["findings"])
        ext_hit = bool(external) and any(SEV_RANK.get(f["severity"], 9) <= max_rank for f in external["findings"])
        if static_hit or ext_hit:
            sys.exit(2)


if __name__ == "__main__":
    main()
