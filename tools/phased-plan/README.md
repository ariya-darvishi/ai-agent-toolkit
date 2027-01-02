# phased-plan

Local Phased-Planning CLI for scaffolding multi-phase plans, checking structure and relative links, tracking checklists, synchronizing `progress.md`, printing ordered post-phase checklists (`finish`), and generating ready-to-paste fresh-session prompts. Zero model or network calls.

## Installation & Verification

```sh
# Install CLI + colocated SKILL.md (`phased-planning`) for your AI clients
sh tools/phased-plan/install.sh --clients agy,cursor,claude
# Or via unified installer from repo root:
./install.sh --only phased-plan --clients all

# Ensure binary is on PATH & inspect the bundled demo plan
export PATH="$HOME/.local/share/token-guide-v2/bin:$HOME/.local/bin:$PATH"
phased-plan --version
sh tools/phased-plan/examples/plan-read.sh
```

Run `sh tools/phased-plan/examples/plan-read.sh` to inspect the bundled fictional example ([`demo/plans/01-billing-refund`](demo/README.md)).

## Using `phased-planning` in Chat (Agent Skill)

With the colocated [`SKILL.md`](SKILL.md) installed:
- **Chat prompt:** *"Use `phased-planning` to plan [feature] across [repos]. Do not edit product code yet. Freeze contracts, Entry Anchors, Follow Pattern, verification commands, and list open questions."*
- **Claude Code slash command:** `/phased-planning`

## Sample Output (`status` & `check`)

```text
╭─ Phased Plan · Status ────────────────────────────────── 1 plan(s) · 0/6 tasks
│  Plan        01-billing-refund  (Phase 01 (`todos/phase-01.md`))
│  Progress    [░░░░░░░░░░░░░░]   0%  0/6 tasks  ·  updated 2026-12-25 23:03
│    ○ phase-01.md    [░░░░░░░░]  0/3   [standard]  Phase 01 — Billing Refund (Step 1)
│    ○ phase-02.md    [░░░░░░░░]  0/3   [standard]  Phase 02 — Billing Refund (Step 2)
╰─ 💡 Tip: run `phased-plan next <slug> --copy` to get the fresh-session prompt

╭─ Phased Plan · check ───────────────────────────────────────── 🟢 STRUCTURE OK
│  ✓ 01-billing-refund        STRUCTURE OK  ·  approval and tests are separate
╰─ ✓ All checked plan(s) passed structural checks.
```

## Sample Output (`finish` — Post-Phase Ordered Checklist, `v1.3.0+`)

Prints the exact sequence after a phase finishes, clearly separating **Terminal (0 tokens)** steps from the **Fresh Session** `code-review` step, what to do with each output, and where to pass it:

```text
╭─ Post-Phase Checklist · 01-billing-refund ────────── phase-01.md · HIGH RISK
│  Timing      HIGH-RISK phase: review right now before starting the next phase.
│  Review      code-review (deep) · high-reasoning (e.g. Neon High / Opus)
├─ Step 1  [TERMINAL · 0 tokens]  Run phase Verification Commands (build, lint, tests) ───
│  $ # Run from backend
│  $ python3 -m pytest tests/test_refunds.py
│  ↳ Output: If any check fails, fix and re-run. Continue ONLY when every check exits 0.
├─ Step 2  [TERMINAL · 0 tokens]  Run code-review-prep and copy output to clipboard ───
│  $ { echo '=== CODE-REVIEW-PREP ==='; code-review-prep --no-color; echo '=== VERIFY ==='; echo 'CHECKS: PASS'; } | pbcopy
│  ↳ Output: Do NOT paste into the heavy finished phase session — keep it in your clipboard for Step 3.
├─ Step 3  [FRESH SESSION · minimal (deep)]  Open a NEW session, pick high-reasoning (e.g. Neon High / Opus), paste prompt + clipboard ───
│  > Use code-review (deep) to review this diff. The code-review-prep output and verification status are below — do not re-run them. Focus only on listed references/*.md, Retry/Lock, External Callers/Callees, and removed_guard.
│  ↳ Output: Paste the Step 2 clipboard output right below this prompt. Collect P0/P1/P2 findings.
├─ Step 4  [FIX + TERMINAL · 0 tokens (verify)]  Fix P0/P1 findings (sweep full function & callers), then re-run checks ───
│  $ # Run from backend
│  $ python3 -m pytest tests/test_refunds.py
│  ↳ Output: Re-run Step 2 + Step 3 (quick) ONLY if a fix introduced new logic or new paths.
├─ Step 5  [TERMINAL · 0 tokens]  Mark this phase done (ONLY after checks and review pass) ───
│  $ phased-plan --dir demo done 01-billing-refund phase-01.md all --confirm-all
│  ↳ Output: Checks off tasks in the phase TODO and syncs progress.md atomically.
├─ Step 6  [TERMINAL · 0 tokens]  Generate the next fresh-session prompt ─────
│  $ phased-plan --dir demo next 01-billing-refund --copy
│  ↳ Output: Open a brand-new session and paste the copied prompt as message #1.
╰─ 💡 Add --copy to copy Step 3's fresh-session review prompt, or --base <ref> for branch reviews.
```

## Who Does What (CLI vs. Skill vs. Developer)

| Actor | Role |
| --- | --- |
| **`phased-plan` CLI** | Scaffolds templates, validates structure/links (`check`), updates task counts, syncs `progress.md`, prints fresh-session prompts (**0 tokens**). |
| **`phased-planning` Skill ([`SKILL.md`](SKILL.md))** | Performs bounded discovery, fills `Entry Anchors` (`file :: symbol()`) + `Follow Pattern` exemplars, freezes contracts, slices 50–100+ file features horizontally, executes approved phases. |
| **You (Developer)** | Sets Goal, Scope, Business Rules, Non-Goals; answers Open Questions; approves contracts before coding; runs final verification. |

## Usage & Step-by-Step Workflow

```sh
phased-plan [common-options] [subcommand] [subcommand-options]
```

Running `phased-plan` with no subcommand runs `status`.

```sh
# 1. Scaffold a new plan (1 phase = 1 repo; short role suffix by default: phase-01-backend.md, phase-02-crm.md)
phased-plan init billing-refund --phase-repos acme-backend,acme-crm --model standard \
  --title "Billing Refund" --goal "Allow authorized partial refunds" --non-goals "Email receipts" --overview

# Optional naming styles: full project/repo name (phase-01-acme-backend.md) or plain numbers (phase-01.md)
phased-plan init billing-refund --phase-repos acme-backend,acme-crm --phase-naming full
phased-plan init billing-refund --phase-repos acme-backend,acme-crm --phase-naming none

# 2. Dashboard, inventory & structural validation
phased-plan                           # Visual progress dashboard (status)
phased-plan list                      # Compact table of all plans
phased-plan check 01-billing-refund   # STRUCTURE OK | REVIEW | ERROR (exit 1; enforces 1 phase = 1 repo)

# 3. Generate & copy fresh-session prompt for the next open phase
phased-plan next 01-billing-refund --copy

# 4. Append, check off, or uncheck tasks (resolves 1, 01, phase-01, or phase-01-backend.md; atomically syncs progress.md)
phased-plan add-task 01-billing-refund 1 "Add concurrent retry test"
phased-plan done 01-billing-refund 1 1
phased-plan done 01-billing-refund 01 1 --undo
phased-plan done 01-billing-refund 1 all --confirm-all

# 5. Record compact locked delta decisions so future sessions skip re-reading completed phases
phased-plan decide 01-billing-refund "Use Idempotency-Key header on refund POST" --phase 1 --rationale "Prevent double refunds"
phased-plan decisions 01-billing-refund
```

## Common Switches (Allowed Before or After Any Subcommand)

| Switch | Values / Default | Description |
| --- | --- | --- |
| `-h`, `--help` | — | Show help message (for root CLI or the selected subcommand). |
| `-V`, `--version` | — | Print `phased-plan` version and exit (root CLI). |
| `--dir DIR` | Path (default: `.`) | Workspace root or `plans/` directory. |
| `--json` | Flag | Output machine-readable JSON. |
| `--color` / `--no-color` | Auto (TTY-aware; respects `NO_COLOR`) | Force or disable ANSI colored output. |

## Subcommands & Switches

### `init` — Scaffold a New Plan Template

```sh
phased-plan init <slug> [options]
```

| Argument / Switch | Values / Default | Description |
| --- | --- | --- |
| `slug` | Required | Feature slug (e.g. `billing-refund` or `02-billing-refund`). Auto-numbered if unprefixed. |
| `--phases N` | Positive integer (default: `3`, or `len(--phase-repos)`) | Number of `todos/phase-XX*.md` files to create (`1–12`). |
| `--title TITLE` | String | Human-readable plan title. |
| `--goal GOAL` | String | Concise Goal written into `plan.md`. |
| `--non-goals TEXT` | String | Explicit Non-Goals written into `plan.md`. |
| `--repo REPO` | Single repo name/path | Single target repository shared by all phases (rejects multi-repo values; use `--phase-repos` for multi-repo plans). |
| `--phase-repos LIST` | Comma-separated repo names/paths | Assigns one target repository per phase (enforces **1 phase = 1 repo**, e.g. `acme-backend,acme-web,acme-mobile`). Mutually exclusive with `--repo`. |
| `--phase-naming MODE` | `short` (default), `full`, `none` | Optional filename suffix when a repo is given: `short` uses short role/layer names (`phase-01-backend.md`, `phase-02-web.md`, `phase-03-mobile.md`); `full` uses the full project/repo name (`phase-01-acme-backend.md`); `none` keeps plain numbering (`phase-01.md`). |
| `--model TIER` | `standard` (default) or `high` | Default recommended model label per phase (advisory only; never changes client model). |
| `--overview` | Flag | Append an entry to `plans/OVERVIEW.md` (creates it if absent). |
| `--force` | Flag (reserved) | Reserved flag; existing plans are protected and never overwritten. |

### `status` / `list` / `next` / `finish` / `check` / `add-task` / `done` / `decide` / `decisions`

- `phased-plan status [slug]` — Visual progress dashboard (default subcommand; auto-sizes filename column for suffixed phase names and displays recorded delta decisions count).
- `phased-plan list` — Compact table of all plans.
- `phased-plan next [slug] [--copy] [--raw]` — Generate (or copy) a fresh-session prompt for the next open phase (automatically points to `decisions.md` when locked decisions exist).
- `phased-plan finish [slug] [phase] [--base REF] [--risk auto|low|standard|high] [--copy] [--raw]` — Print the ordered 6-step post-phase checklist (**Terminal 0-token** vs **Fresh Session**, exact `Verification Commands` pulled from the phase file, `code-review-prep` → clipboard, fresh-session `code-review` prompt, fix/re-verify, `done`, and `next --copy`). Auto-detects risk tier from the phase model and keywords (`migration`, `auth`, `billing`, `lock_timeout`, etc.); `--copy` copies Step 3's review prompt.
- `phased-plan check [slug]` — Validate structure, 1-phase-1-repo invariant, line budgets (including `decisions.md <= 40 lines`), and relative links (`STRUCTURE OK` | `REVIEW` | `ERROR`, exit `1` on error).
- `phased-plan add-task <slug> <phase> "<task>" [--sync-next]` — Append a task before the trailing `progress.md` step (`<phase>` accepts `1`, `01`, `phase-01`, or `phase-01-backend.md`).
- `phased-plan done <slug> <phase> <task> [--undo] [--confirm-all] [--sync-next]` — Check off or uncheck task(s) by 1-based number, unique substring, or `all --confirm-all`, syncing `progress.md` atomically.
- `phased-plan decide <slug> "<decision>" [--phase N] [--rationale "<why>"]` — Append a compact single-line locked architectural/contract decision to `decisions.md` (read by subsequent sessions instead of completed phase TODOs).
- `phased-plan decisions [slug]` — Display recorded delta decisions across matching plan(s).

## Bundled Examples (`examples/`)

- [`examples/plan-read.sh`](examples/plan-read.sh) — Read-only `check`, `status`, and `next --raw` on [`demo/plans/01-billing-refund`](demo/README.md).
- [`examples/plan-toggle.sh`](examples/plan-toggle.sh) & [`examples/plan-undo.sh`](examples/plan-undo.sh) — Check off and undo Task 1 with atomic `progress.md` sync.
- [`examples/plan-start-prompt-en.txt`](examples/plan-start-prompt-en.txt) & [`examples/plan-start-prompt-fa.txt`](examples/plan-start-prompt-fa.txt) — English & Persian prompts for starting bounded discovery.
- [`examples/phase-prompt.en.txt`](examples/phase-prompt.en.txt) & [`examples/phase-prompt.txt`](examples/phase-prompt.txt) — Fresh-session phase execution prompt templates.

## Token Economics: Run `done` Locally After Verification (0 Tokens)

Never spend a follow-up agent turn at the end of a phase just to check off tasks in `progress.md`:

| Where you run `phased-plan done` | Token cost | Risk / trade-off |
| --- | --- | --- |
| **Your own terminal (recommended)** | **0 tokens** | Local Python script (~0.1s); zero model/quota burn. |
| **Follow-up message in the finished phase session** | **~140K–200K tokens** *(~90% cached)* | Re-sends the entire 70K–100K end-of-phase context across 2 turns (tool call + reply) on an expensive model just to toggle checkboxes. |
| **Fresh empty session** | **~30K–50K tokens** | Unnecessary system-prompt + tool-schema overhead for a 1-line local CLI command. |
| **Inside the agent's final turn before tests** | **~2K–3K tokens** | Low cost, but marks unverified code as `done` if a build or test subsequently fails. |

**Best practice (0 tokens, 1 copy-paste):** Have the agent update only `## Handoff` in `progress.md` and print both the phase's `Verification Commands` and the ready-to-copy `phased-plan done` command at the end of its reply. Chain them with `&&` in your terminal so checkboxes are marked **only** when every check exits `0`:

```sh
<verification-commands> && phased-plan --dir <plans-parent-dir> done <slug> <phase> all --confirm-all
```

## Sync & Safety Notes

- Custom user-written `Next Exact Action` text in `progress.md` is preserved automatically during `done` and `add-task` unless `--sync-next` is passed.
- `--undo` recalculates checklist counts from TODO files and is not a snapshot rollback of earlier `progress.md` prose; use Git to revert arbitrary text changes.
- For 50–100+ file features (e.g. full-stack mobile changes spanning endpoints, design system, screens, and multiple locales), split horizontally into 4–6 independently buildable phases of 8–15 files each, annotate existing `Exact Files` with `Entry Anchors` (`path/file :: symbol()`), and specify one `Follow Pattern` exemplar per TODO so fresh sessions jump directly to the target code.
- **Troubleshooting `phased-plan check`:** `REVIEW` means unfilled `TBD` / `Draft` markers remain or `## Handoff` exceeds 8 non-blank lines; `ERROR` (exit `1`) means broken relative links, missing sections, or a phase targeting multiple repositories (split so 1 phase = 1 repo).
