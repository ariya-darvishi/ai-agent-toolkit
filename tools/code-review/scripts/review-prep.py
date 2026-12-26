#!/usr/bin/env python3
"""Zero-token local code-review triage, pre-scanner, and deterministic quality grader.

Uses Python standard library only (Python 3.9+). Never modifies repo files or calls any AI model.
"""

__version__ = "1.0.0"

import argparse
from collections import Counter
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import sys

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
    ".min.js",
    ".min.css",
    ".map",
    ".pb.go",
    ".generated.",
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
    "graphify-out",
}

METADATA_ONLY_FILES = re.compile(
    r"(?:^|/)(?:package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|Cargo\.toml|Cargo\.lock|"
    r"go\.mod|go\.sum|pyproject\.toml|poetry\.lock|uv\.lock|gradle\.properties|libs\.versions\.toml|"
    r"CHANGELOG\.md|version\.txt|VERSION|build\.gradle(?:\.kts)?)$",
    re.I,
)

SECURITY_PATH_RE = re.compile(
    r"(?i)(?:auth|login|oauth|jwt|session|token|rbac|perm|policy|security|crypto|secret|keychain|keystore|"
    r"billing|payment|checkout|refund|payout|ledger|webhook|stripe|paddle|money|wallet|"
    r"sql|migration|query|route|handler|controller|middleware|server|action|api|mcp|"
    r"AndroidManifest\.xml|Info\.plist|webview|deeplink|cors|csrf|nginx|dockerfile|\.github/workflows|\.gitlab-ci)"
)

TEST_PATH_RE = re.compile(
    r"(?i)(?:^|/)(?:test|tests|__tests__|androidTest|commonTest|androidHostTest|iosTest)/|"
    r"(?:Test|_test|\.test|\.spec)\."
)

HASH_COMMENT_EXTS = {".py", ".yml", ".yaml", ".sh", ".toml", ".tf", ".conf"}
HASH_COMMENT_NAMES = {"Dockerfile", "nginx.conf"}
MAX_SCAN_FILE_BYTES = 512 * 1024
MAX_WALK_FILES = 200

# --- Deterministic Pre-Scan Patterns (high-signal, low-noise) ---

SECRET_PATTERNS = [
    ("secret_key", re.compile(r"""(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?token|private[_-]?key|client[_-]?secret|password|passwd)\s*[:=]\s*["'][^"']{8,}["']""")),
    ("known_token", re.compile(r"""(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{25,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)""")),
]

REMOVED_GUARD_RE = re.compile(
    r"""\b(?:require_?auth|requireAuth|ensure_?auth|ensureAuth|verify_?token|verifyToken|verify_?jwt|verifyJwt|"""
    r"""verify_?signature|verifySignature|check_?permission|checkPermission|has_?role|hasRole|is_?admin|isAdmin|"""
    r"""authorize|PreAuthorize|Secured|auth_?middleware|authMiddleware|withAuth|csrf|CSRF|"""
    r"""timingSafeEqual|ConstantTimeCompare|compare_digest|constant_time_eq|rate_?limit|RateLimit|"""
    r"""idempotency_?key|FOR\s+UPDATE)\b"""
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
    if s.startswith(("//", "/*", "*", "<!--")):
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


def scan_code_line(cur_file, line_no, code, hits, security_signal_files, ignore_scans=(), ignore_sec_paths=()):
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


def scan_plain_file(root, rel, hits, added_lines_by_file, security_signal_files, ignore_scans=(), ignore_sec_paths=()):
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
        scan_code_line(rel, idx, line, hits, security_signal_files, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec_paths)


def scan_unified_diff(diff_text, ignore_paths=(), ignore_scans=(), ignore_sec_paths=()):
    """Scan added lines (`+`) and detect removed security/integrity guards on `-` lines."""
    hits = []
    cur_file = None
    cur_line = 0
    old_line = 0
    added_lines_by_file = Counter()
    deleted_lines_by_file = Counter()
    security_signal_files = set()

    hunk_removed_guards = []
    hunk_added_guard_tokens = set()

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
            m = re.search(r"-(\d+)(?:,\d+)?\s+\+(\d+)", raw)
            if m:
                old_line = int(m.group(1)) - 1
                cur_line = int(m.group(2)) - 1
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
            scan_code_line(cur_file, cur_line, code, hits, security_signal_files, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec_paths)
        elif raw.startswith("-") and not raw.startswith("---"):
            old_line += 1
            code = raw[1:]
            deleted_lines_by_file[cur_file] += 1
            if not TEST_PATH_RE.search(cur_file):
                stripped = strip_line_comment(code, cur_file)
                gm = REMOVED_GUARD_RE.search(stripped)
                if gm:
                    hunk_removed_guards.append((cur_file, max(1, cur_line), gm.group(0), code.strip()[:115]))
        else:
            cur_line += 1
            old_line += 1

    flush_hunk()
    return hits, added_lines_by_file, deleted_lines_by_file, sorted(security_signal_files)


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
        scan_plain_file(base_root, rel, hits, added_counts, security_files, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec)
        changed.append({"status": "F", "path": rel, "addedLines": added_counts.get(rel, 0), "deletedLines": 0})

    if security_files:
        refs_needed.add("security.md")

    total_added = sum(added_counts.values())
    all_paths = [c["path"] for c in changed]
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
        "recommendedReferences": sorted(refs_needed),
        "securitySignalFiles": sorted(security_files)[:20],
        "changedFiles": changed,
        "untrackedFiles": [],
        "prescanHitsCount": len(hits),
        "prescanHits": hits[:40],
    }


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

    hits, added_counts, deleted_counts, sec_from_diff = scan_unified_diff(
        diff_out, ignore_paths=ignore_paths, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec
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
            scan_plain_file(repo, rel, hits, added_counts, security_files, ignore_scans=ignore_scans, ignore_sec_paths=ignore_sec)

    if security_files:
        refs_needed.add("security.md")

    total_added = sum(added_counts.values())
    total_deleted = sum(deleted_counts.values())
    all_paths = [c["path"] for c in changed] + untracked
    metadata_only = bool(all_paths) and all(METADATA_ONLY_FILES.search(p) for p in all_paths)

    return {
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
        "recommendedReferences": sorted(refs_needed),
        "securitySignalFiles": sorted(security_files)[:20],
        "changedFiles": [
            {**c, "addedLines": added_counts.get(c["path"], 0), "deletedLines": deleted_counts.get(c["path"], 0)}
            for c in changed
        ],
        "untrackedFiles": [{"path": u, "addedLines": added_counts.get(u, 0)} for u in untracked[:30]],
        "prescanHitsCount": len(hits),
        "prescanHits": hits[:40],
    }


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
    print(card_sec(f"Deterministic Pre-Scan Hits ({data['prescanHitsCount']})", st, width=w))
    if not data["prescanHits"]:
        print(card_line(st.green("✓ Zero automated pre-scan hits") + st.dim(" (still verify logic/auth/tests!)"), st))
    else:
        for h in data["prescanHits"][:20]:
            t_tag = st.dim(" [test]") if h["is_test"] else ""
            loc = f"{h['file']}:{h['line']}"
            icon = st.red("✕") if h["scan"] == "removed_guard" else st.yellow("⚠")
            print(card_line(f"{icon} {st.cyan('[' + h['scan'] + ']')}{t_tag} {st.white(loc)}  {st.gray('→')}  {st.dim(h['snippet'])}", st))
        if data["prescanHitsCount"] > 20:
            print(card_line(st.dim(f"... +{data['prescanHitsCount'] - 20} more hits (use --json for full list)"), st))
    print(card_end(st.dim("💡 Load ONLY listed references/*.md · inspect every hit directly · never guess."), st))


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
    p.add_argument("--base", help="Base ref for branch diff (e.g. main, origin/main)")
    p.add_argument("--staged", action="store_true", help="Inspect staged changes only")
    p.add_argument("--unstaged", action="store_true", help="Inspect unstaged changes only")
    p.add_argument("--files", action="store_true", help="Scan files/paths directly without requiring a Git diff")
    p.add_argument("--paths", nargs="*", default=[], help="Optional path filter(s) or direct file targets")
    p.add_argument("--config", help="Optional path to .codereview.json (default: <dir>/.codereview.json)")
    p.add_argument("--no-config", action="store_true", help="Ignore .codereview.json for a strict unfiltered audit")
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

    data = triage_repo(
        a.dir, base=a.base, staged=a.staged, unstaged=a.unstaged, paths=a.paths,
        files_mode=a.files, config_path=a.config, no_config=a.no_config,
    )
    if a.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        render_triage_card(data, st)


if __name__ == "__main__":
    main()
