#!/usr/bin/env python3
"""Symbol outline index (signatures + line ranges) with optional Universal Ctags JSON backend and regex fallback."""

__version__ = "1.1.0"

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(text: str) -> int:
    clean = ANSI_RE.sub("", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡") else 1 for c in clean)


class Style:
    """Zero-dependency ANSI styler (auto-enabled on TTY, plain Unicode otherwise)."""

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
    def white(self, s: str) -> str: return self._wrap("1;37", s)


def make_style(color_mode: str) -> Style:
    if color_mode == "always":
        return Style(True)
    if color_mode == "never":
        return Style(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return Style(is_tty and not no_color)


def card_top(title: str, right_text: str, st: Style, width: int = 76) -> str:
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title: str, st: Style, width: int = 76) -> str:
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_row(label: str, value: str, st: Style, label_w: int = 10) -> str:
    return f"{st.gray('│')}  {st.dim(f'{label:<{label_w}}')} {value}"


def card_line(text: str, st: Style) -> str:
    return f"{st.gray('│')}  {text}"


def card_end(text: str, st: Style) -> str:
    return f"{st.gray('╰─')} {text}"


KT_DECL = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?:(?:public|private|internal|protected|override|open|abstract|final|sealed|data|enum|value|inline|suspend|actual|expect|operator|infix|tailrec|external|companion)\s+)*"
    r"(?:class|interface|object|fun|typealias)\b"
)
RS_DECL = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?"
    r"(?:struct|enum|trait|impl|fn|mod|type)\b"
)
TS_DECL = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:(?:function|class|interface|type|enum)\b|(?:const|let)\s+[A-Za-z_][A-Za-z0-9_]*\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)\s*=>)"
)
SWIFT_DECL = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?:(?:public|private|fileprivate|internal|open|final|static|class|override|mutating|nonmutating|async|indirect|convenience|required|nonisolated|distributed)\s+)*"
    r"(?:(?:struct|class|actor|enum|protocol|extension|func|typealias)\b|init\??\s*\()"
)
GO_DECL = re.compile(
    r"^(?P<indent>[ \t]*)(?:func\b|type\s+[A-Za-z_][A-Za-z0-9_]*\s+(?:struct|interface)\b)"
)
JAVA_CS_DECL = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?:(?:public|private|protected|internal|static|final|sealed|abstract|virtual|override|async|partial|readonly|extern|synchronized|default)\s+)*"
    r"(?:class|interface|enum|record|struct)\b"
)

REGEX_EXTS = {".kt", ".kts", ".swift", ".rs", ".ts", ".tsx", ".js", ".jsx", ".go"}
BRACE_LANG_EXTS = {
    ".kt", ".kts", ".java", ".swift", ".rs", ".ts", ".tsx", ".js", ".jsx",
    ".mjs", ".cjs", ".cs", ".go", ".c", ".h", ".cc", ".cpp", ".hpp",
    ".m", ".mm", ".dart", ".php", ".scala", ".zig", ".groovy",
}
DEFAULT_DIR_EXTS = {
    ".kt", ".kts", ".java", ".swift", ".py", ".go", ".rs",
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".cs",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".dart", ".rb", ".php", ".scala", ".sql",
}
CTAGS_EXTS = DEFAULT_DIR_EXTS | {
    ".m", ".mm", ".sh", ".bash", ".zsh", ".lua", ".ex", ".exs",
    ".zig", ".proto", ".tf", ".groovy", ".r", ".pl", ".vue", ".svelte",
}

STRUCTURAL_CTAGS_KINDS = frozenset({
    "class", "interface", "object", "struct", "enum", "trait", "impl",
    "implementation", "function", "method", "func", "subroutine", "procedure",
    "constructor", "destructor", "module", "namespace", "protocol", "extension",
    "type", "typedef", "typealias", "talias", "methodspec", "generator",
    "union", "record", "macro", "component",
    "table", "view", "trigger", "target", "singletonmethod", "category",
    "actor", "event", "delegate", "message", "service", "rpc", "resource",
})

_CTAGS_CACHE: tuple[bool, str | None] = (False, None)


def find_universal_ctags() -> str | None:
    """Locate Universal Ctags (strictly rejecting macOS BSD /usr/bin/ctags)."""
    global _CTAGS_CACHE
    if _CTAGS_CACHE[0]:
        return _CTAGS_CACHE[1]

    candidates: list[str] = []
    for name in ("universal-ctags", "uctags", "ctags"):
        found = shutil.which(name)
        if found and found not in candidates:
            candidates.append(found)
    for fallback in ("/opt/homebrew/bin/ctags", "/usr/local/bin/ctags"):
        if os.path.isfile(fallback) and os.access(fallback, os.X_OK) and fallback not in candidates:
            candidates.append(fallback)

    for cand in candidates:
        try:
            proc = subprocess.run(
                [cand, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0 and "Universal Ctags" in (proc.stdout + proc.stderr):
                _CTAGS_CACHE = (True, cand)
                return cand
        except (OSError, subprocess.SubprocessError):
            continue

    _CTAGS_CACHE = (True, None)
    return None


def strip_strings_and_comments(line: str, in_block_comment: bool) -> tuple[str, bool]:
    out = []
    i = 0
    n = len(line)
    in_str = None
    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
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
        if ch == "/" and nxt == "/":
            break
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), in_block_comment


def find_block_end(clean_lines: list[str], start_idx: int) -> int:
    paren_depth = 0
    saw_paren = False
    brace_depth = 0
    saw_body_open = False
    for idx in range(start_idx, len(clean_lines)):
        line = clean_lines[idx]
        # An expression-bodied function must not absorb the following declaration.
        if idx > start_idx and not saw_body_open and not paren_depth:
            if any(rx.match(line) for rx in (KT_DECL, RS_DECL, TS_DECL, SWIFT_DECL, GO_DECL, JAVA_CS_DECL)) or line.lstrip().startswith(("@", "#[")):
                return max(start_idx, idx - 1)
        for ch in line:
            if not saw_body_open:
                if ch == "(":
                    paren_depth += 1
                    saw_paren = True
                elif ch == ")" and paren_depth > 0:
                    paren_depth -= 1
                elif ch == "{" and paren_depth == 0:
                    brace_depth = 1
                    saw_body_open = True
                elif ch == ";" and paren_depth == 0 and idx >= start_idx:
                    return idx
            else:
                if ch == "{":
                    brace_depth += 1
                elif ch == "}":
                    brace_depth -= 1
                    if brace_depth <= 0:
                        return idx
        # Handle single-expression declarations (`fun x() = ...` or `data class Foo(...)` without body braces)
        if not saw_body_open and saw_paren and paren_depth == 0 and idx >= start_idx:
            stripped = line.strip()
            if stripped.endswith(")") and (idx + 1 >= len(clean_lines) or not clean_lines[idx + 1].lstrip().startswith(("{", "=", ":"))):
                return idx
        if not saw_body_open and paren_depth == 0 and idx > start_idx + 25:
            return start_idx
    return start_idx


def _collect_annotations(raw_lines: list[str], decl_idx: int) -> tuple[int, list[str]]:
    ann_start = decl_idx
    annotations: list[str] = []
    j = decl_idx - 1
    while j >= 0:
        prev = raw_lines[j].strip()
        if prev.startswith(("@", "#[")):
            annotations.append(prev)
            ann_start = j
            j -= 1
        elif prev == "":
            j -= 1
        else:
            break
    annotations.reverse()
    return ann_start, annotations


def _build_signature(raw_lines: list[str], start_idx: int, end_idx: int) -> str:
    sig = raw_lines[start_idx].strip()
    k = start_idx + 1
    while k <= min(start_idx + 4, end_idx, len(raw_lines) - 1) and "(" in sig and ")" not in sig:
        sig += " " + raw_lines[k].strip()
        k += 1
    sig = re.sub(r"\s+", " ", sig)
    if "{" in sig:
        sig = sig.split("{", 1)[0].rstrip()
    if len(sig) > 120:
        sig = sig[:117] + "..."
    return sig


def _scan_header_meta(raw_lines: list[str]) -> tuple[str, int]:
    package_line = ""
    import_count = 0
    for line in raw_lines:
        stripped = line.strip()
        if not package_line and stripped.startswith(("package ", "namespace ")):
            package_line = stripped
        if stripped.startswith(("import ", "use ", "from ", "using ", "#include ")):
            import_count += 1
    return package_line, import_count


def _extract_regex_outline(path: Path, raw_lines: list[str], include_previews: bool, max_depth: int) -> dict[str, Any]:
    ext = path.suffix.lower()
    if ext in (".kt", ".kts"):
        decl_re = KT_DECL
    elif ext == ".swift":
        decl_re = SWIFT_DECL
    elif ext == ".rs":
        decl_re = RS_DECL
    elif ext in (".ts", ".tsx", ".js", ".jsx"):
        decl_re = TS_DECL
    elif ext == ".go":
        decl_re = GO_DECL
    else:
        decl_re = JAVA_CS_DECL

    clean_lines: list[str] = []
    in_bc = False
    for line in raw_lines:
        cleaned, in_bc = strip_strings_and_comments(line, in_bc)
        clean_lines.append(cleaned)

    brace_depth_before: list[int] = []
    depth = 0
    for cl in clean_lines:
        brace_depth_before.append(depth)
        depth += cl.count("{") - cl.count("}")
        if depth < 0:
            depth = 0

    package_line, import_count = _scan_header_meta(raw_lines)
    symbols: list[dict[str, Any]] = []
    skipped_previews = 0
    skipped_preview_lines = 0
    i = 0
    n = len(raw_lines)

    while i < n:
        stripped = raw_lines[i].strip()
        if brace_depth_before[i] <= max_depth - 1 and decl_re.match(clean_lines[i]):
            ann_start, annotations = _collect_annotations(raw_lines, i)
            is_preview = any("Preview" in a for a in annotations)
            end_idx = find_block_end(clean_lines, i)

            if is_preview and not include_previews:
                skipped_previews += 1
                skipped_preview_lines += (end_idx - ann_start + 1)
                i = max(i + 1, end_idx + 1)
                continue

            sig = _build_signature(raw_lines, i, end_idx)
            tags = []
            if any("@Composable" in a for a in annotations):
                tags.append("@Composable")
            if is_preview:
                tags.append("@Preview")

            symbols.append({
                "start": ann_start + 1,
                "end": end_idx + 1,
                "depth": brace_depth_before[i],
                "kind": "",
                "tags": tags,
                "signature": sig,
            })

            is_container = bool(re.search(r"\b(class|interface|object|struct|enum|trait|impl|mod|actor|protocol|extension)\b", stripped))
            i = i + 1 if is_container else max(i + 1, end_idx + 1)
            continue

        i += 1

    return {
        "file": str(path),
        "engine": "regex",
        "exact_spans": False,
        "lines": n,
        "imports": import_count,
        "package": package_line,
        "skipped_previews": skipped_previews,
        "skipped_preview_lines": skipped_preview_lines,
        "symbols": symbols,
    }


def _extract_ctags_outline(
    path: Path,
    raw_lines: list[str],
    ctags_bin: str,
    include_previews: bool,
    max_depth: int,
) -> dict[str, Any] | None:
    try:
        proc = subprocess.run(
            [
                ctags_bin,
                "--output-format=json",
                "--fields=+neSKl",
                "--map-TypeScript=+.tsx",
                "--extras=-q",
                "--sort=no",
                "-o",
                "-",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None

    ext = path.suffix.lower()
    n = len(raw_lines)
    clean_lines: list[str] | None = None
    if ext in BRACE_LANG_EXTS:
        clean_lines = []
        in_bc = False
        for line in raw_lines:
            cleaned, in_bc = strip_strings_and_comments(line, in_bc)
            clean_lines.append(cleaned)

    parsed_objs: list[dict[str, Any]] = []
    pkg_prefixes: set[str] = set()
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("_type") != "tag":
            continue
        if str(obj.get("kind") or "").lower() in ("package", "namespace") and obj.get("name"):
            pkg_prefixes.add(str(obj["name"]))
        parsed_objs.append(obj)

    raw_tags: list[dict[str, Any]] = []
    for obj in parsed_objs:
        line_no = obj.get("line")
        if not isinstance(line_no, int) or line_no < 1 or line_no > n:
            continue
        kind = str(obj.get("kind") or "").lower()
        lang = str(obj.get("language") or "")
        src_line = raw_lines[line_no - 1]
        is_ts_arrow = lang in ("TypeScript", "JavaScript") and kind in ("constant", "variable") and "=>" in src_line
        is_callable_member = kind == "member" and (bool(obj.get("signature")) or re.match(r"^\s*(?:async\s+)?(?:def|func|fun)\b", src_line))
        if kind not in STRUCTURAL_CTAGS_KINDS and not is_ts_arrow and not is_callable_member:
            continue
        scope = str(obj.get("scope") or "")
        scope_kind = str(obj.get("scopeKind") or "").lower()
        if scope_kind in ("package", "namespace"):
            scope = ""
        elif scope:
            for pref in pkg_prefixes:
                for sep in (".", "::", "/"):
                    if scope.startswith(pref + sep):
                        scope = scope[len(pref) + len(sep):]
                        break
        depth = len([p for p in re.split(r"(?:\.|::|/)", scope) if p]) if scope else 0
        if depth > max_depth - 1:
            continue
        end_no = obj.get("end")
        if isinstance(end_no, int) and end_no >= line_no:
            exact = True
            end_idx = min(n - 1, end_no - 1)
        elif clean_lines is not None:
            exact = False
            end_idx = find_block_end(clean_lines, line_no - 1)
        else:
            exact = False
            end_idx = line_no - 1
        raw_tags.append({
            "line_idx": line_no - 1,
            "end_idx": end_idx,
            "exact": exact,
            "depth": depth,
            "kind": kind,
            "name": str(obj.get("name") or ""),
        })

    if not raw_tags:
        return None

    raw_tags.sort(key=lambda t: (t["line_idx"], t["depth"], t["name"]))
    package_line, import_count = _scan_header_meta(raw_lines)
    symbols: list[dict[str, Any]] = []
    skipped_previews = 0
    skipped_preview_lines = 0
    skipped_ranges: list[tuple[int, int]] = []
    seen_keys: set[tuple[int, str]] = set()
    any_exact = False

    for tag in raw_tags:
        idx = tag["line_idx"]
        if any(lo <= idx <= hi for lo, hi in skipped_ranges):
            continue
        key = (idx, tag["name"])
        if key in seen_keys:
            continue
        seen_keys.add(key)

        ann_start, annotations = _collect_annotations(raw_lines, idx)
        is_preview = any("Preview" in a for a in annotations)
        end_idx = max(idx, tag["end_idx"])

        if is_preview and not include_previews:
            skipped_previews += 1
            skipped_preview_lines += (end_idx - ann_start + 1)
            skipped_ranges.append((ann_start, end_idx))
            continue

        sig = _build_signature(raw_lines, idx, end_idx)
        tags = []
        if any("@Composable" in a for a in annotations):
            tags.append("@Composable")
        if is_preview:
            tags.append("@Preview")
        if tag["exact"]:
            any_exact = True

        symbols.append({
            "start": ann_start + 1,
            "end": end_idx + 1,
            "depth": tag["depth"],
            "kind": tag["kind"],
            "tags": tags,
            "signature": sig,
        })

    return {
        "file": str(path),
        "engine": "universal-ctags",
        "exact_spans": any_exact,
        "lines": n,
        "imports": import_count,
        "package": package_line,
        "skipped_previews": skipped_previews,
        "skipped_preview_lines": skipped_preview_lines,
        "symbols": symbols,
    }


def analyze_file(
    path: Path,
    include_previews: bool,
    max_depth: int,
    engine: str = "auto",
    ctags_bin: str | None = None,
) -> dict[str, Any]:
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    ext = path.suffix.lower()

    if engine in ("auto", "ctags") and ctags_bin:
        ctags_res = _extract_ctags_outline(path, raw_lines, ctags_bin, include_previews, max_depth)
        if ctags_res is not None:
            return ctags_res
        if engine == "ctags" and ext not in REGEX_EXTS:
            package_line, import_count = _scan_header_meta(raw_lines)
            return {
                "file": str(path),
                "engine": "universal-ctags",
                "exact_spans": True,
                "lines": len(raw_lines),
                "imports": import_count,
                "package": package_line,
                "skipped_previews": 0,
                "skipped_preview_lines": 0,
                "symbols": [],
            }

    if ext in REGEX_EXTS:
        return _extract_regex_outline(path, raw_lines, include_previews, max_depth)

    package_line, import_count = _scan_header_meta(raw_lines)
    return {
        "file": str(path),
        "engine": "universal-ctags" if ctags_bin else "regex",
        "exact_spans": bool(ctags_bin),
        "lines": len(raw_lines),
        "imports": import_count,
        "package": package_line,
        "skipped_previews": 0,
        "skipped_preview_lines": 0,
        "symbols": [],
    }


def render_outline_card(data: dict[str, Any], st: Style) -> str:
    n = data["lines"]
    import_count = data["imports"]
    package_line = data["package"]
    skipped_previews = data["skipped_previews"]
    skipped_preview_lines = data["skipped_preview_lines"]
    symbols = data["symbols"]
    engine = data["engine"]

    meta_badge = st.dim(f"{n:,} lines · {import_count} imports · {engine}")
    out = [card_top(f"File Outline · {data['file']}", meta_badge, st, width=76)]
    if package_line:
        pkg_val = re.sub(r"^(?:package|namespace)\s+", "", package_line).strip()
        out.append(card_row("Package", st.cyan(pkg_val), st, 10))
    if skipped_previews:
        out.append(
            card_row(
                "Previews",
                st.yellow(f"{skipped_previews} @Preview skipped ({skipped_preview_lines} lines · --include-previews)"),
                st,
                10,
            )
        )
    if package_line or skipped_previews:
        out.append(card_sec(f"Symbols ({len(symbols)})", st, width=76))
    if not symbols:
        out.append(card_line(st.dim("(no matching declarations found)"), st))
    else:
        for sym in symbols:
            indent = "  " * sym["depth"]
            start, end = sym["start"], sym["end"]
            span = f"L{start}-L{end}" if end > start else f"L{start}"
            span_col = st.cyan(f"{span:>10}")
            tags_str = (" ".join(sym["tags"]) + " ") if sym["tags"] else ""
            tag_col = st.yellow(tags_str) if tags_str else ""
            out.append(card_line(f"{indent}{span_col} {st.gray('|')} {tag_col}{st.white(sym['signature'])}", st))
    sym_word = "symbol" if len(symbols) == 1 else "symbols"
    span_note = "exact ctags spans" if data.get("exact_spans") else "approximate spans (verify against source)"
    out.append(card_end(st.dim(f"{len(symbols)} {sym_word} · {engine} · {span_note}"), st))
    return "\n".join(out)


def outline_file(
    path: Path,
    include_previews: bool,
    max_depth: int,
    st: Style,
    engine: str = "auto",
    ctags_bin: str | None = None,
) -> str:
    data = analyze_file(path, include_previews, max_depth, engine=engine, ctags_bin=ctags_bin)
    return render_outline_card(data, st)


SKIP_DIRS = {
    ".git",
    ".gradle",
    ".idea",
    ".next",
    "build",
    "dist",
    "node_modules",
    "out",
    "target",
    "__pycache__",
    "DerivedData",
    "Pods",
    ".venv",
    "venv",
}
SUPPORTED_EXTS = REGEX_EXTS


def iter_source_files(paths: list[Path], exts: set[str], allowed_file_exts: set[str], has_ctags: bool) -> list[Path]:
    found: list[Path] = []
    for p in paths:
        if p.is_file():
            ext = p.suffix.lower()
            if ext not in allowed_file_exts:
                hint = "" if has_ctags else " (install `universal-ctags` for 40+ languages)"
                raise SystemExit(f"Unsupported language: {p.suffix}{hint}")
            found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if not child.is_symlink() and child.is_file() and child.suffix.lower() in exts:
                    found.append(child)
    return found


def main() -> int:
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    parser = argparse.ArgumentParser(
        description="Compact outline (signatures + line ranges) for large code files or directories."
    )
    parser.add_argument("-V", "--version", action="version", version=f"file-outline {__version__}")
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="One or more files or directories (.kt/.rs/.ts/.js built-in; 40+ languages with universal-ctags)",
    )
    parser.add_argument("--include-previews", action="store_true", help="Include @Preview functions")
    parser.add_argument("--max-depth", type=int, default=2, help="Max nesting depth to outline (default: 2)")
    parser.add_argument("--ext", default="", help="Comma-separated extensions filter for directory mode (e.g. .kt,.swift,.py)")
    parser.add_argument(
        "--engine",
        choices=("auto", "ctags", "regex"),
        default="auto",
        help="Parser engine: auto (universal-ctags if installed, else regex), ctags, or regex",
    )
    parser.add_argument("--doctor", action="store_true", help="Check available parser engines and supported language count")
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    parser.add_argument("--color", action="store_const", const="always", dest="color_mode", default="auto", help="Force ANSI colors")
    parser.add_argument("--no-color", action="store_const", const="never", dest="color_mode", help="Disable ANSI colors")
    args = parser.parse_args()
    st = make_style(args.color_mode)

    ctags_bin = None if args.engine == "regex" else find_universal_ctags()

    if args.doctor:
        detected = find_universal_ctags()
        payload = {
            "version": __version__,
            "universal_ctags": detected,
            "active_engine": "universal-ctags" if detected else "regex",
            "regex_extensions": sorted(REGEX_EXTS),
            "ctags_extensions_count": len(CTAGS_EXTS),
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            badge = st.green("🟢 UNIVERSAL-CTAGS READY") if detected else st.yellow("🟡 REGEX FALLBACK")
            print(card_top("File Outline · Doctor", badge, st, width=76))
            ctags_val = st.green(f"✓ {detected}") if detected else st.yellow("○ missing (brew install universal-ctags)")
            print(card_row("ctags", ctags_val, st, 10))
            print(card_row("Regex", st.cyan(", ".join(sorted(REGEX_EXTS))), st, 10))
            print(card_row("Languages", st.white(f"{len(CTAGS_EXTS)} extensions with universal-ctags · {len(REGEX_EXTS)} built-in regex"), st, 10))
            print(card_end(st.dim("💡 Use --engine regex to force built-in mode or --json for machine output."), st))
        return 0

    if not args.paths:
        parser.error("the following arguments are required: paths (or pass --doctor)")

    if args.engine == "ctags" and not ctags_bin:
        print("Error: --engine ctags requested, but Universal Ctags was not found (brew install universal-ctags).", file=sys.stderr)
        return 1

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for m in missing:
            print(f"Error: Path not found: {m}", file=sys.stderr)
        return 1

    allowed_exts = CTAGS_EXTS if ctags_bin else REGEX_EXTS
    default_dir_exts = DEFAULT_DIR_EXTS if ctags_bin else REGEX_EXTS
    exts = {e.strip().lower() if e.strip().startswith(".") else f".{e.strip().lower()}" for e in args.ext.split(",") if e.strip()} or default_dir_exts
    if not exts <= allowed_exts:
        parser.error("Choose from " + ", ".join(sorted(allowed_exts)))

    files = iter_source_files(args.paths, exts, allowed_exts, has_ctags=bool(ctags_bin))
    if not files:
        print("Error: No matching source files found.", file=sys.stderr)
        return 1

    results = [analyze_file(f, args.include_previews, max(1, args.max_depth), engine=args.engine, ctags_bin=ctags_bin) for f in files]
    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(render_outline_card(r, st) for r in results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
