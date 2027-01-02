# step-budget-hook

Advisory lifecycle hook that watches local transcript token samples (Claude Code, Codex, Antigravity) or counts local hook events (Cursor / fallback) and emits warnings before context bloats or uncached input spikes. Never compacts a chat and fails open on errors.

## Installation & Verification

```sh
# Standalone install (or via unified installer from repo root)
sh tools/step-budget/install.sh
./install.sh --only step-budget

# Ensure binary is on PATH, run offline smoke tests & check diagnostics
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
sh tools/step-budget/smoke-test.sh
step-budget-hook.py --doctor
```

Generate ready-to-merge client hook JSON with `python3 tools/step-budget/config.py <client>` (writes JSON to stdout; merge only the generated entry into your existing client config — never overwrite existing hooks).

## Sample Output

### 3-Tier Inline Alert (with Culprit Attribution)

```text
🟠 Step-Budget Hook · COMPACT / WRAP UP (SESSION BLOAT · Event 14)
Context: [██████████] 124.5K / 110K (113%) · Cache: 84% (104.6K cached · 19.9K uncached)
Recent tools: read_file(BillingService.kt), mcp:graphify/query_graph, run_command(pytest)
💡 What to do: Let this reply finish, then run `/compact` (for a small remaining step) or save a checkpoint with `session-handoff --agent agy --sid aaaaaaaa --dry-run`.
🔍 Inspect: `session-monitor --agent agy --sid aaaaaaaa`
```

### Diagnostics (`step-budget-hook.py --doctor`)

```text
╭─ Step-Budget Hook · Diagnostics ────────────────────────────────── 🟢 HEALTHY
│  State dir : ~/.local/state/token-guide-v2
│  Database  : events.sqlite3 (WAL · 12 KB · 4 sessions tracked)
├─ Health & Errors ───────────────────────────────────────────────────────────
│  Errors log: ✓ clean (no errors recorded)
╰─ Fail-open hook · run `sh tools/step-budget/smoke-test.sh` for offline verification
```

## 3-Tier Escalation Ladder & Context Window Presets

Every alert displays a 10-block budget gauge, safe `Recent tools:` attribution (file basenames, command names, and `mcp:<server>/<tool>`), a concrete `What to do` action, and a one-line `Inspect:` command:

| Tier | Badge | Default Trigger | Action (After Current Reply Finishes) |
| --- | --- | --- | --- |
| **Tier 1** | `🟡 WATCH` | `80,000` (`CTX_SOFT`), `+25K` jump, or `HIGH UNCACHED INPUT` below ceiling | Finish the current step, narrow large reads, avoid starting a new task here. |
| **Tier 2** | `🟠 COMPACT / WRAP UP` | `110,000` (`CTX_HARD`), repeating every `50,000` (`CTX_REPEAT`) | Run `/compact` (or `/summarize` in Cursor) for a small remaining step, or run `session-handoff --dry-run`. |
| **Tier 3** | `🔴 HANDOFF RECOMMENDED` | `176,000` (`CTX_CRITICAL`, default `1.6× hard`) | Stop expanding this chat; run `session-handoff --agent <client> --sid <id> --emergency --copy` and open a fresh session. |

### Recommended Presets by Model Context Window

| Model Context Window | `--soft-tokens` | `--hard-tokens` | `--critical-tokens` | `--repeat-tokens` | `--cooldown-steps` |
| --- | --- | --- | --- | --- | --- |
| **Default / 128K–200K** | `80,000` | `110,000` | `176,000` | `50,000` | `4` |
| **300K (balanced)** | `120,000` | `165,000` | `225,000` | `50,000` | `4` |
| **300K (strict quota-saving)** | `100,000` | `140,000` | `195,000` | `45,000` | `4` |
| **1M (large repo, quota-guarded)** | `150,000` | `220,000` | `320,000` | `80,000` | `5` |

### Quick Setup, Diagnostics & Reset

```sh
# Generate ready-to-merge hook JSON for your client (never overwrite existing config!)
python3 tools/step-budget/config.py agy
python3 tools/step-budget/config.py claude
python3 tools/step-budget/config.py codex
python3 tools/step-budget/config.py cursor --cursor-mode ask

# Example: 300K balanced Antigravity preset
python3 tools/step-budget/config.py agy \
  --soft-tokens 120000 --hard-tokens 165000 --critical-tokens 225000 \
  --repeat-tokens 50000 --cooldown-steps 4

# Diagnostics, per-session reset & smoke tests
step-budget-hook.py --doctor
sh tools/step-budget/reset-agy.sh <CONVERSATION_ID>
sh tools/step-budget/reset-claude.sh <SESSION_ID>
sh tools/step-budget/smoke-test.sh
```

## `step-budget-hook.py` Switches

```sh
step-budget-hook.py [options]
```

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `step-budget-hook` version and exit. |
| `--agent` | `cursor`, `agy`, `codex`, `claude` (required unless `--doctor`) | Target client payload/response protocol (`preToolUse` for Cursor, `PreInvocation` for Antigravity, `PostToolUse` for Codex & Claude Code — Claude Code receives both terminal `systemMessage` and `hookSpecificOutput.additionalContext`). |
| `--doctor` | Flag | Print state directory, SQLite WAL status, per-agent session stats, recent `errors.log` entries, and error streak state, then exit. |
| `--reset` | Flag | Clear stored event count and token alert state for the session ID supplied on stdin (used by `reset-*.sh`). |
| `--soft N` | Integer (default: `10` for `agy`, `20` for `codex`/`cursor`/`claude`) | Event-count fallback first warning threshold when token telemetry is unavailable. |
| `--hard N` | Integer (default: `13` for `agy`, `28` for `codex`/`cursor`/`claude`) | Event-count fallback ceiling threshold (repeats every 10 events afterward). |
| `--soft-tokens N` | Integer (default: `CTX_SOFT` or `80000`) | Tier 1 (`🟡 WATCH`) warning threshold (`APPROACHING BUDGET`). Auto-resets when context drops below `75%` of this value (`60,000` default). |
| `--hard-tokens N` | Integer (default: `CTX_HARD` or `110000`) | Tier 2 (`🟠 COMPACT / WRAP UP`) budget ceiling (`SESSION BLOAT`). |
| `--critical-tokens N` | Integer (default: `CTX_CRITICAL` or `1.6× hard`, i.e. `176000`) | Tier 3 (`🔴 HANDOFF RECOMMENDED`) critical threshold where starting a fresh session with `session-handoff --emergency --copy` is advised. |
| `--repeat-tokens N` | Integer (default: `CTX_REPEAT` or `50000`) | Token increment above `--hard-tokens` for repeated ceiling reminders (subject to `--cooldown-steps`). |
| `--cooldown-steps N` | Integer (default: `CTX_COOLDOWN` or `4`) | Minimum internal hook events between same-or-lower severity alerts so one long prompt does not emit back-to-back cards. Escalating to a higher tier or a fresh `HIGH UNCACHED INPUT` drop still fires immediately; set `0` to disable. |
| `--cursor-mode` | `ask` (default), `deny`, `post` | Cursor hook response mode. **`ask`** is accepted by `preToolUse` and logs events, but Cursor does not guarantee showing a visible UI prompt; **`deny`** blocks every 10th event from the hard threshold; **`post`** hooks after tool execution. |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colors in `--doctor` diagnostic output (never affects hook JSON output). |

## `tools/step-budget/config.py` Switches (Config Generator)

```sh
python3 tools/step-budget/config.py [options] {cursor,agy,codex,claude}
```

| Argument / Switch | Values / Default | Description |
| --- | --- | --- |
| `client` | Required: `cursor`, `agy`, `codex`, or `claude` | Client format for generated hook JSON (printed to stdout). |
| `-h`, `--help` | — | Show help message and exit. |
| `--soft N` | Optional integer | Include custom `--soft N` event-count warning in the generated command. |
| `--hard N` | Optional integer | Include custom `--hard N` event-count ceiling in the generated command. |
| `--soft-tokens N` | Optional integer | Include custom `--soft-tokens N` Tier 1 warning in the generated command. |
| `--hard-tokens N` | Optional integer | Include custom `--hard-tokens N` Tier 2 ceiling in the generated command. |
| `--critical-tokens N` | Optional integer | Include custom `--critical-tokens N` Tier 3 handoff threshold in the generated command. |
| `--repeat-tokens N` | Optional integer | Include custom `--repeat-tokens N` repeat interval in the generated command. |
| `--cooldown-steps N` | Optional integer | Include custom `--cooldown-steps N` per-turn alert cooldown in the generated command. |
| `--cursor-mode` | `ask` (default), `deny`, `post` | Cursor hook mode included when generating `cursor` config. |

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `STEP_BUDGET_DIR` | `~/.local/state/token-guide-v2` | Private directory (`0700`) storing `events.sqlite3`, `errors.log`, and `error_streak.json`. |
| `TOKEN_GUIDE_HOME` | `~/.local/share/token-guide-v2` | Used by `config.py` to locate the installed `step-budget-hook.py` path. |
| `CTX_SOFT` / `CTX_HARD` / `CTX_CRITICAL` / `CTX_REPEAT` / `CTX_COOLDOWN` | `80000` / `110000` / `1.6× hard` / `50000` / `4` | Default token thresholds, repeat interval, and event cooldown (keep `CTX_SOFT`/`CTX_HARD` aligned with `session-monitor`). |

## Bundled Examples (`examples/`)

- [`examples/hook-agy.sh`](examples/hook-agy.sh) / [`examples/hook-claude.sh`](examples/hook-claude.sh) / [`examples/hook-codex.sh`](examples/hook-codex.sh) / [`examples/hook-cursor.sh`](examples/hook-cursor.sh) — Print ready-to-merge hook JSON for each client.
- [`examples/hook-verify.sh`](examples/hook-verify.sh) — Runs `smoke-test.sh` followed by `step-budget-hook.py --doctor`.

## Client & Behavior Notes

- **Claude Code (CLI):** Run `python3 tools/step-budget/config.py claude` (or inspect [`claude/hooks.json`](claude/hooks.json)) and merge the `PostToolUse` block under `"hooks"` inside `~/.claude/settings.json` (global) or `.claude/settings.json` (project). Claude Code passes `session_id` + `transcript_path` on stdin and displays `systemMessage` in the terminal while injecting `hookSpecificOutput.additionalContext` for the next turn.
- **Codex:** Merge into `hooks.PostToolUse[0].hooks[0].command` in `~/.codex/hooks.json` (or `$CODEX_HOME/hooks.json`). Confirm with `/hooks`. See [Codex hooks](https://developers.openai.com/codex/hooks).
- **Cursor:** Merge into `~/.cursor/hooks.json`. Test in a separate profile with `--soft 2 --hard 3`. Important: `ask` in `preToolUse` may produce no visible UI alert even though events are logged. See [Cursor hooks](https://cursor.com/docs/agent/hooks).
- **Antigravity:** Merge into `.agents/hooks.json` (trusted workspace) or deploy as a plugin (`plugin.json` + `hooks.json`). Do not register the same hook twice. See [Antigravity hooks](https://antigravity.google/docs/hooks/).
- **Reset & Disable:** Run `sh tools/step-budget/reset-claude.sh <ID>` (or `reset-codex.sh` / `reset-cursor.sh` / `reset-agy.sh`) to clear one session's state. Remove the added hook entry and reload the client to disable.
