# Offline Verification Suite (`tests/`)

Self-contained, offline end-to-end tests that execute inside disposable temporary directories (`tempfile.TemporaryDirectory`) — they **never** touch your real `$HOME`, live client configs, active transcripts, or `~/.local/state/` databases.

---

## Running All Checks

From the repository root (`ai-agent-toolkit/`):

```sh
# 1. Core toolkit end-to-end suite (installers, skills, file-outline, rgx, session-monitor, step-budget, phased-plan, handoff, mobile-review)
python3 tests/check.py

# 2. Standalone session-handoff suite (all 5 clients incl. Claude Code, workspace verification, EN/FA follow-ups, emergency recovery)
python3 tests/handoff.py

# 3. Standalone step-budget hook smoke tests (3-tier escalation, cooldown, culprit attribution, DB migration)
sh tools/step-budget/smoke-test.sh

# 4. Quick code-review-prep verification (A-F quality grade + pre-scan)
python3 tools/code-review/scripts/review-prep.py --score '{"correctness":96,"security":100,"architecture":94,"tests":92,"performance":96,"maintainability":94}' --blockers '[]' --majors '[]' --minors '[]'

# 5. Standalone rgx suite (file/content search, 6-ecosystem package/module scoping, preserve-case, safety gates & atomic undo)
python3 tests/rgx.py
```

> **macOS note:** Ensure `python3` resolves to `Python 3.10+` when running `tests/check.py` (for example `PATH="/opt/homebrew/opt/python@3.12/libexec/bin:$PATH" python3 tests/check.py`).

---

## What Each Test File Validates

| File | Coverage |
| --- | --- |
| [`check.py`](check.py) | Isolated CLI installation (`TOKEN_GUIDE_HOME`), non-overwrite skill installs, generated hook JSON parity, `file-outline`, `session-monitor` (exact pricing, `null` missing reasoning, partial vs. complete `--today`, safe redaction, MCP/spike reporting), `step-budget-hook.py` (jumps, uncached dedup, DB schema migration, cooldown), `phased-plan` (check, sync, custom `Next Exact Action` preservation, `--undo`, rollback on error, broken links), `code-review-prep` (`--version`, C#/.NET pre-scanner & deleted `[Authorize]` guard, offline SARIF diff-filtering, token guard & SonarQube parser), and invokes `handoff.py` + `smoke-test.sh`. |
| [`handoff.py`](handoff.py) | Multi-client transcript parsing (Claude Code, Codex, Antigravity App/CLI, Cursor), strict workspace verification, interactive/ambiguous selection guard (exit code `2`), EN/FA follow-up preservation, done/todo reconciliation, `--emergency` recovery (`--tail`, `--auto-plan`, `--repos`, secret-scanned `--with-patch`), and `--sync-progress`. |
| [`rgx.py`](rgx.py) | Isolated end-to-end `rgx` tests (both `rg` and `--no-rg` stdlib fallback): file/content discovery, enclosing symbols across 6 ecosystems, `--package`/`--module` + `--with-importers` (Android/Kotlin/Java, Swift/iOS, Python, TS/JS, Rust, Go), multi-path `--name`, `--lines`, `--skip-comments`, `--preserve-case`, `--map`/`--map-file`, nested dir+file rename, CRLF/BOM/`chmod` preservation, protected-path/blast-radius/clean-git safety gates, and SHA-256 verified `undo`. |
| [`fixtures/rollout-demo.jsonl`](fixtures/rollout-demo.jsonl) | Synthetic Codex rollout transcript with deterministic token usage, cache reads, and model fields used by `check.py` and `tools/session-monitor/examples/monitor.sh`. |
