# session-monitor

Read-only local usage, cache share, spike, compaction, and API-equivalent cost summary across Claude Code CLI, Codex, Antigravity App, Antigravity CLI, and Cursor transcripts. Never calls a model or billing API.

## Installation & Verification

```sh
# Install CLI + colocated SKILL.md for your AI clients (or --clients cli for plain terminal only)
sh tools/session-monitor/install.sh --clients agy,cursor,claude
# Or via unified installer from repo root:
./install.sh --only session-monitor --clients all

# Ensure binary is on PATH & run offline demo
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
session-monitor --version
sh tools/session-monitor/examples/monitor.sh
```

`sh tools/session-monitor/examples/monitor.sh` reads a synthetic Codex fixture (`tests/fixtures/rollout-demo.jsonl`). Expect cumulative input 100,000, output 10,000, last input 10,000, `Reasoning n/a`, and fictional API estimates of `$0.40` overall and `$0.10` last. Omit pricing for unknown amounts.

## Using `session-monitor` in Chat (Agent Skill)

With the colocated [`SKILL.md`](SKILL.md) installed:
- **Chat prompt:** *"Use `session-monitor` on this session and advise whether to continue, `/compact`, or run `session-handoff`."*
- **Claude Code slash command:** `/session-monitor`
- **Action rule of thumb:** Under `<80K` → continue · `110K–176K` with a small step left → `/compact` (or `/summarize` in Cursor) · `>176K` or phase boundary → `session-handoff --pick --emergency --copy` and open a fresh session.

## Supported Clients & Local Transcript Paths

| Client | `--agent` | Local Transcript Path | Reported Metrics |
| --- | --- | --- | --- |
| **Claude Code (CLI)** | `claude` | `${CLAUDE_CONFIG_DIR:-~/.claude}/projects/*/*.jsonl` | Exact token samples (`input + cache_read + cache_creation`), streaming `message.id` deduplication, sidechain filtering, `compact_boundary`, tool & MCP spikes |
| **Codex** | `codex` | `$CODEX_HOME/sessions/**/rollout-*.jsonl` | Exact token samples, `model_context_window`, cache share, spikes, reasoning tokens (when present) |
| **Antigravity App** | `agy` | `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` | `PLANNER_RESPONSE` usage (assumes separate uncached + `cache_read_tokens`), tool & MCP activity, spikes, compactions |
| **Antigravity CLI** | `agy-cli` | `~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl` | Same schema assumptions as Antigravity App |
| **Cursor** | `cursor` | `~/.cursor/projects/*/agent-transcripts/*/*.jsonl` | Transcript characters, observable tool events, and SQLite hook event counts (Cursor does not log local token counts) |

## Usage & Common Commands

```sh
session-monitor [options]

session-monitor                                        # Latest modified session across all clients
session-monitor --agent claude                         # Latest Claude Code CLI session
session-monitor --agent agy --sid <id-or-prefix>       # Exact Antigravity session
session-monitor --agent codex --by-model               # Codex breakdown by model/reasoning effort
session-monitor --recent 8                             # Recent sessions table
session-monitor --today                                # Local calendar-day totals (complete vs partial)
session-monitor --health                               # Hook DB diagnostics (--doctor) & skill parity
session-monitor --file tests/fixtures/rollout-demo.jsonl --price 2.5,0.25,15
```

> **Explicit pricing setup:** Copy [`pricing.example.json`](pricing.example.json) to `~/.local/state/token-guide-v2/pricing.json` (keyed by exact model ID) or pass `--pricing` / `--price`. Cache write charges, tiers, quotas, and taxes are not modeled; confirm real billing in your provider dashboard.

## Sample Output

### Claude Code Session Audit (`session-monitor --agent claude`)

```text
╭─ Session Monitor · claude ─────────────────────────────── 🟢 BELOW WARNING
│  Session    aaaaaaaa-1111-2222-3333-444444444444  ·  2026-12-26 08:15  ·  15m 00s
│  Model      claude-sonnet-4-6
├─ Context & API Estimates ─────────────────────────────────────────────────
│  Budget     [███░░░░░░░░░░░]  22%  24,000 / 110,000 · Peak 96,000
│  Cache      [████████████░░]  88%  21,200 cached · 2,800 uncached
│  Limits     80,000 warning · 110,000 budget
│  Total      In 182,200 · Cached 168,700 · Out 1,070 · API estimate n/a
│  Uncached   13,500 · Reasoning n/a
│  Cost       Last n/a · Hypothetical cache difference n/a
│  Estimates require complete usage and exact model prices (--pricing or --price).
│  Basis      usage records (input + cache_read + cache_creation)
├─ Activity ────────────────────────────────────────────────────────────────
│  Events     3 usage samples · 2 tools · 1 prompts · 0 errors
│  Tools      Read ×1, mcp:context-mode/ctx_search ×1
│  MCP        mcp:context-mode/ctx_search ×1
│  Targets    0 repeatedly read · 0 edited
│  Compact    ↻ 96,000 → 24,000
│  Spike      ⚡ +33,800 (→ 96,000 · 93% cached) · Read(refunds.ts), mcp:context-mode/ctx_search
╰─ ✓ Below your warning threshold. Check usage before long steps.
```

### Codex Session Audit with Explicit Pricing (`sh tools/session-monitor/examples/monitor.sh`)

```text
╭─ Session Monitor · codex ──────────────────────────────── 🟢 BELOW WARNING
│  Session    rollout-demo  ·  2026-12-23 03:40  ·  20m 00s
│  Model      demo-model (low)
├─ Context & API Estimates ─────────────────────────────────────────────────
│  Budget     [█░░░░░░░░░░░░░]   9%  10,000 / 110,000 · Peak 90,000
│  Cache      [░░░░░░░░░░░░░░]   0%  0 cached · 10,000 uncached
│  Limits     80,000 warning · 110,000 budget
│  Total      In 100,000 · Cached 0 · Out 10,000 · API estimate ~$0.400000
│  Uncached   100,000 · Reasoning n/a
│  Cost       Last ~$0.100000 · Hypothetical cache difference ~$0.000000
│  Basis      usage records
├─ By Model / Effort ───────────────────────────────────────────────────────
│  ▸ demo-model (low)  ·  In 100,000 · Cached 0 · Out 10,000 · API estimate ~$0.400000
├─ Activity ────────────────────────────────────────────────────────────────
│  Events     2 usage samples · 0 tools · 0 prompts · 0 errors
│  Tools      none recorded
│  Targets    0 repeatedly read · 0 edited
╰─ ✓ Below your warning threshold. Check usage before long steps.
```

## Switches

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `session-monitor` version and exit. |
| `--agent` | `auto` (default), `all`, `agy`, `agy-cli`, `codex`, `cursor`, `claude` | Filter transcript discovery or specify schema when using `--file`. |
| `--sid SID` | Exact ID or unique prefix | Select exactly one session by unique ID or prefix (cannot combine with `--file`). |
| `--file FILE` | File path | Inspect one specific JSONL transcript file (cannot combine with `--sid`). |
| `--recent [N]` | Optional positive int (default: `8`) | List the `N` most recently modified sessions (mutually exclusive with `--today` and `--health`). |
| `--today` | Flag | Aggregate machine-local calendar-day usage across sessions, separating complete totals from partial `calculable` totals and session counts (mutually exclusive with `--recent` and `--health`). |
| `--health` | Flag | Check local hook/config/state paths, Skill parity across clients, and run `step-budget-hook.py --doctor` if present (mutually exclusive with `--recent` and `--today`). |
| `--pricing PATH` | Path (default: `~/.local/state/token-guide-v2/pricing.json`) | Exact model ID pricing JSON (`usd_per_million: [input, cached, output]`, `as_of`, `source`, `service`; cannot combine with `--price`). |
| `--price RATES` | `in,cached,out` USD / 1M tokens | Apply one manual rate override to **all** models (demo/testing; cannot combine with `--pricing`). |
| `--by-model` | Flag | Include per-model / reasoning-effort breakdown in output. |
| `--json` | Flag | Emit machine-readable JSON instead of formatted cards. |
| `--soft-tokens N` | Integer (default: `CTX_SOFT` or `80000`) | Warning threshold used for `REVIEW` status and budget bar coloring (`0 < soft < hard`). |
| `--hard-tokens N` | Integer (default: `CTX_HARD` or `110000`) | Budget ceiling used for `ABOVE BUDGET` status and budget bar percentage (`0 < soft < hard`). |
| `--color` | Flag | Force ANSI colored output even when stdout is not a TTY. |
| `--no-color` | Flag | Disable ANSI colored output (also respects `NO_COLOR` and `TERM=dumb`). |

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `STEP_BUDGET_DIR` | `~/.local/state/token-guide-v2` | State directory for default `pricing.json` and Cursor SQLite hook step counts (`events.sqlite3`). |
| `CODEX_HOME` | `~/.codex` | Root directory for Codex `sessions/**/rollout-*.jsonl` and `hooks.json`. |
| `CLAUDE_CONFIG_DIR` | `~/.claude` | Root directory for Claude Code `projects/*/*.jsonl`, `settings.json`, and `skills/`. |
| `CTX_SOFT` / `CTX_HARD` | `80000` / `110000` | Default values for `--soft-tokens` and `--hard-tokens`. |
| `NO_COLOR` | Unset | Disables ANSI colors in auto mode when set. |

## Bundled Examples (`examples/`)

- [`examples/monitor.sh`](examples/monitor.sh) — Audits the synthetic Codex fixture (`tests/fixtures/rollout-demo.jsonl`) with fictional `pricing.example.json`.
- [`examples/monitor-today.sh`](examples/monitor-today.sh) — Demonstrates `--agent codex --today --by-model` calendar-day aggregation.

## Data & Privacy Notes

Only a supported usage schema can provide last or peak input. For **Claude Code (`--agent claude`)**, transcripts are read from `~/.claude/projects/*/*.jsonl` (skipping `agent-*.jsonl` and `isSidechain: true` background entries), streaming content-block rows sharing a `message.id`/`requestId` are deduplicated so usage is never double-counted, and per-turn total input equals `input_tokens + cache_read_input_tokens + cache_creation_input_tokens` (any non-zero `cache_creation_input_tokens` keeps 3-rate API estimates `n/a` rather than under-estimating cache-write surcharges). The Antigravity parser assumes separate uncached and cache-read fields; verify with client data. Cursor reports transcript characters and observable events separately. Missing fields such as `reasoning_output_tokens` stay `null` / `n/a` and are never reported as zero. When some sessions lack token data in `--today`, coverage is marked `partial` with `calculable` totals and `sessions_with_data` / `sessions_without_data`. Unknown prices or unsupported cache writes yield unknown amounts (`n/a`). Tool and spike breakdowns normalize MCP invocations to `mcp:<server>/<tool>` and show only safe file basenames or command executable names (never full paths or raw command arguments). No tier changes, subscription quotas, tools, or taxes are modeled. Avoid sharing raw JSON, as it can contain identifiers and activity times.
