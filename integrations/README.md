# Optional Third-Party Integrations (`integrations/`)

Independent external tools that complement the six zero-dependency CLIs in [`../tools/`](../tools/README.md). Every integration here is **100% optional** — none of our custom Python utilities depend on them.

> Back up existing client settings before running external installers (`brew`, `apt`, `uv`, `npm`, or `rtk init`).

---

## Included Integrations

| Integration | Documentation | What It Solves | Requirements |
| --- | --- | --- | --- |
| **[Context Mode MCP](context-mode/README.md)** | [`context-mode/README.md`](context-mode/README.md) | Indexes huge build/debug logs locally in SQLite so agents search matching lines instead of pasting megabytes into context (includes synthetic [`fixtures/gradle-debug.log`](context-mode/fixtures/gradle-debug.log)). | `Node.js 24.15.0+`, `npm` |
| **[RTK (Rust Token Killer)](rtk/README.md)** | [`rtk/README.md`](rtk/README.md) | Condenses noisy Git, cargo, pytest, and test CLI output before it enters model context (supports Claude Code, Codex, Cursor, and Antigravity). | Homebrew (macOS) or verified release binary (Ubuntu) |
| **[Graphify](graphify/README.md)** | [`graphify/README.md`](graphify/README.md) | Builds a local code knowledge graph (`graphify query` / `explain` / `path`) for cross-module architecture discovery. | `uv`, `Python 3.12` |
| **[ripgrep (`rg`)](ripgrep/README.md)** | [`ripgrep/README.md`](ripgrep/README.md) | Ultra-fast literal text (`rg -n -F`) and filename (`rg --files -g`) search that respects `.gitignore`. | Homebrew (macOS) or `apt` (Ubuntu) |
