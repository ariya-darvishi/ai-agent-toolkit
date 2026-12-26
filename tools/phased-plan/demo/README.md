# Practice Multi-Phase Plan (`tools/phased-plan/demo/`)

A complete, self-contained fictional two-repository plan (`01-billing-refund` spanning `backend` and `crm`) illustrating the v2 phased-planning layout used by [`phased-plan`](../README.md) and the colocated [`phased-planning`](../SKILL.md) skill.

---

## Directory Layout

```text
tools/phased-plan/demo/
├── README.md                           # This guide
└── plans/
    ├── OVERVIEW.md                     # Portfolio index of plans & statuses
    ├── EXECUTION_ORDER.md              # Dependency-ordered execution roadmap
    ├── layout.txt                      # ASCII layout reference
    └── 01-billing-refund/
        ├── plan.md                     # Goal, Non-Goals, Frozen Contracts, Base Revisions (<= 120 lines)
        ├── progress.md                 # Live tracker: Current Phase, Done count, Handoff (<= 8 lines), Phase Links
        └── todos/
            ├── phase-01.md             # Backend refund endpoint, idempotency & tests (<= 80 lines)
            └── phase-02.md             # CRM refund modal, API integration & tests (<= 80 lines)
```

---

## Try It Safely (0 Tokens)

Run these commands from the repository root to explore how `phased-plan` validates, renders, and tracks this plan:

```sh
# 1. Inspect the visual dashboard
phased-plan status --dir tools/phased-plan/demo

# 2. Validate structure, line budgets, and relative links
phased-plan check 01-billing-refund --dir tools/phased-plan/demo

# 3. Preview the ready-to-paste fresh-session prompt for the next open phase
phased-plan next 01-billing-refund --dir tools/phased-plan/demo

# 4. Run the bundled read-only demo script
sh tools/phased-plan/examples/plan-read.sh
```

> **Tip:** To test mutating commands (`done`, `add-task`, `--undo`), copy `tools/phased-plan/demo/plans/` into a temporary folder first (or check `git diff` and revert afterward) so the practice fixture stays clean.
