# session-handoff

Create a private, **zero-token** Markdown checkpoint (`.handoffs/<YYYYMMDD-HHMM>-<slug>.md`) from any standalone terminal — even when your AI quota is exhausted and no coding agent is reachable. Uses Python's standard library only and never calls an AI model or network API.

From the repository root install CLI + colocated [`SKILL.md`](SKILL.md) with `sh tools/session-handoff/install.sh --clients agy,cursor,claude` (or run `python3 tools/session-handoff/session-handoff.py` directly). Ensure `.handoffs/` is in `.gitignore` and has no tracked files before saving.

## Quick Standalone Terminal Recovery (0 Tokens — When Quota Hits)

Before your first save inside any Git repository, ensure `.handoffs/` is gitignored and has zero tracked files (`session-handoff` refuses to write otherwise):

```sh
echo '.handoffs/' >> .gitignore
sh tools/session-handoff/examples/check-ignore.sh
```

When your hourly/weekly quota runs out mid-task and you cannot invoke any AI agent, open a regular terminal in your repository:

```sh
cd /path/to/your/repo
session-handoff --sessions                         # list newest local sessions (timestamps + first & last prompts)
session-handoff --pick --emergency --dry-run       # pick the interrupted session & preview full recovery pack
session-handoff --pick --emergency \
  --note "Stopped mid-refactor on quota reset; keep API v2 stable" \
  --repos ../demo-backend ../demo-crm \
  --with-patch --copy                              # save multi-repo pack + secret-scanned patch & copy Resume Prompt
```

What `--emergency` adds automatically (still **0 tokens**):
- **Last 4 redacted turns (`--tail 4`)** so the next model sees the exact interrupted micro-step.
- **Tool & Command Ledger + User Constraints:** Edited/read files, failed commands, and EN/FA user corrections so the incoming model avoids repeating dead ends.
- **Semantic Git Context:** `git diff --stat`, function/class `@@ ... @@` hunk headers, declaration outlines for untracked source files, and optional secret-scanned `.patch` (`--with-patch`).
- **Auto-plan detection (`--auto-plan`) + Antigravity `brain/*/task.md` import** and a cross-model Resume Prompt.

## Everyday & Manual Workflows

```sh
# Everyday checkpoint flow
session-handoff --dry-run          # Always preview first
session-handoff                    # Save checkpoint into .handoffs/
session-handoff --resume --copy    # Copy ONLY the Resume Prompt to clipboard
session-handoff --list             # List saved handoffs in .handoffs/

# Manual checkpoint with zero transcript scanning (private/offline repos)
session-handoff --no-transcript --dry-run \
  --goal "Implement partial refunds" \
  --done "Added backend refund endpoint" \
  --todo "Add concurrent retry tests" \
  --verify "pytest tests/test_refunds.py"

# Link saved checkpoint directly into an active plan's progress.md
session-handoff --plan 01-billing-refund --sync-progress
```

## Sample Output (`session-handoff --sessions`)

```text
╭─ Local Sessions (1) ─────────────────────────────────────────────────── demo
│  [1]  agy     · 0s ago   · ✓ tool paths       · aaaaaaaa
│       💬 First: Goal: Implement partial refunds endpoint with idempotency key
│       ↳  Last:  Great, now add concurrent retry unit tests
╰─ 💡 Run `session-handoff --pick --emergency --dry-run` or `--agent CLIENT --sid PREFIX`
```

## Usage

```sh
session-handoff [options]
```

## Switches

### Session Discovery, Selection & Standalone Terminal Mode

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message and exit. |
| `-V`, `--version` | — | Print `session-handoff` version and exit. |
| `--dir DIR` | Path (default: `.`) | Exact workspace / Git repository root directory. |
| `--repos DIR [DIR ...]` | One or more repo paths | Include additional repositories (branch, HEAD, dirty/untracked files, diff hunks) in one unified multi-repo handoff. |
| `--agent` | `auto` (default), `agy`, `agy-cli`, `codex`, `cursor`, `claude` | Restrict transcript lookup to a specific client (cannot combine with `--no-transcript`). |
| `--sid SID` | Exact ID or unique prefix | Pin one session explicitly (cannot combine with `--no-transcript`). Overrides env hints. |
| `--sessions [N]` | Optional positive int (default: `12`) | List the `N` most recent local sessions across clients (newest first) with relative time, workspace match status, short SID, first prompt, and latest prompt (`↳ Last:`). |
| `--pick` | Flag | Open the interactive recent-first session picker to choose any local session by number (cannot combine with `--no-transcript`). |
| `--allow-unverified-workspace` | Flag | Allow extracting a specifically selected session even when its transcript lacks explicit workspace metadata or spans multiple repos. |
| `--no-transcript` | Flag | Skip all transcript lookup and extraction; build checkpoint solely from Git, manual flags, and optional `--plan`. |

### Quota-Emergency & Cross-Model Recovery Switches

| Switch | Values / Default | Description |
| --- | --- | --- |
| `--emergency` | Flag | Quota-exhaustion / cross-model preset: enables `--tail 4`, `--auto-plan`, and generates a cross-model handover Resume Prompt. |
| `--tail N` | Non-negative int (default: `0`; `4` with `--emergency`) | Include the last `N` redacted user/assistant turns so the next model sees the exact interrupted micro-step. |
| `--note TEXT` | String | Attach a short manual operator note under `Goal & Current State` (e.g. exact stop point or constraint). |
| `--with-patch` | Flag | Save a secret-scanned tracked diff patch (`.handoffs/<TS>-<slug>.patch`); automatically refuses if a secret pattern is detected in the diff. |
| `--auto-plan` | Flag | Auto-detect an active plan under `plans/*/progress.md` when `--plan` is omitted (prefers a dirty plan in Git, or a unique plan). |

### Checkpoint Content & Manual Overrides

| Switch | Values / Default | Description |
| --- | --- | --- |
| `--slug SLUG` | Short kebab-case string | Custom slug for `.handoffs/<TS>-<slug>.md` (defaults to plan name, non-default branch, or workspace name). |
| `--title TITLE` | String | Human-readable title for the handoff heading. |
| `--goal GOAL` | String | Override extracted goal (1–2 sentences); also suppresses auto `Latest User Request`. |
| `--done ITEM` | String (repeatable) | Add confirmed completed item (`- [x]`); overrides unverified transcript `done` suggestions. |
| `--todo ITEM`, `--next ITEM` | String (repeatable) | Add remaining/next task (`- [ ]`); overrides transcript `todo` suggestions (first item gets `**NEXT:**`). |
| `--blocker TEXT` | String | Override extracted blocker/error note. |
| `--verify CMD` | String (repeatable) | Record pending verification command in section 6 (recorded only; never executed). |
| `--model TIER` | String (default: `standard`) | Recommended next model tier written into handoff metadata. |
| `--plan FOLDER` | Exact folder under `plans/` | Attach active plan/TODO info (e.g. `--plan 01-billing-refund`). |
| `--sync-progress` | Flag (requires `--plan`, `--auto-plan`, or `--emergency`) | Write `- **Latest Handoff:**` pointer into the selected plan's `progress.md` (within 8-line Handoff limit). |

### Inspection, Output & Preview Modes

| Switch | Values / Default | Description |
| --- | --- | --- |
| `--dry-run` | Flag | Preview full Markdown (or JSON) without writing to `.handoffs/` (cannot combine with `--copy`). |
| `--list [N]` | Optional positive int (default: `10`) | List up to `N` saved handoffs in `.handoffs/` with branch, done/todo counts, and line counts. |
| `--latest` | Flag | Print the latest saved handoff Markdown from `.handoffs/`. |
| `--resume` | Flag | Print **only** the copy-paste Resume Prompt for the latest saved handoff (combines with `--emergency`). |
| `--copy` | Flag | Copy the Resume Prompt to the system clipboard (`pbcopy` / `wl-copy` / `xclip`). |
| `--json` | Flag | Emit machine-readable JSON (preview, metadata, resume prompt, or error payload). |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colored output. |

## Environment Variables

| Variable | Description |
| --- | --- |
| `SESSION_HANDOFF_SID` | Explicit caller-provided session ID (highest env priority; overridden by `--sid`). |
| `CODEX_THREAD_ID`, `CODEX_SESSION_ID` | Automatic Codex session hints when present in the shell environment. |
| `CURSOR_CONVERSATION_ID`, `CLAUDE_SESSION_ID`, `ANTIGRAVITY_CONVERSATION_ID`, `AGY_CONVERSATION_ID` | Automatic Cursor / Claude Code / Antigravity session hints when present. |
| `CODEX_HOME` | Root directory for Codex transcripts (default: `~/.codex`). |
| `CLAUDE_CONFIG_DIR` | Root directory for Claude Code transcripts (default: `~/.claude`). |

## Bundled Examples (`examples/`)

- [`examples/check-ignore.sh`](examples/check-ignore.sh) — Verifies `.handoffs/` is gitignored and untracked.
- [`examples/handoff-preview.sh`](examples/handoff-preview.sh) — Previews a manual `--no-transcript` handoff linked to `01-billing-refund`.
- [`examples/handoff-save.sh`](examples/handoff-save.sh) — Saves a handoff into `.handoffs/`.
- [`examples/handoff-current.sh`](examples/handoff-current.sh) — Runs a workspace-verified `--dry-run` preview of the current session.

## Workspace Verification & Extraction Rules

1. **Multi-client workspace matching:** Claude Code (`cwd` + `sessionId` in `~/.claude/projects/*/*.jsonl` with encoded project-dir fallback, skipping `agent-*.jsonl` and `isSidechain` background records), Codex (`session_meta.cwd` / `turn_context.cwd`), Cursor (`workspaceUri` / `~/.cursor/projects/<encoded-path>/`), Antigravity (`SESSION_START` or `tool_calls` paths + automatic import of open tasks from `brain/<sid>/task.md`).
2. **Goal & checklist accuracy:** Preserves the last valid explicit goal, separates EN/FA follow-up/status questions into `Latest User Request (review)`, reconciles exact done/todo matches using the latest status, surfaces ambiguous partial overlaps, and extracts user corrections/constraints plus tool/command activity.
3. **Rich Git context:** Captures `git status`, `git diff --stat`, symbol-level diff hunk headers (`@@ ... @@`), declaration outlines for untracked source files, optional multi-repo snapshots (`--repos`), and optional secret-scanned `.patch` files (`--with-patch`).
4. **Offline tests:** `python3 tests/handoff.py`.
