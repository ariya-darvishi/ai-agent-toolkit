# Project Rules, `AGENTS.md`, `CLAUDE.md` & Ignore Templates (`templates/`)

Drop-in templates for configuring any target repository so AI coding assistants discover code narrowly, avoid indexing heavy build/graph artifacts, and never commit temporary handoff or graph files.

> **Always merge, never blindly overwrite:** Adapt these templates to your team's existing `.gitignore`, `AGENTS.md`, and editor rules.

---

## Included Templates

| Template File | Copy / Merge Target | Purpose |
| --- | --- | --- |
| [`AGENTS.md`](AGENTS.md) | `<repo>/AGENTS.md` | Compact repository working agreement defining narrow discovery (`rg -n -F`, `rg --files -g`, `file-outline`, `graphify query`) and forbidding loading raw `graphify-out/graph.json` into context. Respected automatically by Antigravity, Cursor, Codex, and the `code-review` skill. |
| [`CLAUDE.md`](CLAUDE.md) | `<repo>/CLAUDE.md` | Concise Claude Code entry point that imports `@AGENTS.md` (single source of truth across clients) and points Claude to `.claude/rules/` and `.claude/settings.json`. |
| [`.claude/rules/verification.md`](.claude/rules/verification.md) | Copy to `<repo>/.claude/rules/` | Path-scoped Claude Code rule (`paths:` YAML frontmatter) that loads verification discipline on demand only when Kotlin or Python files are read/edited. |
| [`.claude/settings.json`](.claude/settings.json) | Merge into `<repo>/.claude/settings.json` | Declarative Claude Code `permissions.deny` rules (`Read(./.env)`, `Read(**/*.pem)`, `Read(./.handoffs/**)`, `Read(./graphify-out/**)`) enforcing read exclusions deterministically (`deny` always beats `allow`). |
| [`gitignore.fragment`](gitignore.fragment) | Append to `<repo>/.gitignore` | Keeps `.handoffs/` (required by `session-handoff` before saving) and `graphify-out/` untracked in Git. |
| [`.cursorignore`](.cursorignore) | Merge into `<repo>/.cursorignore` | Defense-in-depth exclusions (`.env*`, `*.pem`, `*.key`, `.handoffs/`, `graphify-out/`) so Cursor does not pull sensitive or generated files into AI context. |
| [`.cursorindexingignore`](.cursorindexingignore) | Merge into `<repo>/.cursorindexingignore` | Excludes build artifacts, dependencies, and graph caches (`build/`, `.gradle/`, `target/`, `.next/`, `dist/`, `node_modules/`, `coverage/`, `graphify-out/`) from Cursor's codebase index to reduce noise and CPU/token waste. |
| [`.graphifyrc`](.graphifyrc) | Copy to `<repo>/.graphifyrc` | Optional Graphify CLI tuning (`query_budget=1500`, `query_depth=2`) so graph queries stay compact. |
| [`.cursor/rules/phased-planning.mdc`](.cursor/rules/phased-planning.mdc) | Copy to `<repo>/.cursor/rules/` | Glob-scoped Cursor rule (`alwaysApply: false`) activating phased-plan conventions only when editing `plans/**`. |
| [`.cursor/rules/testing-rules.mdc`](.cursor/rules/testing-rules.mdc) | Copy to `<repo>/.cursor/rules/` | Glob-scoped Cursor rule (`alwaysApply: false`) activating verification discipline only when test files enter context. |
| [`.agents/rules/verification.md`](.agents/rules/verification.md) | Copy to `<repo>/.agents/rules/` | Glob-triggered Antigravity rule (`trigger: glob`) reminding agents to run targeted checks and never claim unverified test runs. |

---

## Security Reminder

Ignore files (`.cursorignore`, `.cursorindexingignore`, `.gitignore`) are **convenience and hygiene controls, NOT a security boundary**. In Claude Code, declarative `permissions.deny` rules inside `.claude/settings.json` enforce tool-level blocks deterministically, while `CLAUDE.md` / `AGENTS.md` remain advisory instructions. Always protect production credentials with OS/sandbox permissions and secret managers.
