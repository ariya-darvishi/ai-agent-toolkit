# RTK (Rust Token Killer) Integration (`integrations/rtk/`)

Optional setup helpers and verification scripts for **[RTK](https://github.com/rtk-ai/rtk)**, which filters noisy Git and test-runner terminal output before it enters your AI coding assistant's context window.

---

## Files

| File | Purpose |
| --- | --- |
| [`install-macos.sh`](install-macos.sh) | Installs `rtk` via Homebrew on macOS. |
| [`install-ubuntu.sh`](install-ubuntu.sh) | Installs a user-verified release binary on Ubuntu (`sh integrations/rtk/install-ubuntu.sh /abs/path/to/rtk`). |
| [`hooks.sh`](hooks.sh) | Connects RTK hooks to **Claude Code**, **Codex**, **Cursor**, or **Antigravity**. |
| [`examples/rtk-check.sh`](examples/rtk-check.sh) | Verifies `rtk --version` and `rtk init --help`. |
| [`examples/rtk.sh`](examples/rtk.sh) | Compares `git status --short` against `rtk git status` and prints `rtk gain`. |
| [`examples/review.sh`](examples/review.sh) | Read-only pre-PR diff summary script (`BASE=main sh integrations/rtk/examples/review.sh`). |

---

## Safe Hook Activation

Back up client settings first, then preview before applying:

```sh
# Claude Code CLI (preview -> apply `~/.claude/settings.json` PreToolUse Bash hook)
sh integrations/rtk/hooks.sh claude
sh integrations/rtk/hooks.sh claude-apply

# Codex CLI (preview -> apply)
sh integrations/rtk/hooks.sh codex
sh integrations/rtk/hooks.sh codex-apply

# Cursor / Antigravity (modifies global client config immediately — back up first!)
sh integrations/rtk/hooks.sh cursor
sh integrations/rtk/hooks.sh agy
```
