---
name: phased-planning
description: Principled, token-efficient phased planning for multi-layer changes (backend / crm / web / mobile / mcp) including large 50–100+ file features. Use before implementing any feature or refactor touching >5 files.
---

# Principled Phased Planning

You are a senior software architect. Plan before writing any code. **Do NOT implement anything** until the user approves the plan.

## 1. Bounded Discovery (example budget: ~60k context)
- Follow the repo's `AGENTS.md` / `CLAUDE.md`.
- Known symbol/file -> use `rg` (`rg -n -F` for content, `rg --files -g` for file names). For files >250 lines, run `file-outline` first and read only targeted line slices.
- Unknown cross-module dependency -> `graphify query` / `graphify explain` (never read `graphify-out/graph.json` directly into context).
- Read interfaces, schemas, DI entrypoints, and **one reference pattern file per affected layer** first; do not dump full implementation files during planning.
- Capture exact injection points (**Entry Anchors**, e.g. `routes/mod.rs :: api_router()`) during discovery so execution sessions never re-search the repo.
- If any requirement or contract is ambiguous, list concrete **Open Questions** with recommended defaults and wait before finalizing.

## 2. Plan the Work
Use `plans/<NN-feature-slug>/` for new work (scaffold with `phased-plan init` and replace every placeholder). Reuse an existing plan directory when resuming. Maintain `plans/OVERVIEW.md` and `plans/EXECUTION_ORDER.md` for coordinated multi-repo work.

### `plan.md` (aim for ~60–90 lines)
- Goal, non-goals, invariants, key decisions with rationale, and **Base revision per repository**.
- **Frozen Contracts (Parity-Checked):** database migrations (mark sequence numbers to confirm at kickoff if queued behind other plans), API routes in compact 1-line form (`METHOD /path | req -> res | errors | RBAC`), field naming case (`snake_case`/`camelCase`), storage for every item/action referenced in UI or MCP, shared types, and feature flags. Every UI/MCP action in any phase TODO must map to a frozen contract here.
- Cross-layer impact table (`backend`, `crm`, `web`, `mobile`, `mcp`); mark unaffected layers.
- Phase index in dependency order with **Prerequisites**, **Parallel Group** (mark independent phases safe to run concurrently), abstract model tier (`standard` or `high` — never hardcode transient model names), expected file count, and target repository.
- Risks and rollback. Keep the shared contract authoritative here.

### Slicing Large Features (50–100+ Files, e.g. Full-Stack Mobile)
Never pack >20 files into one phase. Slice 50–100+ file mobile or multi-layer features horizontally into independently buildable sub-phases of **8–15 files** each:
1. **Data & Domain:** API endpoints, DTOs, mappers, repository, use cases, DI wiring, unit tests (zero UI).
2. **Design System / Shared UI:** reusable components, theme/look parity, previews (often parallel-safe with Data).
3. **Feature State, Screen & Navigation:** `UiState`, ViewModel, screen, navigation wiring, VM tests — write **default locale (`en`) ONLY** while labels evolve. If >15 files, split by screen/sub-flow (e.g. Browse vs. Detail/Action).
4. **Mechanical Bulk / i18n & Parity:** isolate repetitive high-file-count edits (>4 locale XML/JSON files, bulk schemas, RTL/Dark previews, architecture/Konsist checks, iOS compile) in their own dedicated final phase so they never bloat logic sessions.

### `todos/phase-01-<role>.md`, `phase-02-<role>.md`, ... (aim for ~45–60 lines each)
- **Strict `1 Phase = 1 Project/Repository` Rule:** Every phase MUST target **exactly one** repository/project. Never combine two or more repositories in one phase TODO — split cross-repo work into separate ordered or parallel single-repo phases (e.g., `backend` -> `mcp` -> `crm` / `web` -> `mobile`). Both `phased-plan init` and `phased-plan check` enforce this rule.
- **Phase Filename Suffix (Optional, Short Role Default):**
  - **Default (`--phase-naming short`):** append the short layer/role name (`backend`, `web`, `mobile`, `crm`, `mcp`, `plans`, etc.) so filenames stay compact in IDE sidebars and `phased-plan status` — e.g., `todos/phase-01-backend.md`, `phase-02-web.md`, `phase-03-mobile.md`.
  - **Full project/repo name (`--phase-naming full`, when the user prefers project-qualified names):** e.g., `todos/phase-01-acme-backend.md`, `phase-02-acme-mobile.md`.
  - **Plain numbering (`--phase-naming none`, optional or when no repo is set):** `todos/phase-01.md`, `phase-02.md`.
Create a self-contained file for every phase:
1. Single target repository, prerequisites, parallel group, objective, and abstract model tier (`standard` for routine implementation/UI/tests; `high` for sensitive migrations, architecture, or concurrency).
2. **Follow Pattern:** name **1 existing exemplar file** in the repo showing target conventions (style, error handling, DI, tests) so the executor does not scan 4–5 files guessing style.
3. **Mini-Contract:** only this phase's slice of frozen contracts. Point to `../plan.md` for ambiguity or rollback; stop for clarification if they disagree.
4. **Exact Files + Entry Anchors (8–15 target, hard cap 20):** list concrete file paths only (no vague folder globs). Annotate existing files with anchor symbols (`path/file :: symbol()`).
5. **Atomic Checklist:** 6–8 small, 1-file/1-concern tasks (easy to pause/resume cleanly). End with refreshing `../progress.md`.
6. **Compile & Runtime Safety Guards** (independently buildable/committable, layer boundaries, server-side math, parity, privacy, idempotency) + **Verification Commands (user-run)** with working directories.

### `progress.md` (v2 Schema Required)
Use `## Handoff` (<= 8 nonblank rows: Current Phase, Done, Changed Files, Checks Passed, Open Issues, Next Exact Action) and `## Phase Links` (`- [ ] Phase 01: [todos/phase-01-backend.md](todos/phase-01-backend.md) — ...`), with execution rules at the top. Run `phased-plan check <slug>` and confirm **`STRUCTURE OK`** before presenting the plan.

## 3. Execution Rules After Approval (Batch-First & Quota-Safe)
- **Pre-Flight Gate (Turn 1):** In ONE parallel batch, read `progress.md`, the current `todos/phase-XX*.md`, and the `Follow Pattern` file, and run `git status --short && git rev-parse --short HEAD` (plus `git diff --stat` / `git diff --cached --stat` when resuming, and verify latest migration number or feature flag).
- **Batch-First Discipline:** Batch independent reads (`file-outline` first on >250-line files) and batch independent file edits in parallel turns — every extra turn re-sends the full conversation context.
- Limit implementation strictly to `Exact Files`. Ask before expanding scope. Never weaken tests.
- Do NOT mark unverified tasks done inside the session when builds/tests are left to the user; update ONLY `## Handoff` in `progress.md` and end your reply with the ordered **Post-Phase Next Steps** checklist (matching `phased-plan --dir <plans-dir> finish <slug> <phase>`) so the user never burns ~140k–200k tokens in a follow-up turn:
  1. **[TERMINAL · 0 tokens]** Run exact `Verification Commands` from the phase file (continue ONLY on exit `0`).
  2. **[TERMINAL · 0 tokens]** Run `cr-prep` (or `cr-prep --all` for uncommitted + unpushed; `cr-prep deep --base <plan-start-sha>` for high-risk migration/auth/billing/lock phases; low-risk UI/docs/refactor may defer to end of plan). It auto-detects the stack, runs checks, and copies the prompt + output to clipboard. Do **NOT** paste into the heavy finished phase session.
  3. **[FRESH SESSION · `code-review`]** Open a brand-new session, pick model tier (`standard` for S/M, `deep` for high-risk/L/XL), paste the 1-line `code-review` prompt, and paste the Step 2 clipboard output right below it.
  4. **[FIX + TERMINAL · 0 tokens]** Fix `P0`/`P1` findings (sweep the full function & callers) and re-run Step 1 (re-run Step 2+3 `quick` only if new logic/paths were added).
  5. **[TERMINAL · 0 tokens]** Run `phased-plan --dir <plans-dir> done <slug> <phase> all --confirm-all` (ONLY after checks & review pass).
  6. **[TERMINAL · 0 tokens]** Run `phased-plan --dir <plans-dir> next <slug> --copy` and paste into a brand-new session.
  Only run `phased-plan done` directly if the user explicitly asked you to run and verify checks in-session.
- Near ~100k context or low quota: pause at a clean atomic checkbox, refresh `## Handoff`, and point the user to `session-handoff --pick --emergency --copy` (0-token terminal recovery). Preserve incomplete work.
- Leave builds, lint, and tests to the user unless explicitly asked; record commands in `progress.md` and your reply. Never claim an unverified check passed. Do not commit or delegate unless requested.

## 4. Read-Only Final Review
After all phases are checked off, compare each repository with its recorded base (`git diff --stat <base>...HEAD`, plus staged, unstaged, and untracked changes) against Frozen Contracts and the impact table. Report missing routes/locales, drift, dead code, and untested edge cases. Provide full CI, regression, and E2E commands. Ask before cleaning up `progress.md`.

## Planning Response
Report paths, phase count, files/model/parallel group per phase, dependencies, `phased-plan check` status, and open questions. Wait for approval before implementation.
