# file-outline

Compact symbol outline generator (declaration signatures and line ranges) for large source files or directories so coding assistants can read targeted line slices instead of whole files.

Uses **[Universal Ctags](https://ctags.io/) JSON (`--engine auto`, default)** when installed for exact spans across **40+ languages** (Kotlin, Swift, Java, Python, Go, Rust, TypeScript/JS, C#, C/C++, Dart, Ruby, PHP, SQL, etc.) and automatically falls back to a zero-dependency built-in regex engine (`.kt`, `.kts`, `.swift`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`, `.go`) when Universal Ctags is absent.

## Installation & Verification

```sh
# Standalone install (or via unified installer from repo root)
sh tools/file-outline/install.sh
./install.sh --only file-outline

# Ensure binary is on PATH & verify
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
file-outline --version
file-outline --doctor
```

> **macOS note:** macOS ships legacy BSD `/usr/bin/ctags`. Install Universal Ctags (`brew install universal-ctags`) for 40+ language support; without it, `file-outline` automatically uses its zero-dependency built-in regex engine.

You can also run directly from the repository root with zero installation: `python3 tools/file-outline/file-outline.py tools/file-outline/examples/Tiny.kt`. Expect `one` on line 1 and `two` on lines 2–4. Verify with `sh tools/file-outline/examples/outline-slice.sh` (`sed -n '2,4p' tools/file-outline/examples/Tiny.kt`). Read related contracts, callers, and tests when evidence requires them.

## Usage

```sh
file-outline [options] <path> [paths...]
```

### Common Commands

```sh
# Outline a single file, then read only the target slice
file-outline tools/file-outline/examples/Tiny.kt
sed -n '2,4p' tools/file-outline/examples/Tiny.kt

# Check whether Universal Ctags (40+ languages) or regex fallback is active
file-outline --doctor

# Outline a directory filtered by extension & depth
file-outline src/ --ext .kt,.swift,.py --max-depth 3

# Force built-in regex engine or emit structured JSON
file-outline src/ui/HomeScreen.kt --engine regex
file-outline src/BillingClient.swift --json

# Include Kotlin @Preview functions (hidden by default to save tokens)
file-outline src/ui/HomeScreen.kt --include-previews

# Disable ANSI colors when piping output
file-outline src/ui/HomeScreen.kt --no-color
```

## Sample Output

### Outline (`sh tools/file-outline/examples/smoke.sh`)

```text
╭─ File Outline · tools/file-outline/examples/Tiny.kt ─── 4 lines · 0 imports
│          L1 | fun one() = 1
│       L2-L4 | fun two()
╰─ 2 symbols · approximate spans (verify against source)
```

### Targeted Slice (`sh tools/file-outline/examples/outline-slice.sh`)

```kotlin
fun two() {
    println("two")
}
```

## Arguments & Switches

| Argument / Switch | Values / Default | Description |
| --- | --- | --- |
| `paths` | Required (unless `--doctor`) | One or more source files or directories to outline (`.kt/.rs/.ts/.js` built-in; 40+ languages with `universal-ctags`). |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `file-outline` version and exit. |
| `--engine MODE` | `auto` (default), `ctags`, `regex` | Parser backend: `auto` uses Universal Ctags JSON when installed (with regex fallback), `ctags` requires Universal Ctags, `regex` forces built-in heuristics. |
| `--doctor` | Flag | Check whether Universal Ctags is installed and show supported language counts. |
| `--json` | Flag | Output structured JSON (`file`, `engine`, `exact_spans`, `symbols`). |
| `--include-previews` | Flag (default: off) | Include Kotlin `@Preview` functions (skipped by default to keep output compact). |
| `--max-depth MAX_DEPTH` | Integer (default: `2`) | Maximum nesting depth to outline. |
| `--ext EXT` | Comma-separated list | Filter extensions in directory mode (e.g. `--ext .kt,.swift,.py`). |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colors in the outline card output. |

## Bundled Examples (`examples/`)

- [`examples/Tiny.kt`](examples/Tiny.kt) — Synthetic 4-line Kotlin fixture for smoke tests.
- [`examples/smoke.sh`](examples/smoke.sh) — Runs `file-outline.py` on `Tiny.kt`.
- [`examples/outline-slice.sh`](examples/outline-slice.sh) — Slices lines 2–4 from `Tiny.kt` after inspecting the outline.
