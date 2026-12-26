# Context Mode MCP Integration (`integrations/context-mode/`)

Configuration templates and sample JSON payloads for the optional **[context-mode 2.2.22](https://github.com/mksglu/context-mode/blob/v2.2.22/README.md)** MCP server — useful for indexing massive build logs, stack traces, or test outputs locally and searching only matching snippets instead of pasting megabytes into chat context.

> **Completely optional:** None of the six custom Python CLI utilities depend on Context Mode MCP.

---

## Files in This Folder

| File | Purpose |
| --- | --- |
| [`install.sh`](install.sh) | Installs `context-mode@2.2.22` globally via `npm` (`Node.js 24.15.0+`) and prints absolute `node` and `cli.mjs` paths. |
| [`mcp.json`](mcp.json) | Manual MCP server config entry for **Cursor** (`~/.cursor/mcp.json` or `.cursor/mcp.json`), **Antigravity** (`~/.gemini/config/mcp_config.json` or `.agents/mcp_config.json`), and **Claude Code** project scope (`<repo>/.mcp.json`). |
| [`claude-mcp.sh`](claude-mcp.sh) | One-command CLI registration helper for **Claude Code** (`claude mcp add context-mode -- <node> <cli.mjs> server`; pass `--scope user` for global `~/.claude.json`). |
| [`codex.toml`](codex.toml) | MCP server config entry for **Codex** (`~/.codex/config.toml` or `.codex/config.toml`), including the required `--agent codex` flag. |
| [`index.json`](index.json) | Sample arguments for `ctx_index` targeting the sanitized [`fixtures/gradle-debug.log`](fixtures/gradle-debug.log) fixture. |
| [`search.json`](search.json) | Sample arguments for `ctx_search` (replace the source label with the actual label returned by `ctx_index`). |
| [`count.json`](count.json) | Sample arguments for `ctx_execute` running a short Python line-counting snippet against the fixture. |
| [`examples/gradle-prompt.en.txt`](examples/gradle-prompt.en.txt) / [`gradle-prompt.txt`](examples/gradle-prompt.txt) | English & Persian prompt templates instructing an agent to index and search huge build logs via Context Mode. |

---

## Setup & Verification

1. **Install the MCP server** (requires `Node.js 24.15.0+` and `npm`; performs a global npm install — check existing versions first):
   ```sh
   sh integrations/context-mode/install.sh
   ```
2. **Substitute exact absolute paths:** Replace the placeholder `node` binary path and `context-mode/cli.mjs` path printed by `install.sh` inside `mcp.json`, `codex.toml`, or `claude-mcp.sh` (for Claude Code CLI: `claude mcp add context-mode -- /abs/node /abs/context-mode/cli.mjs server` or merge `mcp.json` into `<repo>/.mcp.json`), then **merge** (never overwrite) that single server entry into your client config without duplicate registrations.
3. **Test on the bundled fixture** (from the repository root):
   - Call `ctx_index` with [`index.json`](index.json) (use an absolute path to `integrations/context-mode/fixtures/gradle-debug.log` if relative paths fail against the MCP server's working directory).
   - Call `ctx_search` with [`search.json`](search.json) using the returned source label.
   - Review [`count.json`](count.json) and call `ctx_execute`; expect 1 matching error line at line 2.

---

## Security, Storage & Rollback

- **Host permissions:** `ctx_execute` runs locally with host user permissions — always inspect code arguments before execution and sanitize secrets from logs before indexing.
- **Local storage:** Upstream documents state under `~/.context-mode` with scoped cleanup via `ctx_purge` (verify scope before purging).
- **Rollback:** Remove only the `context-mode` server entry from your client config, restart the client, and uninstall/restore the npm package if desired.
