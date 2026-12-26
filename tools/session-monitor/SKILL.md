---
name: session-monitor
description: >-
  On-demand token usage, cache hit, spike cause, compaction, and activity report for
  Antigravity App, Antigravity CLI (`agy`), Claude Code CLI (`claude`), Codex, and Cursor
  sessions. Run one local command and return its concise report without reading raw transcript files.
---

# Session Monitor (Token & Activity Audit)

Run **one** read-only command via the shell tool and present its output cleanly. Never read raw `transcript.jsonl` or `rollout-*.jsonl` files into context.

## Commands
- **Current / latest session (auto-detects Antigravity App, Antigravity CLI, Claude Code, Codex, Cursor):**
  ```bash
  session-monitor
  ```
- **Specific client or conversation ID:**
  ```bash
  session-monitor --agent agy --sid <conversation-id>
  session-monitor --agent agy-cli
  session-monitor --agent claude
  session-monitor --agent codex
  session-monitor --agent cursor
  ```
- **Recent sessions / Today's totals / Ecosystem & hook health:**
  ```bash
  session-monitor --recent 8
  session-monitor --today
  session-monitor --health
  ```

## Rules
1. Obtain a unique ID and client whenever available. Pass `--agent` and `--sid <current-conversation-id>` when known so the report targets this exact session.
2. Do not run extra searches, edit files, or read full transcripts.
3. Report last-call input and cumulative input separately. Keep unknown metrics (`n/a` / `UNKNOWN`) as unknown; never present missing data as zero.
4. Do not paste raw transcripts, sensitive file names, private session IDs, or tool arguments.
5. Treat spikes or high uncached input as signals to investigate, and confirm billing or quota decisions with client usage data.
6. Reply concisely with the report and a 1-line recommendation (`continue`, `/compact`, or `session-handoff`).
