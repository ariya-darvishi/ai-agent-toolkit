#!/usr/bin/env python3
"""rgx — Fast, safe, zero-dependency file/content search & atomic rename CLI built on ripgrep."""

from __future__ import annotations

__version__ = "1.1.0"

import argparse
import difflib
import fnmatch
import gzip
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

# ---------------------------------------------------------------------------
# Styling & Card Helpers (ANSI TTY-aware, matches ai-agent-toolkit aesthetic)
# ---------------------------------------------------------------------------

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(text: str) -> int:
    clean = ANSI_RE.sub("", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡⚠✕✓●○") else 1 for c in clean)


class Style:
    def __init__(self, enabled: bool):
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else str(text)

    def bold(self, s: str) -> str: return self._wrap("1", s)
    def dim(self, s: str) -> str: return self._wrap("2", s)
    def gray(self, s: str) -> str: return self._wrap("90", s)
    def cyan(self, s: str) -> str: return self._wrap("1;36", s)
    def green(self, s: str) -> str: return self._wrap("1;32", s)
    def yellow(self, s: str) -> str: return self._wrap("1;33", s)
    def red(self, s: str) -> str: return self._wrap("1;31", s)
    def magenta(self, s: str) -> str: return self._wrap("1;35", s)
    def white(self, s: str) -> str: return self._wrap("1;37", s)
    def match(self, s: str) -> str: return self._wrap("1;30;43", s)
    def diff_add(self, s: str) -> str: return self._wrap("32", s)
    def diff_del(self, s: str) -> str: return self._wrap("31", s)


def make_style(color_mode: str) -> Style:
    if color_mode == "always":
        return Style(True)
    if color_mode == "never":
        return Style(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return Style(is_tty and not no_color)


def card_top(title: str, right_text: str, st: Style, width: int = 78) -> str:
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title: str, st: Style, width: int = 78) -> str:
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_row(label: str, value: str, st: Style, label_w: int = 11) -> str:
    return f"{st.gray('│')}  {st.dim(f'{label:<{label_w}}')} {value}"


def card_line(text: str, st: Style) -> str:
    return f"{st.gray('│')}  {text}"


def card_end(text: str, st: Style) -> str:
    return f"{st.gray('╰─')} {text}"


# ---------------------------------------------------------------------------
# Constants: Types, Protected Paths, Excludes, Safety Defaults
# ---------------------------------------------------------------------------

TYPE_EXTS: Dict[str, Tuple[str, ...]] = {
    "kt": (".kt", ".kts"),
    "kotlin": (".kt", ".kts"),
    "java": (".java",),
    "android": (".kt", ".kts", ".java", ".xml", ".gradle", ".pro"),
    "swift": (".swift",),
    "ios": (".swift", ".m", ".mm", ".h", ".plist", ".xib", ".storyboard", ".pbxproj"),
    "py": (".py", ".pyi"),
    "python": (".py", ".pyi"),
    "ts": (".ts", ".tsx", ".mts", ".cts"),
    "js": (".js", ".jsx", ".mjs", ".cjs"),
    "web": (".ts", ".tsx", ".js", ".jsx", ".html", ".css", ".scss", ".vue", ".svelte"),
    "rs": (".rs",),
    "rust": (".rs",),
    "go": (".go",),
    "c": (".c", ".h"),
    "cpp": (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".h"),
    "cs": (".cs", ".cshtml", ".razor"),
    "dart": (".dart",),
    "sql": (".sql",),
    "sh": (".sh", ".bash", ".zsh"),
    "md": (".md", ".mdx"),
    "json": (".json", ".jsonc"),
    "yaml": (".yml", ".yaml"),
    "toml": (".toml",),
    "xml": (".xml",),
    "gradle": (".gradle", ".kts", ".properties"),
}

VCS_DIRS = {".git", ".hg", ".svn"}

DEFAULT_IGNORE_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".gradle", "build", "target",
    ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".idea", ".next", ".nuxt", "dist", "out", "Pods", "DerivedData",
    ".swiftpm", ".build", ".dart_tool", ".tox", "vendor",
}

HOME_NOISY_DIRS = {
    "Library/Caches",
    "Library/Logs",
    "Library/Application Support/Google",
    "Library/Application Support/Firefox",
    "Library/Application Support/Chromium",
    "Library/Developer/CoreSimulator",
    "Library/Developer/Xcode/DerivedData",
    "Library/Containers",
    "Library/Group Containers",
    "Library/Metadata",
    ".Trash",
    ".cache",
    ".npm",
    ".gradle/caches",
    ".cargo/registry",
    ".rustup",
    ".pub-cache",
    ".m2/repository",
}

SYSTEM_PRUNE_DIRS = {
    "/dev", "/proc", "/sys", "/cores", "/net", "/home",
    "/System/Volumes/Data", "/System/Volumes/VM",
    "/System/Volumes/Preboot", "/System/Volumes/Recovery",
    "/System/Volumes/Update", "/Volumes",
}

# Hard-blocked OS & sensitive directories for any WRITE (replace / rename) operation
PROTECTED_EXACT_AND_SUBTREE = (
    "/System", "/Library", "/usr", "/bin", "/sbin", "/etc",
    "/private/etc", "/Applications", "/dev", "/proc", "/sys",
    "/boot", "/root", "/opt",
    "/var/db", "/var/log", "/var/root", "/var/run", "/var/lib",
    "/var/spool", "/var/mail", "/var/backups", "/var/cache",
    "/var/opt", "/var/www", "/var/audit", "/var/vm",
    "/private/var/db", "/private/var/log", "/private/var/root",
    "/private/var/run", "/private/var/lib", "/private/var/spool",
    "/private/var/mail", "/private/var/backups", "/private/var/cache",
    "/private/var/opt", "/private/var/www", "/private/var/audit",
    "/private/var/vm",
)

PROTECTED_ROOT_ONLY = ("/", "/var", "/private", "/private/var", "/Users")

SENSITIVE_HOME_SUBDIRS = (
    "Library", ".ssh", ".gnupg", ".aws", ".kube",
    ".config/gcloud", ".docker", ".local/state/ai-agent-toolkit",
)

DEFAULT_MAX_FILES_WRITE = 100
DEFAULT_MAX_MATCHES_WRITE = 2000
DEFAULT_UNDO_KEEP = 30
BINARY_SNIFF_BYTES = 8192


# ---------------------------------------------------------------------------
# Helpers: Parsing, Formatting, Units, Tool Detection
# ---------------------------------------------------------------------------

def which_rg(no_rg: bool = False) -> Optional[str]:
    if no_rg or os.getenv("RGX_NO_RG") == "1":
        return None
    return shutil.which("rg")


def which_fd(no_fd: bool = False) -> Optional[str]:
    if no_fd or os.getenv("RGX_NO_FD") == "1":
        return None
    return shutil.which("fd") or shutil.which("fdfind")


_AST_GREP_CACHE: Tuple[bool, Optional[str]] = (False, None)


def which_ast_grep() -> Optional[str]:
    """Locate ast-grep binary (verifying `sg` is ast-grep and not shadow-utils sg)."""
    global _AST_GREP_CACHE
    if _AST_GREP_CACHE[0]:
        return _AST_GREP_CACHE[1]
    direct = shutil.which("ast-grep")
    if direct:
        _AST_GREP_CACHE = (True, direct)
        return direct
    sg = shutil.which("sg")
    if sg:
        try:
            p = subprocess.run([sg, "--version"], capture_output=True, text=True, timeout=5)
            if p.returncode == 0 and "ast-grep" in (p.stdout + p.stderr).lower():
                _AST_GREP_CACHE = (True, sg)
                return sg
        except (OSError, subprocess.SubprocessError):
            pass
    _AST_GREP_CACHE = (True, None)
    return None


def parse_size(spec: Optional[str]) -> Optional[int]:
    if not spec:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([kmgKMG]?)[bB]?\s*", spec)
    if not m:
        raise ValueError(f"Invalid size specification: {spec!r} (expected e.g. 500B, 10K, 2M, 1G)")
    val = float(m.group(1))
    unit = m.group(2).upper()
    mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[unit]
    return int(val * mult)


def format_size(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    for suffix, div in (("K", 1024), ("M", 1024 ** 2), ("G", 1024 ** 3)):
        if n < div * 1024 or suffix == "G":
            return f"{n / div:.1f}{suffix}"
    return f"{n}B"


def parse_duration_seconds(spec: Optional[str]) -> Optional[float]:
    if not spec:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhdwSMHDW])\s*", spec)
    if not m:
        raise ValueError(f"Invalid time window: {spec!r} (expected e.g. 30m, 24h, 7d, 2w)")
    val = float(m.group(1))
    unit = m.group(2).lower()
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]
    return val * mult


def parse_line_range(spec: Optional[str]) -> Optional[Tuple[int, int]]:
    if not spec:
        return None
    m = re.fullmatch(r"\s*(\d+)\s*[:-]\s*(\d+)\s*", spec)
    if not m:
        m2 = re.fullmatch(r"\s*(\d+)\s*", spec)
        if m2:
            n = int(m2.group(1))
            if n < 1:
                raise ValueError("--lines numbers must be >= 1")
            return (n, n)
        raise ValueError(f"Invalid --lines range: {spec!r} (expected START:END, e.g. 20:80)")
    start, end = int(m.group(1)), int(m.group(2))
    if start < 1 or end < start:
        raise ValueError(f"Invalid --lines range: {spec!r} (must satisfy 1 <= START <= END)")
    return (start, end)


def normalize_exts(ext_args: Optional[Sequence[str]], type_args: Optional[Sequence[str]]) -> Set[str]:
    exts: Set[str] = set()
    for raw in ext_args or []:
        for item in raw.split(","):
            item = item.strip().lower()
            if not item:
                continue
            exts.add(item if item.startswith(".") else "." + item)
    for raw in type_args or []:
        for item in raw.split(","):
            key = item.strip().lower()
            if not key:
                continue
            if key not in TYPE_EXTS:
                known = ", ".join(sorted(TYPE_EXTS))
                raise ValueError(f"Unknown --type {key!r}. Supported: {known}")
            exts.update(TYPE_EXTS[key])
    return exts


def format_mtime(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def display_path(path: Path, cwd: Path, force_abs: bool = False) -> str:
    if force_abs:
        return str(path)
    try:
        rel = path.resolve().relative_to(cwd.resolve())
        return str(rel)
    except ValueError:
        return str(path)


def is_binary_file(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            chunk = fh.read(BINARY_SNIFF_BYTES)
        return b"\x00" in chunk
    except OSError:
        return True


def read_text_strict(path: Path) -> Optional[Tuple[str, str, bool]]:
    """Read UTF-8 file strictly. Returns (text_with_lf, newline_style, has_bom) or None."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:BINARY_SNIFF_BYTES]:
        return None
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    if has_bom:
        raw = raw[3:]
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None
    crlf_count = text.count("\r\n")
    lf_only = text.count("\n") - crlf_count
    newline = "\r\n" if crlf_count > lf_only else "\n"
    normalized = text.replace("\r\n", "\n")
    return normalized, newline, has_bom


def encode_text_preserving(text_lf: str, newline: str, has_bom: bool) -> bytes:
    out = text_lf.replace("\n", newline) if newline != "\n" else text_lf
    raw = out.encode("utf-8")
    return (b"\xef\xbb\xbf" + raw) if has_bom else raw


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(path: Path, data: bytes, mode: Optional[int] = None) -> None:
    parent = path.parent
    orig_mode = mode
    if orig_mode is None:
        try:
            orig_mode = stat.S_IMODE(path.stat().st_mode)
        except OSError:
            orig_mode = 0o644
    fd, tmp_name = tempfile.mkstemp(prefix=".rgx.tmp.", dir=str(parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, orig_mode)
        os.replace(str(tmp_path), str(path))
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def get_state_dir() -> Path:
    override = os.getenv("RGX_STATE_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".local" / "state" / "ai-agent-toolkit" / "rgx").resolve()


# ---------------------------------------------------------------------------
# Safety: Protected Path Checking, Symlink Guard & Git Awareness
# ---------------------------------------------------------------------------

def _realpath_str(p: Path) -> str:
    try:
        return os.path.realpath(str(p))
    except OSError:
        return str(p.resolve())


def check_write_path_safety(target: Path, allow_broad: bool = False) -> Optional[str]:
    """Return a human-readable block reason if target is unsafe to modify, else None."""
    real = _realpath_str(target)
    norm = os.path.normpath(real)
    home_real = _realpath_str(Path.home())

    if norm in PROTECTED_ROOT_ONLY:
        return f"Refusing write on protected system root: {norm}"

    for blocked in PROTECTED_EXACT_AND_SUBTREE:
        if norm == blocked or norm.startswith(blocked + os.sep):
            return f"Refusing write inside protected system directory: {blocked} ({norm})"

    # Block VCS internal dirs anywhere
    parts = Path(norm).parts
    for vcs in VCS_DIRS:
        if vcs in parts:
            return f"Refusing write inside VCS metadata directory ({vcs}): {norm}"

    # Block sensitive home subdirs
    for rel in SENSITIVE_HOME_SUBDIRS:
        sens = os.path.normpath(os.path.join(home_real, rel))
        if norm == sens or norm.startswith(sens + os.sep):
            return f"Refusing write inside protected user directory: ~/{rel}"

    # Block $HOME root directly unless --allow-broad
    if norm == home_real and not allow_broad:
        return (
            f"Refusing broad write directly on $HOME ({home_real}). "
            "Narrow --in to a project directory, or pass --allow-broad explicitly."
        )
    return None


def git_dirty_files(paths: Sequence[Path]) -> Tuple[Optional[Path], Set[Path]]:
    """Return (git_root, set_of_dirty_resolved_paths) if paths sit inside a Git repo."""
    if not paths:
        return None, set()
    probe = paths[0] if paths[0].is_dir() else paths[0].parent
    try:
        p = subprocess.run(
            ["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5,
        )
        if p.returncode != 0:
            return None, set()
        root = Path(p.stdout.strip()).resolve()
        st = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "-z"],
            capture_output=True, timeout=10,
        )
        if st.returncode != 0:
            return root, set()
        dirty: Set[Path] = set()
        entries = st.stdout.split(b"\x00")
        i = 0
        while i < len(entries):
            item = entries[i]
            if len(item) >= 4:
                code = item[:2].decode("ascii", errors="ignore")
                rel = item[3:].decode("utf-8", errors="replace")
                dirty.add((root / rel).resolve())
                if code[0] in ("R", "C") or code[1] in ("R", "C"):
                    i += 1
            i += 1
        return root, dirty
    except (OSError, subprocess.SubprocessError):
        return None, set()


# ---------------------------------------------------------------------------
# Case-Preserving Identifier Transformation (--preserve-case)
# ---------------------------------------------------------------------------

def split_identifier_words(text: str) -> List[str]:
    """Split camelCase, PascalCase, snake_case, kebab-case, HTTPClient into lowercase words."""
    # Split on underscores, hyphens, dots, spaces first
    raw_parts = re.split(r"[\s_\-.]+", text.strip())
    words: List[str] = []
    for part in raw_parts:
        if not part:
            continue
        # Split transitions: HTTPClient -> HTTP, Client; userProfile -> user, Profile; v2Api -> v2, Api
        tokens = re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+|[A-Z]+", part)
        if tokens:
            words.extend(t.lower() for t in tokens)
        else:
            words.append(part.lower())
    return words


def build_preserve_case_map(old: str, new: str) -> Dict[str, str]:
    """Build deterministic case-style replacement pairs from OLD -> NEW."""
    old_words = split_identifier_words(old)
    new_words = split_identifier_words(new)
    mapping: Dict[str, str] = {old: new}
    if not old_words or not new_words:
        return mapping

    def fmt_camel(ws: List[str]) -> str:
        return ws[0].lower() + "".join(w.capitalize() for w in ws[1:])

    def fmt_pascal(ws: List[str]) -> str:
        return "".join(w.capitalize() for w in ws)

    def fmt_snake(ws: List[str]) -> str:
        return "_".join(w.lower() for w in ws)

    def fmt_screaming(ws: List[str]) -> str:
        return "_".join(w.upper() for w in ws)

    def fmt_kebab(ws: List[str]) -> str:
        return "-".join(w.lower() for w in ws)

    def fmt_upper_kebab(ws: List[str]) -> str:
        return "-".join(w.upper() for w in ws)

    def fmt_train(ws: List[str]) -> str:
        return "-".join(w.capitalize() for w in ws)

    formatters = [fmt_camel, fmt_pascal, fmt_snake, fmt_screaming, fmt_kebab, fmt_upper_kebab, fmt_train]
    if len(old_words) == 1:
        formatters.extend([
            lambda ws: ws[0].lower(),
            lambda ws: ws[0].capitalize(),
            lambda ws: ws[0].upper(),
        ])

    for fn in formatters:
        k = fn(old_words)
        v = fn(new_words)
        if k and k not in mapping:
            mapping[k] = v
    return mapping


def compile_multi_pair_regex(
    pairs: Dict[str, str],
    word: bool = False,
    ignore_case: bool = False,
) -> Tuple[re.Pattern, Dict[str, str]]:
    """Compile a single non-chaining regex matching all keys (longest first)."""
    keys = sorted(pairs.keys(), key=len, reverse=True)
    body = "|".join(re.escape(k) for k in keys)
    if word:
        pat = rf"(?<![A-Za-z0-9_])(?:{body})(?![A-Za-z0-9_])"
    else:
        pat = rf"(?:{body})"
    flags = re.IGNORECASE if ignore_case else 0
    lookup = {k.lower(): v for k, v in pairs.items()} if ignore_case else dict(pairs)
    return re.compile(pat, flags), lookup


# ---------------------------------------------------------------------------
# Comment Masking & Enclosing Symbol Detection (Multi-Language, Zero-Dep)
# ---------------------------------------------------------------------------

C_STYLE_EXTS = {
    ".kt", ".kts", ".java", ".swift", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts",
    ".mjs", ".cjs", ".rs", ".go", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".cs",
    ".dart", ".gradle", ".css", ".scss", ".m", ".mm", ".proto", ".groovy",
}
HASH_STYLE_EXTS = {
    ".py", ".pyi", ".sh", ".bash", ".zsh", ".yml", ".yaml", ".toml", ".rb",
    ".r", ".pl", ".pm", ".env", ".properties", ".conf", ".ini", ".mk",
}
SQL_STYLE_EXTS = {".sql", ".lua", ".hs"}
XML_STYLE_EXTS = {".xml", ".html", ".htm", ".svg", ".xhtml", ".plist", ".xib", ".storyboard"}


def compute_comment_mask(lines: Sequence[str], suffix: str) -> List[List[bool]]:
    """Return per-line boolean mask where True means character index is inside a comment."""
    ext = suffix.lower()
    is_c = ext in C_STYLE_EXTS
    is_hash = ext in HASH_STYLE_EXTS
    is_sql = ext in SQL_STYLE_EXTS
    is_xml = ext in XML_STYLE_EXTS
    if not (is_c or is_hash or is_sql or is_xml):
        return [[False] * len(ln) for ln in lines]

    masks: List[List[bool]] = []
    in_block = False
    block_end = "*/"
    if is_xml:
        block_end = "-->"

    for ln in lines:
        n = len(ln)
        mask = [False] * n
        i = 0
        in_str: Optional[str] = None
        while i < n:
            ch = ln[i]
            nxt = ln[i + 1] if i + 1 < n else ""
            if in_block:
                if ln.startswith(block_end, i):
                    for k in range(len(block_end)):
                        if i + k < n:
                            mask[i + k] = True
                    i += len(block_end)
                    in_block = False
                else:
                    mask[i] = True
                    i += 1
                continue
            if in_str:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == in_str:
                    in_str = None
                i += 1
                continue
            if is_c or is_sql:
                if ch == "/" and nxt == "*":
                    in_block = True
                    block_end = "*/"
                    mask[i] = True
                    mask[i + 1] = True
                    i += 2
                    continue
                if is_c and ch == "/" and nxt == "/":
                    for k in range(i, n):
                        mask[k] = True
                    break
                if is_sql and ch == "-" and nxt == "-":
                    for k in range(i, n):
                        mask[k] = True
                    break
            elif is_xml:
                if ln.startswith("<!--", i):
                    in_block = True
                    block_end = "-->"
                    for k in range(4):
                        if i + k < n:
                            mask[i + k] = True
                    i += 4
                    continue
            elif is_hash:
                if ch == "#":
                    for k in range(i, n):
                        mask[k] = True
                    break
            if ch in ('"', "'", "`"):
                in_str = ch
            i += 1
        masks.append(mask)
    return masks


SYMBOL_PATTERNS: Dict[str, List[re.Pattern]] = {
    "kt": [
        re.compile(r"^\s*(?:(?:public|private|internal|protected|override|open|abstract|final|sealed|data|enum|value|inline|suspend|actual|expect|operator|infix|tailrec|companion)\s+)*(class|interface|object|fun|typealias)\s+([A-Za-z_][A-Za-z0-9_<>.]*)"),
    ],
    "java": [
        re.compile(r"^\s*(?:(?:public|private|protected|static|final|abstract|sealed|non-sealed|record)\s+)*(class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)"),
        re.compile(r"^\s*(?:(?:public|private|protected|static|final|synchronized|abstract|default|native)\s+)+[A-Za-z0-9_<>\[\]., ?]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\("),
    ],
    "swift": [
        re.compile(r"^\s*(?:(?:public|private|fileprivate|internal|open|final|indirect|nonisolated|override|static|class|mutating|nonmutating|convenience|required|async)\s+)*(class|struct|enum|actor|protocol|extension|func|init)\b(?:\s+([A-Za-z_][A-Za-z0-9_<>?]*))?"),
    ],
    "py": [
        re.compile(r"^([ \t]*)(?:async\s+)?(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ],
    "ts": [
        re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?(function|class|interface|type|enum)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
        re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>"),
        re.compile(r"^\s*(?:(?:public|private|protected|static|readonly|async|override)\s+)*([A-Za-z_$][A-Za-z0-9_$]*)\s*\([^)]*\)\s*(?::[^{]+)?\{"),
    ],
    "rs": [
        re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?(fn|struct|enum|trait|impl|mod|type)\s+([A-Za-z_][A-Za-z0-9_<>:]*)"),
    ],
    "go": [
        re.compile(r"^\s*(func)\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)"),
        re.compile(r"^\s*(type)\s+([A-Za-z_][A-Za-z0-9_]*)\s+(?:struct|interface)\b"),
    ],
    "md": [
        re.compile(r"^(#{1,4})\s+(.+?)\s*$"),
    ],
}

EXT_TO_SYM_LANG: Dict[str, str] = {
    ".kt": "kt", ".kts": "kt",
    ".java": "java",
    ".swift": "swift",
    ".py": "py", ".pyi": "py",
    ".ts": "ts", ".tsx": "ts", ".js": "ts", ".jsx": "ts", ".mts": "ts", ".mjs": "ts",
    ".rs": "rs",
    ".go": "go",
    ".md": "md", ".mdx": "md",
}


def detect_enclosing_symbol(lines: Sequence[str], line_no: int, suffix: str) -> Optional[str]:
    """Lightweight backward scan (up to 200 lines) for the enclosing declaration/heading."""
    lang = EXT_TO_SYM_LANG.get(suffix.lower())
    if not lang or line_no < 1 or line_no > len(lines):
        return None
    patterns = SYMBOL_PATTERNS[lang]
    idx = line_no - 1
    target_indent = len(lines[idx]) - len(lines[idx].lstrip(" \t"))
    stop = max(0, idx - 200)

    if lang == "py":
        pat = patterns[0]
        for i in range(idx, stop - 1, -1):
            ln = lines[i]
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            m = pat.match(ln)
            if m:
                indent = len(m.group(1).expandtabs(4))
                if i == idx or indent < target_indent:
                    return f"{m.group(2)} {m.group(3)}"
        return None

    if lang == "md":
        pat = patterns[0]
        for i in range(idx, stop - 1, -1):
            m = pat.match(lines[i])
            if m:
                heading = m.group(2).strip()
                return f"{m.group(1)} {heading[:50]}"
        return None

    for i in range(idx, stop - 1, -1):
        ln = lines[i]
        stripped = ln.strip()
        if not stripped or stripped.startswith(("//", "*", "/*", "@")):
            continue
        for pat in patterns:
            m = pat.match(ln)
            if m:
                groups = [g for g in m.groups() if g]
                if len(groups) >= 2:
                    return f"{groups[0]} {groups[1]}"
                if groups:
                    return f"{groups[0]}()"
    return None


# ---------------------------------------------------------------------------
# Ecosystem-Aware Package & Module Scoping (6 Ecosystems)
# ---------------------------------------------------------------------------

def _iter_walk_files(
    roots: Sequence[Path],
    ignore_dirs: Set[str],
    include_hidden: bool = False,
    max_depth: Optional[int] = None,
) -> Iterable[Path]:
    for root in roots:
        if root.is_file():
            yield root
            continue
        if not root.is_dir():
            continue
        base_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False):
            cur = Path(dirpath)
            depth = len(cur.parts) - base_depth
            if max_depth is not None and depth >= max_depth:
                dirnames[:] = []
            else:
                kept = []
                for d in dirnames:
                    if d in VCS_DIRS:
                        continue
                    if not include_hidden and d.startswith("."):
                        continue
                    if d in ignore_dirs:
                        continue
                    kept.append(d)
                dirnames[:] = kept
            for fn in filenames:
                if not include_hidden and fn.startswith("."):
                    continue
                yield cur / fn


def resolve_module_roots(
    roots: Sequence[Path],
    module_name: str,
    include_hidden: bool = False,
) -> List[Path]:
    """Resolve a module/target/package directory across Gradle, SwiftPM/Xcode, Python, TS/JS, Rust, Go."""
    mod_clean = module_name.strip()
    gradle_rel = mod_clean.lstrip(":").replace(":", os.sep)
    found: List[Path] = []
    seen: Set[Path] = set()

    def add(p: Path) -> None:
        rp = p.resolve()
        if rp.is_dir() and rp not in seen:
            seen.add(rp)
            found.append(rp)

    for root in roots:
        if not root.is_dir():
            continue
        # 1. Gradle / Android direct path (:feature:billing -> feature/billing)
        cand = root / gradle_rel
        if cand.is_dir():
            add(cand)
        # 2. SwiftPM Sources/<Module> & Tests/<Module>Tests
        for swift_sub in (root / "Sources" / mod_clean, root / "Tests" / mod_clean, root / "Tests" / f"{mod_clean}Tests"):
            if swift_sub.is_dir():
                add(swift_sub)
        # 3. Walk manifests & matching module dirs
        for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False):
            cur = Path(dirpath)
            dirnames[:] = [
                d for d in dirnames
                if d not in DEFAULT_IGNORE_DIRS and (include_hidden or not d.startswith("."))
            ]
            fset = set(filenames)
            # Gradle module directory matching name or path suffix
            if ("build.gradle" in fset or "build.gradle.kts" in fset):
                rel = str(cur.relative_to(root)) if cur != root else ""
                if cur.name == mod_clean or rel.replace(os.sep, "/") == gradle_rel.replace(os.sep, "/"):
                    add(cur)
            # npm / TypeScript workspace package.json
            if "package.json" in fset:
                try:
                    pkg_data = json.loads((cur / "package.json").read_text(encoding="utf-8", errors="ignore"))
                    pkg_name = str(pkg_data.get("name", ""))
                    if pkg_name == mod_clean or pkg_name.split("/")[-1] == mod_clean or cur.name == mod_clean:
                        if pkg_name == mod_clean or cur.name == mod_clean:
                            add(cur)
                except (OSError, ValueError):
                    pass
            # Rust Cargo.toml crate
            if "Cargo.toml" in fset:
                try:
                    txt = (cur / "Cargo.toml").read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r'(?ms)^\[package\].*?^\s*name\s*=\s*"([^"]+)"', txt)
                    if m and (m.group(1) == mod_clean or m.group(1).replace("-", "_") == mod_clean.replace("-", "_")):
                        add(cur)
                except OSError:
                    pass
            # Go go.mod
            if "go.mod" in fset:
                try:
                    txt = (cur / "go.mod").read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r"(?m)^\s*module\s+(\S+)", txt)
                    if m and (m.group(1) == mod_clean or m.group(1).endswith("/" + mod_clean)):
                        add(cur)
                except OSError:
                    pass
            # Python pyproject.toml / setup.py / package dir
            if "pyproject.toml" in fset:
                try:
                    txt = (cur / "pyproject.toml").read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r'(?m)^\s*name\s*=\s*["\']([^"\']+)["\']', txt)
                    if m and (m.group(1) == mod_clean or m.group(1).replace("-", "_") == mod_clean.replace("-", "_")):
                        add(cur)
                except OSError:
                    pass
            # SwiftPM Package.swift target directory
            if "Package.swift" in fset:
                for sub in (cur / "Sources" / mod_clean, cur / "Tests" / mod_clean):
                    if sub.is_dir():
                        add(sub)
            # Xcode / iOS or generic sub-module folder with .swift / __init__.py / .go
            if cur.name == mod_clean and (
                "__init__.py" in fset
                or any(fn.endswith((".swift", ".go", ".kt", ".java", ".rs")) for fn in fset)
            ):
                add(cur)
    return found


def resolve_package_files(
    roots: Sequence[Path],
    package_name: str,
    with_importers: bool = False,
    exact_package: bool = False,
    include_hidden: bool = False,
    no_ignore: bool = False,
) -> List[Path]:
    """Resolve files belonging to a package across Kotlin/Java/Android, Swift/iOS, Python, TS/JS, Rust, Go."""
    pkg = package_name.strip()
    pkg_slash = pkg.replace(".", "/")
    pkg_mod_escaped = re.escape(pkg)
    ignore_dirs = set(VCS_DIRS) if no_ignore else set(DEFAULT_IGNORE_DIRS)

    # Regexes for package declarations & importers
    if exact_package:
        kt_java_pkg = re.compile(rf"(?m)^\s*package\s+{pkg_mod_escaped}\s*;?\s*$")
        go_pkg = re.compile(rf"(?m)^\s*package\s+{pkg_mod_escaped}\s*$")
    else:
        kt_java_pkg = re.compile(rf"(?m)^\s*package\s+{pkg_mod_escaped}(?:\.[A-Za-z0-9_.*]+)?\s*;?\s*$")
        go_pkg = re.compile(rf"(?m)^\s*package\s+{pkg_mod_escaped}\s*$")

    imp_patterns = [
        # Kotlin / Java / Swift
        re.compile(rf"(?m)^\s*(?:@testable\s+)?import\s+(?:static\s+)?{pkg_mod_escaped}\b"),
        # Python
        re.compile(rf"(?m)^\s*(?:from\s+{pkg_mod_escaped}(?:\.\S+)?\s+import\b|import\s+{pkg_mod_escaped}\b)"),
        # TS / JS
        re.compile(rf"""(?:from\s+|require\s*\(\s*)['"]{pkg_mod_escaped}(?:/[^'"]*)?['"]"""),
        # Rust
        re.compile(rf"(?m)^\s*use\s+{re.escape(pkg.replace('-', '_'))}(?:::|;)"),
        # Go import string
        re.compile(rf'"(?:[^"]*/)?{pkg_mod_escaped}(?:/[^"]*)?"'),
    ]

    # First check module-level roots (for npm @scope/pkg, Cargo crate, SwiftPM target, Python pkg)
    mod_dirs = set(resolve_module_roots(roots, pkg, include_hidden=include_hidden))
    matched: List[Path] = []
    seen: Set[Path] = set()

    def add(p: Path) -> None:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            matched.append(rp)

    for fp in _iter_walk_files(roots, ignore_dirs=ignore_dirs, include_hidden=include_hidden):
        rp = fp.resolve()
        posix = rp.as_posix()
        ext = rp.suffix.lower()

        # 1. Inside a matched manifest/module directory
        if any(rp == md or md in rp.parents for md in mod_dirs):
            add(rp)
            continue

        # 2. Directory path matches dotted package (Kotlin/Java/Python/Go: .../com/example/billing/...)
        if f"/{pkg_slash}/" in posix or posix.endswith(f"/{pkg_slash}.py") or posix.endswith(f"/{pkg_slash}.rs"):
            add(rp)
            continue

        # 3. Swift/iOS directory matching package name (e.g. .../Sources/BillingKit/... or .../BillingKit/...)
        if ext in (".swift", ".m", ".mm", ".h") and f"/{pkg}/" in posix:
            add(rp)
            continue

        # 4. Inspect header of source files for package declarations (and importers if requested)
        if ext in (".kt", ".kts", ".java", ".go", ".py", ".swift", ".ts", ".tsx", ".js", ".jsx", ".rs"):
            try:
                with rp.open("rb") as fh:
                    head = fh.read(4096)
                if b"\x00" in head:
                    continue
                head_txt = head.decode("utf-8", errors="ignore")
            except OSError:
                continue

            if ext in (".kt", ".kts", ".java") and kt_java_pkg.search(head_txt):
                add(rp)
                continue
            if ext == ".go" and go_pkg.search(head_txt):
                add(rp)
                continue
            if with_importers and any(ip.search(head_txt) for ip in imp_patterns):
                add(rp)
                continue

    return matched


# ---------------------------------------------------------------------------
# Root Resolution & File Discovery (files subcommand + candidate gathering)
# ---------------------------------------------------------------------------

def resolve_search_roots(args: argparse.Namespace) -> Tuple[List[Path], bool, List[str]]:
    """Return (roots, force_abs, extra_excludes)."""
    extra_excludes: List[str] = []
    if getattr(args, "system", False):
        roots = [Path("/")]
        if not getattr(args, "all", False):
            extra_excludes.extend(sorted(SYSTEM_PRUNE_DIRS))
        return roots, True, extra_excludes
    if getattr(args, "home", False):
        home = Path.home()
        roots = [home]
        if not getattr(args, "all", False):
            for d in sorted(HOME_NOISY_DIRS):
                extra_excludes.append(d)
        return roots, True, extra_excludes
    in_paths = getattr(args, "in_paths", None) or []
    if not in_paths:
        return [Path.cwd()], bool(getattr(args, "abs", False)), extra_excludes
    roots = [Path(p).expanduser() for p in in_paths]
    cwd = Path.cwd().resolve()
    force_abs = bool(getattr(args, "abs", False)) or any(
        not str(r.resolve()).startswith(str(cwd)) for r in roots if r.exists()
    )
    return roots, force_abs, extra_excludes


def _matches_name_globs(path: Path, rel_str: str, patterns: Sequence[str], ignore_case: bool = False) -> bool:
    if not patterns:
        return True
    name = path.name
    for pat in patterns:
        p = pat
        target = rel_str if ("/" in p or os.sep in p) else name
        if ignore_case:
            if fnmatch.fnmatch(target.lower(), p.lower()) or fnmatch.fnmatch(name.lower(), p.lower()):
                return True
        else:
            if fnmatch.fnmatchcase(target, p) or fnmatch.fnmatchcase(name, p):
                return True
    return False


def _is_excluded(path: Path, rel_str: str, excludes: Sequence[str]) -> bool:
    if not excludes:
        return False
    posix_abs = path.as_posix()
    posix_rel = rel_str.replace(os.sep, "/")
    name = path.name
    for ex in excludes:
        ex_clean = ex.rstrip("/")
        if ex_clean.startswith("/"):
            if posix_abs == ex_clean or posix_abs.startswith(ex_clean + "/"):
                return True
        else:
            if (
                fnmatch.fnmatch(posix_rel, ex_clean)
                or fnmatch.fnmatch(posix_rel, f"*/{ex_clean}")
                or fnmatch.fnmatch(posix_rel, f"{ex_clean}/*")
                or fnmatch.fnmatch(posix_rel, f"*/{ex_clean}/*")
                or fnmatch.fnmatch(name, ex_clean)
            ):
                return True
    return False


def discover_files_spotlight(pattern: Optional[str], roots: Sequence[Path], exts: Set[str]) -> Optional[List[Path]]:
    """macOS Spotlight fast-path (mdfind) for whole-disk filename lookup."""
    if platform.system() != "Darwin" or not shutil.which("mdfind"):
        return None
    if not pattern:
        return None
    # Strip leading/trailing globs for mdfind -name
    core = pattern.strip("*")
    if not core or any(ch in core for ch in "*?[]"):
        return None
    cmd = ["mdfind"]
    if len(roots) == 1 and str(roots[0]) != "/":
        cmd.extend(["-onlyin", str(roots[0].resolve())])
    cmd.extend(["-name", core])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if p.returncode != 0:
            return None
        out: List[Path] = []
        for line in p.stdout.splitlines():
            if not line:
                continue
            fp = Path(line)
            if exts and fp.suffix.lower() not in exts:
                continue
            if len(roots) > 1:
                resolved_roots = [r.resolve() for r in roots]
                if not any(fp == rr or rr in fp.parents for rr in resolved_roots):
                    continue
            out.append(fp)
        return out
    except (OSError, subprocess.SubprocessError):
        return None


def discover_files(
    roots: Sequence[Path],
    name_globs: Sequence[str] = (),
    excludes: Sequence[str] = (),
    exts: Set[str] = frozenset(),
    hidden: bool = False,
    no_ignore: bool = False,
    max_depth: Optional[int] = None,
    min_size: Optional[int] = None,
    max_size: Optional[int] = None,
    modified_secs: Optional[float] = None,
    dirs_only: bool = False,
    include_dirs: bool = False,
    pattern_regex: Optional[re.Pattern] = None,
    ignore_case_name: bool = True,
    use_rg: bool = True,
    use_fd: bool = True,
    spotlight: bool = False,
    spotlight_pattern: Optional[str] = None,
    max_results: int = 0,
    sort_by: str = "path",
    reverse: bool = False,
) -> Tuple[List[Dict[str, Any]], int, str]:
    """Discover files/dirs returning (entries, skipped_perm_errors, engine_used)."""
    now = time.time()
    skipped_errors = 0
    raw_paths: List[Path] = []
    engine = "python"

    # Optional macOS Spotlight fast path
    if spotlight and not dirs_only:
        sp = discover_files_spotlight(spotlight_pattern, roots, set(exts))
        if sp is not None:
            raw_paths = sp
            engine = "spotlight"

    # Optional fd fast path (supports files, dirs_only, include_dirs, hidden, no_ignore, max_depth)
    fd_bin = which_fd(no_fd=not use_fd) if use_rg else None
    existing_roots = [r for r in roots if r.exists()]
    can_use_fd = (
        engine == "python"
        and fd_bin is not None
        and bool(existing_roots)
        and all(r.is_dir() for r in existing_roots)
        and not any(str(r) == "/" for r in existing_roots)
    )
    if can_use_fd and fd_bin is not None:
        fd_cmd: List[str] = [fd_bin, "--color", "never"]
        if hidden:
            fd_cmd.append("--hidden")
        if no_ignore:
            fd_cmd.append("--no-ignore")
        if max_depth is not None:
            fd_cmd.extend(["--max-depth", str(max_depth)])
        if dirs_only:
            fd_cmd.extend(["--type", "d"])
        elif include_dirs:
            fd_cmd.extend(["--type", "f", "--type", "d"])
        else:
            fd_cmd.extend(["--type", "f"])
        for vcs in VCS_DIRS:
            fd_cmd.extend(["--exclude", vcs])
        for ex in excludes:
            if not ex.startswith("/"):
                fd_cmd.extend(["--exclude", ex])
        if exts and not dirs_only and not include_dirs:
            for ext in sorted(exts):
                clean_ext = ext.lstrip(".")
                if clean_ext:
                    fd_cmd.extend(["-e", clean_ext])
        fd_cmd.append(".")
        fd_cmd.extend(str(r) for r in existing_roots)
        try:
            p = subprocess.run(fd_cmd, capture_output=True, text=True, timeout=60)
            if p.returncode in (0, 1):
                engine = "fd"
                for line in p.stdout.splitlines():
                    if line:
                        raw_paths.append(Path(line))
                if p.stderr:
                    skipped_errors += sum(
                        1 for ln in p.stderr.splitlines() if "Permission denied" in ln or "os error 13" in ln
                    )
        except (OSError, subprocess.SubprocessError):
            raw_paths = []
            engine = "python"

    rg_bin = which_rg(no_rg=not use_rg)
    can_use_rg = (
        engine == "python"
        and rg_bin is not None
        and not dirs_only
        and not include_dirs
        and not any(str(r) == "/" for r in roots)
    )

    if can_use_rg and rg_bin is not None:
        cmd: List[str] = [rg_bin, "--files", "--color", "never"]
        if hidden:
            cmd.append("--hidden")
        if no_ignore:
            cmd.append("--no-ignore")
        if max_depth is not None:
            cmd.extend(["--max-depth", str(max_depth)])
        # Always exclude VCS internals
        for vcs in VCS_DIRS:
            cmd.extend(["-g", f"!{vcs}/**", "-g", f"!{vcs}"])
        for ex in excludes:
            if not ex.startswith("/"):
                cmd.extend(["-g", f"!{ex}", "-g", f"!{ex}/**"])
        if exts:
            for ext in sorted(exts):
                cmd.extend(["-g", f"*{ext}"])
        if name_globs and pattern_regex is None:
            flag = "--iglob" if ignore_case_name else "-g"
            for ng in name_globs:
                cmd.extend([flag, ng])
        existing_roots = [str(r) for r in roots if r.exists()]
        if not existing_roots:
            return [], 0, "rg"
        cmd.append("--")
        cmd.extend(existing_roots)
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if p.returncode in (0, 1):
                engine = "rg"
                for line in p.stdout.splitlines():
                    if line:
                        raw_paths.append(Path(line))
                if p.stderr:
                    skipped_errors += sum(
                        1 for ln in p.stderr.splitlines() if "Permission denied" in ln or "os error 13" in ln
                    )
        except (OSError, subprocess.SubprocessError):
            raw_paths = []
            engine = "python"

    if engine == "python":
        ignore_dirs = set(VCS_DIRS) if no_ignore else set(DEFAULT_IGNORE_DIRS)
        for root in roots:
            if not root.exists():
                continue
            if root.is_file():
                if not dirs_only:
                    raw_paths.append(root)
                continue
            base_depth = len(root.resolve().parts)

            def _onerror(_err: OSError) -> None:
                nonlocal skipped_errors
                skipped_errors += 1

            for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False, onerror=_onerror):
                cur = Path(dirpath)
                depth = len(cur.parts) - base_depth
                rel_dir = ""
                try:
                    rel_dir = str(cur.relative_to(root))
                except ValueError:
                    rel_dir = str(cur)
                if rel_dir == ".":
                    rel_dir = ""

                kept_dirs: List[str] = []
                for d in dirnames:
                    child = cur / d
                    child_rel = f"{rel_dir}/{d}" if rel_dir else d
                    if d in VCS_DIRS:
                        continue
                    if not hidden and d.startswith("."):
                        continue
                    if not no_ignore and d in ignore_dirs:
                        continue
                    if _is_excluded(child, child_rel, excludes):
                        continue
                    if max_depth is None or depth < max_depth:
                        kept_dirs.append(d)
                    if dirs_only or include_dirs:
                        raw_paths.append(child)
                dirnames[:] = kept_dirs

                if not dirs_only:
                    for fn in filenames:
                        if not hidden and fn.startswith("."):
                            continue
                        child = cur / fn
                        child_rel = f"{rel_dir}/{fn}" if rel_dir else fn
                        if _is_excluded(child, child_rel, excludes):
                            continue
                        raw_paths.append(child)

    # Post-filter metadata, pattern_regex, excludes, deduplicate
    entries: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    cwd = Path.cwd().resolve()
    for fp in raw_paths:
        key = str(fp)
        if key in seen:
            continue
        seen.add(key)

        try:
            st_res = fp.lstat()
        except OSError:
            skipped_errors += 1
            continue

        is_dir = stat.S_ISDIR(st_res.st_mode)
        if dirs_only and not is_dir:
            continue
        if not dirs_only and not include_dirs and is_dir:
            continue

        if not is_dir and exts and fp.suffix.lower() not in exts:
            continue

        rel_str = display_path(fp, cwd, force_abs=False)
        if _is_excluded(fp, rel_str, excludes):
            continue

        if pattern_regex is not None:
            if not (pattern_regex.search(fp.name) or pattern_regex.search(rel_str)):
                continue
        elif name_globs:
            if not _matches_name_globs(fp, rel_str, name_globs, ignore_case=ignore_case_name):
                continue

        size = 0 if is_dir else st_res.st_size
        mtime = st_res.st_mtime
        if not is_dir:
            if min_size is not None and size < min_size:
                continue
            if max_size is not None and size > max_size:
                continue
        if modified_secs is not None and (now - mtime) > modified_secs:
            continue

        entries.append({
            "path": fp,
            "is_dir": is_dir,
            "size": size,
            "mtime": mtime,
        })

    if sort_by == "modified":
        entries.sort(key=lambda e: e["mtime"], reverse=not reverse)
    elif sort_by == "size":
        entries.sort(key=lambda e: e["size"], reverse=not reverse)
    else:
        entries.sort(key=lambda e: str(e["path"]), reverse=reverse)

    if max_results > 0:
        entries = entries[:max_results]

    return entries, skipped_errors, engine


# ---------------------------------------------------------------------------
# Content Search Engine (rg --json primary + Python stdlib fallback)
# ---------------------------------------------------------------------------

def compile_search_regex(
    query: str,
    regex: bool = False,
    word: bool = False,
    ignore_case: bool = False,
    smart_case: bool = False,
) -> re.Pattern:
    effective_ic = ignore_case or (smart_case and query == query.lower())
    flags = re.IGNORECASE if effective_ic else 0
    body = query if regex else re.escape(query)
    if word:
        body = rf"(?<![A-Za-z0-9_])(?:{body})(?![A-Za-z0-9_])"
    try:
        return re.compile(body, flags)
    except re.error as exc:
        raise ValueError(f"Invalid regex pattern {query!r}: {exc}") from exc


def _rg_candidate_files(
    query: str,
    roots: Sequence[Path],
    regex: bool,
    word: bool,
    ignore_case: bool,
    smart_case: bool,
    name_globs: Sequence[str],
    excludes: Sequence[str],
    exts: Set[str],
    hidden: bool,
    no_ignore: bool,
    max_depth: Optional[int],
    rg_bin: str,
) -> Tuple[Optional[List[Path]], int]:
    """Use `rg --files-with-matches` as a blazing fast candidate filter."""
    cmd: List[str] = [rg_bin, "--files-with-matches", "--color", "never"]
    if not regex:
        cmd.append("-F")
    if word:
        cmd.append("-w")
    if ignore_case:
        cmd.append("-i")
    elif smart_case:
        cmd.append("-S")
    if hidden:
        cmd.append("--hidden")
    if no_ignore:
        cmd.append("--no-ignore")
    if max_depth is not None:
        cmd.extend(["--max-depth", str(max_depth)])
    for vcs in VCS_DIRS:
        cmd.extend(["-g", f"!{vcs}/**", "-g", f"!{vcs}"])
    for ex in excludes:
        if not ex.startswith("/"):
            cmd.extend(["-g", f"!{ex}", "-g", f"!{ex}/**"])
    if exts:
        for ext in sorted(exts):
            cmd.extend(["-g", f"*{ext}"])
    for ng in name_globs:
        cmd.extend(["-g", ng])
    existing_roots = [str(r) for r in roots if r.exists()]
    if not existing_roots:
        return [], 0
    cmd.extend(["-e", query, "--"])
    cmd.extend(existing_roots)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        skipped = sum(
            1 for ln in p.stderr.splitlines() if "Permission denied" in ln or "os error 13" in ln
        ) if p.stderr else 0
        if p.returncode in (0, 1):
            return [Path(ln) for ln in p.stdout.splitlines() if ln], skipped
        return None, skipped
    except (OSError, subprocess.SubprocessError):
        return None, 0


def search_content(
    query: str,
    roots: Sequence[Path],
    explicit_files: Optional[Sequence[Path]] = None,
    regex: bool = False,
    word: bool = False,
    ignore_case: bool = False,
    smart_case: bool = False,
    before: int = 0,
    after: int = 0,
    name_globs: Sequence[str] = (),
    excludes: Sequence[str] = (),
    exts: Set[str] = frozenset(),
    hidden: bool = False,
    no_ignore: bool = False,
    max_depth: Optional[int] = None,
    max_size: Optional[int] = None,
    modified_secs: Optional[float] = None,
    line_range: Optional[Tuple[int, int]] = None,
    skip_comments: bool = False,
    detect_symbols: bool = True,
    max_results: int = 200,
    max_per_file: int = 0,
    max_line_len: int = 300,
    use_rg: bool = True,
) -> Dict[str, Any]:
    """Search content across roots/explicit_files. Returns structured result dictionary."""
    pat = compile_search_regex(query, regex=regex, word=word, ignore_case=ignore_case, smart_case=smart_case)
    rg_bin = which_rg(no_rg=not use_rg)
    skipped_errors = 0
    engine = "python"
    candidates: List[Path] = []

    if explicit_files is not None:
        candidates = list(explicit_files)
        engine = "scoped-python"
    elif rg_bin is not None and not any(str(r) == "/" for r in roots):
        rg_cands, skipped_errors = _rg_candidate_files(
            query=query, roots=roots, regex=regex, word=word,
            ignore_case=ignore_case, smart_case=smart_case,
            name_globs=name_globs, excludes=excludes, exts=exts,
            hidden=hidden, no_ignore=no_ignore, max_depth=max_depth,
            rg_bin=rg_bin,
        )
        if rg_cands is not None:
            candidates = rg_cands
            engine = "rg"
        else:
            entries, skipped_errors, _ = discover_files(
                roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
                hidden=hidden, no_ignore=no_ignore, max_depth=max_depth,
                use_rg=False,
            )
            candidates = [e["path"] for e in entries]
            engine = "python"
    else:
        entries, skipped_errors, _ = discover_files(
            roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
            hidden=hidden, no_ignore=no_ignore, max_depth=max_depth,
            use_rg=False,
        )
        candidates = [e["path"] for e in entries]
        engine = "python"

    now = time.time()
    cwd = Path.cwd().resolve()
    matches: List[Dict[str, Any]] = []
    file_counts: Dict[str, int] = {}
    total_matches = 0
    truncated = False

    # Sort deterministically
    candidates = sorted({c.resolve() if c.exists() else c for c in candidates}, key=str)

    for fp in candidates:
        if not fp.is_file():
            continue
        if exts and fp.suffix.lower() not in exts:
            continue
        rel_str = display_path(fp, cwd, force_abs=False)
        if name_globs and not _matches_name_globs(fp, rel_str, name_globs, ignore_case=False):
            continue
        if _is_excluded(fp, rel_str, excludes):
            continue
        try:
            st_res = fp.stat()
        except OSError:
            skipped_errors += 1
            continue
        if max_size is not None and st_res.st_size > max_size:
            continue
        if modified_secs is not None and (now - st_res.st_mtime) > modified_secs:
            continue

        read_res = read_text_strict(fp)
        if read_res is None:
            continue
        text_lf, _, _ = read_res
        lines = text_lf.split("\n")
        comment_mask = compute_comment_mask(lines, fp.suffix) if skip_comments else None

        start_l = line_range[0] if line_range else 1
        end_l = min(line_range[1], len(lines)) if line_range else len(lines)
        per_file_kept = 0
        per_file_total = 0

        for ln_no in range(start_l, end_l + 1):
            line = lines[ln_no - 1]
            spans: List[Tuple[int, int]] = []
            for m in pat.finditer(line):
                s, e = m.start(), m.end()
                if comment_mask is not None and s < len(comment_mask[ln_no - 1]) and comment_mask[ln_no - 1][s]:
                    continue
                spans.append((s, e))
            if not spans:
                continue

            per_file_total += len(spans)
            total_matches += len(spans)
            if max_per_file > 0 and per_file_kept >= max_per_file:
                truncated = True
                continue
            if max_results > 0 and len(matches) >= max_results:
                truncated = True
                continue

            per_file_kept += 1
            col = spans[0][0] + 1
            sym = detect_enclosing_symbol(lines, ln_no, fp.suffix) if detect_symbols else None

            ctx_before = [
                {"line": i, "text": _clip_line(lines[i - 1], max_line_len)}
                for i in range(max(1, ln_no - before), ln_no)
            ] if before > 0 else []
            ctx_after = [
                {"line": i, "text": _clip_line(lines[i - 1], max_line_len)}
                for i in range(ln_no + 1, min(len(lines), ln_no + after) + 1)
            ] if after > 0 else []

            matches.append({
                "path": fp,
                "line": ln_no,
                "col": col,
                "spans": spans,
                "text": _clip_line(line, max_line_len),
                "symbol": sym,
                "before": ctx_before,
                "after": ctx_after,
            })

        if per_file_total > 0:
            file_counts[str(fp)] = per_file_total

    return {
        "engine": engine,
        "matches": matches,
        "file_counts": file_counts,
        "total_matches": total_matches,
        "total_files": len(file_counts),
        "truncated": truncated,
        "skipped_errors": skipped_errors,
    }


def _clip_line(line: str, max_len: int) -> str:
    if max_len <= 0 or len(line) <= max_len:
        return line
    return line[: max_len - 1] + "…"


# ---------------------------------------------------------------------------
# Optional ast-grep Structural Search & Read-Only Rewrite Engine
# ---------------------------------------------------------------------------

def _run_ast_grep_json(
    ast_bin: str,
    pattern: str,
    targets: Sequence[Path],
    rewrite: Optional[str] = None,
    lang: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Run ast-grep in pure read-only --json=stream mode across chunked targets."""
    if not targets:
        return []
    matches: List[Dict[str, Any]] = []
    chunk_size = 200
    for idx in range(0, len(targets), chunk_size):
        chunk = [str(t) for t in targets[idx : idx + chunk_size]]
        cmd: List[str] = [ast_bin, "run", "--pattern", pattern, "--json=stream"]
        if rewrite is not None:
            cmd.extend(["--rewrite", rewrite])
        if lang:
            cmd.extend(["--lang", lang])
        cmd.append("--")
        cmd.extend(chunk)
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if p.returncode not in (0, 1):
            err = (p.stderr or p.stdout or "").strip()
            raise ValueError(f"ast-grep failed (exit {p.returncode}): {err[:300]}")
        for line in p.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and obj.get("file"):
                matches.append(obj)
    return matches


def _resolve_ast_targets(
    roots: Sequence[Path],
    explicit_files: Optional[Sequence[Path]],
    name_globs: Sequence[str],
    excludes: Sequence[str],
    exts: Set[str],
    hidden: bool,
    no_ignore: bool,
    max_depth: Optional[int],
    max_size: Optional[int],
    modified_secs: Optional[float],
    use_rg: bool,
    use_fd: bool,
) -> List[Path]:
    if explicit_files is not None:
        cwd = Path.cwd().resolve()
        out: List[Path] = []
        for fp in explicit_files:
            if not fp.is_file() or fp.is_symlink():
                continue
            if exts and fp.suffix.lower() not in exts:
                continue
            rel = display_path(fp, cwd, force_abs=False)
            if name_globs and not _matches_name_globs(fp, rel, name_globs, ignore_case=False):
                continue
            if _is_excluded(fp, rel, excludes):
                continue
            out.append(fp.resolve())
        return sorted(set(out), key=str)

    entries, _, _ = discover_files(
        roots=roots,
        name_globs=name_globs,
        excludes=excludes,
        exts=exts,
        hidden=hidden,
        no_ignore=no_ignore,
        max_depth=max_depth,
        max_size=max_size,
        modified_secs=modified_secs,
        use_rg=use_rg,
        use_fd=use_fd,
    )
    return [e["path"].resolve() for e in entries if not e["is_dir"] and not e["path"].is_symlink()]


def search_content_ast(
    ast_bin: str,
    query: str,
    roots: Sequence[Path],
    explicit_files: Optional[Sequence[Path]] = None,
    lang: Optional[str] = None,
    before: int = 0,
    after: int = 0,
    name_globs: Sequence[str] = (),
    excludes: Sequence[str] = (),
    exts: Set[str] = frozenset(),
    hidden: bool = False,
    no_ignore: bool = False,
    max_depth: Optional[int] = None,
    max_size: Optional[int] = None,
    modified_secs: Optional[float] = None,
    line_range: Optional[Tuple[int, int]] = None,
    detect_symbols: bool = True,
    max_results: int = 200,
    max_per_file: int = 0,
    max_line_len: int = 300,
    use_rg: bool = True,
    use_fd: bool = True,
) -> Dict[str, Any]:
    targets = _resolve_ast_targets(
        roots=roots,
        explicit_files=explicit_files,
        name_globs=name_globs,
        excludes=excludes,
        exts=exts,
        hidden=hidden,
        no_ignore=no_ignore,
        max_depth=max_depth,
        max_size=max_size,
        modified_secs=modified_secs,
        use_rg=use_rg,
        use_fd=use_fd,
    )
    raw_matches = _run_ast_grep_json(ast_bin, pattern=query, targets=targets, rewrite=None, lang=lang)

    matches: List[Dict[str, Any]] = []
    file_counts: Dict[str, int] = {}
    file_lines_cache: Dict[Path, List[str]] = {}
    total_matches = 0
    truncated = False

    for obj in raw_matches:
        fp = Path(obj["file"]).resolve()
        rng = obj.get("range") or {}
        st_pos = rng.get("start") or {}
        en_pos = rng.get("end") or {}
        line_no = int(st_pos.get("line", 0)) + 1
        col_no = int(st_pos.get("column", 0)) + 1
        if line_range and not (line_range[0] <= line_no <= line_range[1]):
            continue

        if fp not in file_lines_cache:
            read_res = read_text_strict(fp)
            file_lines_cache[fp] = read_res[0].splitlines() if read_res is not None else []
        flines = file_lines_cache[fp]
        raw_line = flines[line_no - 1] if 1 <= line_no <= len(flines) else str(obj.get("lines") or obj.get("text") or "").splitlines()[0]

        end_line_no = int(en_pos.get("line", line_no - 1)) + 1
        end_col = int(en_pos.get("column", col_no)) if end_line_no == line_no else len(raw_line)
        s_idx = max(0, min(len(raw_line), col_no - 1))
        e_idx = max(s_idx + 1, min(len(raw_line), end_col)) if raw_line else s_idx

        fp_key = str(fp)
        file_counts[fp_key] = file_counts.get(fp_key, 0) + 1
        total_matches += 1

        if max_per_file > 0 and file_counts[fp_key] > max_per_file:
            truncated = True
            continue
        if max_results > 0 and len(matches) >= max_results:
            truncated = True
            continue

        b_ctx: List[Dict[str, Any]] = []
        if before > 0 and flines:
            for ln in range(max(1, line_no - before), line_no):
                b_ctx.append({"line": ln, "text": _clip_line(flines[ln - 1], max_line_len)})
        a_ctx: List[Dict[str, Any]] = []
        if after > 0 and flines:
            for ln in range(line_no + 1, min(len(flines), line_no + after) + 1):
                a_ctx.append({"line": ln, "text": _clip_line(flines[ln - 1], max_line_len)})

        sym = detect_enclosing_symbol(flines, line_no, fp.suffix) if (detect_symbols and flines) else None
        matches.append({
            "path": fp,
            "line": line_no,
            "col": col_no,
            "symbol": sym,
            "text": _clip_line(raw_line, max_line_len),
            "spans": [(s_idx, e_idx)] if e_idx > s_idx else [],
            "before": b_ctx,
            "after": a_ctx,
        })

    return {
        "engine": "ast-grep",
        "matches": matches,
        "file_counts": file_counts,
        "total_matches": total_matches,
        "total_files": len(file_counts),
        "truncated": truncated,
        "skipped_errors": 0,
    }


def plan_ast_content_changes(
    ast_bin: str,
    old_pattern: str,
    new_rewrite: str,
    targets: Sequence[Path],
    lang: Optional[str],
    line_range: Optional[Tuple[int, int]],
    cwd: Path,
    force_abs: bool,
) -> Tuple[List[Dict[str, Any]], int, int]:
    """Plan atomic AST rewrites purely in-memory using ast-grep --json=stream byte offsets."""
    raw_matches = _run_ast_grep_json(
        ast_bin,
        pattern=old_pattern,
        targets=targets,
        rewrite=new_rewrite,
        lang=lang,
    )
    by_file: Dict[Path, List[Dict[str, Any]]] = {}
    for obj in raw_matches:
        fp = Path(obj["file"]).resolve()
        by_file.setdefault(fp, []).append(obj)

    file_plans: List[Dict[str, Any]] = []
    total_hits = 0
    skipped_nonutf8 = 0

    for fp in sorted(by_file.keys(), key=str):
        if fp.is_symlink() or not fp.is_file():
            continue
        if check_write_path_safety(fp, allow_broad=True) is not None:
            continue
        read_res = read_text_strict(fp)
        if read_res is None:
            skipped_nonutf8 += 1
            continue
        text_lf, newline, has_bom = read_res
        before_bytes = fp.read_bytes()

        # Collect valid non-overlapping byte edits
        raw_edits: List[Tuple[int, int, bytes, int]] = []
        for obj in by_file[fp]:
            rng = obj.get("range") or {}
            st_pos = rng.get("start") or {}
            line_no = int(st_pos.get("line", 0)) + 1
            if line_range and not (line_range[0] <= line_no <= line_range[1]):
                continue
            bo = rng.get("byteOffset") or {}
            b_start = bo.get("start")
            b_end = bo.get("end")
            repl_str = obj.get("replacement")
            if not isinstance(b_start, int) or not isinstance(b_end, int) or repl_str is None:
                continue
            if b_start < 0 or b_end > len(before_bytes) or b_start > b_end:
                continue
            repl_norm = str(repl_str)
            if newline == "\r\n" and "\n" in repl_norm and "\r\n" not in repl_norm:
                repl_norm = repl_norm.replace("\n", "\r\n")
            raw_edits.append((b_start, b_end, repl_norm.encode("utf-8"), line_no))

        if not raw_edits:
            continue

        # Select maximal non-overlapping byte spans
        raw_edits.sort(key=lambda e: (e[0], -(e[1] - e[0])))
        chosen: List[Tuple[int, int, bytes, int]] = []
        last_end = -1
        for ed in raw_edits:
            if ed[0] >= last_end:
                chosen.append(ed)
                last_end = ed[1]

        buf = bytearray(before_bytes)
        changed_lines: Set[int] = set()
        for b_start, b_end, repl_bytes, line_no in reversed(chosen):
            buf[b_start:b_end] = repl_bytes
            changed_lines.add(line_no)
        after_bytes = bytes(buf)
        if after_bytes == before_bytes:
            continue

        after_raw = after_bytes[3:] if has_bom and after_bytes.startswith(b"\xef\xbb\xbf") else after_bytes
        after_text_lf = after_raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        mode = stat.S_IMODE(fp.stat().st_mode)
        hits = len(chosen)
        total_hits += hits
        file_plans.append({
            "path": fp,
            "display": display_path(fp, cwd, force_abs=force_abs),
            "hits": hits,
            "comment_hits": 0,
            "before_text": text_lf,
            "after_text": after_text_lf,
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "before_sha256": sha256_bytes(before_bytes),
            "after_sha256": sha256_bytes(after_bytes),
            "mode": mode,
            "changed_lines": sorted(changed_lines),
        })

    return file_plans, total_hits, skipped_nonutf8


# ---------------------------------------------------------------------------
# Replace / Rename Planning, Execution, Interactive Hunks & Atomic Undo
# ---------------------------------------------------------------------------

def load_map_pairs(map_args: Sequence[str], map_file: Optional[str]) -> Dict[str, str]:
    pairs: Dict[str, str] = {}
    if map_file:
        p = Path(map_file).expanduser()
        if not p.is_file():
            raise ValueError(f"--map-file not found: {p}")
        raw = p.read_text(encoding="utf-8")
        if p.suffix.lower() == ".json":
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("--map-file JSON must be an object {\"old\": \"new\", ...}")
            for k, v in data.items():
                if not k:
                    raise ValueError("Empty key in --map-file")
                pairs[str(k)] = str(v)
        else:
            for ln in raw.splitlines():
                ln = ln.strip()
                if not ln or ln.startswith("#"):
                    continue
                if "\t" in ln:
                    k, v = ln.split("\t", 1)
                elif "=" in ln:
                    k, v = ln.split("=", 1)
                else:
                    raise ValueError(f"Invalid --map-file line (expected OLD=NEW or OLD<TAB>NEW): {ln!r}")
                if not k:
                    raise ValueError(f"Empty key in --map-file line: {ln!r}")
                pairs[k] = v
    for item in map_args:
        if "=" not in item:
            raise ValueError(f"Invalid --map entry {item!r} (expected OLD=NEW)")
        k, v = item.split("=", 1)
        if not k:
            raise ValueError(f"Empty source key in --map {item!r}")
        pairs[k] = v
    return pairs


def make_replacer(
    old: Optional[str],
    new: Optional[str],
    regex: bool,
    word: bool,
    ignore_case: bool,
    preserve_case: bool,
    map_pairs: Dict[str, str],
) -> Tuple[re.Pattern, Any, Dict[str, str]]:
    """Build (compiled_regex, replace_callback, effective_pairs_dict)."""
    if map_pairs:
        if regex:
            raise ValueError("--regex cannot be combined with --map / --map-file")
        expanded: Dict[str, str] = {}
        for k, v in map_pairs.items():
            if preserve_case:
                expanded.update(build_preserve_case_map(k, v))
            else:
                expanded[k] = v
        pat, lookup = compile_multi_pair_regex(expanded, word=word, ignore_case=ignore_case)
        def _cb(m: re.Match) -> str:
            txt = m.group(0)
            return lookup[txt.lower()] if ignore_case else lookup[txt]
        return pat, _cb, expanded

    if old is None or new is None:
        raise ValueError("Provide OLD and NEW arguments, or use --map / --map-file")
    if old == "":
        raise ValueError("OLD pattern cannot be empty")

    if preserve_case:
        if regex:
            raise ValueError("--preserve-case cannot be combined with --regex")
        pairs = build_preserve_case_map(old, new)
        pat, lookup = compile_multi_pair_regex(pairs, word=word, ignore_case=ignore_case)
        def _cb(m: re.Match) -> str:
            txt = m.group(0)
            return lookup[txt.lower()] if ignore_case else lookup[txt]
        return pat, _cb, pairs

    pat = compile_search_regex(old, regex=regex, word=word, ignore_case=ignore_case, smart_case=False)
    if regex:
        def _cb(m: re.Match) -> str:
            return m.expand(new)
    else:
        def _cb(_m: re.Match) -> str:
            return new
    return pat, _cb, {old: new}


def transform_file_text(
    text_lf: str,
    suffix: str,
    pat: re.Pattern,
    repl_fn: Any,
    line_range: Optional[Tuple[int, int]],
    skip_comments: bool,
) -> Tuple[str, int, int, List[Tuple[int, str, str]]]:
    """Apply replacement line-by-line. Returns (new_text, total_hits, comment_hits, changed_lines)."""
    lines = text_lf.split("\n")
    mask = compute_comment_mask(lines, suffix)
    start_l = line_range[0] if line_range else 1
    end_l = min(line_range[1], len(lines)) if line_range else len(lines)

    out_lines = list(lines)
    total_hits = 0
    comment_hits = 0
    changed_lines: List[Tuple[int, str, str]] = []

    for ln_no in range(start_l, end_l + 1):
        orig = lines[ln_no - 1]
        ln_mask = mask[ln_no - 1]
        pieces: List[str] = []
        last = 0
        line_changed = False

        for m in pat.finditer(orig):
            s, e = m.start(), m.end()
            in_comment = s < len(ln_mask) and ln_mask[s]
            if in_comment:
                if skip_comments:
                    continue
                comment_hits += 1
            rep = repl_fn(m)
            if rep != orig[s:e]:
                line_changed = True
                total_hits += 1
            pieces.append(orig[last:s])
            pieces.append(rep)
            last = e

        if line_changed:
            pieces.append(orig[last:])
            updated = "".join(pieces)
            out_lines[ln_no - 1] = updated
            changed_lines.append((ln_no, orig, updated))

    return "\n".join(out_lines), total_hits, comment_hits, changed_lines


def plan_path_renames(
    roots: Sequence[Path],
    pat: re.Pattern,
    repl_fn: Any,
    name_globs: Sequence[str],
    excludes: Sequence[str],
    exts: Set[str],
    hidden: bool,
    no_ignore: bool,
    max_depth: Optional[int],
    include_dirs: bool,
    explicit_files: Optional[Sequence[Path]] = None,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Plan filename (and optional dir) renames deepest-first with collision checks."""
    candidates: List[Path] = []
    if explicit_files is not None:
        candidates = list(explicit_files)
    else:
        entries, _, _ = discover_files(
            roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
            hidden=hidden, no_ignore=no_ignore, max_depth=max_depth,
            include_dirs=include_dirs, use_rg=not include_dirs,
        )
        candidates = [e["path"] for e in entries]

    # Deepest paths first so renaming files inside a renamed dir happens before renaming the dir
    candidates = sorted({c.resolve() for c in candidates if c.exists()}, key=lambda p: len(p.parts), reverse=True)
    root_set = {r.resolve() for r in roots if r.exists()}

    renames: List[Dict[str, Any]] = []
    collisions: List[str] = []
    planned_targets: Set[Path] = set()

    for p in candidates:
        if p in root_set and p.is_dir():
            continue  # never rename the user's explicit root folder itself
        if p.is_symlink():
            continue
        if p.is_dir() and not include_dirs:
            continue
        new_name = pat.sub(repl_fn, p.name)
        if new_name == p.name or not new_name or os.sep in new_name or "/" in new_name:
            continue
        dst = p.parent / new_name
        # Case-insensitive FS check (macOS APFS default): allow pure case-change of same file
        same_inode = False
        if dst.exists():
            try:
                same_inode = os.path.samefile(p, dst)
            except OSError:
                same_inode = False
        if (dst.exists() and not same_inode) or dst in planned_targets:
            collisions.append(f"Collision: {p} -> {dst} (destination already exists)")
            continue
        planned_targets.add(dst)
        renames.append({
            "src": p,
            "dst": dst,
            "is_dir": p.is_dir(),
            "same_inode_case_change": same_inode,
        })

    return renames, collisions


def save_undo_transaction(
    command_summary: str,
    roots: Sequence[Path],
    file_records: Sequence[Dict[str, Any]],
    path_renames: Sequence[Dict[str, Any]],
) -> str:
    """Persist gzipped original snapshots + SHA-256 manifest outside any Git repo."""
    state = get_state_dir()
    undo_root = state / "undo"
    old_umask = os.umask(0o077)
    try:
        tx_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f") + "-" + secrets.token_hex(2)
        tx_dir = undo_root / tx_id
        blobs_dir = tx_dir / "blobs"
        blobs_dir.mkdir(parents=True, exist_ok=True)

        manifest_files = []
        for rec in file_records:
            blob_hash = rec["before_sha256"]
            blob_path = blobs_dir / f"{blob_hash}.gz"
            if not blob_path.exists():
                atomic_write_bytes(blob_path, gzip.compress(rec["before_bytes"], compresslevel=6), mode=0o600)
            manifest_files.append({
                "path": str(rec["path"]),
                "before_sha256": blob_hash,
                "after_sha256": rec["after_sha256"],
                "mode": rec["mode"],
                "hits": rec["hits"],
            })

        manifest_renames = [
            {
                "src": str(r["src"]),
                "dst": str(r["dst"]),
                "is_dir": bool(r["is_dir"]),
            }
            for r in path_renames
        ]

        manifest = {
            "tx_id": tx_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cwd": str(Path.cwd().resolve()),
            "command": command_summary,
            "roots": [str(r.resolve()) for r in roots],
            "reverted": False,
            "reverted_at": None,
            "files": manifest_files,
            "renames": manifest_renames,
        }
        atomic_write_bytes(
            tx_dir / "manifest.json",
            (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
            mode=0o600,
        )
        _prune_old_transactions(undo_root)
        return tx_id
    finally:
        os.umask(old_umask)


def _prune_old_transactions(undo_root: Path) -> None:
    try:
        keep = int(os.getenv("RGX_UNDO_KEEP", str(DEFAULT_UNDO_KEEP)))
    except ValueError:
        keep = DEFAULT_UNDO_KEEP
    if keep <= 0 or not undo_root.is_dir():
        return
    dirs = sorted(
        [d for d in undo_root.iterdir() if d.is_dir() and (d / "manifest.json").is_file()],
        key=lambda d: d.name,
        reverse=True,
    )
    for stale in dirs[keep:]:
        shutil.rmtree(stale, ignore_errors=True)


def list_transactions(limit: int = 15) -> List[Dict[str, Any]]:
    undo_root = get_state_dir() / "undo"
    if not undo_root.is_dir():
        return []
    out: List[Dict[str, Any]] = []
    for d in undo_root.iterdir():
        mf = d / "manifest.json"
        if not mf.is_file():
            continue
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            out.append(data)
        except (OSError, ValueError):
            continue
    out.sort(key=lambda t: (str(t.get("timestamp", "")), str(t.get("tx_id", ""))), reverse=True)
    return out[:limit] if limit > 0 else out


def execute_undo(tx_id: Optional[str], dry_run: bool = False, force: bool = False) -> Dict[str, Any]:
    """Revert a saved transaction after SHA-256 verification."""
    txs = list_transactions(limit=0)
    if not txs:
        raise ValueError("No undo transactions found.")

    target: Optional[Dict[str, Any]] = None
    if tx_id:
        matches = [t for t in txs if t["tx_id"] == tx_id or t["tx_id"].startswith(tx_id)]
        if not matches:
            raise ValueError(f"Transaction not found: {tx_id}")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous transaction prefix {tx_id!r}; matches: {[m['tx_id'] for m in matches]}")
        target = matches[0]
    else:
        active = [t for t in txs if not t.get("reverted")]
        if not active:
            raise ValueError("All recorded transactions are already reverted. Pass an explicit TX_ID with --force if needed.")
        target = active[0]

    if target.get("reverted") and not force:
        raise ValueError(f"Transaction {target['tx_id']} was already reverted (pass --force to restore again).")

    tx_dir = get_state_dir() / "undo" / target["tx_id"]
    blobs_dir = tx_dir / "blobs"
    renames = target.get("renames", [])
    files = target.get("files", [])

    # Helper: transform a path through a slice of forward renames
    def apply_forward_renames(path_obj: Path, slice_renames: Sequence[Dict[str, Any]]) -> Path:
        cur = path_obj
        for r in slice_renames:
            r_src = Path(r["src"])
            r_dst = Path(r["dst"])
            if cur == r_src:
                cur = r_dst
            else:
                try:
                    rel = cur.relative_to(r_src)
                    cur = r_dst / rel
                except ValueError:
                    pass
        return cur

    # Step 1: Verify rename targets exist (accounting for later parent dir renames) and won't collide
    issues: List[str] = []
    for idx in range(len(renames) - 1, -1, -1):
        r = renames[idx]
        later = renames[idx + 1:]
        dst_now = apply_forward_renames(Path(r["dst"]), later)
        src_now = apply_forward_renames(Path(r["src"]), later)
        if not dst_now.exists():
            issues.append(f"Renamed path missing: {dst_now}")
        elif src_now.exists():
            try:
                same = os.path.samefile(src_now, dst_now)
            except OSError:
                same = False
            if not same and not force:
                issues.append(f"Original path already exists (collision): {src_now}")

    def locate_current_path(orig_path: str) -> Path:
        return apply_forward_renames(Path(orig_path), renames)

    # Step 2: Verify SHA-256 of modified files before touching anything
    for f in files:
        blob = blobs_dir / f"{f['before_sha256']}.gz"
        if not blob.is_file():
            issues.append(f"Missing backup blob for {f['path']}")
            continue
        curr_p = locate_current_path(f["path"])
        if not curr_p.is_file():
            issues.append(f"File missing on disk: {curr_p}")
            continue
        actual_sha = sha256_file(curr_p)
        if actual_sha != f["after_sha256"] and not force:
            issues.append(
                f"Modified after transaction (SHA-256 mismatch): {curr_p} "
                "(pass --force to overwrite newer edits)"
            )

    if issues:
        return {
            "ok": False,
            "tx_id": target["tx_id"],
            "dry_run": dry_run,
            "issues": issues,
            "files_count": len(files),
            "renames_count": len(renames),
        }

    if dry_run:
        return {
            "ok": True,
            "tx_id": target["tx_id"],
            "dry_run": True,
            "issues": [],
            "files": [f["path"] for f in files],
            "renames": [{"from": r["dst"], "to": r["src"]} for r in reversed(renames)],
            "files_count": len(files),
            "renames_count": len(renames),
        }

    # Step 3: Reverse path renames in exact reverse order
    for r in reversed(renames):
        src_orig = Path(r["src"])
        dst_curr = Path(r["dst"])
        _safe_rename_path(dst_curr, src_orig)

    # Step 4: Restore file contents atomically with original permissions
    for f in files:
        blob = blobs_dir / f"{f['before_sha256']}.gz"
        orig_bytes = gzip.decompress(blob.read_bytes())
        atomic_write_bytes(Path(f["path"]), orig_bytes, mode=f.get("mode"))

    # Mark reverted
    target["reverted"] = True
    target["reverted_at"] = datetime.now(timezone.utc).isoformat()
    atomic_write_bytes(
        tx_dir / "manifest.json",
        (json.dumps(target, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        mode=0o600,
    )
    return {
        "ok": True,
        "tx_id": target["tx_id"],
        "dry_run": False,
        "issues": [],
        "files_count": len(files),
        "renames_count": len(renames),
    }


def _safe_rename_path(src: Path, dst: Path) -> None:
    """Rename src -> dst safely, handling case-only renames on case-insensitive filesystems (macOS APFS)."""
    if src == dst:
        return
    same = False
    if dst.exists():
        try:
            same = os.path.samefile(src, dst)
        except OSError:
            same = False
    if same:
        # Case-only rename on APFS/HFS+: hop through a temporary sibling
        hop = src.parent / f".rgx_casehop_{secrets.token_hex(4)}_{dst.name}"
        os.rename(str(src), str(hop))
        os.rename(str(hop), str(dst))
    else:
        os.rename(str(src), str(dst))


# ---------------------------------------------------------------------------
# Interactive Picker, Clipboard Copy & Editor Open
# ---------------------------------------------------------------------------

def copy_to_clipboard(text: str) -> bool:
    for cmd in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        if shutil.which(cmd[0]):
            try:
                p = subprocess.run(cmd, input=text, text=True, capture_output=True, timeout=5)
                if p.returncode == 0:
                    return True
            except (OSError, subprocess.SubprocessError):
                pass
    return False


def open_in_editor(path: Path, line: int = 1, col: int = 1) -> Tuple[bool, str]:
    editor = os.getenv("VISUAL") or os.getenv("EDITOR") or ""
    target = str(path.resolve())
    if editor:
        parts = editor.split()
        exe = os.path.basename(parts[0])
        if exe in ("code", "cursor", "codium", "windsurf"):
            cmd = parts + ["-g", f"{target}:{line}:{col}"]
        elif exe in ("zed", "subl", "atom"):
            cmd = parts + [f"{target}:{line}:{col}"]
        elif exe in ("vim", "nvim", "vi", "nano", "emacs"):
            cmd = parts + [f"+{line}", target]
        elif exe in ("idea", "studio", "pycharm", "webstorm", "goland"):
            cmd = parts + ["--line", str(line), target]
        else:
            cmd = parts + [target]
    elif shutil.which("code"):
        cmd = ["code", "-g", f"{target}:{line}:{col}"]
    elif platform.system() == "Darwin" and shutil.which("open"):
        cmd = ["open", target]
    elif shutil.which("xdg-open"):
        cmd = ["xdg-open", target]
    else:
        return False, "No editor found ($EDITOR / code / open / xdg-open)."
    try:
        subprocess.run(cmd, check=False)
        return True, " ".join(cmd)
    except OSError as exc:
        return False, str(exc)


def interactive_pick(items: Sequence[Dict[str, Any]], use_fzf: bool, st: Style) -> Optional[Dict[str, Any]]:
    """Interactive picker (fzf if requested & installed, else built-in numbered picker)."""
    if not items:
        return None
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return items[0]

    if use_fzf and shutil.which("fzf"):
        lines = [f"{i}\t{it['label']}" for i, it in enumerate(items)]
        p = subprocess.run(
            ["fzf", "--with-nth=2..", "--delimiter=\t", "--ansi"],
            input="\n".join(lines), text=True, capture_output=True,
        )
        if p.returncode == 0 and p.stdout.strip():
            idx = int(p.stdout.split("\t", 1)[0])
            return items[idx]
        return None

    show_n = min(len(items), 30)
    print(st.cyan(f"\nPick an item (1-{show_n}, or q to cancel):"))
    for idx in range(show_n):
        print(f"  {st.yellow(f'[{idx + 1}]')} {items[idx]['label']}")
    try:
        raw = input(st.bold("Select number (append c=copy, o=open, e.g. '2o'): ")).strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not raw or raw.lower() == "q":
        return None
    m = re.fullmatch(r"(\d+)\s*([coCO]?)", raw)
    if not m:
        return None
    idx = int(m.group(1)) - 1
    if not (0 <= idx < show_n):
        return None
    chosen = dict(items[idx])
    action = m.group(2).lower()
    if action:
        chosen["_action"] = action
    return chosen


# ---------------------------------------------------------------------------
# Rendering Helpers
# ---------------------------------------------------------------------------

def highlight_spans(text: str, spans: Sequence[Tuple[int, int]], st: Style) -> str:
    if not st.enabled or not spans:
        return text
    out: List[str] = []
    last = 0
    for s, e in spans:
        if s >= len(text):
            break
        e = min(e, len(text))
        if s < last:
            continue
        out.append(text[last:s])
        out.append(st.match(text[s:e]))
        last = e
    out.append(text[last:])
    return "".join(out)


def unified_diff_lines(old_text: str, new_text: str, label: str, max_lines: int = 40) -> List[str]:
    diff = list(
        difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile=f"a/{label}",
            tofile=f"b/{label}",
            n=2,
            lineterm="",
        )
    )
    if max_lines > 0 and len(diff) > max_lines:
        extra = len(diff) - max_lines
        diff = diff[:max_lines] + [f"... ({extra} more diff lines omitted)"]
    return diff


# ---------------------------------------------------------------------------
# Subcommand Handlers
# ---------------------------------------------------------------------------

def cmd_files(args: argparse.Namespace) -> int:
    st = make_style(args.color)
    cwd = Path.cwd().resolve()
    roots, force_abs, extra_excludes = resolve_search_roots(args)
    exts = normalize_exts(args.ext, args.type)
    min_sz = parse_size(args.min_size)
    max_sz = parse_size(args.max_size)
    mod_secs = parse_duration_seconds(args.modified)
    excludes = list(args.exclude or []) + extra_excludes

    # Scope by --module or --package
    explicit_pkg_files: Optional[List[Path]] = None
    if args.module:
        mod_roots = resolve_module_roots(roots, args.module, include_hidden=args.hidden or args.all)
        if not mod_roots:
            return _emit_error(f"Module not found: {args.module!r}", args.json, st)
        roots = mod_roots
    if args.package:
        explicit_pkg_files = resolve_package_files(
            roots, args.package,
            with_importers=args.with_importers,
            exact_package=args.exact_package,
            include_hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
        )

    # Pattern handling
    name_globs = list(args.name or []) + list(args.glob or [])
    pat_re: Optional[re.Pattern] = None
    spotlight_pat: Optional[str] = None
    if args.pattern:
        if args.regex:
            flags = re.IGNORECASE if not args.case_sensitive else 0
            pat_re = re.compile(args.pattern, flags)
        else:
            p = args.pattern
            if not any(ch in p for ch in "*?[]"):
                p = f"*{p}*"
            name_globs.append(p)
            spotlight_pat = args.pattern

    default_limit = 100 if args.compact else 200
    max_res = default_limit if args.max_results is None else args.max_results

    if explicit_pkg_files is not None:
        # Filter resolved package files through standard filters
        entries = []
        skipped = 0
        engine = "package-scope"
        now = time.time()
        for fp in explicit_pkg_files:
            if not fp.exists():
                continue
            if exts and fp.suffix.lower() not in exts:
                continue
            rel = display_path(fp, cwd, force_abs=force_abs)
            if _is_excluded(fp, rel, excludes):
                continue
            if pat_re and not (pat_re.search(fp.name) or pat_re.search(rel)):
                continue
            if name_globs and not _matches_name_globs(fp, rel, name_globs, ignore_case=not args.case_sensitive):
                continue
            try:
                st_res = fp.lstat()
            except OSError:
                skipped += 1
                continue
            if min_sz is not None and st_res.st_size < min_sz:
                continue
            if max_sz is not None and st_res.st_size > max_sz:
                continue
            if mod_secs is not None and (now - st_res.st_mtime) > mod_secs:
                continue
            entries.append({"path": fp, "is_dir": fp.is_dir(), "size": st_res.st_size, "mtime": st_res.st_mtime})
        entries.sort(key=lambda e: str(e["path"]))
        if max_res > 0:
            entries = entries[:max_res]
    else:
        entries, skipped, engine = discover_files(
            roots=roots,
            name_globs=name_globs,
            excludes=excludes,
            exts=exts,
            hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
            max_depth=args.max_depth,
            min_size=min_sz,
            max_size=max_sz,
            modified_secs=mod_secs,
            dirs_only=args.dirs_only,
            include_dirs=args.include_dirs,
            pattern_regex=pat_re,
            ignore_case_name=not args.case_sensitive,
            use_rg=not args.no_rg,
            use_fd=not args.no_fd,
            spotlight=args.spotlight,
            spotlight_pattern=spotlight_pat,
            max_results=max_res,
            sort_by=args.sort,
            reverse=args.reverse,
        )

    formatted = [
        {
            "path": display_path(e["path"], cwd, force_abs=force_abs),
            "abs_path": str(e["path"].resolve()),
            "is_dir": e["is_dir"],
            "size": e["size"],
            "mtime": format_mtime(e["mtime"]),
        }
        for e in entries
    ]

    if args.json:
        print(json.dumps({
            "command": "files",
            "engine": engine,
            "roots": [str(r) for r in roots],
            "count": len(formatted),
            "skipped_errors": skipped,
            "files": formatted,
        }, indent=2, ensure_ascii=False))
        return 0 if formatted else 1

    if args.compact:
        for item in formatted:
            suffix = "/" if item["is_dir"] else ""
            print(f"{item['path']}{suffix}")
        if skipped:
            print(f"# skipped {skipped} unreadable paths", file=sys.stderr)
        return 0 if formatted else 1

    if args.summary:
        by_dir: Dict[str, int] = {}
        for item in formatted:
            parent = str(Path(item["path"]).parent)
            by_dir[parent] = by_dir.get(parent, 0) + 1
        print(card_top("rgx files · summary", f"{len(formatted)} items · {engine}", st))
        for d, cnt in sorted(by_dir.items(), key=lambda kv: (-kv[1], kv[0]))[:40]:
            print(card_line(f"{st.yellow(f'{cnt:>4}')}  {d}", st))
        tail = f"✓ {len(formatted)} match(es) across {len(by_dir)} director(ies)"
        if skipped:
            tail += f"  ·  ⚠ {skipped} unreadable skipped"
        print(card_end(tail, st))
        return 0 if formatted else 1

    scope_lbl = ", ".join(display_path(r, cwd, force_abs=force_abs) for r in roots[:3]) + (" ..." if len(roots) > 3 else "")
    print(card_top("rgx files", f"{len(formatted)} found · {engine}", st))
    print(card_row("Scope", scope_lbl, st))
    if args.pattern:
        print(card_row("Pattern", args.pattern, st))
    if args.package:
        print(card_row("Package", args.package, st))
    if args.module:
        print(card_row("Module", args.module, st))
    if formatted:
        print(card_sec(f"Matches ({len(formatted)})", st))
        for item in formatted:
            kind = st.cyan("DIR ") if item["is_dir"] else st.dim(f"{format_size(item['size']):>6}")
            suffix = "/" if item["is_dir"] else ""
            print(card_line(f"{kind}  {st.dim(item['mtime'])}  {st.white(item['path'] + suffix)}", st))
    else:
        print(card_line(st.yellow("No matching files found."), st))
    tail = f"✓ {len(formatted)} item(s)"
    if skipped:
        tail += f"  ·  ⚠ {skipped} unreadable paths skipped"
    print(card_end(tail, st))

    # Optional --pick / --copy / --open
    chosen = None
    if args.pick and formatted:
        pick_items = [{"label": it["path"], "path": Path(it["abs_path"]), "line": 1, "col": 1} for it in formatted]
        chosen = interactive_pick(pick_items, use_fzf=args.fzf, st=st)
    elif (args.copy or args.open) and formatted:
        chosen = {"label": formatted[0]["path"], "path": Path(formatted[0]["abs_path"]), "line": 1, "col": 1}

    if chosen:
        act = chosen.get("_action", "")
        if args.copy or act == "c":
            ok = copy_to_clipboard(chosen["label"])
            print(st.green(f"Copied: {chosen['label']}") if ok else st.yellow("Clipboard tool unavailable."))
        if args.open or act == "o":
            ok, msg = open_in_editor(chosen["path"], 1, 1)
            print(st.green(f"Opened: {msg}") if ok else st.yellow(msg))

    return 0 if formatted else 1


def cmd_find(args: argparse.Namespace) -> int:
    st = make_style(args.color)
    cwd = Path.cwd().resolve()
    roots, force_abs, extra_excludes = resolve_search_roots(args)
    exts = normalize_exts(args.ext, args.type)
    max_sz = parse_size(args.max_size)
    mod_secs = parse_duration_seconds(args.modified)
    line_range = parse_line_range(args.lines)
    excludes = list(args.exclude or []) + extra_excludes
    name_globs = list(args.name or []) + list(args.glob or [])

    explicit_files: Optional[List[Path]] = None
    if args.module:
        mod_roots = resolve_module_roots(roots, args.module, include_hidden=args.hidden or args.all)
        if not mod_roots:
            return _emit_error(f"Module not found: {args.module!r}", args.json, st)
        roots = mod_roots
    if args.package:
        explicit_files = resolve_package_files(
            roots, args.package,
            with_importers=args.with_importers,
            exact_package=args.exact_package,
            include_hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
        )

    before = args.before if args.before is not None else args.context
    after = args.after if args.after is not None else args.context
    default_max = 100 if args.compact else 200
    max_res = default_max if args.max_results is None else args.max_results
    default_line_len = 200 if args.compact else 300
    max_line_len = default_line_len if args.max_line_len is None else args.max_line_len

    if args.ast:
        ast_bin = which_ast_grep()
        if not ast_bin:
            return _emit_error(
                "--ast requires `ast-grep` (not found on PATH). Install via `brew install ast-grep`.",
                args.json, st,
            )
        if args.regex:
            return _emit_error("--ast cannot be combined with --regex (use ast-grep metavariables like $A).", args.json, st)
        res = search_content_ast(
            ast_bin=ast_bin,
            query=args.query,
            roots=roots,
            explicit_files=explicit_files,
            lang=args.lang,
            before=before,
            after=after,
            name_globs=name_globs,
            excludes=excludes,
            exts=exts,
            hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
            max_depth=args.max_depth,
            max_size=max_sz,
            modified_secs=mod_secs,
            line_range=line_range,
            detect_symbols=not args.no_symbol,
            max_results=0 if (args.summary or args.files_only) else max_res,
            max_per_file=args.max_per_file,
            max_line_len=max_line_len,
            use_rg=not args.no_rg,
            use_fd=not args.no_fd,
        )
    else:
        res = search_content(
            query=args.query,
            roots=roots,
            explicit_files=explicit_files,
            regex=args.regex,
            word=args.word,
            ignore_case=args.ignore_case,
            smart_case=args.smart_case,
            before=before,
            after=after,
            name_globs=name_globs,
            excludes=excludes,
            exts=exts,
            hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
            max_depth=args.max_depth,
            max_size=max_sz,
            modified_secs=mod_secs,
            line_range=line_range,
            skip_comments=args.skip_comments,
            detect_symbols=not args.no_symbol,
            max_results=0 if (args.summary or args.files_only) else max_res,
            max_per_file=args.max_per_file,
            max_line_len=max_line_len,
            use_rg=not args.no_rg,
        )

    matches_out = [
        {
            "path": display_path(m["path"], cwd, force_abs=force_abs),
            "abs_path": str(m["path"].resolve()),
            "line": m["line"],
            "col": m["col"],
            "symbol": m["symbol"],
            "text": m["text"],
            "spans": m["spans"],
            "before": m["before"],
            "after": m["after"],
        }
        for m in res["matches"]
    ]
    file_counts_disp = {
        display_path(Path(p), cwd, force_abs=force_abs): cnt
        for p, cnt in res["file_counts"].items()
    }

    if args.json:
        print(json.dumps({
            "command": "find",
            "query": args.query,
            "engine": res["engine"],
            "total_matches": res["total_matches"],
            "total_files": res["total_files"],
            "truncated": res["truncated"],
            "skipped_errors": res["skipped_errors"],
            "file_counts": file_counts_disp,
            "matches": [] if (args.summary or args.files_only) else matches_out,
        }, indent=2, ensure_ascii=False))
        return 0 if res["total_matches"] > 0 else 1

    if args.files_only:
        for fp in file_counts_disp:
            print(fp)
        return 0 if file_counts_disp else 1

    if args.summary:
        print(card_top("rgx find · summary", f"{res['total_matches']} hits · {res['total_files']} files · {res['engine']}", st))
        print(card_row("Query", args.query, st))
        if file_counts_disp:
            print(card_sec(f"Files ({len(file_counts_disp)})", st))
            for fp, cnt in sorted(file_counts_disp.items(), key=lambda kv: (-kv[1], kv[0])):
                print(card_line(f"{st.yellow(f'{cnt:>4}')}  {fp}", st))
        else:
            print(card_line(st.yellow("No matches found."), st))
        tail = f"✓ {res['total_matches']} match(es) in {res['total_files']} file(s)"
        if res["skipped_errors"]:
            tail += f"  ·  ⚠ {res['skipped_errors']} unreadable skipped"
        print(card_end(tail, st))
        return 0 if res["total_matches"] > 0 else 1

    if args.compact:
        for m in matches_out:
            sym = f" [{m['symbol']}]" if m["symbol"] else ""
            print(f"{m['path']}:{m['line']}:{m['col']}{sym}: {m['text'].strip()}")
        if res["truncated"]:
            print(f"# truncated: showing {len(matches_out)} of {res['total_matches']} matches across {res['total_files']} files")
        return 0 if res["total_matches"] > 0 else 1

    # Rich terminal card view
    print(card_top("rgx find", f"{res['total_matches']} hits · {res['total_files']} files · {res['engine']}", st))
    q_mode = "ast-grep" if args.ast else ("regex" if args.regex else "literal")
    if not args.ast and args.word:
        q_mode += ", word"
    if args.ast and args.lang:
        q_mode += f", lang={args.lang}"
    print(card_row("Query", f"{args.query!r} ({q_mode})", st))
    if args.package:
        print(card_row("Package", args.package + (" (+importers)" if args.with_importers else ""), st))
    if args.module:
        print(card_row("Module", args.module, st))
    if line_range:
        print(card_row("Lines", f"L{line_range[0]}-L{line_range[1]}", st))

    if matches_out:
        # Group by file for clean visual hierarchy
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for m in matches_out:
            grouped.setdefault(m["path"], []).append(m)
        for fp, items in grouped.items():
            cnt = file_counts_disp.get(fp, len(items))
            print(card_sec(f"{fp} ({cnt})", st))
            for m in items:
                sym = f"  {st.magenta('in ' + m['symbol'])}" if m["symbol"] else ""
                for b in m["before"]:
                    print(card_line(st.dim(f"{b['line']:>5} │ {b['text']}"), st))
                hl = highlight_spans(m["text"], m["spans"], st)
                loc = st.green(f"{m['line']:>5}:{m['col']:<3}")
                print(card_line(f"{loc} │ {hl}{sym}", st))
                for a in m["after"]:
                    print(card_line(st.dim(f"{a['line']:>5} │ {a['text']}"), st))
    else:
        print(card_line(st.yellow("No matches found."), st))

    tail = f"✓ {res['total_matches']} hit(s) in {res['total_files']} file(s)"
    if res["truncated"]:
        tail += f"  (showing {len(matches_out)}; pass --max-results 0 for all)"
    if res["skipped_errors"]:
        tail += f"  ·  ⚠ {res['skipped_errors']} unreadable skipped"
    print(card_end(tail, st))

    # Optional --pick / --copy / --open
    chosen = None
    if args.pick and matches_out:
        pick_items = [
            {
                "label": f"{m['path']}:{m['line']}:{m['col']}  {m['text'].strip()[:80]}",
                "path": Path(m["abs_path"]),
                "line": m["line"],
                "col": m["col"],
            }
            for m in matches_out
        ]
        chosen = interactive_pick(pick_items, use_fzf=args.fzf, st=st)
    elif (args.copy or args.open) and matches_out:
        m0 = matches_out[0]
        chosen = {"label": f"{m0['path']}:{m0['line']}:{m0['col']}", "path": Path(m0["abs_path"]), "line": m0["line"], "col": m0["col"]}

    if chosen:
        act = chosen.get("_action", "")
        loc_str = f"{chosen['path']}:{chosen['line']}:{chosen['col']}"
        if args.copy or act == "c":
            ok = copy_to_clipboard(loc_str)
            print(st.green(f"Copied: {loc_str}") if ok else st.yellow("Clipboard tool unavailable."))
        if args.open or act == "o":
            ok, msg = open_in_editor(chosen["path"], chosen["line"], chosen["col"])
            print(st.green(f"Opened: {msg}") if ok else st.yellow(msg))

    return 0 if res["total_matches"] > 0 else 1


def cmd_replace(args: argparse.Namespace, is_rename_cmd: bool = False) -> int:
    st = make_style(args.color)
    cwd = Path.cwd().resolve()
    roots, force_abs, extra_excludes = resolve_search_roots(args)
    exts = normalize_exts(args.ext, args.type)
    line_range = parse_line_range(args.lines)
    excludes = list(args.exclude or []) + extra_excludes
    name_globs = list(args.name or []) + list(args.glob or [])

    with_paths = bool(args.with_paths or args.paths_only or (is_rename_cmd and not args.content_only))
    do_content = not args.paths_only

    # Resolve --module / --package
    explicit_files: Optional[List[Path]] = None
    if args.module:
        mod_roots = resolve_module_roots(roots, args.module, include_hidden=args.hidden or args.all)
        if not mod_roots:
            return _emit_error(f"Module not found: {args.module!r}", args.json, st)
        roots = mod_roots
    if args.package:
        explicit_files = resolve_package_files(
            roots, args.package,
            with_importers=args.with_importers,
            exact_package=args.exact_package,
            include_hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
        )

    # Layer 1 Safety: Protected Path Hard-Block on ALL roots
    for r in roots:
        if not r.exists():
            return _emit_error(f"Target path does not exist: {r}", args.json, st)
        block = check_write_path_safety(r, allow_broad=args.allow_broad)
        if block:
            return _emit_error(block, args.json, st)

    # Build replacer (or validate --ast mode)
    map_pairs = load_map_pairs(args.map or [], args.map_file)
    ast_bin: Optional[str] = None
    pat: Optional[re.Pattern] = None
    repl_fn: Any = None
    effective_pairs: Dict[str, str] = {}

    if args.ast:
        ast_bin = which_ast_grep()
        if not ast_bin:
            return _emit_error(
                "--ast requires `ast-grep` (not found on PATH). Install via `brew install ast-grep`.",
                args.json, st,
            )
        if map_pairs or args.preserve_case or args.regex:
            return _emit_error(
                "--ast cannot be combined with --regex, --preserve-case, or --map/--map-file.",
                args.json, st,
            )
        if not args.old or args.new is None:
            return _emit_error("--ast requires both OLD pattern and NEW rewrite.", args.json, st)
        effective_pairs = {args.old: args.new}
        if with_paths and "$" not in args.old and "$" not in args.new:
            pat, repl_fn, _ = make_replacer(
                old=args.old, new=args.new,
                regex=False, word=args.word,
                ignore_case=args.ignore_case,
                preserve_case=False,
                map_pairs={},
            )
    else:
        pat, repl_fn, effective_pairs = make_replacer(
            old=args.old, new=args.new,
            regex=args.regex, word=args.word,
            ignore_case=args.ignore_case,
            preserve_case=args.preserve_case,
            map_pairs=map_pairs,
        )

    # Gather candidate files for content replacement
    file_plans: List[Dict[str, Any]] = []
    total_hits = 0
    total_comment_hits = 0
    skipped_binary_or_nonutf8 = 0

    if do_content and args.ast and ast_bin is not None:
        ast_targets = _resolve_ast_targets(
            roots=roots,
            explicit_files=explicit_files,
            name_globs=name_globs,
            excludes=excludes,
            exts=exts,
            hidden=args.hidden or args.all,
            no_ignore=args.no_ignore or args.all,
            max_depth=args.max_depth,
            max_size=None,
            modified_secs=None,
            use_rg=not args.no_rg,
            use_fd=not args.no_fd,
        )
        file_plans, total_hits, skipped_binary_or_nonutf8 = plan_ast_content_changes(
            ast_bin=ast_bin,
            old_pattern=args.old,
            new_rewrite=args.new,
            targets=ast_targets,
            lang=args.lang,
            line_range=line_range,
            cwd=cwd,
            force_abs=force_abs,
        )
    elif do_content:
        assert pat is not None
        rg_bin = which_rg(no_rg=args.no_rg)
        candidates: List[Path] = []
        if explicit_files is not None:
            candidates = list(explicit_files)
        elif rg_bin is not None and not args.preserve_case and not map_pairs:
            # Fast pre-filter with rg when single pattern
            assert args.old is not None
            rg_cands, _ = _rg_candidate_files(
                query=args.old, roots=roots, regex=args.regex, word=args.word,
                ignore_case=args.ignore_case, smart_case=False,
                name_globs=name_globs, excludes=excludes, exts=exts,
                hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
                max_depth=args.max_depth, rg_bin=rg_bin,
            )
            if rg_cands is not None:
                candidates = rg_cands
            else:
                entries, _, _ = discover_files(
                    roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
                    hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
                    max_depth=args.max_depth, use_rg=False,
                )
                candidates = [e["path"] for e in entries]
        else:
            # Multi-pair / preserve-case: use rg with OR regex if available, else discover_files
            if rg_bin is not None and len(effective_pairs) <= 64:
                alt = "|".join(re.escape(k) for k in effective_pairs.keys())
                rg_cands, _ = _rg_candidate_files(
                    query=alt, roots=roots, regex=True, word=args.word,
                    ignore_case=args.ignore_case, smart_case=False,
                    name_globs=name_globs, excludes=excludes, exts=exts,
                    hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
                    max_depth=args.max_depth, rg_bin=rg_bin,
                )
                if rg_cands is not None:
                    candidates = rg_cands
                else:
                    entries, _, _ = discover_files(
                        roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
                        hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
                        max_depth=args.max_depth, use_rg=False,
                    )
                    candidates = [e["path"] for e in entries]
            else:
                entries, _, _ = discover_files(
                    roots=roots, name_globs=name_globs, excludes=excludes, exts=exts,
                    hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
                    max_depth=args.max_depth, use_rg=not args.no_rg,
                )
                candidates = [e["path"] for e in entries]

        candidates = sorted({c.resolve() for c in candidates if c.exists()}, key=str)
        for fp in candidates:
            if fp.is_symlink() or not fp.is_file():
                continue
            # Per-file safety re-check (defends against anything crossing into protected paths)
            if check_write_path_safety(fp, allow_broad=True) is not None:
                continue
            if exts and fp.suffix.lower() not in exts:
                continue
            rel = display_path(fp, cwd, force_abs=False)
            if name_globs and not _matches_name_globs(fp, rel, name_globs, ignore_case=False):
                continue
            if _is_excluded(fp, rel, excludes):
                continue

            read_res = read_text_strict(fp)
            if read_res is None:
                skipped_binary_or_nonutf8 += 1
                continue
            text_lf, newline, has_bom = read_res
            new_text, hits, c_hits, changed_lines = transform_file_text(
                text_lf, fp.suffix, pat, repl_fn, line_range, args.skip_comments
            )
            if hits == 0 or new_text == text_lf:
                continue

            before_bytes = fp.read_bytes()
            after_bytes = encode_text_preserving(new_text, newline, has_bom)
            mode = stat.S_IMODE(fp.stat().st_mode)
            total_hits += hits
            total_comment_hits += c_hits
            file_plans.append({
                "path": fp,
                "display": display_path(fp, cwd, force_abs=force_abs),
                "hits": hits,
                "comment_hits": c_hits,
                "before_text": text_lf,
                "after_text": new_text,
                "before_bytes": before_bytes,
                "after_bytes": after_bytes,
                "before_sha256": sha256_bytes(before_bytes),
                "after_sha256": sha256_bytes(after_bytes),
                "mode": mode,
                "changed_lines": changed_lines,
            })

    # Plan path renames if enabled
    path_renames: List[Dict[str, Any]] = []
    collisions: List[str] = []
    if with_paths and pat is not None and repl_fn is not None:
        path_renames, collisions = plan_path_renames(
            roots=roots, pat=pat, repl_fn=repl_fn,
            name_globs=name_globs, excludes=excludes, exts=exts,
            hidden=args.hidden or args.all, no_ignore=args.no_ignore or args.all,
            max_depth=args.max_depth, include_dirs=args.include_dirs,
            explicit_files=explicit_files,
        )
        # Re-check safety on every rename target
        for r in path_renames:
            blk = check_write_path_safety(r["src"], allow_broad=True) or check_write_path_safety(r["dst"], allow_broad=True)
            if blk:
                return _emit_error(blk, args.json, st)

    if collisions:
        return _emit_error("Aborted due to destination filename collision(s):\n  " + "\n  ".join(collisions), args.json, st)

    # Git dirty awareness
    affected_paths = [p["path"] for p in file_plans] + [r["src"] for r in path_renames]
    git_root, dirty_set = git_dirty_files(roots)
    dirty_affected = [p for p in affected_paths if p.resolve() in dirty_set]

    if args.apply and args.require_clean_git and dirty_affected:
        names = ", ".join(display_path(p, cwd, force_abs=force_abs) for p in dirty_affected[:5])
        return _emit_error(
            f"Refusing --apply (--require-clean-git): {len(dirty_affected)} target file(s) have uncommitted Git edits ({names}).",
            args.json, st,
        )

    # Blast-radius gate on --apply
    total_ops_files = len({p["path"] for p in file_plans} | {r["src"] for r in path_renames})
    if args.apply:
        if args.max_files > 0 and total_ops_files > args.max_files:
            return _emit_error(
                f"Blast-radius gate: operation affects {total_ops_files} files (limit: --max-files {args.max_files}). "
                f"Review dry-run output carefully and pass --max-files {total_ops_files} if intended.",
                args.json, st,
            )
        if args.max_matches > 0 and total_hits > args.max_matches:
            return _emit_error(
                f"Blast-radius gate: operation affects {total_hits} replacements (limit: --max-matches {args.max_matches}). "
                f"Pass --max-matches {total_hits} if intended.",
                args.json, st,
            )

    # Nothing to change
    if not file_plans and not path_renames:
        if args.json:
            print(json.dumps({
                "command": "rename" if is_rename_cmd else "replace",
                "applied": False,
                "dry_run": not args.apply,
                "files_changed": 0,
                "total_replacements": 0,
                "path_renames": 0,
                "tx_id": None,
            }, indent=2))
            return 0
        print(card_top("rgx " + ("rename" if is_rename_cmd else "replace"), "0 changes", st))
        print(card_line(st.yellow("No matching content or paths to change."), st))
        print(card_end("✓ Nothing modified.", st))
        return 0

    # Interactive per-file confirmation (-i / --interactive)
    if args.interactive and args.apply:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return _emit_error("--interactive requires an interactive TTY terminal.", args.json, st)
        approved_files: List[Dict[str, Any]] = []
        apply_all = False
        aborted = False
        for fp_rec in file_plans:
            if apply_all:
                approved_files.append(fp_rec)
                continue
            print(st.cyan(f"\n── {fp_rec['display']} ({fp_rec['hits']} change(s)) ──"))
            for dln in unified_diff_lines(fp_rec["before_text"], fp_rec["after_text"], fp_rec["display"], max_lines=30):
                print(_color_diff_line(dln, st))
            while True:
                try:
                    ans = input(st.bold("Apply this file? [y]es / [n]o / [a]ll / [q]uit: ")).strip().lower()
                except (EOFError, KeyboardInterrupt):
                    ans = "q"
                if ans in ("y", "yes"):
                    approved_files.append(fp_rec)
                    break
                if ans in ("n", "no", "s", "skip"):
                    break
                if ans in ("a", "all"):
                    apply_all = True
                    approved_files.append(fp_rec)
                    break
                if ans in ("q", "quit"):
                    aborted = True
                    break
            if aborted:
                break
        if aborted and not approved_files:
            print(st.yellow("Aborted. Zero files modified."))
            return 0
        file_plans = approved_files
        total_hits = sum(f["hits"] for f in file_plans)

        approved_renames: List[Dict[str, Any]] = []
        for r in path_renames:
            if apply_all:
                approved_renames.append(r)
                continue
            s_disp = display_path(r["src"], cwd, force_abs=force_abs)
            d_disp = display_path(r["dst"], cwd, force_abs=force_abs)
            try:
                ans = input(st.bold(f"Rename {s_disp} -> {d_disp}? [y/n/a/q]: ")).strip().lower()
            except (EOFError, KeyboardInterrupt):
                ans = "q"
            if ans in ("y", "yes"):
                approved_renames.append(r)
            elif ans in ("a", "all"):
                apply_all = True
                approved_renames.append(r)
            elif ans in ("q", "quit"):
                break
        path_renames = approved_renames

    # Apply atomically + save undo journal
    tx_id: Optional[str] = None
    if args.apply and (file_plans or path_renames):
        cmd_desc = f"{'rename' if is_rename_cmd else 'replace'} " + (
            f"{args.old!r} -> {args.new!r}" if args.old is not None else f"map({len(effective_pairs)} pairs)"
        )
        tx_id = save_undo_transaction(cmd_desc, roots, file_plans, path_renames)
        # 1. Write file contents atomically BEFORE renaming paths
        for rec in file_plans:
            atomic_write_bytes(rec["path"], rec["after_bytes"], mode=rec["mode"])
        # 2. Rename paths deepest-first
        for r in path_renames:
            _safe_rename_path(r["src"], r["dst"])

    # Emit JSON
    if args.json:
        print(json.dumps({
            "command": "rename" if is_rename_cmd else "replace",
            "engine": "ast-grep" if args.ast else "regex",
            "applied": bool(args.apply),
            "dry_run": not args.apply,
            "tx_id": tx_id,
            "pairs": effective_pairs,
            "files_changed": len(file_plans),
            "total_replacements": total_hits,
            "comment_hits": total_comment_hits,
            "path_renames_count": len(path_renames),
            "dirty_git_files": [display_path(p, cwd, force_abs=force_abs) for p in dirty_affected],
            "files": [
                {
                    "path": f["display"],
                    "hits": f["hits"],
                    "comment_hits": f["comment_hits"],
                }
                for f in file_plans
            ],
            "path_renames": [
                {
                    "from": display_path(r["src"], cwd, force_abs=force_abs),
                    "to": display_path(r["dst"], cwd, force_abs=force_abs),
                    "is_dir": r["is_dir"],
                }
                for r in path_renames
            ],
        }, indent=2, ensure_ascii=False))
        return 0

    # Render card output
    mode_badge = st.green("APPLIED") if args.apply else st.yellow("DRY-RUN (0 bytes modified)")
    cmd_title = "rgx " + ("rename" if is_rename_cmd else "replace")
    print(card_top(cmd_title, mode_badge, st))
    if args.ast:
        ast_lbl = "ast-grep" + (f" (lang={args.lang})" if args.lang else "")
        print(card_row("Engine", st.cyan(ast_lbl), st))
    if args.preserve_case or map_pairs:
        sample = ", ".join(f"{k}→{v}" for k, v in list(effective_pairs.items())[:5])
        if len(effective_pairs) > 5:
            sample += f" (+{len(effective_pairs) - 5} more)"
        print(card_row("Mapping", sample, st))
    else:
        print(card_row("Replace", f"{args.old!r}  →  {args.new!r}", st))
    print(card_row("Impact", f"{total_hits} replacement(s) in {len(file_plans)} file(s)" + (f" · {len(path_renames)} path rename(s)" if path_renames else ""), st))
    if total_comment_hits and not args.skip_comments:
        print(card_row("Comments", st.yellow(f"⚠ {total_comment_hits} hit(s) inside comments (use --skip-comments to skip)"), st))
    if dirty_affected:
        print(card_row("Git Warn", st.yellow(f"⚠ {len(dirty_affected)} target file(s) have uncommitted changes"), st))
    if tx_id:
        print(card_row("Undo TX", st.green(f"{tx_id}  (rollback: rgx undo {tx_id})"), st))

    if file_plans:
        print(card_sec(f"Content Changes ({len(file_plans)} file(s))", st))
        max_show_files = 15 if args.compact else 30
        for rec in file_plans[:max_show_files]:
            chits = rec["comment_hits"]
            rhits = rec["hits"]
            c_note = f"  {st.yellow(f'({chits} in comments)')}" if chits else ""
            print(card_line(f"{st.white(rec['display'])}  {st.cyan(f'{rhits} hit(s)')}{c_note}", st))
            if not args.compact and not args.summary:
                for dln in unified_diff_lines(rec["before_text"], rec["after_text"], rec["display"], max_lines=18):
                    if dln.startswith(("---", "+++")):
                        continue
                    print(card_line("  " + _color_diff_line(dln, st), st))
        if len(file_plans) > max_show_files:
            print(card_line(st.dim(f"... and {len(file_plans) - max_show_files} more file(s)"), st))

    if path_renames:
        print(card_sec(f"Path Renames ({len(path_renames)})", st))
        for r in path_renames:
            tag = "[DIR]" if r["is_dir"] else "[FILE]"
            s_disp = display_path(r["src"], cwd, force_abs=force_abs)
            d_disp = display_path(r["dst"], cwd, force_abs=force_abs)
            print(card_line(f"{st.dim(tag)} {st.diff_del(s_disp)}  →  {st.diff_add(d_disp)}", st))

    if args.apply:
        print(card_end(st.green(f"✓ Applied atomically. Run `rgx undo {tx_id}` to revert."), st))
    else:
        print(card_end(st.yellow("💡 Dry-run only — re-run with --apply (or --apply -i) to write changes."), st))
    return 0


def _color_diff_line(line: str, st: Style) -> str:
    if line.startswith("+"):
        return st.diff_add(line)
    if line.startswith("-"):
        return st.diff_del(line)
    if line.startswith("@@"):
        return st.cyan(line)
    return st.dim(line)


def cmd_undo(args: argparse.Namespace) -> int:
    st = make_style(args.color)
    res = execute_undo(args.tx_id, dry_run=args.dry_run, force=args.force)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ok"] else 1

    if not res["ok"]:
        print(card_top("rgx undo", st.red("BLOCKED"), st))
        print(card_row("TX ID", res["tx_id"], st))
        for issue in res["issues"]:
            print(card_line(st.red(f"✕ {issue}"), st))
        print(card_end("No files were changed.", st))
        return 1

    badge = st.yellow("DRY-RUN") if res["dry_run"] else st.green("REVERTED")
    print(card_top("rgx undo", badge, st))
    print(card_row("TX ID", res["tx_id"], st))
    print(card_row("Restored", f"{res['files_count']} file(s) · {res['renames_count']} path rename(s)", st))
    if res["dry_run"]:
        for fp in res.get("files", [])[:20]:
            print(card_line(f"restore  {fp}", st))
        for r in res.get("renames", [])[:20]:
            print(card_line(f"rename   {r['from']}  →  {r['to']}", st))
        print(card_end("Dry-run verified (all SHA-256 hashes match). Re-run without --dry-run to revert.", st))
    else:
        print(card_end(st.green("✓ Transaction reverted cleanly."), st))
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    st = make_style(args.color)
    txs = list_transactions(limit=args.limit)
    if args.json:
        print(json.dumps({"transactions": txs}, indent=2, ensure_ascii=False))
        return 0
    print(card_top("rgx history", f"{len(txs)} transaction(s)", st))
    if not txs:
        print(card_line(st.dim("No recorded transactions yet."), st))
    else:
        for tx in txs:
            status = st.dim("reverted") if tx.get("reverted") else st.green("active  ")
            ts = str(tx.get("timestamp", ""))[:19].replace("T", " ")
            nf = len(tx.get("files", []))
            nr = len(tx.get("renames", []))
            print(card_line(
                f"{st.cyan(tx['tx_id'])}  {status}  {st.dim(ts)}  "
                f"{nf}f/{nr}p  {tx.get('command', '')}",
                st,
            ))
    print(card_end("Undo with: rgx undo [TX_ID]", st))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    st = make_style(args.color)
    rg_bin = which_rg(no_rg=False)
    fd_bin = which_fd(no_fd=False)
    ast_bin = which_ast_grep()
    fzf_bin = shutil.which("fzf")
    mdfind_bin = shutil.which("mdfind") if platform.system() == "Darwin" else None
    clip_bin = shutil.which("pbcopy") or shutil.which("wl-copy") or shutil.which("xclip")

    engines = {
        "rg": {"installed": bool(rg_bin), "path": rg_bin, "role": "Fast content search & file listing", "install": "brew install ripgrep"},
        "fd": {"installed": bool(fd_bin), "path": fd_bin, "role": "Ultra-fast file/dir discovery (rgx files)", "install": "brew install fd"},
        "ast-grep": {"installed": bool(ast_bin), "path": ast_bin, "role": "Structural AST find/replace (--ast)", "install": "brew install ast-grep"},
        "fzf": {"installed": bool(fzf_bin), "path": fzf_bin, "role": "Interactive fuzzy picker (--pick --fzf)", "install": "brew install fzf"},
        "mdfind": {"installed": bool(mdfind_bin), "path": mdfind_bin, "role": "macOS Spotlight lookup (--spotlight)", "install": "macOS built-in"},
        "clipboard": {"installed": bool(clip_bin), "path": clip_bin, "role": "Clipboard copy (--copy)", "install": "pbcopy / wl-copy / xclip"},
    }
    ready = sum(1 for v in engines.values() if v["installed"])
    if args.json:
        print(json.dumps({"command": "doctor", "version": __version__, "ready": ready, "total": len(engines), "engines": engines}, indent=2))
        return 0
    badge = st.green(f"{ready}/{len(engines)} engines ready") if ready >= 3 else st.yellow(f"{ready}/{len(engines)} engines ready")
    print(card_top(f"rgx doctor (v{__version__})", badge, st))
    for name, info in engines.items():
        if info["installed"]:
            val = f"{st.green('✓')} {st.white(str(info['path']))}  {st.dim('· ' + info['role'])}"
        else:
            val = f"{st.yellow('○')} {st.dim('missing')}  {st.dim('· ' + info['role'])}  ({info['install']})"
        print(card_row(name, val, st, 10))
    print(card_end("All core commands also run with pure Python 3.9+ stdlib fallback.", st))
    return 0


def _emit_error(message: str, as_json: bool, st: Style) -> int:
    if as_json:
        print(json.dumps({"error": message}, indent=2, ensure_ascii=False))
    else:
        print(st.red(f"rgx error: {message}"), file=sys.stderr)
    return 2


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------

def add_common_scope_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--in", dest="in_paths", action="extend", nargs="+", metavar="PATH",
                   help="Target path(s): file(s) or director(ies) (default: current directory)")
    p.add_argument("--home", action="store_true", help="Search inside user home directory (prunes noisy OS caches)")
    p.add_argument("--system", action="store_true", help="Search across / (prunes virtual FS & macOS loops; read-only)")
    p.add_argument("--package", metavar="PKG",
                   help="Scope to a package (Kotlin/Java/Android, Swift/iOS, Python, TS/JS, Rust, Go)")
    p.add_argument("--exact-package", action="store_true", help="Match exact --package only (exclude subpackages)")
    p.add_argument("--with-importers", action="store_true", help="With --package, also include files importing it")
    p.add_argument("--module", metavar="MOD",
                   help="Scope to a module/crate/target (e.g. :feature:billing, BillingKit, billing-core)")
    p.add_argument("--name", action="append", metavar="GLOB", help="Filter by filename glob (repeatable, e.g. Config.kt)")
    p.add_argument("--glob", "-g", action="append", metavar="GLOB", help="Filter by path/file glob (repeatable)")
    p.add_argument("--exclude", "-x", action="append", metavar="GLOB", help="Exclude path/file glob (repeatable)")
    p.add_argument("--ext", action="append", metavar="EXTS", help="Filter extensions (comma-separated, e.g. .kt,.swift)")
    p.add_argument("--type", "-t", action="append", metavar="TYPES",
                   help="Filter language family (kt,java,android,swift,ios,py,ts,js,rs,go,sql,md,...)")
    p.add_argument("--hidden", action="store_true", help="Include hidden dotfiles and dotdirs")
    p.add_argument("--no-ignore", action="store_true", help="Ignore .gitignore and default build-dir exclusions")
    p.add_argument("--all", action="store_true", help="Include hidden, ignored, and cache directories")
    p.add_argument("--max-depth", type=int, default=None, metavar="N", help="Maximum directory recursion depth")


def add_common_output_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--summary", action="store_true", help="Compact summary view (file/directory counts only)")
    p.add_argument("--compact", action="store_true", help="Ultra-compact token-efficient output for AI agents/pipes")
    p.add_argument("--json", action="store_true", help="Structured JSON output")
    p.add_argument("--abs", action="store_true", help="Always print absolute paths")
    p.add_argument("--no-rg", action="store_true", help="Force pure-Python stdlib engine (bypass ripgrep and fd)")
    p.add_argument("--no-fd", action="store_true", help="Skip fd fast file backend (use rg or Python)")
    color_grp = p.add_mutually_exclusive_group()
    color_grp.add_argument("--color", dest="color", action="store_const", const="always", default="auto",
                           help="Force ANSI color output")
    color_grp.add_argument("--no-color", dest="color", action="store_const", const="never",
                           help="Disable ANSI color output")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rgx",
        description="Fast, safe, zero-dependency file/content search & atomic rename CLI built on ripgrep.",
        epilog="Examples:\n"
               "  rgx files '*Billing*' --in ~/Projects\n"
               "  rgx find 'calculateTax' --in src/ -C 2\n"
               "  rgx replace OldUrl NewUrl --in projA projB --name Config.kt\n"
               "  rgx rename UserRepo AccountRepo --package com.app.billing --preserve-case --apply\n"
               "  rgx undo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"rgx {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    # files
    p_files = sub.add_parser("files", aliases=["ls", "locate"], help="Find files or directories anywhere on the system")
    p_files.add_argument("pattern", nargs="?", default=None, help="Filename substring, glob (*Billing*), or --regex")
    p_files.add_argument("--regex", "-E", action="store_true", help="Treat pattern as a regular expression")
    p_files.add_argument("--case-sensitive", "-s", action="store_true", help="Case-sensitive filename matching")
    p_files.add_argument("--dirs-only", action="store_true", help="Return directories only")
    p_files.add_argument("--include-dirs", action="store_true", help="Include directories alongside files")
    p_files.add_argument("--min-size", metavar="SIZE", help="Minimum file size (e.g. 10K, 2M)")
    p_files.add_argument("--max-size", metavar="SIZE", help="Maximum file size (e.g. 5M)")
    p_files.add_argument("--modified", metavar="WIN", help="Modified within time window (e.g. 30m, 24h, 7d, 2w)")
    p_files.add_argument("--sort", choices=["path", "modified", "size"], default="path", help="Sort order")
    p_files.add_argument("--reverse", action="store_true", help="Reverse sort order")
    p_files.add_argument("--spotlight", action="store_true", help="macOS Spotlight (mdfind) fast-path for disk lookup")
    p_files.add_argument("--max-results", type=int, default=None, metavar="N", help="Cap results (0 = unlimited)")
    p_files.add_argument("--pick", action="store_true", help="Interactive result picker")
    p_files.add_argument("--fzf", action="store_true", help="Use fzf with --pick when installed")
    p_files.add_argument("--open", action="store_true", help="Open chosen/first match in editor")
    p_files.add_argument("--copy", action="store_true", help="Copy chosen/first path to clipboard")
    add_common_scope_args(p_files)
    add_common_output_args(p_files)

    # find
    p_find = sub.add_parser("find", aliases=["grep", "search"], help="Search content inside files with exact location & context")
    p_find.add_argument("query", help="Literal string (default) or regex (--regex)")
    p_find.add_argument("--regex", "-E", action="store_true", help="Interpret query as a regular expression")
    p_find.add_argument("--ast", action="store_true", help="Structural AST pattern search via ast-grep (ignores strings/comments)")
    p_find.add_argument("--lang", metavar="LANG", help="Optional ast-grep language override with --ast (e.g. kotlin, swift, py, ts, rs, go)")
    p_find.add_argument("--word", "-w", action="store_true", help="Match whole words / identifiers only")
    p_find.add_argument("--ignore-case", "-i", action="store_true", help="Case-insensitive search")
    p_find.add_argument("--smart-case", "-S", action="store_true", help="Case-insensitive unless query has uppercase")
    p_find.add_argument("-C", "--context", type=int, default=0, metavar="N", help="Context lines before and after match")
    p_find.add_argument("-B", "--before", type=int, default=None, metavar="N", help="Context lines before match")
    p_find.add_argument("-A", "--after", type=int, default=None, metavar="N", help="Context lines after match")
    p_find.add_argument("--lines", metavar="START:END", help="Restrict search to line range (e.g. 20:80)")
    p_find.add_argument("--skip-comments", action="store_true", help="Skip matches inside comments")
    p_find.add_argument("--no-symbol", action="store_true", help="Disable enclosing function/class detection")
    p_find.add_argument("--files-only", "-l", action="store_true", help="Print only matching file paths")
    p_find.add_argument("--max-size", metavar="SIZE", help="Skip files larger than SIZE")
    p_find.add_argument("--modified", metavar="WIN", help="Only files modified within window (e.g. 24h, 7d)")
    p_find.add_argument("--max-results", type=int, default=None, metavar="N", help="Cap match lines (0 = unlimited)")
    p_find.add_argument("--max-per-file", type=int, default=0, metavar="N", help="Cap matches shown per file")
    p_find.add_argument("--max-line-len", type=int, default=None, metavar="N", help="Truncate long lines (0 = no cap)")
    p_find.add_argument("--pick", action="store_true", help="Interactive result picker")
    p_find.add_argument("--fzf", action="store_true", help="Use fzf with --pick when installed")
    p_find.add_argument("--open", action="store_true", help="Open chosen/first match at line:col in editor")
    p_find.add_argument("--copy", action="store_true", help="Copy chosen/first path:line:col to clipboard")
    add_common_scope_args(p_find)
    add_common_output_args(p_find)

    # replace & rename
    for cmd_name, help_txt in (
        ("replace", "Preview (default) or atomically replace content across scoped files"),
        ("rename", "Preview (default) or atomically rename symbol in content + filenames"),
    ):
        p_rep = sub.add_parser(cmd_name, help=help_txt)
        p_rep.add_argument("old", nargs="?", default=None, help="Source literal or regex (optional with --map/--map-file)")
        p_rep.add_argument("new", nargs="?", default=None, help="Replacement string (optional with --map/--map-file)")
        p_rep.add_argument("--regex", "-E", action="store_true", help="Interpret OLD as regex (supports \\1 backreferences)")
        p_rep.add_argument("--ast", action="store_true", help="Structural AST rewrite via ast-grep (keeps all 6 rgx safety layers + atomic undo)")
        p_rep.add_argument("--lang", metavar="LANG", help="Optional ast-grep language override with --ast (e.g. kotlin, swift, py, ts, rs, go)")
        p_rep.add_argument("--word", "-w", action="store_true", help="Match whole identifier boundaries only")
        p_rep.add_argument("--ignore-case", action="store_true", help="Case-insensitive matching")
        p_rep.add_argument("--preserve-case", action="store_true",
                           help="Smart multi-case rename (camelCase, PascalCase, snake_case, SCREAMING_SNAKE, kebab-case)")
        p_rep.add_argument("--map", action="append", metavar="OLD=NEW", help="Multi-pair atomic replacement (repeatable)")
        p_rep.add_argument("--map-file", metavar="FILE", help="JSON or TSV/KEY=VAL mapping file for batch rename")
        p_rep.add_argument("--lines", metavar="START:END", help="Restrict content replacement to line range (e.g. 40:95)")
        p_rep.add_argument("--skip-comments", action="store_true", help="Do not modify matches inside comments")
        p_rep.add_argument("--with-paths", action="store_true", help="Also rename matching filenames (default in `rename`)")
        p_rep.add_argument("--content-only", action="store_true", help="Modify file contents only (overrides `rename` default)")
        p_rep.add_argument("--paths-only", action="store_true", help="Rename matching file/dir names only (skip content)")
        p_rep.add_argument("--include-dirs", action="store_true", help="With --with-paths/--paths-only, also rename matching directories")
        p_rep.add_argument("--apply", action="store_true", help="Apply changes (without --apply, runs as safe dry-run)")
        p_rep.add_argument("-i", "--interactive", action="store_true", help="Confirm each file/rename interactively (with --apply)")
        p_rep.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES_WRITE, metavar="N",
                           help=f"Blast-radius gate: max modified files on --apply (default: {DEFAULT_MAX_FILES_WRITE})")
        p_rep.add_argument("--max-matches", type=int, default=DEFAULT_MAX_MATCHES_WRITE, metavar="N",
                           help=f"Blast-radius gate: max replacements on --apply (default: {DEFAULT_MAX_MATCHES_WRITE})")
        p_rep.add_argument("--allow-broad", action="store_true",
                           help="Explicitly allow writing directly on $HOME root (protected OS/SSH/Library dirs stay blocked)")
        p_rep.add_argument("--require-clean-git", action="store_true",
                           help="Refuse --apply if any target file has uncommitted Git edits")
        add_common_scope_args(p_rep)
        add_common_output_args(p_rep)

    # undo
    p_undo = sub.add_parser("undo", help="Revert a previous --apply transaction safely (verifies SHA-256)")
    p_undo.add_argument("tx_id", nargs="?", default=None, help="Transaction ID or prefix (default: latest active)")
    p_undo.add_argument("--dry-run", action="store_true", help="Verify SHA-256 and preview revert without modifying files")
    p_undo.add_argument("--force", action="store_true", help="Overwrite files even if modified after the transaction")
    p_undo.add_argument("--json", action="store_true", help="Structured JSON output")
    uc = p_undo.add_mutually_exclusive_group()
    uc.add_argument("--color", dest="color", action="store_const", const="always", default="auto")
    uc.add_argument("--no-color", dest="color", action="store_const", const="never")

    # history
    p_hist = sub.add_parser("history", help="List recorded atomic undo transactions")
    p_hist.add_argument("--limit", type=int, default=15, metavar="N", help="Max transactions to display (default: 15)")
    p_hist.add_argument("--json", action="store_true", help="Structured JSON output")
    hc = p_hist.add_mutually_exclusive_group()
    hc.add_argument("--color", dest="color", action="store_const", const="always", default="auto")
    hc.add_argument("--no-color", dest="color", action="store_const", const="never")

    # doctor
    p_doc = sub.add_parser("doctor", help="Check installed companion engines (rg, fd, ast-grep, fzf, Spotlight)")
    p_doc.add_argument("--json", action="store_true", help="Structured JSON output")
    dc = p_doc.add_mutually_exclusive_group()
    dc.add_argument("--color", dest="color", action="store_const", const="always", default="auto")
    dc.add_argument("--no-color", dest="color", action="store_const", const="never")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    parser = build_parser()
    args = parser.parse_args(argv)
    st = make_style(getattr(args, "color", "auto"))
    try:
        cmd = args.subcommand
        if cmd in ("files", "ls", "locate"):
            return cmd_files(args)
        if cmd in ("find", "grep", "search"):
            return cmd_find(args)
        if cmd == "replace":
            return cmd_replace(args, is_rename_cmd=False)
        if cmd == "rename":
            return cmd_replace(args, is_rename_cmd=True)
        if cmd == "undo":
            return cmd_undo(args)
        if cmd == "history":
            return cmd_history(args)
        if cmd == "doctor":
            return cmd_doctor(args)
        return _emit_error(f"Unknown subcommand: {cmd}", getattr(args, "json", False), st)
    except ValueError as exc:
        return _emit_error(str(exc), getattr(args, "json", False), st)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
