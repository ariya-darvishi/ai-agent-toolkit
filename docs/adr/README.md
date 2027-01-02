# Architecture Decision Records — `ai-agent-toolkit`

Master ADR index for the multi-tool repository. Read only the ADRs matching the tool you edit.
- **Lifecycle:** Routine changes need no ADR edit; update `Enforcement` for new tests/`.codereview.json` rules; create a new ADR (and mark old ones `Superseded by ADR-XXXX`) only for new or reversed architectural decisions.

## Shared Root ADRs
| ADR | Title | Scope | Enforcement |
|---|---|---|---|
| [0001](0001-zero-external-deps-and-posix-sh.md) | Zero external Python deps & POSIX `sh` | `tools/`, `install.sh` | `tests/check.py` + `sh -n` + `.codereview.json` |
| [0002](0002-offline-local-only-default.md) | Offline & local-only by default | All tools | `.codereview.json` + review |
| [0003](0003-mock-only-fixtures-and-privacy.md) | Strict privacy & synthetic fixtures only | Repo-wide | Review + `tests/check.py` |
| [0004](0004-semver-monorepo-releases.md) | SemVer monorepo versioning & tags | `tools/*`, root | Review + changelog sync |

## Per-Tool ADR Indexes
- **`tools/code-review`:** [tools/code-review/docs/adr/README.md](../../tools/code-review/docs/adr/README.md)
- **`tools/mobile-app-review`:** [tools/mobile-app-review/docs/adr/README.md](../../tools/mobile-app-review/docs/adr/README.md)
- **`tools/rgx`:** [tools/rgx/docs/adr/README.md](../../tools/rgx/docs/adr/README.md)
- **`tools/session-handoff`:** [tools/session-handoff/docs/adr/README.md](../../tools/session-handoff/docs/adr/README.md)
- **`tools/step-budget`:** [tools/step-budget/docs/adr/README.md](../../tools/step-budget/docs/adr/README.md)
- *Tools inheriting root ADRs directly:* `tools/file-outline`, `tools/phased-plan`, `tools/session-monitor`.
