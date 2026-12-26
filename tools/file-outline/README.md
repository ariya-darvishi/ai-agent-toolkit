# file-outline

Compact heuristic outline generator (declaration signatures and approximate line ranges) for large source files or directories so coding assistants can read targeted line slices instead of whole files.

From the repository root run `python3 tools/file-outline/file-outline.py tools/file-outline/examples/Tiny.kt`. Expect `one` on line 1 and `two` on lines 2–4. Verify with `sh tools/file-outline/examples/outline-slice.sh` (`sed -n '2,4p' tools/file-outline/examples/Tiny.kt`). Install via `sh tools/file-outline/install.sh` (or `./install.sh --only file-outline`).

This is a heuristic index for Kotlin, Rust, TypeScript, and JavaScript (`.kt`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`). Comments, strings, macros, nesting, and syntax variants can fool it. Read related contracts, callers, and tests when evidence requires them. Use a language parser or IDE for definitive spans.

## Usage

```sh
file-outline [options] <path> [paths...]
```

### Common Commands

```sh
# Outline a single file, then read only the target slice
file-outline tools/file-outline/examples/Tiny.kt
sed -n '2,4p' tools/file-outline/examples/Tiny.kt

# Outline a directory filtered by extension & depth
file-outline src/ --ext .kt,.rs --max-depth 3

# Include Kotlin @Preview functions (hidden by default to save tokens)
file-outline src/ui/HomeScreen.kt --include-previews

# Disable ANSI colors when piping output
file-outline src/ui/HomeScreen.kt --no-color
```

## Sample Output

```text
╭─ File Outline · tools/file-outline/examples/Tiny.kt ─── 4 lines · 0 imports
│          L1 | fun one() = 1
│       L2-L4 | fun two()
╰─ 2 symbols · approximate spans (verify against source)
```

## Arguments & Switches

| Argument / Switch | Values / Default | Description |
| --- | --- | --- |
| `paths` | Required (one or more) | One or more source files or directories to outline (`.kt`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`). |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `file-outline` version and exit. |
| `--include-previews` | Flag (default: off) | Include Kotlin `@Preview` functions (skipped by default to keep output compact). |
| `--max-depth MAX_DEPTH` | Integer (default: `2`) | Maximum brace nesting depth to outline. |
| `--ext EXT` | Comma-separated list (default: all 6 supported) | Filter extensions in directory mode (e.g. `--ext .kt,.rs`). Must be a subset of `.kt`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`. |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colors in the outline card output. |

## Bundled Examples (`examples/`)

- [`examples/Tiny.kt`](examples/Tiny.kt) — Synthetic 4-line Kotlin fixture for smoke tests.
- [`examples/smoke.sh`](examples/smoke.sh) — Runs `file-outline.py` on `Tiny.kt`.
- [`examples/outline-slice.sh`](examples/outline-slice.sh) — Slices lines 2–4 from `Tiny.kt` after inspecting the outline.
