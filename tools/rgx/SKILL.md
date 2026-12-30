---
name: rgx
description: >-
  Fast, token-efficient file/content search and safe atomic rename CLI built on ripgrep (`rg`).
  Use for locating files or content anywhere on disk, inspecting exact `path:line:col` and enclosing
  symbols with compact/summary progressive disclosure, and performing scoped dry-run + atomic
  undoable renames across paths, specific filenames, or packages/modules (Kotlin/Java/Android,
  Swift/iOS, Python, TypeScript/JS, Rust, Go).
---

# `rgx` — Fast Scoped Search & Safe Atomic Rename

Use `rgx` via the shell tool instead of reading whole files, running verbose `grep -R`, or running unsafe `sed -i` loops.

## Progressive-Disclosure Search Rules (Save Tokens)
1. **Start with `--summary` or `--compact`:** Never dump unbounded search matches into context.
   ```sh
   rgx find "calculateTax" --in src/ --summary
   rgx find "calculateTax" --in src/ --compact --max-results 40 --max-line-len 180
   ```
2. **Locate files narrowly before reading:**
   ```sh
   rgx files "*Billing*" --in ~/Projects --compact
   rgx files "Config.kt" --home --compact --max-results 20
   rgx files "*Invoice*" --system --spotlight --compact   # macOS instant lookup
   ```
3. **Scope precisely by package, module, path, filename, or line range:**
   ```sh
   rgx find "retry" --package com.example.billing --with-importers --compact
   rgx find "Client" --module BillingKit --compact
   rgx find "BASE_URL" --in service-a service-b --name "Config.kt" --compact
   rgx find "status" --in src/Order.kt --lines 40:120 --skip-comments --compact
   rgx find 'oldCall($ARG)' --ast --in src/ --compact    # Structural AST search (requires ast-grep; ignores strings/comments)
   ```
   Every `rgx find` hit includes `path:line:col` and the enclosing symbol (`[fun ...]`, `[class ...]`, `[func ...]`, `[def ...]`), so you can read only the exact targeted slice afterward.

## Safe Atomic Replace & Rename Protocol
1. **ALWAYS dry-run first (default behavior — 0 bytes modified):**
   ```sh
   rgx replace OldSymbol NewSymbol --in src/ --word --summary
   rgx rename UserRepo AccountRepo --package com.example.billing --preserve-case --json
   ```
2. **Inspect comment hits, Git warnings, and path collisions** reported in the dry-run output. Add `--skip-comments` if comments should stay untouched, or `--word` to prevent substring accidents.
3. **Apply only after verifying scope:**
   ```sh
   rgx rename UserRepo AccountRepo --package com.example.billing --preserve-case --apply
   ```
4. **Structural AST rewrites (when `ast-grep` is installed — check `rgx doctor`):**
   ```sh
   rgx replace 'oldCall($ARG)' 'newCall($ARG, true)' --ast --in src/   # dry-run AST preview (ignores strings/comments)
   rgx replace 'oldCall($ARG)' 'newCall($ARG, true)' --ast --in src/ --apply
   ```
5. **Multi-pair atomic refactors (zero chaining collisions):**
   ```sh
   rgx replace --map OldA=NewA --map OldB=NewB --in src/ --word --apply
   ```
6. **Instant safe rollback (SHA-256 verified):**
   ```sh
   rgx history
   rgx undo --dry-run
   rgx undo
   ```

## Hard Safety Guardrails (Never Bypass Without User Confirmation)
- Never pass `--allow-broad`, `--force`, or raise `--max-files` past a large blast radius without explicit user approval.
- Protected OS directories (`/`, `/System`, `/etc`, `/usr`, `~/Library`, `~/.ssh`, `~/.gnupg`, `.git/`) are always hard-blocked for writes.
- Prefer `--json` or `--compact` in agent turns; reserve rich ANSI cards and `--pick` / `-i` for human terminal sessions (0 tokens).
