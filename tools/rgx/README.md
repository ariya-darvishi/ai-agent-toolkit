# `rgx` — Fast File/Content Search & Safe Atomic Rename CLI

Zero-dependency, offline Python 3.9+ CLI built on **[ripgrep](https://github.com/BurntSushi/ripgrep) (`rg`)** (with automatic pure-Python stdlib fallback when `rg` is unavailable) + companion **Agent Skill (`SKILL.md`)**.

Designed to work in **both** modes:
- **Plain terminal (0 tokens, no AI agent required):** rich ANSI Unicode cards, clickable `path:line:col`, highlighted matches, enclosing symbol hints (`in fun ...` / `in class ...`), colored diffs, interactive confirmation (`-i`), and quick picker (`--pick`, `--open`, `--copy`).
- **With AI coding agents (Antigravity, Claude Code, Cursor, Codex):** progressive-disclosure `--summary`, token-budgeted `--compact` (`--max-results`, `--max-line-len`), deterministic `--json`, and strict dry-run-first rename workflows.

---

## Requirements & Installation (Plain Terminal, CLI Agents & IDE Agent Sessions)

### Prerequisites

| Requirement | Status | Notes |
| --- | --- | --- |
| **Python 3.9+** | **Required** | Uses Python's standard library only — zero `pip` packages. (`./install.sh --only rgx` works on stock macOS Python 3.9+.) |
| **`ripgrep` (`rg`)** | **Recommended** | Fast primary search engine (`brew install ripgrep` on macOS · `sudo apt install ripgrep` on Ubuntu). If absent, `rgx` automatically falls back to pure-Python stdlib. |
| **`git`** | Optional | Enables dirty-working-tree warnings and `--require-clean-git`. |
| **`fd` & `ast-grep`** | Optional (Recommended) | `fd` accelerates disk-wide `rgx files` 5–10× (`brew install fd`); `ast-grep` enables structural AST `--ast` search & rewrite that ignores comments/strings while keeping all 6 `rgx` safety gates + atomic `undo` (`brew install ast-grep`). Check status with `rgx doctor`. |
| **`fzf` / `pbcopy` / `wl-copy` / `xclip`** | Optional | Enables `--pick --fzf` fuzzy picker and `--copy` clipboard support. macOS `--spotlight` uses built-in `mdfind` (no install needed). |

### 1. Plain Terminal Without Any AI Agent (0 Tokens)

You only need the **`rgx` binary** on your `PATH` (no `SKILL.md`, no MCP server, no AI client):

```sh
# Install CLI binary only (defaults to ~/.local/share/token-guide-v2/bin/rgx)
./install.sh --only rgx --clients cli

# Or install directly into ~/.local/bin/rgx (recommended if ~/.local/bin is already on PATH)
TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients cli

# Ensure bin directory is in ~/.zshrc or ~/.bashrc, then verify:
export PATH="$HOME/.local/bin:$HOME/.local/share/token-guide-v2/bin:$PATH"
rgx --version
```

You can also run directly from a clone with zero installation: `python3 tools/rgx/rgx.py --help`.

### 2. Terminal CLI Agents (Claude Code CLI, Antigravity CLI `agy`, Codex CLI)

Terminal agents need **both** (1) the `rgx` CLI binary on `PATH` (so their shell tool can execute `rgx`) **and** (2) the `rgx` Agent Skill (`SKILL.md`) installed in the client's skill directory:

| Terminal CLI Agent | Install Command (CLI + Skill) | Installed Skill Path | How to Use Inside CLI Session |
| --- | --- | --- | --- |
| **Claude Code CLI (`claude`)** | `TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients claude` | `~/.claude/skills/rgx/SKILL.md` | Automatic when searching/renaming, or invoke explicitly via `/rgx` |
| **Antigravity CLI (`agy`)** | `TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients agy` | `~/.gemini/config/skills/rgx/SKILL.md` | Shared with Antigravity App; ask to use `rgx` (`--summary`/`--compact` + dry-run) |
| **Codex CLI (`codex`)** | `TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients codex` | `~/.agents/skills/rgx/SKILL.md` | Ask to use `rgx` via shell tool (`--compact` / `--json`) |

### 3. Inside GUI / IDE Agent Sessions (Antigravity App & Cursor)

GUI/IDE agents run commands inside a non-interactive or login subshell and read skills from their client skill folder:

| IDE / GUI Agent | Install Command (CLI + Skill) | Installed Skill Path | Extra Requirement for IDE Sessions |
| --- | --- | --- | --- |
| **Antigravity App** | `TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients agy` | `~/.gemini/config/skills/rgx/SKILL.md` | Ensure `~/.local/bin` (or `$TOKEN_GUIDE_HOME/bin`) is exported in `~/.zshrc` / `~/.bashrc` so the agent's shell tool finds `rgx`; start a new chat or reload skills after installing. |
| **Cursor** | `TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients cursor` | `~/.cursor/skills/rgx/SKILL.md` | Ensure `rgx` is in your shell profile `PATH` and reload the Cursor window if a terminal session was already open. |

### One-Command Install for Everything (All 4 Clients + Plain Terminal)

```sh
# Install CLI into ~/.local/bin/rgx + Skill for Antigravity, Cursor, Claude Code & Codex
TOKEN_GUIDE_HOME="$HOME/.local" ./install.sh --only rgx --clients all

# Verify CLI binary and all installed skills
command -v rgx && rgx --version
ls -1 ~/.gemini/config/skills/rgx/SKILL.md ~/.cursor/skills/rgx/SKILL.md ~/.claude/skills/rgx/SKILL.md ~/.agents/skills/rgx/SKILL.md
```

> **Tip (Project-Level Consistency):** Optionally mention `rgx` in your repo's `AGENTS.md` / `CLAUDE.md` so any agent session prefers `rgx find --compact` and dry-run `rgx rename` over raw `grep` or unsafe `sed -i`. Pass `--force` when upgrading an existing installation.

---

## Sample Output

Command: `sh tools/rgx/examples/smoke.sh` (`files`, package-scoped `find`, and `--preserve-case` dry-run `rename` on synthetic Kotlin/Swift fixtures)

```text
╭─ rgx files ──────────────────────────────────────────────────── 2 found · rg
│  Scope       tools/rgx/examples/demo-workspace
│  Pattern     *Billing*
├─ Matches (2) ───────────────────────────────────────────────────────────────
│    240B  2026-12-30 12:55  tools/rgx/examples/demo-workspace/android-app/src/main/kotlin/com/demo/billing/BillingService.kt
│    150B  2026-12-30 12:55  tools/rgx/examples/demo-workspace/ios-kit/Sources/BillingKit/BillingClient.swift
╰─ ✓ 2 item(s)

╭─ rgx find ───────────────────────────────── 2 hits · 2 files · scoped-python
│  Query       'loadUserProfile' (literal)
│  Package     com.demo.billing (+importers)
├─ tools/rgx/examples/demo-workspace/android-app/src/main/kotlin/com/demo/app/CheckoutScreen.kt (1) ───
│      6:46  │     fun render(id: String): String = service.loadUserProfile(id)  in fun render
├─ tools/rgx/examples/demo-workspace/android-app/src/main/kotlin/com/demo/billing/BillingService.kt (1) ───
│      5:9   │     fun loadUserProfile(userProfileId: String): String {  in fun loadUserProfile
╰─ ✓ 2 hit(s) in 2 file(s)

╭─ rgx rename ───────────────────────────────────── DRY-RUN (0 bytes modified)
│  Mapping     userProfile→accountSettings, UserProfile→AccountSettings, user_profile→account_settings, USER_PROFILE→ACCOUNT_SETTINGS, user-profile→account-settings (+2 more)
│  Impact      8 replacement(s) in 2 file(s)
│  Comments    ⚠ 1 hit(s) inside comments (use --skip-comments to skip)
├─ Content Changes (2 file(s)) ───────────────────────────────────────────────
│  tools/rgx/examples/demo-workspace/android-app/src/main/kotlin/com/demo/app/CheckoutScreen.kt  1 hit(s)
│    @@ -4,4 +4,4 @@
│     class CheckoutScreen(private val service: BillingService) {
│    -    fun render(id: String): String = service.loadUserProfile(id)
│    +    fun render(id: String): String = service.loadAccountSettings(id)
│     }
│  tools/rgx/examples/demo-workspace/android-app/src/main/kotlin/com/demo/billing/BillingService.kt  7 hit(s)  (1 in comments)
│    @@ -2,8 +2,8 @@
│     class BillingService {
│    -    // Legacy userProfile helper comment
│    -    fun loadUserProfile(userProfileId: String): String {
│    -        val user_profile = "user-profile:$userProfileId"
│    -        return user_profile
│    +    // Legacy accountSettings helper comment
│    +    fun loadAccountSettings(accountSettingsId: String): String {
│    +        val account_settings = "account-settings:$accountSettingsId"
│    +        return account_settings
│         }
│     }
╰─ 💡 Dry-run only — re-run with --apply (or --apply -i) to write changes.
```

---

## Quick Examples

```sh
# 1. Find any file anywhere on disk (current dir, $HOME, or whole system)
rgx files "*Billing*" --in ~/Projects
rgx files "Config.kt" --home
rgx files "*Invoice*" --system --spotlight          # macOS instant Spotlight fast-path

# 2. Find content + exact path:line:col + enclosing function/class + context
rgx find "calculateTax" --in src/ -C 2
rgx find "BASE_URL" --in service-a service-b --name "Config.kt"
rgx find "retry" --package com.demo.billing --with-importers
rgx find "status" --in src/Order.kt --lines 40:120 --skip-comments

# 3. Preview (dry-run by default — 0 bytes written) then atomically replace
rgx replace OldUrl NewUrl --in service-a service-b --name "Config.kt"
rgx replace OldUrl NewUrl --in service-a service-b --name "Config.kt" --apply

# 4. Smart case-preserving rename (content + filenames together!)
#    Replaces userProfile, UserProfile, user_profile, USER_PROFILE, user-profile in one pass
rgx rename userProfile accountSettings --package com.demo.billing --preserve-case --apply

# 5. Multi-pair non-chaining batch replace in one atomic transaction
rgx replace --map OldA=NewA --map OldB=NewB --in src/ --word --apply

# 6. Inspect history and revert cleanly (SHA-256 verified)
rgx history
rgx undo --dry-run
rgx undo
```

---

## 6-Layer Safety Architecture

1. **Dry-run by default:** `replace` and `rename` never write a single byte without `--apply`.
2. **Protected system & sensitive path hard-block:** Writes are unconditionally blocked on `/`, `/System`, `/Library`, `/usr`, `/bin`, `/sbin`, `/etc`, `/Applications`, `/dev`, `/proc`, `/sys`, `/var/{db,log,lib,...}`, `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.kube`, `~/Library`, and any `.git`/`.hg`/`.svn` directory. Direct writes on `$HOME` require explicit `--allow-broad` (while sensitive subdirs remain blocked).
3. **Blast-radius gates:** `--apply` defaults to `--max-files 100` and `--max-matches 2000`. Exceeding either stops cleanly until raised explicitly.
4. **Binary, symlink, permission & line-ending safety:** Binary/non-UTF-8 files and symlinks are skipped on write; original `chmod` mode, UTF-8 BOM, and `LF`/`CRLF` endings are preserved; writes use sibling temp files + `fsync` + `os.replace()`.
5. **Collision & Git awareness:** Path renames (`--with-paths` / `rename`) abort before writing if any destination already exists, warn on dirty Git files, and support `--require-clean-git`.
6. **Atomic SHA-256 undo journal:** Every `--apply` snapshots original blobs outside the repo (`${RGX_STATE_DIR:-~/.local/state/ai-agent-toolkit/rgx}/undo/<tx-id>/`). `rgx undo` verifies current file SHA-256 hashes before reverting so newer manual edits are never silently overwritten without `--force`.

---

## Supported Ecosystems (`--package` & `--module`)

| Ecosystem | `--package` / `--module` Detection |
| --- | --- |
| **Android / Kotlin / Java** | `package com.app.pkg` (+ subpackages), `.../com/app/pkg/` paths, Gradle `:feature:billing` modules (`build.gradle(.kts)`), `import` tracking with `--with-importers` |
| **Swift / iOS** | SwiftPM `Package.swift` `Sources/<Target>` / `Tests/<Target>Tests`, Xcode module dirs, `import` / `@testable import` with `--with-importers` |
| **Python** | Dotted packages (`pkg.sub`), `pyproject.toml` `name`, `__init__.py` dirs, `import` / `from ... import` with `--with-importers` |
| **TypeScript / JavaScript** | `package.json` `"name"` (including `@scope/pkg`), `import ... from` / `require()` with `--with-importers` |
| **Rust** | `Cargo.toml` `[package] name`, `src/<mod>.rs`, `use crate::` with `--with-importers` |
| **Go** | `package <name>`, `go.mod` module paths, Go import paths with `--with-importers` |

---

## Commands & Key Switches

| Subcommand | Aliases | Key Switches |
| --- | --- | --- |
| `rgx files [PATTERN]` | `ls`, `locate` | `--in PATH...`, `--home`, `--system`, `--spotlight`, `--package`, `--module`, `--ext`, `--type`, `--name`, `--glob`, `--exclude`, `--dirs-only`, `--include-dirs`, `--min-size`, `--max-size`, `--modified 7d`, `--sort path\|modified\|size`, `--max-depth`, `--max-results`, `--summary`, `--compact`, `--json`, `--pick`, `--fzf`, `--open`, `--copy`, `--no-fd`, `--no-rg` |
| `rgx find QUERY` | `grep`, `search` | `--ast`, `--lang LANG`, `--regex`, `-w/--word`, `-i/--ignore-case`, `-S/--smart-case`, `-C/-B/-A N`, `--lines START:END`, `--skip-comments`, `--no-symbol`, `-l/--files-only`, `--summary`, `--compact`, `--json`, `--max-results`, `--max-per-file`, `--max-line-len`, `--in`, `--home`, `--system`, `--package`, `--with-importers`, `--exact-package`, `--module`, `--name`, `--glob`, `--exclude`, `--ext`, `--type`, `--pick`, `--open`, `--copy`, `--no-fd`, `--no-rg` |
| `rgx replace OLD NEW` | — | Dry-run by default; `--apply`, `-i/--interactive`, `--ast`, `--lang LANG`, `--word`, `--regex`, `--ignore-case`, `--preserve-case`, `--map OLD=NEW`, `--map-file FILE`, `--lines START:END`, `--skip-comments`, `--with-paths`, `--paths-only`, `--include-dirs`, `--max-files N`, `--max-matches N`, `--allow-broad`, `--require-clean-git`, plus all scope/output flags |
| `rgx rename OLD NEW` | — | Same engine as `replace`, with `--with-paths` enabled by default (pass `--content-only` or `--paths-only` to narrow; combines cleanly with `--ast` for plain symbols) |
| `rgx undo [TX_ID]` | — | `--dry-run`, `--force`, `--json`, `--color`/`--no-color` |
| `rgx history` | — | `--limit N`, `--json`, `--color`/`--no-color` |
| `rgx doctor` | — | Check available companion engines (`rg`, `fd`, `ast-grep`, `fzf`, Spotlight, clipboard); supports `--json` |

Global flags: `-V`/`--version`, `-h`/`--help`, `--color`/`--no-color` (respects `NO_COLOR`), `RGX_STATE_DIR` (custom undo state dir), `RGX_UNDO_KEEP` (max saved transactions, default `30`), `RGX_NO_RG=1` (force stdlib fallback), `RGX_NO_FD=1` (skip `fd` backend).

---

## Bundled Examples (`examples/`)

- [`examples/demo-workspace/`](examples/demo-workspace/) — Synthetic Kotlin, Swift, and multi-path config fixtures.
- [`examples/smoke.sh`](examples/smoke.sh) — Read-only smoke test exercising `files`, `find`, and dry-run `rename` on `demo-workspace/`.
