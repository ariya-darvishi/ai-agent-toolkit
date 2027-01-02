#!/usr/bin/env python3
"""Zero-token local code-review triage, pre-scanner, and deterministic quality grader.

Uses Python standard library only (Python 3.9+). Never modifies repo files or calls any AI model.
"""

__version__ = "1.5.0"

import argparse
import base64
from collections import Counter
import fnmatch
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

# --- Extensions & Filenames -> Reference Checklists ---

EXT_TO_REF = {
    ".kt": "kotlin-android-kmp.md",
    ".kts": "kotlin-android-kmp.md",
    ".java": "kotlin-android-kmp.md",
    ".swift": "swift-ios.md",
    ".rs": "rust.md",
    ".ts": "ts-js.md",
    ".tsx": "ts-js.md",
    ".js": "ts-js.md",
    ".jsx": "ts-js.md",
    ".mjs": "ts-js.md",
    ".cjs": "ts-js.md",
    ".go": "go.md",
    ".py": "python.md",
    ".cs": "csharp-dotnet.md",
    ".csx": "csharp-dotnet.md",
    ".razor": "csharp-dotnet.md",
    ".cshtml": "csharp-dotnet.md",
    ".csproj": "csharp-dotnet.md",
    ".props": "csharp-dotnet.md",
    ".targets": "csharp-dotnet.md",
    ".sln": "csharp-dotnet.md",
    ".slnx": "csharp-dotnet.md",
    ".sql": "sql-infra.md",
    ".tf": "sql-infra.md",
}

NAME_TO_REF = {
    "AndroidManifest.xml": "kotlin-android-kmp.md",
    "Info.plist": "swift-ios.md",
    "PrivacyInfo.xcprivacy": "swift-ios.md",
    "Package.swift": "swift-ios.md",
    "Cargo.toml": "rust.md",
    "go.mod": "go.md",
    "pyproject.toml": "python.md",
    "global.json": "csharp-dotnet.md",
    "Directory.Build.props": "csharp-dotnet.md",
    "Directory.Build.targets": "csharp-dotnet.md",
    "Directory.Packages.props": "csharp-dotnet.md",
    "NuGet.Config": "csharp-dotnet.md",
    "nuget.config": "csharp-dotnet.md",
    "Dockerfile": "sql-infra.md",
    "docker-compose.yml": "sql-infra.md",
    "docker-compose.yaml": "sql-infra.md",
    "compose.yml": "sql-infra.md",
    "compose.yaml": "sql-infra.md",
    "nginx.conf": "sql-infra.md",
}

PATH_TO_REF_RES = [
    (re.compile(r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$", re.I), "sql-infra.md"),
    (re.compile(r"(?:^|/)\.gitlab-ci\.ya?ml$", re.I), "sql-infra.md"),
    (re.compile(r"(?:^|/)Dockerfile(?:\.[^/]+)?$"), "sql-infra.md"),
    (re.compile(r"(?:^|/)migrations?/[^/]+\.sql$", re.I), "sql-infra.md"),
    (re.compile(r"(?:^|/)appsettings(?:\.[^/]+)?\.json$", re.I), "csharp-dotnet.md"),
]

IGNORED_LOCK_OR_GEN = (
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "poetry.lock",
    "uv.lock",
    "go.sum",
    "Podfile.lock",
    "Package.resolved",
    "packages.lock.json",
    ".min.js",
    ".min.css",
    ".map",
    ".pb.go",
    ".g.cs",
    ".g.i.cs",
    ".Designer.cs",
    ".designer.cs",
    ".generated.",
    "bin/Debug/",
    "bin/Release/",
    "obj/Debug/",
    "obj/Release/",
    "graphify-out/",
)

IGNORED_WALK_DIRS = {
    ".git",
    "node_modules",
    "target",
    "build",
    "dist",
    ".next",
    ".gradle",
    ".idea",
    ".venv",
    "venv",
    "__pycache__",
    "Pods",
    "DerivedData",
    "obj",
    "graphify-out",
}

METADATA_ONLY_FILES = re.compile(
    r"(?:^|/)(?:package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|Cargo\.toml|Cargo\.lock|"
    r"go\.mod|go\.sum|pyproject\.toml|poetry\.lock|uv\.lock|gradle\.properties|libs\.versions\.toml|"
    r"packages\.lock\.json|Directory\.Packages\.props|global\.json|"
    r"CHANGELOG\.md|version\.txt|VERSION|build\.gradle(?:\.kts)?)$",
    re.I,
)

SECURITY_PATH_RE = re.compile(
    r"(?i)(?:auth|login|oauth|jwt|session|token|rbac|perm|policy|security|crypto|secret|keychain|keystore|"
    r"billing|payment|checkout|refund|payout|ledger|webhook|stripe|paddle|money|wallet|"
    r"sql|migration|query|route|handler|controller|middleware|server|action|api|mcp|"
    r"AndroidManifest\.xml|Info\.plist|appsettings(?:\.[^/]+)?\.json|webview|deeplink|cors|csrf|nginx|dockerfile|\.github/workflows|\.gitlab-ci)"
)

TEST_PATH_RE = re.compile(
    r"(?i:(?:^|/)(?:[\w.-]+\.)?(?:tests?|unittests?|integrationtests?|__tests__|androidTest|commonTest|androidHostTest|iosTest)/)|"
    r"Tests?\.|(?i:(?:_tests?|\.tests?|\.specs?)\.)"
)

HASH_COMMENT_EXTS = {".py", ".yml", ".yaml", ".sh", ".toml", ".tf", ".conf"}
HASH_COMMENT_NAMES = {"Dockerfile", "nginx.conf"}
MAX_SCAN_FILE_BYTES = 512 * 1024
MAX_WALK_FILES = 200
MAX_JSON_PRESCAN_HITS = 500
MAX_CALLER_SYMBOLS = 12
MAX_CALLER_FILES = 6
MAX_EXTERNAL_CALLER_NOISE = 40
MAX_CALLEE_SYMBOLS = 12
MAX_CALLEE_RESULTS = 10
MAX_CUSTOM_SCANS = 30

CALLEE_CALL_RE = re.compile(r"(?:\bself\.[a-zA-Z_][a-zA-Z0-9_]*\.|\b[a-zA-Z_][a-zA-Z0-9_]*\.)?([a-zA-Z_][a-zA-Z0-9_]{3,})\s*\(")
HIGH_SIGNAL_CALLEE_RE = re.compile(
    r"(?i)(?:verify|claim|set_nx|settle|refund|claw|debit|credit|apply|acquire|lock|post_entries|"
    r"record_|cancel_|freeze_|revoke|validate|check_|auth|consume|reconcile|execute|sign|encrypt|decrypt|jti|nonce|token)"
)
GENERIC_CALLEES = {
    "unwrap", "expect", "clone", "format", "to_string", "to_owned", "push", "insert", "remove",
    "get", "set", "len", "is_empty", "ok", "err", "map", "map_err", "and_then", "unwrap_or",
    "unwrap_or_else", "bind", "query", "execute", "fetch_one", "fetch_all", "fetch_optional",
    "begin", "commit", "rollback", "into", "from", "as_str", "as_deref", "as_ref", "trim",
    "split", "join", "append", "entry", "json", "debug", "info", "warn", "error", "trace",
    "require", "matches", "Some", "None", "Ok", "Err", "vec", "println", "eprintln", "assert",
    "assert_eq", "assert_ne", "String", "Path", "PathBuf", "Result", "Option", "HashMap", "HashSet",
    "filter", "collect", "iter", "into_iter", "enumerate", "contains", "starts_with", "ends_with",
    "replace", "chars", "bytes", "parse", "write", "read", "open", "close", "sleep", "spawn",
    "print", "range", "list", "dict", "tuple", "bool", "str", "int", "float", "isinstance",
    "super", "require_human_crm", "saturating_add", "saturating_sub", "checked_add", "checked_sub",
}

RETRY_SIGNAL_RE = re.compile(
    r"""(?i)(?:\b503\b|LOCK_RETRY|\bretry\b[^.\n]{0,40}\bsame\s+request\b|\bis_[a-z0-9_]*retry\b|"""
    r"""\block_timeout\b|\bidempotenc|\bset_nx\b|\bclaim_jti\b|\bFOR\s+UPDATE\b)"""
)

LOCK_TIMEOUT_RE = re.compile(r"\block_timeout\b", re.I)
RAW_MAP_ERR_DB_RE = re.compile(r"\.map_err\s*\(\s*db\s*\)")
RUST_FN_DEF_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([a-zA-Z_][a-zA-Z0-9_]*)\b")

SYMBOL_DEF_RES = (
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*[<(]"),
    re.compile(r"^\s*(?:async\s+)?def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\("),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*[<(]"),
    re.compile(r"^\s*func\s+(?:\([^)]+\)\s*)?([a-zA-Z_][a-zA-Z0-9_]*)\s*[(\[]"),
    re.compile(r"^\s*(?:(?:public|private|internal|protected|override|suspend|inline|open|final)\s+)*fun\s+(?:<[^>]+>\s*)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\("),
    re.compile(r"^\s*(?:(?:public|private|internal|protected|static|async|virtual|override|sealed)\s+)+(?:[A-Za-z0-9_<>,?.\[\]]+\s+)+([A-Za-z_][A-Za-z0-9_]*)\s*\("),
)

GENERIC_SYMBOLS = {
    "main", "init", "build", "create", "update", "delete", "remove", "fetch", "parse",
    "format", "render", "handle", "process", "execute", "apply", "check", "verify",
    "validate", "close", "reset", "clear", "start", "clone", "default", "value", "error",
    "toString", "equals", "hashCode", "compareTo", "constructor", "setup", "teardown",
}

# --- Deterministic Pre-Scan Patterns (high-signal, low-noise) ---

SECRET_PATTERNS = [
    ("secret_key", re.compile(r"""(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?token|private[_-]?key|client[_-]?secret|password|passwd)\s*[:=]\s*["'][^"']{8,}["']""")),
    ("known_token", re.compile(r"""(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{25,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)""")),
]

REMOVED_GUARD_RE = re.compile(
    r"""\b(?:require_?auth|requireAuth|ensure_?auth|ensureAuth|verify_?token|verifyToken|verify_?jwt|verifyJwt|"""
    r"""verify_?signature|verifySignature|check_?permission|checkPermission|has_?role|hasRole|is_?admin|isAdmin|"""
    r"""authorize|Authorize|RequireAuthorization|UseAuthorization|UseAuthentication|PreAuthorize|Secured|"""
    r"""ValidateAntiForgeryToken|AutoValidateAntiforgeryToken|auth_?middleware|authMiddleware|withAuth|csrf|CSRF|"""
    r"""timingSafeEqual|ConstantTimeCompare|FixedTimeEquals|compare_digest|constant_time_eq|"""
    r"""rate_?limit|RateLimit|RequireRateLimiting|EnableRateLimiting|idempotency_?key|FOR\s+UPDATE)\b"""
)

LANG_SCANS = {
    "kotlin-android-kmp.md": [
        ("kt_not_null_assert", re.compile(r"!!")),
        ("kt_global_scope", re.compile(r"\bGlobalScope\b")),
        ("kt_run_blocking", re.compile(r"\brunBlocking\b")),
        ("kt_physical_dir", re.compile(r"\b(?:Alignment\.(?:Top|Center|Bottom)?(?:Left|Right)|TextAlign\.(?:Left|Right)|Arrangement\.(?:Left|Right)|padding\([^)]*\b(?:left|right)\s*=)")),
        ("android_security", re.compile(r"""android:exported\s*=\s*"true"|usesCleartextTraffic\s*=\s*"true"|setJavaScriptEnabled\s*\(\s*true\s*\)|fallbackToDestructiveMigration|ALLOW_ALL_HOSTNAME_VERIFIER|TrustAll""")),
        ("java_unsafe_sec", re.compile(r"\b(?:ObjectInputStream|Runtime\.getRuntime\(\)\.exec|X509TrustManager)\b")),
    ],
    "swift-ios.md": [
        ("swift_force_try_cast", re.compile(r"\b(?:try!|as!|fatalError\(|preconditionFailure\()")),
        ("ios_ats_insecure", re.compile(r"NSAllowsArbitraryLoads|UserDefaults\.standard")),
        ("swift_unchecked_sendable", re.compile(r"@unchecked\s+Sendable|nonisolated\(unsafe\)")),
    ],
    "rust.md": [
        ("rust_unwrap_panic", re.compile(r"\.unwrap\(\)|\.expect\(|panic!\(|todo!\(|unimplemented!\(")),
        ("rust_unsafe", re.compile(r"\bunsafe\s*\{|\bunsafe\s+fn\b")),
        ("rust_sync_lock", re.compile(r"std::sync::(?:Mutex|RwLock)|std::thread::sleep")),
        ("rust_sql_format", re.compile(r"""format!\s*\([^)]*(?:SELECT|INSERT|UPDATE|DELETE)\b""", re.I)),
    ],
    "ts-js.md": [
        ("js_xss_exec", re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*=|\beval\s*\(|new\s+Function\s*\(")),
        ("js_tls_cors_sql", re.compile(r"""rejectUnauthorized\s*:\s*false|sql\.raw\s*\(|credentials\s*:\s*true.*origin\s*:\s*(?:true|['"]\*['"])""")),
        ("ts_unsafe_cast", re.compile(r"\bas\s+any\b|@ts-ignore\b")),
        ("next_server_action", re.compile(r"""["']use server["']""")),
    ],
    "go.md": [
        ("go_default_http", re.compile(r"\bhttp\.(?:Get|Post|PostForm|Head)\s*\(")),
        ("go_sql_sprintf", re.compile(r"""(?:Query|Exec)(?:Context)?\s*\([^)]*fmt\.Sprintf""")),
        ("go_shell_exec", re.compile(r"""exec\.Command\s*\(\s*"(?:sh|bash)"\s*,\s*"-c"\s*""")),
    ],
    "python.md": [
        ("py_code_exec_deser", re.compile(r"\b(?:eval|exec)\s*\(|pickle\.loads?\(|yaml\.load\(|shell\s*=\s*True|os\.system\s*\(")),
        ("py_sql_fstring", re.compile(r"""execute\s*\(\s*f["']""")),
        ("py_bare_except", re.compile(r"^\s*except\s*:")),
        ("py_mutable_default", re.compile(r"^\s*(?:async\s+)?def\s+\w+\([^)]*=\s*(?:\[\]|\{\})")),
    ],
    "csharp-dotnet.md": [
        ("cs_async_void", re.compile(r"\basync\s+void\b")),
        ("cs_sync_over_async", re.compile(r"\.GetAwaiter\(\)\.GetResult\s*\(|\bTask\.Wait(?:All|Any)\s*\(|\)\.(?:Result\b|Wait\s*\()|(?i:task|async)\w*\.(?:Result\b|Wait\s*\()")),
        ("cs_sql_raw_interp", re.compile(
            r"""(?:FromSqlRaw|ExecuteSqlRaw(?:Async)?|SqlQueryRaw)\s*\(\s*(?:(?:\$@?|@\$)"|[^)]*\+)|"""
            r"""(?:new\s+(?:Sql|Npgsql|MySql|Sqlite|Oracle)Command\s*\(|CommandText\s*=\s*)(?:(?:\$@?|@\$)"|[^;\n]*\+)"""
        )),
        ("cs_unsafe_sec", re.compile(
            r"""\b(?:BinaryFormatter|SoapFormatter|NetDataContractSerializer|LosFormatter|ObjectStateFormatter)\b|"""
            r"""TypeNameHandling\.(?:All|Auto|Objects|Arrays)\b|DangerousAcceptAnyServerCertificateValidator\b|"""
            r"""ServerCertificateCustomValidationCallback\s*=[^;\n]*=>\s*true\b|DtdProcessing\.Parse\b|"""
            r"""\bProcess\.Start\s*\(|\[AllowAnonymous\]"""
        )),
        ("cs_xss_raw_html", re.compile(r"@Html\.Raw\s*\(")),
        ("cs_httpclient_new", re.compile(r"\bnew\s+HttpClient\s*\(")),
    ],
    "sql-infra.md": [
        ("sql_destructive", re.compile(r"\b(?:DROP\s+(?:TABLE|COLUMN|DATABASE|SCHEMA)|TRUNCATE\s+TABLE)\b", re.I)),
        ("sql_blocking_ddl", re.compile(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)|\bADD\s+COLUMN\b.*\bNOT\s+NULL\b(?!.*\bDEFAULT\b)", re.I)),
        ("ci_pr_target_or_pipe", re.compile(r"\bpull_request_target\b|curl\s+[^|\n]*\|\s*(?:ba)?sh\b")),
        ("docker_root_or_secret", re.compile(r"^\s*USER\s+root\b|^\s*(?:ARG|ENV)\s+[A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|API_KEY|PRIVATE_KEY)\b")),
    ],
}

SECURITY_HIT_MARKERS = ("security", "xss", "sql", "exec", "ats", "tls", "cors", "unsafe_sec", "ci_pr_target", "docker_root", "removed_guard")

# --- Deterministic Percentage-Weight + Severity-Deduction Quality Grader ---

DIMENSION_PCT_WEIGHTS = {
    "correctness": 25,
    "security": 25,
    "architecture": 15,
    "tests": 15,
    "performance": 10,
    "maintainability": 10,
}

DIMENSION_SHORTCUTS = {
    "correctness": "correctness",
    "reliability": "correctness",
    "logic": "correctness",
    "security": "security",
    "sec": "security",
    "architecture": "architecture",
    "arch": "architecture",
    "design": "architecture",
    "tests": "tests",
    "testing": "tests",
    "performance": "performance",
    "perf": "performance",
    "maintainability": "maintainability",
    "readability": "maintainability",
}

DEDUCTION_BLOCKER = 35   # per P0 blocker on a dimension
DEDUCTION_MAJOR = 15     # per P1 major on a dimension
DEDUCTION_MINOR = 5      # per P2 minor on a dimension (optional)


def normalize_dimension(raw):
    key = re.sub(r"[\s_-]+", "", str(raw or "")).lower()
    return DIMENSION_SHORTCUTS.get(key)


def is_na_value(val):
    if val is None:
        return True
    if isinstance(val, str) and val.strip().lower() in ("n/a", "na", "none", "-", "—"):
        return True
    return False


def letter_grade(score):
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 45:
        return "D"
    return "F"


def evaluate_quality_grade(raw_scores, blockers=(), majors=(), minors=(), block_release=False):
    """Compute a 0-100 Risk-Adjusted Quality Index, A-F Grade, and Release Readiness."""
    scores = {}
    na_dims = set()
    for k, v in (raw_scores or {}).items():
        dk = normalize_dimension(k)
        if dk not in DIMENSION_PCT_WEIGHTS:
            continue
        if is_na_value(v):
            na_dims.add(dk)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            scores[dk] = max(0, min(100, int(round(float(v)))))
    na_dims -= set(scores.keys())

    p0_counts = Counter()
    for item in (blockers or []):
        dk = normalize_dimension(item) or "correctness"
        p0_counts[dk] += 1

    p1_counts = Counter()
    for item in (majors or []):
        dk = normalize_dimension(item) or "correctness"
        p1_counts[dk] += 1

    p2_counts = Counter()
    for item in (minors or []):
        dk = normalize_dimension(item) or "maintainability"
        p2_counts[dk] += 1

    # Apply direct per-dimension severity deductions (N/A cannot conceal a P0/P1 finding)
    adjusted = dict(scores)
    deductions = {}
    for dim in set(p0_counts.keys()) | set(p1_counts.keys()) | set(p2_counts.keys()):
        if p0_counts[dim] > 0 or p1_counts[dim] > 0:
            na_dims.discard(dim)
        if dim in na_dims:
            continue
        base_v = adjusted.get(dim, 100)
        pen = p0_counts[dim] * DEDUCTION_BLOCKER + p1_counts[dim] * DEDUCTION_MAJOR + p2_counts[dim] * DEDUCTION_MINOR
        deductions[dim] = pen
        adjusted[dim] = max(0, base_v - pen)

    active_weight = sum(DIMENSION_PCT_WEIGHTS[d] for d in adjusted)
    weighted_index = (
        int(round(sum(DIMENSION_PCT_WEIGHTS[d] * adjusted[d] for d in adjusted) / active_weight))
        if active_weight
        else 0
    )

    total_p0 = sum(p0_counts.values())
    total_p1 = sum(p1_counts.values())

    # Round severity readiness gate: P0 <= 50 (-15 per extra), P1 <= 70 (-5 per extra)
    gate_limit = 100
    gate_reason = None
    if total_p0 > 0:
        gate_limit = max(0, 50 - 15 * (total_p0 - 1))
        gate_reason = f"{total_p0} P0 blocker(s) → max {gate_limit}"
    elif total_p1 > 0:
        gate_limit = max(55, 70 - 5 * (total_p1 - 1))
        gate_reason = f"{total_p1} P1 major(s) → max {gate_limit}"

    final_index = min(weighted_index, gate_limit)
    grade = letter_grade(final_index)

    auto_sec_block = p0_counts.get("security", 0) > 0
    if block_release or auto_sec_block:
        readiness = "DO NOT MERGE — SECURITY / DATA RISK"
    elif total_p0 > 0:
        readiness = "FIX BEFORE MERGE (BLOCKER)"
    elif total_p1 > 0 or final_index < 75:
        readiness = "FIX BEFORE MERGE"
    elif final_index >= 90:
        readiness = "READY TO MERGE"
    else:
        readiness = "MERGE WITH MINOR NOTES"

    return {
        "readiness": readiness,
        "grade": grade,
        "qualityIndex": final_index,
        "weightedIndex": weighted_index,
        "gateApplied": final_index < weighted_index,
        "gateLimit": gate_limit if final_index < weighted_index else None,
        "gateReason": gate_reason if final_index < weighted_index else None,
        "autoSecurityBlock": auto_sec_block,
        "blockerCounts": dict(p0_counts),
        "majorCounts": dict(p1_counts),
        "minorCounts": dict(p2_counts),
        "deductions": deductions,
        "naDimensions": sorted(na_dims),
        "dimensions": adjusted,
    }


# --- Git Diff Triage, File Mode & Pre-Scan ---

def run_git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return p.returncode == 0, p.stdout, p.stderr


def is_ignored_file(rel):
    norm = rel.replace("\\", "/")
    return any(norm.endswith(s) or s in norm for s in IGNORED_LOCK_OR_GEN)


def matches_any_glob(rel, patterns):
    """Match a repo-relative POSIX path against user glob patterns or directory prefixes."""
    if not patterns:
        return False
    norm = rel.replace("\\", "/").lstrip("./")
    parts = norm.split("/")
    for raw in patterns:
        pat = str(raw or "").strip().replace("\\", "/").lstrip("./")
        if not pat:
            continue
        if pat.endswith("/"):
            if norm.startswith(pat) or f"/{pat}" in f"/{norm}":
                return True
            continue
        if fnmatch.fnmatch(norm, pat):
            return True
        if pat.startswith("**/"):
            sub = pat[3:]
            if fnmatch.fnmatch(norm, sub) or any(fnmatch.fnmatch("/".join(parts[i:]), sub) for i in range(len(parts))):
                return True
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if norm == prefix or norm.startswith(prefix + "/"):
                return True
    return False


def load_project_config(root, config_path=None, disabled=False):
    """Load optional `.codereview.json` safely without crashing on malformed JSON."""
    cfg = {
        "present": False,
        "path": None,
        "architecture": None,
        "ignorePaths": [],
        "ignoreScans": set(),
        "ignoreSecuritySignals": [],
        "extraRefs": [],
        "customScans": [],
        "sonar": {},
        "warning": None,
    }
    if disabled:
        return cfg
    p = Path(config_path).expanduser() if config_path else (Path(root) / ".codereview.json")
    if not p.is_file():
        return cfg
    cfg["present"] = True
    cfg["path"] = str(p.name if p.parent.resolve() == Path(root).resolve() else p)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("root must be a JSON object")
    except Exception as exc:
        cfg["warning"] = f"Invalid {cfg['path']}: {exc}"
        return cfg

    arch = raw.get("architecture")
    if isinstance(arch, str) and arch.strip():
        cfg["architecture"] = arch.strip()[:80]
    if isinstance(raw.get("ignorePaths"), list):
        cfg["ignorePaths"] = [str(x).strip() for x in raw["ignorePaths"] if isinstance(x, str) and x.strip()]
    if isinstance(raw.get("ignoreScans"), list):
        cfg["ignoreScans"] = {str(x).strip() for x in raw["ignoreScans"] if isinstance(x, str) and x.strip()}
    if isinstance(raw.get("ignoreSecuritySignals"), list):
        cfg["ignoreSecuritySignals"] = [str(x).strip() for x in raw["ignoreSecuritySignals"] if isinstance(x, str) and x.strip()]
    valid_refs = set(EXT_TO_REF.values()) | set(NAME_TO_REF.values()) | {"security.md", "sql-infra.md"}
    if isinstance(raw.get("extraRefs"), list):
        for r in raw["extraRefs"]:
            if isinstance(r, str):
                rn = Path(r.strip()).name
                if rn in valid_refs and rn not in cfg["extraRefs"]:
                    cfg["extraRefs"].append(rn)
    sonar_raw = raw.get("sonar")
    if isinstance(sonar_raw, dict):
        if "token" in sonar_raw or "authToken" in sonar_raw:
            cfg["warning"] = "Never store SonarQube tokens in .codereview.json; set SONAR_TOKEN in your shell instead."
        sonar_cfg = {}
        for key in ("url", "projectKey", "branch"):
            val = sonar_raw.get(key)
            if isinstance(val, str) and val.strip():
                sonar_cfg[key] = val.strip()
        if isinstance(sonar_raw.get("newCodeOnly"), bool):
            sonar_cfg["newCodeOnly"] = sonar_raw["newCodeOnly"]
        cfg["sonar"] = sonar_cfg
    if isinstance(raw.get("customScans"), list):
        bad_custom = []
        for idx, item in enumerate(raw["customScans"][:MAX_CUSTOM_SCANS]):
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or f"custom_{idx + 1}").strip()
            pat = item.get("pattern")
            if not isinstance(pat, str) or not pat.strip():
                continue
            try:
                rx = re.compile(pat)
            except re.error as exc:
                bad_custom.append(f"{cid}: {exc}")
                continue
            cpaths = [str(x).strip() for x in (item.get("paths") or []) if isinstance(x, str) and x.strip()]
            note = str(item.get("note") or "").strip()[:80]
            cfg["customScans"].append({
                "id": cid,
                "rx": rx,
                "paths": cpaths,
                "security": bool(item.get("security", False)),
                "note": note,
            })
        if bad_custom and not cfg["warning"]:
            cfg["warning"] = f"Skipped invalid customScans regex: {bad_custom[0]}"
    return cfg


def detect_ref_for_path(rel):
    norm = rel.replace("\\", "/")
    for rx, ref in PATH_TO_REF_RES:
        if rx.search(norm):
            return ref
    p = Path(norm)
    if p.name in NAME_TO_REF:
        return NAME_TO_REF[p.name]
    return EXT_TO_REF.get(p.suffix.lower())


def strip_line_comment(code, rel):
    """Strip pure/trailing comments for language scans without breaking URLs or Rust attributes."""
    s = code.lstrip()
    if s.startswith(("//", "/*", "*", "<!--", "@*")):
        return ""
    p = Path(rel)
    ext = p.suffix.lower()
    use_hash = ext in HASH_COMMENT_EXTS or p.name in HASH_COMMENT_NAMES or p.name.startswith("Dockerfile.")
    if use_hash:
        if s.startswith("#"):
            return ""
        code = re.sub(r"\s+#.*$", "", code)
    elif ext == ".sql":
        if s.startswith("--"):
            return ""
        code = re.sub(r"\s+--.*$", "", code)
    else:
        code = re.sub(r"(?:^|\s)//.*$", "", code)
    return code


def scan_code_line(cur_file, line_no, code, hits, security_signal_files, ignore_scans=(), ignore_sec_paths=(), custom_scans=()):
    is_test = bool(TEST_PATH_RE.search(cur_file))
    if SECURITY_PATH_RE.search(cur_file) and not matches_any_glob(cur_file, ignore_sec_paths):
        security_signal_files.add(cur_file)
    for tag, rx in SECRET_PATTERNS:
        if tag in ignore_scans:
            continue
        if rx.search(code):
            security_signal_files.add(cur_file)
            hits.append({"file": cur_file, "line": line_no, "scan": tag, "is_test": is_test, "snippet": code.strip()[:120]})

    stripped = strip_line_comment(code, cur_file)
    if not stripped.strip():
        return
    ref = detect_ref_for_path(cur_file)
    if ref in LANG_SCANS:
        for tag, rx in LANG_SCANS[ref]:
            if tag in ignore_scans:
                continue
            if rx.search(stripped):
                if any(m in tag for m in SECURITY_HIT_MARKERS):
                    security_signal_files.add(cur_file)
                hits.append({"file": cur_file, "line": line_no, "scan": tag, "is_test": is_test, "snippet": code.strip()[:120]})
    for rule in custom_scans:
        tag = rule["id"]
        if tag in ignore_scans:
            continue
        if rule["paths"] and not matches_any_glob(cur_file, rule["paths"]):
            continue
        if rule["rx"].search(stripped):
            if rule["security"] and not matches_any_glob(cur_file, ignore_sec_paths):
                security_signal_files.add(cur_file)
            snip = code.strip()[:90]
            if rule["note"]:
                snip = f"{snip}  ({rule['note']})"
            hits.append({"file": cur_file, "line": line_no, "scan": f"custom:{tag}", "is_test": is_test, "snippet": snip[:140]})


def scan_lock_timeout_functions(root, rel_paths, hits, ignore_scans=(), retry_files=None):
    """Function-scoped Rust scan: in any fn containing lock_timeout, report every raw .map_err(db)."""
    if "lock_timeout_raw_map_err_db" in ignore_scans:
        return
    seen_files = set()
    existing = {(h["file"], h["line"], h["scan"]) for h in hits}
    for rel in rel_paths:
        if rel in seen_files or not rel.endswith(".rs") or TEST_PATH_RE.search(rel):
            continue
        seen_files.add(rel)
        fpath = Path(root) / rel
        try:
            if not fpath.is_file() or fpath.stat().st_size > MAX_SCAN_FILE_BYTES:
                continue
            raw = fpath.read_bytes()
            if b"\x00" in raw[:4096]:
                continue
            text = raw.decode("utf-8", errors="ignore")
        except OSError:
            continue
        if "lock_timeout" not in text.lower() or "map_err" not in text:
            continue
        in_fn = None
        awaiting_open = False
        depth = 0
        fn_has_lock_timeout = False
        fn_map_err_hits = []

        def flush_fn():
            if in_fn and fn_has_lock_timeout and fn_map_err_hits:
                if retry_files is not None and rel not in retry_files:
                    retry_files.append(rel)
                for lno, snippet in fn_map_err_hits:
                    key = (rel, lno, "lock_timeout_raw_map_err_db")
                    if key in existing:
                        continue
                    existing.add(key)
                    hits.append({
                        "file": rel,
                        "line": lno,
                        "scan": "lock_timeout_raw_map_err_db",
                        "is_test": False,
                        "snippet": f"{snippet[:90]}  (fn {in_fn} sets lock_timeout — map 55P03/40P01 to 503?)"[:140],
                    })

        for idx, line in enumerate(text.splitlines(), start=1):
            stripped = strip_line_comment(line, rel)
            code_no_str = re.sub(r'"(?:\\.|[^"\\])*"', '""', stripped)
            if in_fn is None:
                m = RUST_FN_DEF_RE.search(stripped)
                if m:
                    in_fn = m.group(1)
                    awaiting_open = True
                    depth = 0
                    fn_has_lock_timeout = False
                    fn_map_err_hits = []
            if in_fn is not None:
                if LOCK_TIMEOUT_RE.search(stripped):
                    fn_has_lock_timeout = True
                if RAW_MAP_ERR_DB_RE.search(code_no_str):
                    fn_map_err_hits.append((idx, line.strip()))
                opens = code_no_str.count("{")
                closes = code_no_str.count("}")
                if awaiting_open:
                    if opens > 0:
                        awaiting_open = False
                        depth += opens - closes
                        if depth <= 0:
                            flush_fn()
                            in_fn = None
                    elif ";" in code_no_str:
                        in_fn = None
                        awaiting_open = False
                else:
                    depth += opens - closes
                    if depth <= 0:
                        flush_fn()
                        in_fn = None
        flush_fn()


def scan_plain_file(root, rel, hits, added_lines_by_file, security_signal_files, ignore_scans=(), ignore_sec_paths=(), custom_scans=()):
    fpath = Path(root) / rel
    try:
        if not fpath.is_file() or fpath.stat().st_size > MAX_SCAN_FILE_BYTES:
            return
        raw = fpath.read_bytes()
        if b"\x00" in raw[:4096]:
            return
        text = raw.decode("utf-8", errors="ignore")
    except OSError:
        return
    lines = text.splitlines()
    added_lines_by_file[rel] += len(lines)
    if SECURITY_PATH_RE.search(rel) and not matches_any_glob(rel, ignore_sec_paths):
        security_signal_files.add(rel)
    for idx, line in enumerate(lines, start=1):
        scan_code_line(
            rel, idx, line, hits, security_signal_files,
            ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec_paths, custom_scans=custom_scans,
        )


def extract_symbol_name(line):
    """Extract a non-generic function/method name from a definition or hunk header line."""
    for pat in SYMBOL_DEF_RES:
        m = pat.search(line)
        if m:
            sym = m.group(1)
            if len(sym) >= 5 and sym not in GENERIC_SYMBOLS and not sym.startswith("test_"):
                return sym
    return None


def summarize_prescan_hits(hits):
    """Sort hits production-first (removed_guard at top) and build compact per-rule/per-file summaries."""
    ordered = sorted(
        hits,
        key=lambda h: (1 if h.get("is_test") else 0, 0 if h.get("scan") == "removed_guard" else 1, h.get("file", ""), h.get("line", 0)),
    )
    by_scan = {}
    by_file = {}
    prod_count = 0
    test_count = 0
    for h in ordered:
        is_test = bool(h.get("is_test"))
        if is_test:
            test_count += 1
        else:
            prod_count += 1
        sc = h.get("scan", "unknown")
        p_c, t_c = by_scan.get(sc, (0, 0))
        by_scan[sc] = (p_c + (0 if is_test else 1), t_c + (1 if is_test else 0))
        fp = h.get("file", "")
        prev_test, prev_cnt = by_file.get(fp, (is_test, 0))
        by_file[fp] = (prev_test and is_test, prev_cnt + 1)
    summary = {
        "total": len(ordered),
        "prodCount": prod_count,
        "testCount": test_count,
        "byScan": [
            {"scan": sc, "prod": counts[0], "test": counts[1]}
            for sc, counts in sorted(by_scan.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))
        ],
        "byFile": [
            {"file": fp, "isTest": info[0], "count": info[1]}
            for fp, info in sorted(by_file.items(), key=lambda kv: (1 if kv[1][0] else 0, -kv[1][1], kv[0]))
        ],
    }
    return ordered, summary


def find_external_callers(repo, changed_symbols, changed_files_set, ignore_paths=()):
    """Find non-diff files referencing modified non-test symbols via fast git grep."""
    results = []
    seen = set()
    for sym, def_file in changed_symbols:
        if sym in seen:
            continue
        seen.add(sym)
        if len(seen) > MAX_CALLER_SYMBOLS:
            break
        ok, out, _ = run_git(repo, "grep", "-l", "-w", "-F", "--", sym)
        if not ok or not out.strip():
            continue
        matched_files = [f.strip() for f in out.splitlines() if f.strip()]
        if len(matched_files) > MAX_EXTERNAL_CALLER_NOISE:
            continue
        ext_files = [
            f for f in matched_files
            if f != def_file
            and f not in changed_files_set
            and not is_ignored_file(f)
            and not matches_any_glob(f, ignore_paths)
        ]
        if not ext_files:
            continue
        ext_files.sort(key=lambda f: (1 if TEST_PATH_RE.search(f) else 0, f))
        prod_ext = [f for f in ext_files if not TEST_PATH_RE.search(f)]
        if not prod_ext:
            continue
        results.append({
            "symbol": sym,
            "definedIn": def_file,
            "externalCallerCount": len(prod_ext),
            "externalCallerFiles": prod_ext[:MAX_CALLER_FILES],
        })
    return results


def find_external_callees(repo, candidate_callees, sensitive_files_set, changed_files_set, ignore_paths=()):
    """Find non-diff production definitions of stateful/security callees invoked in sensitive changed files."""
    filtered = [
        (sym, src) for sym, src in candidate_callees
        if src in sensitive_files_set and HIGH_SIGNAL_CALLEE_RE.search(sym)
    ]
    results = []
    seen = set()
    for sym, called_from in filtered:
        if sym in seen:
            continue
        seen.add(sym)
        if len(seen) > MAX_CALLEE_SYMBOLS or len(results) >= MAX_CALLEE_RESULTS:
            break
        def_rx = rf"(^|[^a-zA-Z0-9_])(fn|def|function|func|fun)[[:space:]]+{re.escape(sym)}[[:space:]]*[<(]"
        ok, out, _ = run_git(repo, "grep", "-l", "-E", "--", def_rx)
        if not ok or not out.strip():
            continue
        def_files = [
            f.strip() for f in out.splitlines()
            if f.strip()
            and f.strip() != called_from
            and f.strip() not in changed_files_set
            and not TEST_PATH_RE.search(f.strip())
            and not is_ignored_file(f.strip())
            and not matches_any_glob(f.strip(), ignore_paths)
        ]
        if not def_files or len(def_files) > 8:
            continue
        results.append({
            "callee": sym,
            "calledFrom": called_from,
            "definedIn": sorted(def_files)[:4],
        })
    return results


def scan_unified_diff(diff_text, ignore_paths=(), ignore_scans=(), ignore_sec_paths=(), custom_scans=()):
    """Scan added lines (`+`), removed guards (`-`), retry signals, modified symbols, and callees."""
    hits = []
    cur_file = None
    cur_line = 0
    old_line = 0
    added_lines_by_file = Counter()
    deleted_lines_by_file = Counter()
    security_signal_files = set()
    retry_signal_files = set()
    changed_symbols = []
    seen_symbols = set()
    candidate_callees = []
    seen_callees = set()

    hunk_removed_guards = []
    hunk_added_guard_tokens = set()

    def record_symbol(sym):
        if sym and cur_file and not TEST_PATH_RE.search(cur_file):
            key = (sym, cur_file)
            if key not in seen_symbols:
                seen_symbols.add(key)
                changed_symbols.append(key)

    def record_callees(line_text):
        if not cur_file or TEST_PATH_RE.search(cur_file):
            return
        stripped = strip_line_comment(line_text, cur_file)
        if not stripped:
            return
        for m in CALLEE_CALL_RE.finditer(stripped):
            sym = m.group(1)
            if sym in GENERIC_CALLEES or sym.startswith("test_"):
                continue
            key = (sym, cur_file)
            if key not in seen_callees:
                seen_callees.add(key)
                candidate_callees.append(key)

    def flush_hunk():
        nonlocal hunk_removed_guards, hunk_added_guard_tokens
        if "removed_guard" not in ignore_scans:
            for fpath, lno, token, snippet in hunk_removed_guards:
                if token.lower() not in hunk_added_guard_tokens:
                    security_signal_files.add(fpath)
                    hits.append({"file": fpath, "line": lno, "scan": "removed_guard", "is_test": False, "snippet": f"- {snippet}"})
        hunk_removed_guards = []
        hunk_added_guard_tokens = set()

    for raw in diff_text.splitlines():
        if raw.startswith("+++ b/"):
            flush_hunk()
            cur_file = raw[6:].strip()
            continue
        if raw.startswith("+++ /dev/null"):
            flush_hunk()
            cur_file = None
            continue
        if raw.startswith("@@ "):
            flush_hunk()
            m = re.search(r"-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@(?:\s*(.*))?$", raw)
            if m:
                old_line = int(m.group(1)) - 1
                cur_line = int(m.group(2)) - 1
                if m.group(3):
                    record_symbol(extract_symbol_name(m.group(3)))
            else:
                old_line = 0
                cur_line = 0
            continue
        if cur_file is None or is_ignored_file(cur_file) or matches_any_glob(cur_file, ignore_paths):
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            cur_line += 1
            code = raw[1:]
            added_lines_by_file[cur_file] += 1
            for gm in REMOVED_GUARD_RE.finditer(code):
                hunk_added_guard_tokens.add(gm.group(0).lower())
            if not TEST_PATH_RE.search(cur_file):
                record_symbol(extract_symbol_name(code))
                record_callees(code)
                if not matches_any_glob(cur_file, ignore_sec_paths) and RETRY_SIGNAL_RE.search(code):
                    retry_signal_files.add(cur_file)
            scan_code_line(
                cur_file, cur_line, code, hits, security_signal_files,
                ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec_paths, custom_scans=custom_scans,
            )
        elif raw.startswith("-") and not raw.startswith("---"):
            old_line += 1
            code = raw[1:]
            deleted_lines_by_file[cur_file] += 1
            if not TEST_PATH_RE.search(cur_file):
                record_symbol(extract_symbol_name(code))
                stripped = strip_line_comment(code, cur_file)
                gm = REMOVED_GUARD_RE.search(stripped)
                if gm:
                    hunk_removed_guards.append((cur_file, max(1, cur_line), gm.group(0), code.strip()[:115]))
        else:
            cur_line += 1
            old_line += 1

    flush_hunk()
    return hits, added_lines_by_file, deleted_lines_by_file, sorted(security_signal_files), sorted(retry_signal_files), changed_symbols, candidate_callees


def classify_diff_size(total_added, total_deleted):
    churn = total_added + total_deleted
    if churn <= 150:
        return "S"
    if churn <= 400:
        return "M"
    if churn <= 800:
        return "L"
    return "XL"


def triage_files_direct(root_dir, paths=(), cfg=None):
    """Non-git or explicit --files mode: scan files/directories directly."""
    root = Path(root_dir).resolve()
    cfg = cfg or load_project_config(root)
    ignore_paths = cfg["ignorePaths"]
    ignore_scans = cfg["ignoreScans"]
    ignore_sec = cfg["ignoreSecuritySignals"]
    targets = []
    skipped_generated = []
    ignored_by_config = []

    raw_inputs = [Path(p) if Path(p).is_absolute() else (root / p) for p in (paths or [root])]
    for target in raw_inputs:
        if not target.exists():
            continue
        if target.is_file():
            try:
                rel = str(target.resolve().relative_to(root))
            except ValueError:
                rel = target.name
            if is_ignored_file(rel):
                skipped_generated.append(rel)
            elif matches_any_glob(rel, ignore_paths):
                ignored_by_config.append(rel)
            else:
                targets.append((target.resolve().parent if rel == target.name else root, rel))
        elif target.is_dir():
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_WALK_DIRS)
                for fn in sorted(filenames):
                    fp = Path(dirpath) / fn
                    try:
                        rel = str(fp.resolve().relative_to(root))
                    except ValueError:
                        rel = str(fp)
                    if is_ignored_file(rel):
                        skipped_generated.append(rel)
                        continue
                    if matches_any_glob(rel, ignore_paths):
                        ignored_by_config.append(rel)
                        continue
                    targets.append((root, rel))
                    if len(targets) >= MAX_WALK_FILES:
                        break
                if len(targets) >= MAX_WALK_FILES:
                    break

    hits = []
    added_counts = Counter()
    refs_needed = set(cfg["extraRefs"])
    security_files = set()
    changed = []

    for base_root, rel in targets:
        r = detect_ref_for_path(rel)
        if r:
            refs_needed.add(r)
        scan_plain_file(
            base_root, rel, hits, added_counts, security_files,
            ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec, custom_scans=cfg.get("customScans") or (),
        )
        changed.append({"status": "F", "path": rel, "addedLines": added_counts.get(rel, 0), "deletedLines": 0})

    if security_files:
        refs_needed.add("security.md")

    total_added = sum(added_counts.values())
    all_paths = [c["path"] for c in changed]
    retry_files = []
    scan_lock_timeout_functions(root, all_paths, hits, ignore_scans=ignore_scans, retry_files=retry_files)
    if retry_files:
        refs_needed.add("security.md")
    ordered_hits, prescan_summary = summarize_prescan_hits(hits)
    return {
        "mode": "files",
        "repo": str(root),
        "changedCount": len(changed),
        "untrackedCount": 0,
        "skippedGeneratedCount": len(skipped_generated),
        "ignoredByConfigCount": len(ignored_by_config),
        "totalAdded": total_added,
        "totalDeleted": 0,
        "diffSize": classify_diff_size(total_added, 0),
        "metadataOnlyDiff": bool(all_paths) and all(METADATA_ONLY_FILES.search(p) for p in all_paths),
        "hasCodeReviewMd": (root / ".codereview.md").is_file(),
        "hasAgentsMd": (root / "AGENTS.md").is_file(),
        "hasClaudeMd": (root / "CLAUDE.md").is_file(),
        "configPresent": cfg["present"],
        "configPath": cfg["path"],
        "configWarning": cfg["warning"],
        "architecture": cfg["architecture"],
        "ignoredScans": sorted(ignore_scans),
        "customScansCount": len(cfg.get("customScans") or ()),
        "recommendedReferences": sorted(refs_needed),
        "securitySignalFiles": sorted(security_files)[:20],
        "retrySignalFiles": sorted(retry_files)[:15],
        "changedSymbolCallers": [],
        "externalCallees": [],
        "changedFiles": changed,
        "untrackedFiles": [],
        "prescanHitsCount": len(ordered_hits),
        "prescanHitsTruncated": len(ordered_hits) > MAX_JSON_PRESCAN_HITS,
        "prescanSummary": prescan_summary,
        "prescanHits": ordered_hits[:MAX_JSON_PRESCAN_HITS],
    }


def resolve_base(repo, base):
    """Return an existing base ref and a notice when a fallback was needed."""
    def exists(ref):
        if not ref or ref.startswith("-"):
            return False
        ok, _, _ = run_git(repo, "rev-parse", "--verify", "--quiet", ref)
        return ok

    if exists(base):
        return base, None

    candidates = ["origin/" + base]
    ok, out, _ = run_git(repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if ok and out.strip():
        default = out.strip()
        prefix = "refs/remotes/"
        candidates.append(default[len(prefix):] if default.startswith(prefix) else default)
    candidates.extend(["master", "dev"])

    tried = [base]
    for candidate in candidates:
        if candidate in tried:
            continue
        tried.append(candidate)
        if exists(candidate):
            return candidate, f"base '{base}' not found → using '{candidate}'"
    raise SystemExit(
        f"base '{base}' not found; tried: " + ", ".join(tried)
        + ". Pass an existing ref with --base <ref>, or omit --base to review uncommitted work."
    )


def triage_repo(repo, base=None, staged=False, unstaged=False, paths=(), files_mode=False, config_path=None, no_config=False):
    root_path = Path(repo).resolve()
    cfg = load_project_config(root_path, config_path=config_path, disabled=no_config)
    if files_mode:
        return triage_files_direct(root_path, paths=paths, cfg=cfg)

    ok, _, _ = run_git(repo, "rev-parse", "--is-inside-work-tree")
    if not ok:
        return triage_files_direct(root_path, paths=paths, cfg=cfg)

    ignore_paths = cfg["ignorePaths"]
    ignore_scans = cfg["ignoreScans"]
    ignore_sec = cfg["ignoreSecuritySignals"]

    diff_args = ["diff", "--unified=0", "-M"]
    stat_args = ["diff", "--name-status", "-M"]
    requested_base = base
    base_notice = None
    if base and not staged:
        base, base_notice = resolve_base(repo, base)
    if staged:
        diff_args.append("--cached")
        stat_args.append("--cached")
    elif base:
        diff_args.append(f"{base}...HEAD")
        stat_args.append(f"{base}...HEAD")
    elif unstaged:
        pass
    else:
        _, st_out, _ = run_git(repo, "status", "--porcelain")
        if st_out.strip():
            diff_args.append("HEAD")
            stat_args.append("HEAD")
        else:
            diff_args.append("HEAD~1..HEAD")
            stat_args.append("HEAD~1..HEAD")

    if paths:
        diff_args.extend(["--", *paths])
        stat_args.extend(["--", *paths])

    ok_s, stat_out, err_s = run_git(repo, *stat_args)
    if not ok_s:
        raise SystemExit(f"git diff failed: {err_s.strip()}")
    _, diff_out, _ = run_git(repo, *diff_args)

    changed = []
    skipped_generated = []
    ignored_by_config = []
    refs_needed = set(cfg["extraRefs"])
    security_files = set()

    for ln in stat_out.splitlines():
        if not ln.strip():
            continue
        parts = ln.split("\t")
        status = parts[0]
        rel = parts[-1]
        if is_ignored_file(rel):
            skipped_generated.append(rel)
            continue
        if matches_any_glob(rel, ignore_paths):
            ignored_by_config.append(rel)
            continue
        changed.append({"status": status, "path": rel})
        r = detect_ref_for_path(rel)
        if r:
            refs_needed.add(r)
        if SECURITY_PATH_RE.search(rel) and not matches_any_glob(rel, ignore_sec):
            security_files.add(rel)

    custom_scans = cfg.get("customScans") or ()
    hits, added_counts, deleted_counts, sec_from_diff, retry_files, changed_symbols, candidate_callees = scan_unified_diff(
        diff_out, ignore_paths=ignore_paths, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec, custom_scans=custom_scans
    )
    security_files.update(sec_from_diff)

    untracked = []
    if not staged and not base:
        _, u_out, _ = run_git(repo, "ls-files", "--others", "--exclude-standard")
        for rel in u_out.splitlines():
            rel = rel.strip()
            if not rel or is_ignored_file(rel):
                continue
            if paths and not any(rel == p or rel.startswith(p.rstrip("/") + "/") for p in paths):
                continue
            if matches_any_glob(rel, ignore_paths):
                ignored_by_config.append(rel)
                continue
            untracked.append(rel)
            r = detect_ref_for_path(rel)
            if r:
                refs_needed.add(r)
            scan_plain_file(
                repo, rel, hits, added_counts, security_files,
                ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec, custom_scans=custom_scans,
            )

    if security_files or retry_files:
        refs_needed.add("security.md")

    total_added = sum(added_counts.values())
    total_deleted = sum(deleted_counts.values())
    all_paths = [c["path"] for c in changed] + untracked
    scan_lock_timeout_functions(repo, all_paths, hits, ignore_scans=ignore_scans, retry_files=retry_files)
    if retry_files:
        refs_needed.add("security.md")
    metadata_only = bool(all_paths) and all(METADATA_ONLY_FILES.search(p) for p in all_paths)
    ordered_hits, prescan_summary = summarize_prescan_hits(hits)
    external_callers = find_external_callers(
        repo, changed_symbols, set(all_paths), ignore_paths=ignore_paths
    ) if changed_symbols else []
    sensitive_files = set(security_files) | set(retry_files)
    external_callees = find_external_callees(
        repo, candidate_callees, sensitive_files, set(all_paths), ignore_paths=ignore_paths
    ) if (candidate_callees and sensitive_files) else []

    data = {
        "mode": "git",
        "repo": str(root_path),
        "changedCount": len(changed),
        "untrackedCount": len(untracked),
        "skippedGeneratedCount": len(skipped_generated),
        "ignoredByConfigCount": len(ignored_by_config),
        "totalAdded": total_added,
        "totalDeleted": total_deleted,
        "diffSize": classify_diff_size(total_added, total_deleted),
        "metadataOnlyDiff": metadata_only,
        "hasCodeReviewMd": (root_path / ".codereview.md").is_file(),
        "hasAgentsMd": (root_path / "AGENTS.md").is_file(),
        "hasClaudeMd": (root_path / "CLAUDE.md").is_file(),
        "configPresent": cfg["present"],
        "configPath": cfg["path"],
        "configWarning": cfg["warning"],
        "architecture": cfg["architecture"],
        "ignoredScans": sorted(ignore_scans),
        "customScansCount": len(custom_scans),
        "recommendedReferences": sorted(refs_needed),
        "securitySignalFiles": sorted(security_files)[:20],
        "retrySignalFiles": retry_files[:15],
        "changedSymbolCallers": external_callers,
        "externalCallees": external_callees,
        "changedFiles": [
            {**c, "addedLines": added_counts.get(c["path"], 0), "deletedLines": deleted_counts.get(c["path"], 0)}
            for c in changed
        ],
        "untrackedFiles": [{"path": u, "addedLines": added_counts.get(u, 0)} for u in untracked[:30]],
        "prescanHitsCount": len(ordered_hits),
        "prescanHitsTruncated": len(ordered_hits) > MAX_JSON_PRESCAN_HITS,
        "prescanSummary": prescan_summary,
        "prescanHits": ordered_hits[:MAX_JSON_PRESCAN_HITS],
    }
    if base_notice:
        data.update({"base": base, "baseResolvedFrom": requested_base, "baseNotice": base_notice})
    return data


# --- Optional External Static Analysis (SARIF 2.1.0 + Opt-In SonarQube REST API) ---

MAX_SARIF_BYTES = 20 * 1024 * 1024
SEVERITY_RANK = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
EXTERNAL_SEC_RE = re.compile(
    r"(?i)\b(?:security|cwe-\d+|owasp|vuln|vulnerability|hotspot|sqli|sql[-_]?injection|xss|ssrf|csrf|"
    r"command[-_]?injection|path[-_]?traversal|deserializ|secret|hardcoded|password|crypto|auth|idor|rce)\b"
)


def normalize_finding_path(raw, project_key=None):
    s = str(raw or "").strip().replace("\\", "/")
    if s.startswith("file://"):
        s = urllib.parse.unquote(urllib.parse.urlparse(s).path)
    if project_key and s.startswith(f"{project_key}:"):
        s = s[len(project_key) + 1 :]
    elif ":" in s and not re.match(r"^[A-Za-z]:/", s):
        # SonarQube component format: "<projectKey>:<relative/path>"
        s = s.split(":", 1)[1]
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def path_matches_scope(rel, scope_set):
    if not scope_set:
        return True
    norm = normalize_finding_path(rel)
    if not norm:
        return False
    if norm in scope_set:
        return True
    for s in scope_set:
        if norm.endswith("/" + s) or s.endswith("/" + norm):
            return True
    return False


def is_external_security_hit(rule, message, issue_type=""):
    if str(issue_type or "").upper() in ("VULNERABILITY", "SECURITY_HOTSPOT"):
        return True
    return bool(EXTERNAL_SEC_RE.search(f"{rule} {message}"))


def load_sarif_findings(sarif_paths, scope_files, include_all=False):
    """Parse one or more local SARIF 2.1.0 reports (100% offline, stdlib only)."""
    scope_set = {normalize_finding_path(f) for f in (scope_files or ()) if f}
    findings = []
    warnings = []
    tools_seen = Counter()
    filtered_out = 0
    seen_keys = set()
    level_map = {"error": "HIGH", "warning": "MEDIUM", "note": "LOW", "none": "LOW"}

    for raw_path in (sarif_paths or ()):
        sp = Path(raw_path).expanduser()
        if not sp.is_file():
            warnings.append(f"SARIF file not found: {raw_path}")
            continue
        try:
            if sp.stat().st_size > MAX_SARIF_BYTES:
                warnings.append(f"SARIF file exceeds 20 MB limit: {sp.name}")
                continue
            doc = json.loads(sp.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or not isinstance(doc.get("runs"), list):
                raise ValueError("missing SARIF 'runs' array")
        except Exception as exc:
            warnings.append(f"Invalid SARIF ({sp.name}): {exc}")
            continue

        for run in doc["runs"]:
            if not isinstance(run, dict):
                continue
            driver = ((run.get("tool") or {}).get("driver") or {}) if isinstance(run.get("tool"), dict) else {}
            tool_name = str(driver.get("name") or sp.stem).strip()[:40] or "sarif"
            rules_meta = {}
            for r in (driver.get("rules") or []):
                if isinstance(r, dict) and r.get("id"):
                    rules_meta[str(r["id"])] = r
            for res in (run.get("results") or []):
                if not isinstance(res, dict):
                    continue
                rule_id = str(res.get("ruleId") or "unknown").strip()[:80]
                lvl = str(res.get("level") or "").lower()
                if not lvl and rule_id in rules_meta:
                    lvl = str(((rules_meta[rule_id].get("defaultConfiguration") or {}).get("level")) or "").lower()
                severity = level_map.get(lvl, "MEDIUM")
                msg_obj = res.get("message") or {}
                msg = str(msg_obj.get("text") or msg_obj.get("markdown") or "").replace("\n", " ").strip()[:160]
                locs = res.get("locations") or []
                rel_path = ""
                line_no = 0
                if locs and isinstance(locs[0], dict):
                    ploc = locs[0].get("physicalLocation") or {}
                    art = ploc.get("artifactLocation") or {}
                    reg = ploc.get("region") or {}
                    rel_path = normalize_finding_path(art.get("uri") or "")
                    if isinstance(reg.get("startLine"), int):
                        line_no = max(0, reg["startLine"])
                if not include_all and scope_set and (not rel_path or not path_matches_scope(rel_path, scope_set)):
                    filtered_out += 1
                    continue
                dedup = (tool_name, rule_id, rel_path, line_no)
                if dedup in seen_keys:
                    continue
                seen_keys.add(dedup)
                tools_seen[tool_name] += 1
                findings.append({
                    "source": "sarif",
                    "tool": tool_name,
                    "rule": rule_id,
                    "severity": severity,
                    "type": "SECURITY" if is_external_security_hit(rule_id, msg) else "STATIC",
                    "file": rel_path or "(project)",
                    "line": line_no,
                    "message": msg or rule_id,
                    "security": is_external_security_hit(rule_id, msg),
                })

    return {
        "findings": findings,
        "tools": dict(tools_seen),
        "filteredOut": filtered_out,
        "warnings": warnings,
    }


def parse_sonar_payload(issues_payload, gate_payload, project_key, scope_files=(), include_all=False):
    """Pure parser for SonarQube REST API responses (testable offline with zero network calls)."""
    scope_set = {normalize_finding_path(f) for f in (scope_files or ()) if f}
    sev_map = {"BLOCKER": "HIGH", "CRITICAL": "HIGH", "MAJOR": "MEDIUM", "MINOR": "LOW", "INFO": "LOW"}

    gate = None
    if isinstance(gate_payload, dict):
        ps = gate_payload.get("projectStatus")
        if isinstance(ps, dict) and ps.get("status"):
            failed = []
            for cond in (ps.get("conditions") or []):
                if isinstance(cond, dict) and str(cond.get("status") or "").upper() in ("ERROR", "WARN"):
                    metric = str(cond.get("metricKey") or "metric")
                    actual = cond.get("actualValue")
                    thresh = cond.get("errorThreshold")
                    failed.append(f"{metric}={actual}" + (f" (limit {thresh})" if thresh is not None else ""))
            gate = {
                "status": str(ps["status"]).upper(),
                "failedConditions": failed[:6],
            }

    findings = []
    filtered_out = 0
    seen_keys = set()
    raw_issues = (issues_payload.get("issues") or []) if isinstance(issues_payload, dict) else []
    for item in raw_issues:
        if not isinstance(item, dict):
            continue
        rel_path = normalize_finding_path(item.get("component") or "", project_key=project_key)
        if not include_all and scope_set and (not rel_path or not path_matches_scope(rel_path, scope_set)):
            filtered_out += 1
            continue
        rule = str(item.get("rule") or "sonar:unknown").strip()[:80]
        raw_sev = str(item.get("severity") or "MAJOR").upper()
        severity = sev_map.get(raw_sev, "MEDIUM")
        issue_type = str(item.get("type") or "CODE_SMELL").upper()
        line_no = item.get("line") if isinstance(item.get("line"), int) else 0
        if not line_no and isinstance(item.get("textRange"), dict) and isinstance(item["textRange"].get("startLine"), int):
            line_no = item["textRange"]["startLine"]
        msg = str(item.get("message") or rule).replace("\n", " ").strip()[:160]
        dedup = ("SonarQube", rule, rel_path, line_no)
        if dedup in seen_keys:
            continue
        seen_keys.add(dedup)
        sec = is_external_security_hit(rule, msg, issue_type)
        findings.append({
            "source": "sonar",
            "tool": "SonarQube",
            "rule": rule,
            "severity": severity,
            "rawSeverity": raw_sev,
            "type": issue_type,
            "file": rel_path or "(project)",
            "line": max(0, line_no),
            "message": msg,
            "security": sec,
        })

    return {
        "qualityGate": gate,
        "findings": findings,
        "filteredOut": filtered_out,
        "totalServerIssues": issues_payload.get("total") if isinstance(issues_payload, dict) else None,
    }


def _sonar_http_json(url, token=None, timeout=10):
    headers = {"Accept": "application/json", "User-Agent": f"code-review-prep/{__version__}"}
    if token:
        auth_b64 = base64.b64encode(f"{token}:".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {auth_b64}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_sonar_findings(base_url, project_key, token=None, branch=None, pr=None, scope_files=(), include_all=False, timeout=10):
    """Opt-in SonarQube REST API fetch (stdlib urllib only; fail-open; never logs tokens)."""
    warnings = []
    if not base_url or not project_key:
        warnings.append("SonarQube skipped: provide --sonar-url / SONAR_HOST_URL and --sonar-project / SONAR_PROJECT_KEY (or .codereview.json sonar settings).")
        return {"qualityGate": None, "findings": [], "filteredOut": 0, "warnings": warnings}

    parsed = urllib.parse.urlparse(base_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        warnings.append("SonarQube skipped: --sonar-url must use http:// or https:// with a valid host.")
        return {"qualityGate": None, "findings": [], "filteredOut": 0, "warnings": warnings}

    root_url = base_url.strip().rstrip("/")
    gate_params = {"projectKey": project_key}
    issue_params = {"componentKeys": project_key, "resolved": "false", "ps": "100"}
    if not include_all:
        issue_params["inNewCodePeriod"] = "true"
    if pr:
        gate_params["pullRequest"] = str(pr)
        issue_params["pullRequest"] = str(pr)
    elif branch:
        gate_params["branch"] = str(branch)
        issue_params["branch"] = str(branch)

    gate_payload = None
    issues_payload = None
    try:
        gate_url = f"{root_url}/api/qualitygates/project_status?{urllib.parse.urlencode(gate_params)}"
        gate_payload = _sonar_http_json(gate_url, token=token, timeout=timeout)
    except urllib.error.HTTPError as exc:
        warnings.append(f"SonarQube quality gate HTTP {exc.code} (check SONAR_TOKEN / projectKey).")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        warnings.append(f"SonarQube quality gate unreachable: {type(exc).__name__}")

    try:
        issues_url = f"{root_url}/api/issues/search?{urllib.parse.urlencode(issue_params)}"
        issues_payload = _sonar_http_json(issues_url, token=token, timeout=timeout)
    except urllib.error.HTTPError as exc:
        warnings.append(f"SonarQube issues HTTP {exc.code} (check SONAR_TOKEN / permissions).")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        warnings.append(f"SonarQube issues unreachable: {type(exc).__name__}")

    parsed_res = parse_sonar_payload(issues_payload, gate_payload, project_key, scope_files=scope_files, include_all=include_all)
    parsed_res["warnings"] = warnings
    return parsed_res


# --- Optional Local Static-Analysis Scanners (--doctor & opt-in --run-tools) ---

OSS_SCANNER_CATALOG = [
    {"id": "gitleaks", "bin": "gitleaks", "cat": "Secrets (offline)", "runner": True, "install": "brew install gitleaks", "sarif_hint": "gitleaks detect --no-git -f sarif -r gitleaks.sarif"},
    {"id": "semgrep", "bin": "semgrep", "cat": "SAST / Taint", "runner": True, "install": "brew install semgrep", "sarif_hint": "semgrep scan --metrics=off --sarif --output semgrep.sarif"},
    {"id": "trivy", "bin": "trivy", "cat": "CVE / IaC / Secrets", "runner": True, "install": "brew install trivy", "sarif_hint": "trivy fs --format sarif --output trivy.sarif ."},
    {"id": "detekt", "bin": "detekt", "cat": "Kotlin Linter", "runner": False, "install": "brew install detekt", "sarif_hint": "detekt --report sarif:detekt.sarif"},
    {"id": "swiftlint", "bin": "swiftlint", "cat": "Swift Linter", "runner": False, "install": "brew install swiftlint", "sarif_hint": "swiftlint lint --reporter sarif > swiftlint.sarif"},
    {"id": "ruff", "bin": "ruff", "cat": "Python Linter", "runner": False, "install": "brew install ruff", "sarif_hint": "ruff check --output-format sarif > ruff.sarif"},
    {"id": "eslint", "bin": "eslint", "cat": "TS/JS Linter", "runner": False, "install": "npm i -D eslint", "sarif_hint": "eslint -f @microsoft/eslint-formatter-sarif -o eslint.sarif ."},
]

ALLOWED_RUN_TOOLS = tuple(t["id"] for t in OSS_SCANNER_CATALOG if t["runner"])
MAX_RUNNER_FILES = 250
MAX_RUNNER_FILE_BYTES = 2 * 1024 * 1024


def collect_doctor_report():
    """Check installed local static analysis scanners (100% offline, zero network)."""
    tools = []
    ready_runners = 0
    for item in OSS_SCANNER_CATALOG:
        path = shutil.which(item["bin"])
        installed = bool(path)
        if installed and item["runner"]:
            ready_runners += 1
        tools.append({
            "id": item["id"],
            "bin": item["bin"],
            "category": item["cat"],
            "runner": item["runner"],
            "installed": installed,
            "path": path,
            "install": item["install"],
            "sarifHint": item["sarif_hint"],
        })
    return {
        "version": __version__,
        "readyRunners": ready_runners,
        "totalRunners": len(ALLOWED_RUN_TOOLS),
        "installedTotal": sum(1 for t in tools if t["installed"]),
        "totalTools": len(tools),
        "tools": tools,
    }


def _stage_scope_files(repo_root, scope_files, dest_dir):
    """Copy regular, non-symlink in-scope files into a temp dir preserving repo-relative layout."""
    staged = []
    skipped = 0
    root_res = Path(repo_root).resolve()
    for rel in scope_files[:MAX_RUNNER_FILES]:
        norm = normalize_finding_path(rel)
        if not norm or norm.startswith(".."):
            continue
        src = (root_res / norm)
        if src.is_symlink() or not src.is_file():
            continue
        try:
            src_res = src.resolve()
            src_res.relative_to(root_res)
            if src_res.stat().st_size > MAX_RUNNER_FILE_BYTES:
                skipped += 1
                continue
            dst = dest_dir / norm
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_res, dst)
            staged.append(norm)
        except (OSError, ValueError):
            skipped += 1
    return staged, skipped


def run_local_scanners(repo_root, scope_files, tools_spec, semgrep_config=None, offline=False):
    """Opt-in runner for local read-only security/SAST scanners scoped strictly to diff/target files."""
    findings = []
    tools_seen = Counter()
    warnings = []
    executed = []
    filtered_out = 0

    raw_items = [t.strip().lower() for t in str(tools_spec or "").split(",") if t.strip()]
    if not raw_items:
        return {"findings": [], "tools": {}, "executed": [], "warnings": [], "filteredOut": 0}

    if "auto" in raw_items or "all" in raw_items:
        selected = [tid for tid in ALLOWED_RUN_TOOLS if shutil.which(tid)]
        if not selected:
            warnings.append("No supported --run-tools binaries found (install gitleaks, semgrep, or trivy; check --doctor)")
            return {"findings": [], "tools": {}, "executed": [], "warnings": warnings, "filteredOut": 0}
    else:
        selected = []
        for tid in raw_items:
            if tid not in ALLOWED_RUN_TOOLS:
                warnings.append(f"Unsupported --run-tools entry '{tid}' (supported: {', '.join(ALLOWED_RUN_TOOLS)})")
                continue
            if tid not in selected:
                selected.append(tid)

    if not scope_files:
        warnings.append("--run-tools skipped: no in-scope files to scan")
        return {"findings": [], "tools": {}, "executed": [], "warnings": warnings, "filteredOut": 0}

    root_res = Path(repo_root).resolve()
    with tempfile.TemporaryDirectory(prefix="cr_scan_") as tmp:
        tmp_path = Path(tmp)
        scope_dir = tmp_path / "scope"
        scope_dir.mkdir()
        staged, skipped_cnt = _stage_scope_files(root_res, scope_files, scope_dir)
        if skipped_cnt:
            warnings.append(f"Skipped {skipped_cnt} oversized/unreadable file(s) during scanner staging")
        if not staged:
            return {"findings": [], "tools": {}, "executed": [], "warnings": warnings, "filteredOut": 0}

        sarif_outputs = []
        for tid in selected:
            bin_path = shutil.which(tid)
            if not bin_path:
                warnings.append(f"Scanner '{tid}' not installed (see --doctor)")
                continue
            out_sarif = tmp_path / f"{tid}.sarif"
            cmd = None
            if tid == "gitleaks":
                cmd = [
                    bin_path, "detect", "--no-git",
                    "--source", str(scope_dir),
                    "-f", "sarif", "-r", str(out_sarif),
                    "--exit-code", "0",
                ]
            elif tid == "semgrep":
                eff_cfg = semgrep_config
                if not eff_cfg:
                    for local_cfg in (".semgrep.yml", ".semgrep.yaml", ".semgrep"):
                        cand = root_res / local_cfg
                        if cand.exists():
                            eff_cfg = str(cand)
                            break
                if not eff_cfg:
                    if offline:
                        warnings.append("semgrep skipped in --offline mode without local .semgrep.yml or --semgrep-config")
                        continue
                    eff_cfg = "auto"
                cmd = [
                    bin_path, "scan", "--metrics=off",
                    "--sarif", "--output", str(out_sarif),
                    "--config", eff_cfg,
                    str(scope_dir),
                ]
            elif tid == "trivy":
                cmd = [
                    bin_path, "fs",
                    "--scanners", "vuln,secret,misconfig",
                    "--format", "sarif",
                    "--output", str(out_sarif),
                    "--skip-version-check",
                    "--quiet",
                ]
                if offline:
                    cmd.append("--offline-scan")
                cmd.append(str(scope_dir))

            if not cmd:
                continue
            try:
                proc = subprocess.run(cmd, cwd=str(scope_dir), capture_output=True, text=True, timeout=120)
                if out_sarif.is_file() and out_sarif.stat().st_size > 0:
                    sarif_outputs.append((tid, out_sarif))
                    executed.append(tid)
                elif proc.returncode != 0:
                    err_msg = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip().splitlines()[-1][:140]
                    warnings.append(f"{tid} failed: {err_msg}")
                else:
                    executed.append(tid)
            except subprocess.TimeoutExpired:
                warnings.append(f"{tid} timed out after 120s (fail-open)")
            except OSError as exc:
                warnings.append(f"{tid} could not run: {exc}")

        scope_prefix = str(scope_dir).replace("\\", "/").rstrip("/") + "/"
        scope_prefix_res = str(scope_dir.resolve()).replace("\\", "/").rstrip("/") + "/"
        if sarif_outputs:
            parsed = load_sarif_findings([str(p) for _, p in sarif_outputs], scope_files, include_all=True)
            for f in parsed["findings"]:
                fp = f.get("file", "")
                for pref in (scope_prefix, scope_prefix_res):
                    if fp.startswith(pref):
                        fp = fp[len(pref):]
                f["file"] = normalize_finding_path(fp) or fp
                f["source"] = "runner"
                findings.append(f)
            tools_seen.update(parsed["tools"])
            warnings.extend(parsed["warnings"])
            filtered_out += parsed["filteredOut"]
            for tid in executed:
                if not any(k.lower() == tid for k in tools_seen):
                    tools_seen.setdefault(tid, 0)

    return {
        "findings": findings,
        "tools": dict(tools_seen),
        "executed": executed,
        "warnings": warnings,
        "filteredOut": filtered_out,
    }


def detect_git_branch(repo):
    ok, out, _ = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    branch = out.strip() if ok else ""
    return branch if branch and branch != "HEAD" else None


def attach_external_analysis(
    data,
    sarif_paths=(),
    sarif_all=False,
    run_tools=None,
    semgrep_config=None,
    offline=False,
    sonar_enabled=False,
    sonar_url=None,
    sonar_project=None,
    sonar_branch=None,
    sonar_pr=None,
    sonar_all=False,
    cfg=None,
):
    """Enrich triage payload with optional local scanners / SARIF / SonarQube findings (never called unless opted in)."""
    if not sarif_paths and not run_tools and not sonar_enabled:
        return data

    scope_files = [c["path"] for c in data.get("changedFiles", ())] + [
        (u["path"] if isinstance(u, dict) else u) for u in data.get("untrackedFiles", ())
    ]
    findings = []
    tools_summary = Counter()
    warnings = []
    executed_tools = []
    filtered_out = 0
    quality_gate = None

    if run_tools:
        r_res = run_local_scanners(
            data["repo"], scope_files, run_tools,
            semgrep_config=semgrep_config, offline=offline,
        )
        findings.extend(r_res["findings"])
        tools_summary.update(r_res["tools"])
        warnings.extend(r_res["warnings"])
        executed_tools.extend(r_res["executed"])
        filtered_out += r_res["filteredOut"]

    if sarif_paths:
        s_res = load_sarif_findings(sarif_paths, scope_files, include_all=sarif_all)
        findings.extend(s_res["findings"])
        tools_summary.update(s_res["tools"])
        warnings.extend(s_res["warnings"])
        filtered_out += s_res["filteredOut"]

    if sonar_enabled:
        sonar_cfg = (cfg or {}).get("sonar") or {}
        eff_url = sonar_url or os.getenv("SONAR_HOST_URL") or sonar_cfg.get("url")
        eff_proj = sonar_project or os.getenv("SONAR_PROJECT_KEY") or sonar_cfg.get("projectKey")
        eff_pr = sonar_pr or os.getenv("SONAR_PR")
        eff_branch = None if eff_pr else (sonar_branch or os.getenv("SONAR_BRANCH") or sonar_cfg.get("branch") or detect_git_branch(data["repo"]))
        eff_token = os.getenv("SONAR_TOKEN")
        eff_all = sonar_all or (sonar_cfg.get("newCodeOnly") is False)
        q_res = fetch_sonar_findings(
            eff_url, eff_proj, token=eff_token, branch=eff_branch, pr=eff_pr,
            scope_files=scope_files, include_all=eff_all,
        )
        findings.extend(q_res["findings"])
        if q_res["findings"]:
            tools_summary["SonarQube"] += len(q_res["findings"])
        elif q_res.get("qualityGate"):
            tools_summary.setdefault("SonarQube", 0)
        warnings.extend(q_res["warnings"])
        filtered_out += q_res["filteredOut"]
        quality_gate = q_res.get("qualityGate")

    # Deduplicate findings across scanners & SARIF inputs
    deduped = []
    seen = set()
    for f in findings:
        key = (str(f.get("tool", "")).lower(), f.get("rule", ""), f.get("file", ""), f.get("line", 0))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(f)
    findings = deduped

    findings.sort(key=lambda x: (SEVERITY_RANK.get(x["severity"], 9), x["file"], x["line"]))
    if any(f.get("security") for f in findings) and "security.md" not in data["recommendedReferences"]:
        data["recommendedReferences"] = sorted(set(data["recommendedReferences"]) | {"security.md"})

    ext_payload = {
        "qualityGate": quality_gate,
        "tools": dict(tools_summary),
        "findingsCount": len(findings),
        "filteredOutCount": filtered_out,
        "warnings": warnings,
        "findings": findings[:100],
    }
    if executed_tools:
        ext_payload["executedTools"] = executed_tools
    data["externalAnalysis"] = ext_payload
    return data


# --- Styling (zero-dependency ANSI + Unicode cards, TTY-aware) ---

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(text):
    clean = ANSI_RE.sub("", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡⏭") else 1 for c in clean)


class Style:
    def __init__(self, enabled):
        self.enabled = enabled

    def _wrap(self, code, text):
        return f"\033[{code}m{text}\033[0m" if self.enabled else str(text)

    def bold(self, s): return self._wrap("1", s)
    def dim(self, s): return self._wrap("2", s)
    def gray(self, s): return self._wrap("90", s)
    def cyan(self, s): return self._wrap("1;36", s)
    def green(self, s): return self._wrap("1;32", s)
    def yellow(self, s): return self._wrap("1;33", s)
    def red(self, s): return self._wrap("1;31", s)
    def white(self, s): return self._wrap("1;37", s)


def make_style(color_mode="auto"):
    if color_mode == "always":
        return Style(True)
    if color_mode == "never":
        return Style(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return Style(is_tty and not no_color)


def render_bar(score, width=12, st=None):
    pct = max(0.0, min(100.0, float(score)))
    filled = int(round(pct / 100.0 * width))
    full_s, empty_s = "█" * filled, "░" * (width - filled)
    color = "green" if pct >= 85 else ("yellow" if pct >= 65 else "red")
    if st and st.enabled:
        fn = getattr(st, color, st.green)
        return st.gray("[") + fn(full_s) + st.gray(empty_s + "]")
    return f"[{full_s}{empty_s}]"


def card_top(title, right_text, st, width=78):
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title, st, width=78):
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_row(label, value, st, label_w=11):
    return f"{st.gray('│')}  {st.dim(f'{label:<{label_w}}')} {value}"


def card_line(text, st):
    return f"{st.gray('│')}  {text}"


def card_end(text, st):
    return f"{st.gray('╰─')} {text}"


def render_triage_card(data, st):
    w = 78
    size_tag = data.get("diffSize", "S")
    size_col = st.red if size_tag == "XL" else (st.yellow if size_tag == "L" else st.cyan)
    if data["metadataOnlyDiff"]:
        badge = st.yellow("⏭ METADATA-ONLY?")
    elif data.get("mode") == "files":
        badge = st.cyan(f"📁 FILES · {data['changedCount']} files · {size_tag}")
    else:
        badge = size_col(f"{size_tag} · {data['changedCount']} changed · {data['untrackedCount']} untracked")
    print(card_top("Code Review Prep", badge, st, width=w))
    cr_md_s = st.green("✓") if data.get("hasCodeReviewMd") else st.gray("○")
    agents_s = st.green("✓") if data["hasAgentsMd"] else st.gray("○")
    claude_s = st.green("✓") if data.get("hasClaudeMd") else st.gray("○")
    print(card_row("Target", f"{st.white(Path(data['repo']).name)}  {st.dim('(.codereview.md:')} {cr_md_s} {st.dim('· AGENTS.md:')} {agents_s} {st.dim('· CLAUDE.md:')} {claude_s}{st.dim(')')}", st))
    if data.get("baseNotice"):
        print(card_row("Base", st.yellow(f"⚠ {data['baseNotice']}"), st))
    if data.get("configPresent"):
        if data.get("configWarning"):
            print(card_row("Config", st.yellow(f"⚠ {data['configWarning']}"), st))
        else:
            bits = []
            if data.get("architecture"):
                bits.append(f"arch={st.cyan(data['architecture'])}")
            if data.get("ignoredByConfigCount"):
                bits.append(f"{data['ignoredByConfigCount']} path(s) ignored")
            if data.get("ignoredScans"):
                bits.append(f"skip scans: {', '.join(data['ignoredScans'][:5])}")
            if data.get("customScansCount"):
                bits.append(f"{data['customScansCount']} custom scan(s)")
            summary = " · ".join(bits) or st.dim("loaded (no overrides)")
            print(card_row("Config", f"{st.green('✓ ' + str(data.get('configPath') or '.codereview.json'))}  {st.dim('(')}{summary}{st.dim(')')}", st))
    churn_s = f"{st.green('+' + str(data['totalAdded']))} {st.red('-' + str(data['totalDeleted']))} lines  {st.dim('(' + size_tag + ')')}"
    if size_tag in ("L", "XL"):
        churn_s += st.yellow("  ⚡ Large diff: prioritize Security, Migrations & Domain first")
    print(card_row("Churn", churn_s, st))
    refs = ", ".join(st.cyan(f"references/{r}") for r in data["recommendedReferences"]) or st.dim("(core SKILL.md only)")
    print(card_row("Load Refs", refs, st))
    if data["skippedGeneratedCount"] or data.get("ignoredByConfigCount"):
        f_parts = []
        if data["skippedGeneratedCount"]:
            f_parts.append(f"{data['skippedGeneratedCount']} lockfile/generated")
        if data.get("ignoredByConfigCount"):
            f_parts.append(f"{data['ignoredByConfigCount']} via .codereview.json")
        print(card_row("Filtered", st.dim(" + ".join(f_parts) + " file(s) skipped"), st))
    if data["securitySignalFiles"]:
        sec_s = ", ".join(data["securitySignalFiles"][:5]) + (f" (+{len(data['securitySignalFiles']) - 5})" if len(data["securitySignalFiles"]) > 5 else "")
        print(card_row("Security", st.yellow(f"⚠ {sec_s}"), st))
    if data.get("retrySignalFiles"):
        ret_s = ", ".join(data["retrySignalFiles"][:4]) + (f" (+{len(data['retrySignalFiles']) - 4})" if len(data["retrySignalFiles"]) > 4 else "")
        print(card_row("Retry/Lock", st.yellow(f"⚠ {ret_s}  ") + st.dim("(trace tokens/JTI, audits & lock_timeout)"), st))
    ext = data.get("externalAnalysis")
    if ext:
        qg = ext.get("qualityGate")
        if qg:
            q_st = qg["status"]
            q_badge = st.green("🟢 OK") if q_st == "OK" else (st.red(f"🔴 {q_st}") if q_st == "ERROR" else st.yellow(f"🟡 {q_st}"))
            conds = f"  {st.dim('(' + ', '.join(qg['failedConditions'][:3]) + ')')}" if qg.get("failedConditions") else ""
            print(card_row("QualityGate", q_badge + conds, st))
        if ext.get("tools"):
            t_bits = ", ".join(f"{name} ({cnt})" for name, cnt in sorted(ext["tools"].items()))
            if ext.get("filteredOutCount"):
                t_bits += f" · {ext['filteredOutCount']} outside diff filtered"
            print(card_row("StaticTools", st.cyan(t_bits), st))
        for warn in ext.get("warnings", ())[:3]:
            print(card_row("StaticWarn", st.yellow(f"⚠ {warn}"), st))
    sec_label = f"Files ({data['changedCount']})" if data.get("mode") == "files" else f"Changed Files ({data['changedCount']})"
    print(card_sec(sec_label, st, width=w))
    for c in data["changedFiles"][:25]:
        st_col = st.green(f"{c['status']:4s}") if c["status"].startswith("A") else (st.red(f"{c['status']:4s}") if c["status"].startswith("D") else st.yellow(f"{c['status']:4s}"))
        add_s = st.green(f"+{c['addedLines']:<4d}")
        del_s = st.red(f"-{c.get('deletedLines', 0):<4d}")
        print(card_line(f"{st_col}  {add_s} {del_s}  {st.white(c['path'])}", st))
    if len(data["changedFiles"]) > 25:
        print(card_line(st.dim(f"... +{len(data['changedFiles']) - 25} more files"), st))
    if data["untrackedFiles"]:
        print(card_sec(f"Untracked ({data['untrackedCount']} · pre-scanned)", st, width=w))
        for u in data["untrackedFiles"][:10]:
            u_path = u["path"] if isinstance(u, dict) else u
            u_add = u.get("addedLines", 0) if isinstance(u, dict) else 0
            print(card_line(f"{st.yellow('??  ')}  {st.green(f'+{u_add:<4d}')}        {st.white(u_path)}", st))
    ext_callers = data.get("changedSymbolCallers") or []
    if ext_callers:
        print(card_sec(f"External Callers of Modified Symbols ({len(ext_callers)})", st, width=w))
        for item in ext_callers[:10]:
            files_s = ", ".join(item["externalCallerFiles"][:3])
            extra = item["externalCallerCount"] - min(3, len(item["externalCallerFiles"]))
            if extra > 0:
                files_s += f" (+{extra})"
            print(card_line(f"{st.cyan(item['symbol'])} {st.dim('(' + item['definedIn'] + ')')}  {st.gray('→')}  {st.white(files_s)}", st))
    ext_callees = data.get("externalCallees") or []
    if ext_callees:
        print(card_sec(f"External Callees to Inspect ({len(ext_callees)})", st, width=w))
        for item in ext_callees[:8]:
            defs_s = ", ".join(item["definedIn"][:3])
            print(card_line(f"{st.cyan(item['callee'])} {st.dim('(' + item['calledFrom'] + ')')}  {st.gray('→')}  {st.white(defs_s)}", st))
    ps = data.get("prescanSummary") or {}
    prod_cnt = ps.get("prodCount", sum(0 if h.get("is_test") else 1 for h in data["prescanHits"]))
    test_cnt = ps.get("testCount", data["prescanHitsCount"] - prod_cnt)
    ps_title = f"Deterministic Pre-Scan Hits ({data['prescanHitsCount']} · {prod_cnt} prod, {test_cnt} test)" if data["prescanHitsCount"] else "Deterministic Pre-Scan Hits (0)"
    print(card_sec(ps_title, st, width=w))
    if not data["prescanHits"]:
        print(card_line(st.green("✓ Zero automated pre-scan hits") + st.dim(" (still verify logic/auth/tests!)"), st))
    elif prod_cnt == 0 and test_cnt > 0:
        print(card_line(st.green("✓ Zero production pre-scan hits") + st.dim(f" ({test_cnt} test-only hit(s) summarized below)"), st))
        for row in (ps.get("byScan") or [])[:6]:
            print(card_line(f"{st.dim('·')} {st.cyan('[' + row['scan'] + ']')} {st.dim('[test]')}  {st.white(str(row['test']) + ' hit(s)')}", st))
        for frow in (ps.get("byFile") or [])[:6]:
            print(card_line(f"  {st.dim('↳')} {st.white(frow['file'])}  {st.dim('(' + str(frow['count']) + ' test hit(s))')}", st))
    else:
        prod_hits = [h for h in data["prescanHits"] if not h.get("is_test")]
        for h in prod_hits[:20]:
            loc = f"{h['file']}:{h['line']}"
            icon = st.red("✕") if h["scan"] == "removed_guard" else st.yellow("⚠")
            print(card_line(f"{icon} {st.cyan('[' + h['scan'] + ']')} {st.white(loc)}  {st.gray('→')}  {st.dim(h['snippet'])}", st))
        if len(prod_hits) > 20:
            print(card_line(st.dim(f"... +{len(prod_hits) - 20} more production hits (use --json for full list)"), st))
        if test_cnt > 0:
            t_scans = ", ".join(f"{r['scan']} ({r['test']})" for r in (ps.get("byScan") or []) if r["test"] > 0)[:64]
            print(card_line(st.dim(f"· {test_cnt} test-only hit(s) summarized: {t_scans} (use --json for full list)"), st))
    if ext:
        print(card_sec(f"External Static Analysis Hits ({ext['findingsCount']})", st, width=w))
        if not ext["findings"]:
            print(card_line(st.green("✓ Zero in-scope external static findings"), st))
        else:
            for f in ext["findings"][:20]:
                sev = f["severity"]
                icon = st.red("✕") if sev == "HIGH" else (st.yellow("⚠") if sev == "MEDIUM" else st.dim("·"))
                loc = f"{f['file']}:{f['line']}" if f.get("line") else f["file"]
                tag = f"[{f['tool']}:{f['rule']}]"
                print(card_line(f"{icon} {st.cyan(tag)} {st.white(loc)}  {st.gray('→')}  {st.dim(f['message'][:95])}", st))
            if ext["findingsCount"] > 20:
                print(card_line(st.dim(f"... +{ext['findingsCount'] - 20} more findings (use --json for full list)"), st))
    print(card_end(st.dim("💡 Load ONLY listed references/*.md · inspect every hit directly · never guess."), st))


def render_doctor_card(doc, st):
    w = 78
    badge = st.green(f"{doc['readyRunners']}/{doc['totalRunners']} runners ready") if doc["readyRunners"] else st.yellow("0 runners installed")
    print(card_top(f"Code Review Prep · Doctor (v{doc['version']})", badge, st, width=w))
    print(card_sec("Opt-In Diff-Scoped Scanners (--run-tools)", st, width=w))
    for t in doc["tools"]:
        if not t["runner"]:
            continue
        tid_s = f"{t['id']:10s}"
        cat_s = f"{t['category']:20s}"
        if t["installed"]:
            val = f"{st.green('✓')} {st.white(tid_s)} {st.dim(cat_s)} {st.dim(str(t['path']))}"
        else:
            val = f"{st.yellow('○')} {st.dim(tid_s)} {st.dim(cat_s)} {t['install']}"
        print(card_line(val, st))
    print(card_sec("Companion SARIF Linters (feed via --sarif)", st, width=w))
    for t in doc["tools"]:
        if t["runner"]:
            continue
        tid_s = f"{t['id']:10s}"
        cat_s = f"{t['category']:20s}"
        if t["installed"]:
            val = f"{st.green('✓')} {st.white(tid_s)} {st.dim(cat_s)} {st.dim(str(t['path']))}"
        else:
            val = f"{st.gray('○')} {st.dim(tid_s)} {st.dim(cat_s)} {t['install']}"
        print(card_line(val, st))
    print(card_end(st.dim("💡 Run `code-review-prep --run-tools gitleaks,semgrep,trivy` (or `auto`) to scan changed files."), st))


def render_grade_card(res, st):
    w = 78
    r = res["readiness"]
    if r.startswith("DO NOT MERGE"):
        badge = st.red("🔴 " + r)
    elif r.startswith("FIX BEFORE MERGE"):
        badge = st.yellow("🟠 " + r)
    elif r.startswith("MERGE WITH"):
        badge = st.yellow("🟡 " + r)
    else:
        badge = st.green("🟢 " + r)
    print(card_top("Code Review · Quality Grade", badge, st, width=w))
    idx = res["qualityIndex"]
    g = res["grade"]
    col = st.green if idx >= 85 else (st.yellow if idx >= 65 else st.red)
    gate_s = st.yellow(f"  (gated from {res['weightedIndex']} · {res['gateReason']})") if res["gateApplied"] else ""
    print(card_row("Grade", f"{col(f'Grade {g}')}  {render_bar(idx, 12, st)} {col(f'{idx:3d}/100')}{gate_s}", st, 10))
    print(card_sec("Dimension Breakdown (100% Weight)", st, width=w))
    na_set = set(res.get("naDimensions", []))
    for dim, pct_w in DIMENSION_PCT_WEIGHTS.items():
        if dim in res["dimensions"]:
            sc = res["dimensions"][dim]
            sc_col = st.green if sc >= 85 else (st.yellow if sc >= 65 else st.red)
            tags = []
            b_n = res["blockerCounts"].get(dim, 0)
            m_n = res["majorCounts"].get(dim, 0)
            n_n = res["minorCounts"].get(dim, 0)
            if b_n:
                tags.append(st.red(f"✕ {b_n} P0 (−{b_n * DEDUCTION_BLOCKER})"))
            if m_n:
                tags.append(st.yellow(f"⚠ {m_n} P1 (−{m_n * DEDUCTION_MAJOR})"))
            if n_n:
                tags.append(st.dim(f"· {n_n} P2 (−{n_n * DEDUCTION_MINOR})"))
            tag_s = ("  " + " · ".join(tags)) if tags else ""
            print(card_line(f"{st.white(f'{dim:15s}')} {st.dim(f'({pct_w:2d}%)')}  {render_bar(sc, 10, st)} {sc_col(f'{sc:3d}/100')}{tag_s}", st))
        elif dim in na_set:
            print(card_line(f"{st.dim(f'{dim:15s}')} {st.dim(f'({pct_w:2d}%)')}  {st.gray('[··········]')}  {st.dim('   N/A')}", st))
    print(card_end(f"Release Readiness: {badge}", st))


def main():
    p = argparse.ArgumentParser(description="Zero-token code-review triage, pre-scanner, and deterministic quality grader.")
    p.add_argument("-V", "--version", action="version", version=f"code-review-prep {__version__}")
    p.add_argument("--dir", default=".", help="Target repository or directory (default: .)")
    p.add_argument("--base", help="Base ref for branch diff (e.g. main, origin/main); if missing, falls back to origin/<base>, the origin default branch, master, or dev")
    p.add_argument("--staged", action="store_true", help="Inspect staged changes only")
    p.add_argument("--unstaged", action="store_true", help="Inspect unstaged changes only")
    p.add_argument("--files", action="store_true", help="Scan files/paths directly without requiring a Git diff")
    p.add_argument("--paths", nargs="*", default=[], help="Optional path filter(s) or direct file targets")
    p.add_argument("--config", help="Optional path to .codereview.json (default: <dir>/.codereview.json)")
    p.add_argument("--no-config", action="store_true", help="Ignore .codereview.json for a strict unfiltered audit")
    p.add_argument("--sarif", action="append", default=[], help="Optional local SARIF 2.1.0 report file (repeatable; SonarQube, Semgrep, Detekt, Ruff, Clippy, ESLint)")
    p.add_argument("--sarif-all", action="store_true", help="Include SARIF findings outside changed/target files (default: diff-scoped)")
    p.add_argument("--doctor", action="store_true", help="Check installed local static-analysis scanners (offline, zero network)")
    p.add_argument("--run-tools", metavar="TOOLS", help="Opt-in: run installed local scanners on changed files only (auto, or comma-separated: gitleaks,semgrep,trivy)")
    p.add_argument("--semgrep-config", metavar="CFG", help="Optional Semgrep ruleset/path with --run-tools semgrep (default: local .semgrep.yml or auto)")
    p.add_argument("--offline", action="store_true", help="Enforce strictly offline scanner flags with --run-tools (no rule/DB downloads)")
    p.add_argument("--sonar", action="store_true", help="Opt-in: fetch SonarQube Quality Gate & issues via REST API (uses SONAR_HOST_URL & SONAR_TOKEN)")
    p.add_argument("--sonar-url", help="SonarQube base URL (overrides SONAR_HOST_URL and .codereview.json)")
    p.add_argument("--sonar-project", help="SonarQube project key (overrides SONAR_PROJECT_KEY and .codereview.json)")
    p.add_argument("--sonar-branch", help="SonarQube branch name (default: SONAR_BRANCH, .codereview.json, or current Git branch)")
    p.add_argument("--sonar-pr", help="SonarQube pull request ID (takes precedence over --sonar-branch)")
    p.add_argument("--sonar-all", action="store_true", help="Include all open SonarQube issues instead of filtering to changed files & new code")
    p.add_argument("--score", help="Compute deterministic Quality Grade from JSON dimension map (supports null/'N/A')")
    p.add_argument("--blockers", default="[]", help="JSON list of dimensions with P0 Blocker findings (−35 each, caps index <=50)")
    p.add_argument("--majors", default="[]", help="JSON list of dimensions with P1 Major findings (−15 each, caps index <=70)")
    p.add_argument("--minors", default="[]", help="Optional JSON list of dimensions with P2 Minor findings (−5 each)")
    p.add_argument("--block-release", action="store_true", help="Force DO NOT MERGE — SECURITY / DATA RISK (auto-enabled on security P0)")
    p.add_argument("--color", action="store_const", const="always", dest="color_mode", default="auto", help="Force ANSI colors")
    p.add_argument("--no-color", action="store_const", const="never", dest="color_mode", default="auto", help="Disable ANSI colors")
    p.add_argument("--json", action="store_true", help="Output JSON")
    a = p.parse_args()
    st = make_style(a.color_mode)

    if a.doctor:
        doc = collect_doctor_report()
        if a.json:
            print(json.dumps(doc, indent=2))
        else:
            render_doctor_card(doc, st)
        return

    if a.score:
        raw = json.loads(a.score)
        res = evaluate_quality_grade(
            raw,
            blockers=json.loads(a.blockers),
            majors=json.loads(a.majors),
            minors=json.loads(a.minors),
            block_release=a.block_release,
        )
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            render_grade_card(res, st)
        return

    cfg = load_project_config(Path(a.dir).resolve(), config_path=a.config, disabled=a.no_config)
    data = triage_repo(
        a.dir, base=a.base, staged=a.staged, unstaged=a.unstaged, paths=a.paths,
        files_mode=a.files, config_path=a.config, no_config=a.no_config,
    )
    attach_external_analysis(
        data,
        sarif_paths=a.sarif,
        sarif_all=a.sarif_all,
        run_tools=a.run_tools,
        semgrep_config=a.semgrep_config,
        offline=a.offline,
        sonar_enabled=a.sonar,
        sonar_url=a.sonar_url,
        sonar_project=a.sonar_project,
        sonar_branch=a.sonar_branch,
        sonar_pr=a.sonar_pr,
        sonar_all=a.sonar_all,
        cfg=cfg,
    )
    if a.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        render_triage_card(data, st)


if __name__ == "__main__":
    main()
