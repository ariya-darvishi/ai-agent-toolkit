#!/usr/bin/env python3
"""Heuristic symbol index for Kotlin, Rust, TypeScript and JavaScript. Verify spans in source."""

__version__ = "1.0.0"

import argparse
import os
import re
import sys
from pathlib import Path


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
            if any(rx.match(line) for rx in (KT_DECL, RS_DECL, TS_DECL)) or line.lstrip().startswith(("@", "#[")):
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
            # Check if next non-empty line starts a body or continues expression
            stripped = line.strip()
            if stripped.endswith(")") and (idx + 1 >= len(clean_lines) or not clean_lines[idx + 1].lstrip().startswith(("{", "=", ":"))):
                return idx
        if not saw_body_open and paren_depth == 0 and idx > start_idx + 25:
            return start_idx
    return start_idx


def outline_file(path: Path, include_previews: bool, max_depth: int, st: Style) -> str:
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    ext = path.suffix.lower()
    if ext == ".kt":
        decl_re = KT_DECL
    elif ext == ".rs":
        decl_re = RS_DECL
    elif ext in (".ts", ".tsx", ".js", ".jsx"):
        decl_re = TS_DECL
    else:
        decl_re = KT_DECL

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

    package_line = ""
    import_count = 0
    entries: list[tuple[str, str, str, str]] = []
    skipped_previews = 0
    skipped_preview_lines = 0
    i = 0
    n = len(raw_lines)

    while i < n:
        stripped = raw_lines[i].strip()
        if not package_line and stripped.startswith("package "):
            package_line = stripped
        if stripped.startswith(("import ", "use ")):
            import_count += 1

        if brace_depth_before[i] <= max_depth - 1 and decl_re.match(clean_lines[i]):
            # Collect immediately preceding annotations (e.g. @Composable, @Preview, #[test])
            ann_start = i
            annotations: list[str] = []
            j = i - 1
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

            is_preview = any("Preview" in a for a in annotations)
            end_idx = find_block_end(clean_lines, i)

            if is_preview and not include_previews:
                skipped_previews += 1
                skipped_preview_lines += (end_idx - ann_start + 1)
                i = max(i + 1, end_idx + 1)
                continue

            # Build compact signature (join up to 3 lines if multi-line params, truncated cleanly)
            sig = stripped
            k = i + 1
            while k <= min(i + 4, end_idx) and "(" in sig and ")" not in sig:
                sig += " " + raw_lines[k].strip()
                k += 1
            sig = re.sub(r"\s+", " ", sig)
            if "{" in sig:
                sig = sig.split("{", 1)[0].rstrip()
            if len(sig) > 120:
                sig = sig[:117] + "..."

            tags = ""
            if any("@Composable" in a for a in annotations):
                tags += "@Composable "
            if is_preview:
                tags += "@Preview "

            indent = "  " * brace_depth_before[i]
            span = f"L{ann_start + 1}-L{end_idx + 1}" if end_idx > ann_start else f"L{i + 1}"
            entries.append((indent, span, tags, sig))

            # Skip over leaf function bodies, but descend into class/interface/object/impl/trait bodies
            is_container = bool(re.search(r"\b(class|interface|object|struct|enum|trait|impl|mod)\b", stripped))
            i = i + 1 if is_container else max(i + 1, end_idx + 1)
            continue

        i += 1

    meta_badge = st.dim(f"{n:,} lines · {import_count} imports")
    out = [card_top(f"File Outline · {path}", meta_badge, st, width=76)]
    if package_line:
        out.append(card_row("Package", st.cyan(package_line.removeprefix("package ").strip()), st, 10))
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
        out.append(card_sec(f"Symbols ({len(entries)})", st, width=76))
    if not entries:
        out.append(card_line(st.dim("(no matching declarations found)"), st))
    else:
        for indent, span, tags, sig in entries:
            span_col = st.cyan(f"{span:>10}")
            tag_col = st.yellow(tags) if tags else ""
            out.append(card_line(f"{indent}{span_col} {st.gray('|')} {tag_col}{st.white(sig)}", st))
    sym_word = "symbol" if len(entries) == 1 else "symbols"
    out.append(card_end(st.dim(f"{len(entries)} {sym_word} · approximate spans (verify against source)"), st))
    return "\n".join(out)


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
}
SUPPORTED_EXTS = {".kt", ".rs", ".ts", ".tsx", ".js", ".jsx"}


def iter_source_files(paths: list[Path], exts: set[str]) -> list[Path]:
    found: list[Path] = []
    for p in paths:
        if p.is_file():
            if p.suffix.lower() not in SUPPORTED_EXTS:
                raise SystemExit(f"Unsupported language: {p.suffix}")
            found.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if not child.is_symlink() and child.is_file() and child.suffix.lower() in exts:
                    found.append(child)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compact outline (signatures + line ranges) for large code files or directories."
    )
    parser.add_argument("-V", "--version", action="version", version=f"file-outline {__version__}")
    parser.add_argument("paths", nargs="+", type=Path, help="One or more files or directories (.kt, .rs, .ts/.tsx, .js/.jsx)")
    parser.add_argument("--include-previews", action="store_true", help="Include @Preview functions")
    parser.add_argument("--max-depth", type=int, default=2, help="Max brace nesting depth to outline (default: 2)")
    parser.add_argument("--ext", default="", help="Comma-separated extensions filter for directory mode (e.g. .kt,.rs)")
    parser.add_argument("--color", action="store_const", const="always", dest="color_mode", default="auto", help="Force ANSI colors")
    parser.add_argument("--no-color", action="store_const", const="never", dest="color_mode", help="Disable ANSI colors")
    args = parser.parse_args()
    st = make_style(args.color_mode)

    missing = [p for p in args.paths if not p.exists()]
    if missing:
        for m in missing:
            print(f"Error: Path not found: {m}", file=sys.stderr)
        return 1

    exts = {e.strip().lower() if e.strip().startswith(".") else f".{e.strip().lower()}" for e in args.ext.split(",") if e.strip()} or SUPPORTED_EXTS
    if not exts <= SUPPORTED_EXTS:
        parser.error("Choose from " + ", ".join(sorted(SUPPORTED_EXTS)))
    files = iter_source_files(args.paths, exts)
    if not files:
        print("Error: No matching source files found.", file=sys.stderr)
        return 1

    blocks = [outline_file(f, args.include_previews, max(1, args.max_depth), st) for f in files]
    print("\n\n".join(blocks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
