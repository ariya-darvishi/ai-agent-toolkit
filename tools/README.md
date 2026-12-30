# Self-Contained AI Engineering Tools (`tools/`)

All **8 zero-dependency Python CLI utilities** and **6 reusable Agent Skills** live here as uniform, self-contained modules. Each module pairs its local zero-token CLI with its `SKILL.md` (where applicable), `README.md`, `examples/`, and `install.sh`.

---

## Included Tools & Agent Skills

| Module | CLI Binary | Agent Skill (`SKILL.md`) | Python | What It Does |
| --- | --- | --- | :---: | --- |
| [`code-review/`](code-review/README.md) | `code-review-prep` | [`code-review/SKILL.md`](code-review/SKILL.md) + 9 `references/*.md` | 3.9+ | Security-first multi-language code review (Android/Kotlin/Java/KMP, Swift/iOS, Rust, TS/JS, Go, Python, C#/.NET, SQL/Docker/CI) with `.codereview.md`/`.codereview.json`, `--doctor`, opt-in diff-scoped `--run-tools` (`gitleaks`/`semgrep`/`trivy`), `--sarif`, progressive disclosure, and deterministic A–F grading. |
| [`mobile-app-review/`](mobile-app-review/README.md) | `mobile-review-prep` | [`mobile-app-review/SKILL.md`](mobile-app-review/SKILL.md) + 17 `references/*.md` | 3.9+ | 360° Mobile App Review for Kotlin Android, Swift iOS, KMP/CMP & Swift-on-Android (Skip). Standalone terminal CLI + 17 modular `--focus` domains (incl. `release-binary` & `testing-qa`), `--auto-reports` (SARIF/Lint/JUnit/ComposeMetrics/Gitleaks/Trivy/MobSF), `--doctor`, opt-in `--run-tools`, Android↔iOS `parity` & 4-team A–F scorecard. |
| [`rgx/`](rgx/README.md) | `rgx` | [`rgx/SKILL.md`](rgx/SKILL.md) | 3.9+ | `rg`/`fd`-backed file & content search anywhere on disk (stdlib fallback, enclosing symbols, macOS `--spotlight`, `rgx doctor`) plus optional `ast-grep` `--ast` & dry-run-first atomic `replace`/`rename` (`--preserve-case`, `--map`, `--with-paths`, 6-ecosystem `--package`/`--module`), 6-layer safety gates & SHA-256 verified `undo`. |
| [`file-outline/`](file-outline/README.md) | `file-outline` | — | 3.10+ | Extracts declaration signatures & line ranges across 40+ languages via optional Universal Ctags JSON (`--engine auto`, `--doctor`, `--json`) with built-in regex fallback (`.kt`, `.kts`, `.swift`, `.rs`, `.ts`, `.tsx`, `.js`, `.jsx`, `.go`). |
| [`phased-plan/`](phased-plan/README.md) | `phased-plan` | [`phased-plan/SKILL.md`](phased-plan/SKILL.md) (`phased-planning`) | 3.10+ | Enforces 1-phase-1-repo plans with optional filename suffixes (`--phase-naming short\|full\|none`), validates structure/links, syncs `progress.md`, records compact delta decisions (`decide`/`decisions`), prints fresh-session prompts, and slices 50–100+ file features. Includes [`phased-plan/demo/`](phased-plan/demo/README.md). |
| [`session-handoff/`](session-handoff/README.md) | `session-handoff` | [`session-handoff/SKILL.md`](session-handoff/SKILL.md) | 3.10+ | Workspace-verified local Markdown checkpoints (`.handoffs/`), `--sessions`/`--pick` browser, `--emergency` zero-token quota recovery, and cross-model Resume Prompts. |
| [`session-monitor/`](session-monitor/README.md) | `session-monitor` | [`session-monitor/SKILL.md`](session-monitor/SKILL.md) | 3.10+ | Read-only token, cache hit, MCP/tool spike, compaction, `--today`, API estimate, and `--health` audit across Antigravity, Claude Code, Codex, and Cursor. |
| [`step-budget/`](step-budget/README.md) | `step-budget-hook.py` | — | 3.10+ | Advisory lifecycle hook (`PreInvocation` / `PostToolUse` / `preToolUse`) with 3-tier escalation, culprit attribution, cooldown, client templates, and `--doctor`. |

---

## Skill Installation Paths by Client

| Client | Skill Root Directory | Unified Install Command |
| --- | --- | --- |
| **Antigravity** | `~/.gemini/config/skills/<skill>/` | `./install.sh --clients agy` |
| **Claude Code (CLI)** | `~/.claude/skills/<skill>/` *(callable as `/skill-name`)* | `./install.sh --clients claude` |
| **Cursor** | `~/.cursor/skills/<skill>/` | `./install.sh --clients cursor` |
| **Codex** | `~/.agents/skills/<skill>/` | `./install.sh --clients codex` |

To install just one module (CLI + its skill if applicable), run `./install.sh --only <tool> --clients <clients>` or execute `sh tools/<tool>/install.sh` directly.
