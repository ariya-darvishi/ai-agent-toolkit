# Documentation, Output Gallery & Verification Helpers (`docs/`)

Visual showcase of every tool's real terminal output, token-math reference notes, an optional measurement worksheet, and a one-line verification runner.

---

## Contents

| Path | Description |
| --- | --- |
| **[`GUIDE.md`](GUIDE.md)** | **Complete User Guide** — Step-by-step installation, client setup (Antigravity, Claude Code, Cursor, Codex), 300K/1M context presets, daily lifecycle workflows, and troubleshooting. |
| **[`SHOWCASE.md`](SHOWCASE.md)** | **Output Gallery (All Tools at a Glance)** — Single-page showcase displaying authentic mock terminal outputs for all 6 custom CLIs (`code-review-prep`, `session-monitor`, `step-budget-hook.py`, `session-handoff`, `phased-plan`, `file-outline`) plus `ripgrep` and a full `code-review` chat report preview. |
| [`formula.txt`](formula.txt) | Elementary arithmetic progression formula illustrating how repeated context growth and cache share impact cumulative session token cost. |
| [`measurement.csv`](measurement.csv) | Optional blank CSV template for comparing before/after session token metrics on comparable engineering tasks. |
| [`verify.sh`](verify.sh) | Convenience wrapper running `python3 tests/check.py` from the repository root. |
