#!/bin/sh
# Register Context Mode MCP in Claude Code CLI (substitute the exact paths printed by integrations/context-mode/install.sh).
# Project scope (writes/uses .mcp.json): default; pass `--scope user` to register globally in ~/.claude.json.
set -eu
NODE_BIN="${NODE_BIN:-/path/to/node}"
CLI_MJS="${CLI_MJS:-/path/to/node_modules/context-mode/cli.mjs}"
claude mcp add context-mode -- "$NODE_BIN" "$CLI_MJS" server
