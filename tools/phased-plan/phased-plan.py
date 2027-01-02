#!/usr/bin/env python3
"""Local phased-plan helper. Uses the standard library and does not call a model."""

__version__ = "1.3.0"
import argparse
import tempfile
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# --- Styling (matches session-monitor & session-handoff) ---

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(text):
    clean = ANSI_RE.sub("", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡") else 1 for c in clean)


class Style:
    def __init__(self, enabled):
        self.enabled = enabled

    def _wrap(self, code, text):
        return f"\033[{code}m{text}\033[0m" if self.enabled else str(text)

    def bold(self, s): return self._wrap("1", s)
    def dim(self, s): return self._wrap("2", s)
    def gray(self, s): return self._wrap("90", s)
    def cyan(self, s): return self._wrap("1;36", s)
    def green(self, s): return self._wrap("1;32", s)
    def yellow(self, s): return self._wrap("1;33", s)
    def red(self, s): return self._wrap("1;31", s)
    def white(self, s): return self._wrap("1;37", s)


def make_style(color_mode):
    if color_mode == "always":
        return Style(True)
    if color_mode == "never":
        return Style(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return Style(is_tty and not no_color)


def render_bar(pct, width=12, st=None, color="green"):
    clamped = max(0.0, min(100.0, pct))
    filled = int(round(clamped / 100.0 * width))
    full_s = "█" * filled
    empty_s = "░" * (width - filled)
    if st and st.enabled:
        fn = getattr(st, color, st.green)
        return st.gray("[") + fn(full_s) + st.gray(empty_s + "]")
    return f"[{full_s}{empty_s}]"


def card_top(title, right_text, st, width=78):
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title, st, width=78):
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_row(label, value, st, label_w=11):
    return f"{st.gray('│')}  {st.dim(f'{label:<{label_w}}')} {value}"


def card_line(text, st):
    return f"{st.gray('│')}  {text}"


def card_end(text, st):
    return f"{st.gray('╰─')} {text}"


def slugify(text):
    return re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")[:48] or "feature"


SHORT_REPO_ROLES = frozenset({
    "backend", "frontend", "web", "mobile", "android", "ios",
    "crm", "mcp", "api", "server", "client", "admin", "app",
    "infra", "cdk", "devops", "plans", "docs", "cli", "sdk",
    "worker", "shared", "core", "db", "data", "ai", "ml",
    "ui", "design", "qa", "ops", "tools",
})

MULTI_REPO_SEP_RE = re.compile(r"[,;]|\s*[+&]\s*|\s+(?:and|/)\s+", re.IGNORECASE)


def _is_multi_repo_value(raw_value):
    cleaned = re.sub(r"\([^)]*\)", "", str(raw_value or ""))
    cleaned = re.split(r"\s+[—–]\s+", cleaned, maxsplit=1)[0].strip()
    if not cleaned:
        return False
    ticks = re.findall(r"`([^`]+)`", cleaned)
    if len(ticks) > 1:
        return True
    if len(ticks) == 1:
        outside = re.sub(r"`[^`]+`", "", cleaned).strip()
        return bool(MULTI_REPO_SEP_RE.search(ticks[0]) or MULTI_REPO_SEP_RE.search(outside))
    return bool(MULTI_REPO_SEP_RE.search(cleaned))


def phase_repo_suffix(repo, naming_mode="short"):
    if naming_mode == "none" or not repo:
        return ""
    raw = str(repo).strip().strip("`")
    if not raw or (raw.startswith("<") and raw.endswith(">")):
        return ""
    base = Path(raw.replace("\\", "/").rstrip("/")).name
    if not base:
        return ""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", base.lower()).strip("-")[:48]
    if not slug:
        return ""
    if naming_mode == "full":
        return slug
    parts = slug.split("-")
    if len(parts) >= 2 and parts[-1] in SHORT_REPO_ROLES:
        return parts[-1]
    return slug


def copy_to_clipboard(text):
    for cmd in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]):
        try:
            proc = subprocess.run(cmd, input=text, text=True, capture_output=True)
            if proc.returncode == 0:
                return cmd[0]
        except FileNotFoundError:
            continue
    return None


# --- Plan Discovery & Parsing ---

def resolve_plans_root(dir_arg):
    base = Path(dir_arg).expanduser().resolve()
    if base.name == "plans" and base.is_dir():
        return base
    if (base / "plans").is_symlink(): sys.exit("Refusing symbolic plans directory")
    if (base / "plans").is_dir():
        return base / "plans"
    # Support repos whose root IS the plans repo (01-*/plan.md directly)
    direct_plans = list(base.glob("[0-9][0-9]-*/plan.md")) + list(base.glob("[0-9][0-9]-*/progress.md"))
    if direct_plans:
        return base
    return base / "plans"


def discover_plans(plans_root):
    if not plans_root.is_dir():
        return []
    found = []
    for d in sorted(plans_root.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        has_plan = (d / "plan.md").is_file() or (d / "progress.md").is_file() or (d / "todos").is_dir()
        if has_plan:
            found.append(d)
    return found


def parse_checklist(path):
    done = []
    todo = []
    if not path.is_file():
        return done, todo
    body = path.read_text(encoding="utf-8", errors="replace")
    if path.parent.name=="todos":
        match = re.search(r"^## Atomic Checklist[^\n]*\n(.*?)(?=^## |\Z)",body,re.M|re.S)
        body = match[1] if match else ""
    for ln in body.splitlines():
        m_d = re.match(r"^\s*-\s*\[[xX]\]\s+(.+)", ln)
        m_t = re.match(r"^\s*-\s*\[\s\]\s+(.+)", ln)
        if m_d:
            done.append(m_d.group(1).strip())
        elif m_t:
            todo.append(m_t.group(1).strip())
    return done, todo


def parse_plan(plan_dir):
    plan_md = plan_dir / "plan.md"
    progress_md = plan_dir / "progress.md"
    decisions_md = plan_dir / "decisions.md"
    todos_dir = plan_dir / "todos"
    todo_files = sorted(todos_dir.glob("phase-*.md")) if todos_dir.is_dir() else []

    if any(p.is_symlink() for p in (plan_dir,plan_md,progress_md,decisions_md,todos_dir,*todo_files)):
        sys.exit("Refusing symbolic plan paths")
    phases = []
    tot_done = 0
    tot_todo = 0
    for tf in todo_files:
        d, t = parse_checklist(tf)
        tot_done += len(d)
        tot_todo += len(t)
        txt = tf.read_text(encoding="utf-8", errors="replace")
        title_m = re.search(r"^#\s+(.+)$", txt, flags=re.MULTILINE)
        model_m = re.search(r"(?:Model|Recommended Model)\s*:\*\*\s*`?([^`\n]+)`?", txt, flags=re.IGNORECASE)
        phases.append({
            "file": tf,
            "name": tf.name,
            "title": title_m.group(1).strip() if title_m else tf.stem,
            "model": model_m.group(1).strip() if model_m else "standard",
            "done": len(d),
            "todo": len(t),
            "total": len(d) + len(t),
            "next_task": t[0] if t else None,
            "lines": len(txt.splitlines()),
        })

    # Fallback: legacy plans with checkboxes directly inside plan.md or progress.md
    if not phases and plan_md.is_file():
        d, t = parse_checklist(plan_md)
        tot_done, tot_todo = len(d), len(t)

    current_phase = None
    last_updated = None
    if progress_md.is_file():
        ptxt = progress_md.read_text(encoding="utf-8", errors="replace")
        cm = re.search(r"Current Phase\s*:\*\*\s*(.+)$", ptxt, flags=re.MULTILINE | re.IGNORECASE)
        if cm:
            current_phase = cm.group(1).strip()
        last_updated = progress_md.stat().st_mtime
    elif plan_md.is_file():
        last_updated = plan_md.stat().st_mtime

    decisions = []
    decisions_lines = 0
    if decisions_md.is_file():
        d_txt = decisions_md.read_text(encoding="utf-8", errors="replace")
        decisions_lines = len(d_txt.splitlines())
        for ln in d_txt.splitlines():
            m_dec = re.match(r"^\s*-\s+(.+)$", ln)
            if m_dec:
                decisions.append(m_dec.group(1).strip())

    active_phase = next((p for p in phases if p["todo"] > 0), None)
    return {
        "name": plan_dir.name,
        "dir": plan_dir,
        "plan_md": plan_md if plan_md.is_file() else None,
        "progress_md": progress_md if progress_md.is_file() else None,
        "decisions_md": decisions_md if decisions_md.is_file() else None,
        "decisions": decisions,
        "decisions_lines": decisions_lines,
        "plan_lines": len(plan_md.read_text(encoding="utf-8", errors="replace").splitlines()) if plan_md.is_file() else 0,
        "progress_lines": len(progress_md.read_text(encoding="utf-8", errors="replace").splitlines()) if progress_md.is_file() else 0,
        "phases": phases,
        "active_phase": active_phase,
        "current_phase_label": current_phase,
        "done": tot_done,
        "todo": tot_todo,
        "total": tot_done + tot_todo,
        "last_updated": last_updated,
    }


def match_plans(plans_root, slug_filter=None):
    dirs = discover_plans(plans_root)
    if slug_filter:
        low = slug_filter.lower()
        dirs = [d for d in dirs if low == d.name.lower()] or [d for d in dirs if low in d.name.lower()]
    return [parse_plan(d) for d in dirs]


# --- Subcommand: init ---

def next_plan_number(plans_root):
    max_n = 0
    if plans_root.is_dir():
        for d in plans_root.iterdir():
            m = re.match(r"^(\d+)-", d.name)
            if m:
                max_n = max(max_n, int(m.group(1)))
    return max_n + 1


def cmd_init(args, plans_root, st):
    slug = slugify(args.slug)
    if re.match(r"^\d+-", slug):
        folder_name = slug
    else:
        num = next_plan_number(plans_root)
        folder_name = f"{num:02d}-{slug}"
    plan_dir = plans_root / folder_name
    todos_dir = plan_dir / "todos"

    if args.overview and (plans_root/"OVERVIEW.md").is_symlink(): sys.exit("Refusing symbolic overview")
    if plan_dir.is_symlink(): sys.exit("Refusing a symbolic plan")
    if plan_dir.exists() and args.force:
        sys.exit("For safety, use a fresh numbered slug instead of overwriting.")
    if plan_dir.exists():
        sys.exit(f"Plan directory already exists: {plan_dir} (choose a different slug)")

    title = args.title or re.sub(r"^\d+-", "", folder_name).replace("-", " ").title()
    model = args.model
    naming_mode = getattr(args, "phase_naming", "short")
    goal_val = args.goal or "<clear statement of what this change delivers>"
    non_goals_val = args.non_goals or "<explicit exclusions to prevent scope creep>"

    if args.phase_repos:
        if args.repo:
            sys.exit("Use either --repo or --phase-repos, not both")
        phase_repos = [r.strip() for r in args.phase_repos.split(",")]
        if not phase_repos or any(not r for r in phase_repos):
            sys.exit("Invalid --phase-repos list (expected comma-separated single repository names)")
        for r in phase_repos:
            if _is_multi_repo_value(r):
                sys.exit(f"One phase = one repository. Split '{r}' into separate entries in --phase-repos")
        n_phases = len(phase_repos) if args.phases is None else args.phases
        if len(phase_repos) != n_phases:
            sys.exit(f"--phase-repos count ({len(phase_repos)}) must match --phases ({n_phases})")
    else:
        n_phases = 3 if args.phases is None else args.phases
        if args.repo is not None:
            repo_clean = args.repo.strip()
            if not repo_clean:
                sys.exit("--repo cannot be empty")
            if _is_multi_repo_value(repo_clean):
                sys.exit("One phase = one repository. Pass a single --repo or use --phase-repos repo1,repo2,...")
            phase_repos = [repo_clean] * n_phases
        else:
            phase_repos = ["<target-repo>"] * n_phases

    if not 1 <= n_phases <= 12: sys.exit("Choose 1–12 phases")
    today = datetime.now().strftime("%Y-%m-%d")

    todos_dir.mkdir(parents=True, exist_ok=True)

    phase_rows = []
    todo_links = []
    phase_files = []
    for i, ph_repo in enumerate(phase_repos, 1):
        suffix = phase_repo_suffix(ph_repo, naming_mode)
        pfile = f"todos/phase-{i:02d}-{suffix}.md" if suffix else f"todos/phase-{i:02d}.md"
        phase_files.append(pfile)
        prereq = "none" if i == 1 else f"Phase {i - 1:02d}"
        phase_rows.append(f"| Phase {i:02d} | [{pfile}]({pfile}) | {prereq} | `{model}` | TBD | `{ph_repo}` |")
        todo_links.append(f"- [ ] Phase {i:02d}: [{pfile}]({pfile}) — pending")

        phase_md = f"""# Phase {i:02d} — {title} (Step {i})

- **Target Repository:** `{ph_repo}`
- **Prerequisites:** {prereq}
- **Recommended Model:** `{model}`
- **Objective:** <1-2 sentences defining this phase's independently committable outcome>

## Mini-Contract
- Refer to [../plan.md](../plan.md) for full frozen contracts and rollback rules.
- Key types / API paths / invariants for this phase:
  - <contract slice>

## Exact Files (target 8–15 when appropriate, maximum 20)
- `<path/to/implementation-file>`
- `<path/to/test-file>`

## Atomic Checklist
- [ ] Implement core change within Exact Files
- [ ] Add targeted unit test
- [ ] Update `../progress.md` Handoff block (Overwrite, <= 8 lines)

## Compile & Runtime Safety Guards
- Keep this phase independently buildable and committable; preserve layer boundaries and idempotency.

## Verification Commands
```bash
# Run from {ph_repo}
<targeted build/lint/test command>
```
"""
        (plan_dir / pfile).write_text(phase_md, encoding="utf-8")

    plan_md = f"""# Plan: {title}

- **Created:** `{today}`
- **Base revision per repository:** <record the starting commit>
- **Status:** Draft (awaiting approval before implementation)
- **Progress:** [progress.md](progress.md)

## 1. Goal, Non-Goals & Invariants
- **Goal:** {goal_val}
- **Non-Goals:** {non_goals_val}
- **Invariants:** <security, data integrity, or compatibility rules that must not break>

## 2. Frozen Contracts
- **Schema / API / Types:** <exact frozen signatures, routes, error codes, feature flags>
- **Key Decisions:** <non-obvious choices and rationale>

## 3. Cross-Layer Impact
| Layer | Affected? | Summary |
|---|---|---|
| Backend | TBD | - |
| Web / CRM | TBD | - |
| Mobile | TBD | - |
| MCP / CLI | TBD | - |

## 4. Phase Index
| Phase | TODO | Prerequisites | Model | Est. Files | Repository |
|---|---|---|---|---|---|
{chr(10).join(phase_rows)}

## 5. Risks & Rollback
- **Risk:** <main technical risk>
- **Rollback:** <safe revert path>
"""
    (plan_dir / "plan.md").write_text(plan_md, encoding="utf-8")

    first_pfile = phase_files[0]
    progress_md = f"""# Progress — {title}

## Execution Rules
- Read `progress.md` and the current `todos/phase-XX*.md` first.
- Restrict edits to Exact Files; keep the Handoff to eight nonblank rows. Keep pending checks explicit.

## Handoff
- **Current Phase:** Phase 01 (`{first_pfile}`)
- **Done:** Plan scaffolded (`{today}`)
- **Changed Files:** none
- **Checks Passed:** none (pending verification)
- **Open Issues:** Awaiting contract review / approval
- **Next Exact Action:** Fill frozen contracts in `plan.md`, get approval, then start Phase 01

## Phase Links
{chr(10).join(todo_links)}
"""
    (plan_dir / "progress.md").write_text(progress_md, encoding="utf-8")

    created = [
        str(plan_dir / "plan.md"),
        str(plan_dir / "progress.md"),
        *[str(plan_dir / pf) for pf in phase_files],
    ]

    if args.overview:
        ov = plans_root / "OVERVIEW.md"
        if not ov.is_file():
            ov.write_text("# Plans Overview\n\n| Plan | Status | Path |\n|---|---|---|\n", encoding="utf-8")
        ov_txt = ov.read_text(encoding="utf-8", errors="replace")
        row = f"| {title} | Draft | [{folder_name}/plan.md]({folder_name}/plan.md) |\n"
        if folder_name not in ov_txt:
            ov.write_text(ov_txt.rstrip() + "\n" + row, encoding="utf-8")
            created.append(str(ov))

    if args.json:
        print(json.dumps({"plan_dir": str(plan_dir), "created": created}, indent=2))
        return

    repo_summary = ", ".join(dict.fromkeys(phase_repos))
    print(card_top("Phased Plan · init", st.green("🟢 SCAFFOLDED (local)"), st))
    print(card_row("Directory", st.white(str(plan_dir)), st))
    print(card_row("Phases", f"{n_phases}  ·  default model: {st.cyan(model)}  ·  naming: {naming_mode}  ·  repo(s): {repo_summary}", st))
    print(card_sec("Created Files", st))
    for fp in created:
        print(card_line(f"{st.green('✓')} {Path(fp).relative_to(plans_root.parent) if plans_root.parent in Path(fp).parents else fp}", st))
    print(card_end("💡 Next: ask your agent to fill frozen contracts in plan.md, or run `phased-plan status`.", st))


# --- Subcommand: status / list ---

def cmd_status(args, plans_root, st):
    plans = match_plans(plans_root, args.slug)
    if args.json:
        out = []
        for p in plans:
            out.append({
                "name": p["name"], "dir": str(p["dir"]),
                "done": p["done"], "todo": p["todo"], "total": p["total"],
                "current_phase": p["current_phase_label"],
                "decisions_count": len(p.get("decisions", ())),
                "phases": [{**ph, "file": str(ph["file"])} for ph in p["phases"]],
            })
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    tot_done = sum(p["done"] for p in plans)
    tot_tasks = sum(p["total"] for p in plans)
    name_w = max(20, max((len(ph["name"]) for p in plans for ph in p["phases"]), default=20))
    card_w = max(86, name_w + 66)
    top_badge = st.cyan(f"{len(plans)} plan(s) · {tot_done}/{tot_tasks} tasks") if plans else st.dim("0 plans")
    print(card_top("Phased Plan · Status", top_badge, st, width=card_w))
    if not plans:
        print(card_end(f"No plans found under {plans_root}. Run `phased-plan init <slug>` to create one.", st))
        return

    for idx, p in enumerate(plans):
        if idx > 0:
            print(card_sec(p["name"], st, width=card_w))
        else:
            print(card_row("Plan", st.white(p["name"]) + (f"  {st.dim('(' + p['current_phase_label'] + ')')}" if p["current_phase_label"] else ""), st))

        pct = (p["done"] / p["total"] * 100.0) if p["total"] else 0.0
        col = "green" if pct >= 99.9 else ("cyan" if pct > 0 else "yellow")
        bar = render_bar(pct, 14, st, col)
        upd = datetime.fromtimestamp(p["last_updated"]).strftime("%Y-%m-%d %H:%M") if p["last_updated"] else "-"
        dec_cnt = len(p.get("decisions", ()))
        dec_bit = f"  {st.gray('·')}  {st.cyan(str(dec_cnt) + ' decision(s)')}" if dec_cnt else ""
        print(card_row(
            "Progress",
            f"{bar} {getattr(st, col)(f'{pct:3.0f}%')}  {p['done']}/{p['total']} tasks  {st.gray('·')}  updated {upd}{dec_bit}",
            st,
        ))
        if p["phases"]:
            for ph in p["phases"]:
                ph_pct = (ph["done"] / ph["total"] * 100.0) if ph["total"] else 0.0
                mark = st.green("✓") if (ph["total"] > 0 and ph["todo"] == 0) else (st.yellow("▸") if ph["done"] > 0 else st.gray("○"))
                ph_bar = render_bar(ph_pct, 8, st, "green" if ph["todo"] == 0 and ph["total"] else "yellow")
                print(card_line(
                    f"  {mark} {ph['name']:{name_w}s} {ph_bar} {ph['done']:2d}/{ph['total']:<2d}  "
                    f"{st.dim('[' + ph['model'] + ']')}  {ph['title'][:36]}",
                    st,
                ))
    print(card_end(st.dim("💡 Tip: run `phased-plan next <slug> --copy` to get the fresh-session prompt"), st))


def cmd_list(args, plans_root, st):
    plans = match_plans(plans_root, None)
    if args.json:
        print(json.dumps([{"name": p["name"], "phases": len(p["phases"]), "done": p["done"], "total": p["total"]} for p in plans], indent=2))
        return
    print(card_top(f"Plans Inventory ({len(plans)})", st.dim(plans_root.name), st, width=82))
    if not plans:
        print(card_end(f"No plans found in {plans_root}.", st))
        return
    hdr = f"{'PLAN':26s} {'PHASES':>6s}  {'PROGRESS':16s} {'TASKS':>7s}  {'UPDATED':16s}"
    print(card_line(st.dim(hdr), st))
    print(card_line(st.gray("─" * 77), st))
    for p in plans:
        pct = (p["done"] / p["total"] * 100.0) if p["total"] else 0.0
        col = "green" if pct >= 99.9 else ("cyan" if pct > 0 else "yellow")
        bar = render_bar(pct, 8, st, col)
        upd = datetime.fromtimestamp(p["last_updated"]).strftime("%Y-%m-%d %H:%M") if p["last_updated"] else "-"
        t_s = f"{p['done']}/{p['total']}"
        p_nm = f"{p['name'][:26]:26s}"
        print(card_line(f"{st.white(p_nm)} {len(p['phases']):6d}  {bar} {getattr(st, col)(f'{pct:4.0f}%')} {t_s:>7s}  {st.dim(upd)}", st))
    print(card_end(st.dim("💡 Run `phased-plan status <slug>` or `phased-plan check <slug>` for details."), st))


# --- Subcommand: next ---

def cmd_next(args, plans_root, st):
    if args.cmd in ("done","add-task") and not (getattr(args,"slug",None) or "").strip(): sys.exit("Missing plan name")
    plans = match_plans(plans_root, args.slug)
    if len(plans)>1:
        sys.exit("Ambiguous plan. Use the complete folder name.")
    if not plans:
        sys.exit(f"No matching plan found in {plans_root}")
    p = plans[0]
    ap = p["active_phase"]
    if p["total"] and p["todo"]==0:
        sys.exit("Checklist complete. Verify checks and review changes before closing the plan.")
    base_rel = p["dir"].relative_to(plans_root.parent) if plans_root.parent in p["dir"].parents else p["dir"]
    prog_rel = f"{base_rel}/progress.md"
    todo_rel = f"{base_rel}/todos/{ap['name']}" if ap else f"{base_rel}/plan.md"

    dec_hint = f" Also read `{base_rel}/decisions.md` ({len(p['decisions'])} locked delta decision(s)) instead of completed phase files." if p.get("decisions") else ""
    prompt = (
        f"Start the next phase in `{p['name']}`:\n"
        f"1. Read `{prog_rel}` and `{todo_rel}` first. Check approval and unresolved prerequisites before editing.{dec_hint}\n"
        f"2. Consult `{base_rel}/plan.md` for shared contracts and rollback requirements.\n"
        f"3. Limit edits strictly to Exact Files in `{todo_rel}`.\n"
        f"4. Run allowed targeted checks. Summarize failures and mark skipped checks as pending.\n"
        f"5. Mark only verified tasks. Refresh the Handoff in `{prog_rel}` within eight lines. Keep paths and pending checks."
    )
    copied = copy_to_clipboard(prompt) if args.copy else None

    if args.json:
        print(json.dumps({
            "plan": p["name"],
            "phase": ap["name"] if ap else None,
            "next_task": ap["next_task"] if ap else None,
            "prompt": prompt,
            "copied_via": copied,
        }, indent=2, ensure_ascii=False))
        return

    if args.raw:
        print(prompt)
        return

    print(card_top(f"Next Phase Prompt · {p['name']}", ap["name"] if ap else "plan.md", st))
    if ap and ap["next_task"]:
        print(card_row("Next Task", st.yellow(ap["next_task"]), st))
        print(card_row("Model", st.cyan(ap["model"]), st))
    print(card_sec("Copy-Paste Prompt (Fresh Session)", st))
    for ln in prompt.splitlines():
        print(card_line(ln, st))
    foot = f"📋 Copied to clipboard via {copied}." if copied else "💡 Add --copy to copy straight to clipboard, or --raw for plain text."
    print(card_end(foot, st))


# --- Subcommand: check ---

def cmd_check(args, plans_root, st):
    plans = match_plans(plans_root, args.slug)
    if not plans:
        sys.exit("No matching plan")
    results = []
    for p in plans:
        errors, notes = [], []
        for field in ("plan_md","progress_md"):
            if not p[field]:
                errors.append("Missing " + field.replace("_","."))
        if p["plan_lines"] > 120:
            notes.append("Long plan, consider a shorter index.")
        if p["progress_md"]:
            progress = p["progress_md"].read_text(encoding="utf-8")
            block = re.search(r"^## Handoff[ \t]*\n(.*?)(?=^## |\Z)", progress, re.M | re.S)
            if not block:
                errors.append("Use the v2 ## Handoff template")
            else:
                if sum(bool(line.strip()) for line in block[1].splitlines()) > 8:
                    notes.append("Handoff exceeds 8 rows")
                for key in ("Current Phase","Done","Next Exact Action"):
                    if block[1].count(f"- **{key}:**")!=1:
                        errors.append("Missing or repeated field: "+key)
            if len(re.findall(r"^## Handoff$",progress,re.M))!=1 or len(re.findall(r"^## Phase Links$",progress,re.M))!=1:
                errors.append("Expected one Handoff and one Phase Links section")
            for ph in p["phases"]:
                rel="todos/"+ph["name"]
                pattern=r"^-\s*\[[ xX]\]\s*Phase\s+\d+\s*:\s*\["+re.escape(rel)+r"\]\("+re.escape(rel)+r"\)"
                if len(re.findall(pattern,progress,re.M))!=1: errors.append("Check phase pointer: "+rel)
        if not p["phases"]:
            notes.append("No standalone phase file, automatic progress sync unavailable.")
        for phase in p["phases"]:
            body = phase["file"].read_text(encoding="utf-8")
            if phase["lines"] > 80:
                notes.append(phase["name"] + " exceeds 80 lines")
            repo_m = re.search(r"^\s*-\s*\*\*Target Repository:\*\*\s*(.+)$", body, re.M)
            if repo_m and _is_multi_repo_value(repo_m.group(1)):
                errors.append(phase["name"] + " targets multiple repositories (use 1 phase = 1 repo)")
            for title in ("Exact Files","Atomic Checklist","Verification Commands"):
                if not re.search(r"^## "+title, body, re.M):
                    errors.append(phase["name"] + " missing " + title)
            if not phase["total"]:
                errors.append(phase["name"] + " has no tasks")
            scope = re.search(r"^## Exact Files.*?\n(.*?)(?=^## |\Z)", body, re.S|re.M)
            if scope:
                paths = re.findall(r"^-\s+.+",scope[1],re.M)
                if not paths or len(paths)>20:
                    errors.append("Exact Files requires 1–20 paths")
        docs = [p["plan_md"],p["progress_md"],p.get("decisions_md")] + [item["file"] for item in p["phases"]]
        if p.get("decisions_md") and p.get("decisions_lines", 0) > 40:
            notes.append("decisions.md exceeds 40 lines (keep delta decisions concise)")
        for doc in docs:
            if not doc: continue
            body = doc.read_text(encoding="utf-8")
            if re.search(r"<[A-Za-z][^>\n]*>|\bTBD\b|\*\*Status:\*\* Draft",body):
                notes.append(doc.name+" contains placeholders or is a draft")
            for link in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", body):
                href = link[1].split("#")[0].strip()
                if not href or href.startswith(("http:","https:","mailto:","file:","/")): continue
                if not (doc.parent / href).exists():
                    errors.append(doc.name+" broken link: "+href)
        results.append(dict(plan=p["name"],ok=not errors,issues=errors,warnings=notes))
    if args.json:
        print(json.dumps(results,indent=2,ensure_ascii=False))
    else:
        has_err = any(r["issues"] for r in results)
        has_warn = any(r["warnings"] for r in results)
        top_badge = st.red("🔴 ERROR") if has_err else (st.yellow("🟡 REVIEW") if has_warn else st.green("🟢 STRUCTURE OK"))
        print(card_top("Phased Plan · check", top_badge, st, width=80))
        for idx, result in enumerate(results):
            if idx > 0:
                print(card_line(st.gray("─" * 74), st))
            flag = "ERROR" if result["issues"] else ("REVIEW" if result["warnings"] else "STRUCTURE OK")
            if flag == "ERROR":
                icon, styled_flag = st.red("✕"), st.red(flag)
            elif flag == "REVIEW":
                icon, styled_flag = st.yellow("⚠"), st.yellow(flag)
            else:
                icon, styled_flag = st.green("✓"), st.green(flag)
            p_nm = f"{result['plan']:24s}"
            print(card_line(f"{icon} {st.white(p_nm)} {styled_flag}  {st.gray('·')}  {st.dim('approval and tests are separate')}", st))
            for message in result["issues"]:
                print(card_line(f"    {st.red('✕')} {message}", st))
            for message in result["warnings"]:
                print(card_line(f"    {st.yellow('⚠')} {message}", st))
        if has_err:
            print(card_end(st.red("✕ Fix structural errors above before proceeding."), st))
        elif has_warn:
            print(card_end(st.yellow("⚠ Review warnings above before starting implementation."), st))
        else:
            print(card_end(st.green("✓ All checked plan(s) passed structural checks."), st))
    if not all(r["ok"] for r in results):
        raise SystemExit(1)


def resolve_phase_file(plan, phase_arg):
    value = str(phase_arg).strip().lower()
    if value.isdigit():
        prefix = f"phase-{int(value):02d}"
        matches = [
            ph for ph in plan["phases"]
            if ph["file"].stem.lower() == prefix or ph["file"].stem.lower().startswith(prefix + "-")
        ]
    else:
        name = Path(value).stem
        matches = [ph for ph in plan["phases"] if name == ph["file"].stem.lower()]
        if not matches:
            m = re.fullmatch(r"phase-(\d+)", name)
            if m:
                prefix = f"phase-{int(m.group(1)):02d}"
                matches = [
                    ph for ph in plan["phases"]
                    if ph["file"].stem.lower() == prefix or ph["file"].stem.lower().startswith(prefix + "-")
                ]
    if len(matches)!=1:
        sys.exit("Missing or ambiguous phase: "+value)
    return matches[0]


def save_file(path, text):
    if path.is_symlink():
        raise ValueError("Refusing symbolic file")
    with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as tmp:
        tmp.write(text)
    Path(tmp.name).replace(path)
    if path.read_text(encoding="utf-8")!=text:
        raise ValueError("Write verification failed")


def _phase_label(ph):
    m = re.match(r"phase-(\d+)", ph["name"], re.I)
    num = f"{int(m.group(1)):02d}" if m else ph["name"]
    return f"Phase {num} (`todos/{ph['name']}`)"


def _all_task_texts(plan):
    texts = set()
    for ph in plan["phases"]:
        for ln in ph["file"].read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^\s*-\s*\[[ xX]\]\s+(.+)", ln)
            if m:
                texts.add(m.group(1).strip())
    return texts


def sync_progress_from_todos(plan_dir, sync_next=False):
    plan = parse_plan(plan_dir)
    prog = plan["progress_md"]
    if not prog:
        raise ValueError("Missing progress.md")
    text = prog.read_text(encoding="utf-8")
    if text.count("## Handoff\n")!=1 or text.count("## Phase Links\n")!=1:
        raise ValueError("Upgrade progress.md to the v2 template")
    for ph in plan["phases"]:
        rel = "todos/"+ph["name"]
        state = "x" if ph["total"] and not ph["todo"] else " "
        pat = r"^-\s*\[[ xX]\]\s*(Phase\s+\d+\s*:\s*\["+re.escape(rel)+r"\]\("+re.escape(rel)+r"\)).*$"
        label = f"{ph['done']}/{ph['total']} checked"
        text,n = re.subn(pat,lambda m:f"- [{state}] {m[1]} — {label}",text,flags=re.M)
        if n!=1: raise ValueError("Missing or duplicate phase link: "+rel)
    ph = plan["active_phase"]
    auto_next = ph["next_task"] if ph else "Check verification evidence and review"
    next_match = re.search(r"^- \*\*Next Exact Action:\*\*[ \t]*(.*)$", text, flags=re.M)
    cur_next = next_match.group(1).strip() if next_match else ""
    auto_managed = (
        sync_next
        or not cur_next
        or cur_next in _all_task_texts(plan)
        or cur_next == "Check verification evidence and review"
        or cur_next.startswith("Fill frozen contracts in `plan.md`")
    )
    next_preserved = not auto_managed
    data = {
        "Current Phase": _phase_label(ph) if ph else "Checklist complete, review pending",
        "Done": f"{plan['done']}/{plan['total']} tasks checked",
    }
    if auto_managed:
        data["Next Exact Action"] = auto_next
    elif not next_match:
        raise ValueError("Missing or duplicate field: Next Exact Action")
    if len(re.findall(r"^- \*\*Next Exact Action:\*\*", text, flags=re.M)) != 1:
        raise ValueError("Missing or duplicate field: Next Exact Action")
    for field,value in data.items():
        key = "- **"+field+":**"
        text,n = re.subn("^"+re.escape(key)+".*$",lambda _:key+" "+value,text,flags=re.M)
        if n!=1: raise ValueError("Missing or duplicate field: "+field)
    save_file(prog,text)
    return True, next_preserved


def commit_task_edit(plan,phase,lines,sync_next=False):
    path = phase["file"]
    if any(x.is_symlink() for x in (plan["dir"],plan["dir"]/"todos",path,plan["dir"]/"progress.md")):
        sys.exit("Refusing a symbolic plan path")
    original = path.read_text(encoding="utf-8")
    try:
        save_file(path,"\n".join(lines)+"\n")
        return sync_progress_from_todos(plan["dir"], sync_next=sync_next)
    except (OSError,ValueError) as error:
        save_file(path,original)
        sys.exit("Progress sync failed. Task change reverted. "+str(error))


def cmd_add_task(args, plans_root, st):
    if args.cmd in ("done","add-task") and not (getattr(args,"slug",None) or "").strip(): sys.exit("Missing plan name")
    plans = match_plans(plans_root, args.slug)
    if len(plans)>1:
        sys.exit("Ambiguous plan. Use the complete folder name.")
    if not plans:
        sys.exit(f"No plan matching '{args.slug}' in {plans_root}")
    plan = plans[0]
    ph = resolve_phase_file(plan, args.phase)
    task_text = args.task.strip()
    if "\n" in task_text or "\r" in task_text: sys.exit("Use a single-line task")
    if not task_text:
        sys.exit("Task text cannot be empty.")

    lines = ph["file"].read_text(encoding="utf-8", errors="replace").splitlines()
    new_line = f"- [ ] {task_text}"

    # Find ## Atomic Checklist (or last checklist item) and insert before trailing progress.md update item
    sec_start = None
    sec_end = len(lines)
    for i, ln in enumerate(lines):
        if re.match(r"^##\s+.*Checklist", ln, flags=re.IGNORECASE):
            sec_start = i
            continue
        if sec_start is not None and i > sec_start and ln.startswith("## "):
            sec_end = i
            break

    insert_at = None
    if sec_start is not None:
        last_item = sec_start + 1
        handoff_item = None
        for i in range(sec_start + 1, sec_end):
            if re.match(r"^\s*-\s*\[[ xX]\]\s+", lines[i]):
                last_item = i + 1
                if "progress.md" in lines[i].lower() and "handoff" in lines[i].lower():
                    handoff_item = i
        insert_at = handoff_item if handoff_item is not None else last_item
        lines.insert(insert_at, new_line)
    else:
        lines.extend(["", "## Atomic Checklist", new_line])

    synced, next_preserved = commit_task_edit(plan, ph, lines, sync_next=getattr(args, "sync_next", False))
    updated = parse_plan(plan["dir"])
    uph = resolve_phase_file(updated, args.phase)

    if args.json:
        print(json.dumps({
            "plan": plan["name"],
            "phase": uph["name"],
            "added": task_text,
            "done": uph["done"],
            "total": uph["total"],
            "progress_synced": synced,
            "next_action_preserved": next_preserved,
        }, indent=2, ensure_ascii=False))
        return

    print(card_top("Phased Plan · add-task", st.green("🟢 UPDATED (local)"), st))
    print(card_row("Plan", f"{st.white(plan['name'])}  ·  {st.cyan(uph['name'])}", st))
    print(card_row("Added", f"- [ ] {st.white(task_text)}", st))
    sync_s = f"  ·  {st.green('✓ progress.md synced')}" if synced else ""
    if next_preserved:
        sync_s += f"  {st.dim('(custom Next Exact Action preserved)')}"
    print(card_row("Progress", f"{uph['done']}/{uph['total']} tasks in {uph['name']}{sync_s}", st))
    print(card_end("💡 Run `phased-plan status` to inspect all phases.", st))


def cmd_done(args, plans_root, st):
    if args.cmd in ("done","add-task") and not (getattr(args,"slug",None) or "").strip(): sys.exit("Missing plan name")
    plans = match_plans(plans_root, args.slug)
    if len(plans)>1:
        sys.exit("Ambiguous plan. Use the complete folder name.")
    if not plans:
        sys.exit(f"No plan matching '{args.slug}' in {plans_root}")
    plan = plans[0]
    ph = resolve_phase_file(plan, args.phase)

    lines = ph["file"].read_text(encoding="utf-8", errors="replace").splitlines()
    start = next((i for i,line in enumerate(lines) if line.startswith("## Atomic Checklist")),None)
    stop = next((i for i,line in enumerate(lines) if start is not None and i>start and line.startswith("## ")),len(lines))
    if start is None: sys.exit("Missing Atomic Checklist")
    task_indices = [i for i, ln in enumerate(lines) if start<i<stop and re.match(r"^\s*-\s*\[[ xX]\]\s+", ln)]
    if not task_indices:
        sys.exit(f"No checklist items found in {ph['file']}")

    sel = str(args.task).strip()
    if not sel: sys.exit("Specify a task")
    target_box = " " if args.undo else "x"
    matched_idx = []

    if sel.lower() == "all":
        if not args.confirm_all: sys.exit("Use --confirm-all only after reviewing every item")
        matched_idx = list(task_indices)
    elif sel.isdigit():
        n = int(sel)
        if n < 1 or n > len(task_indices):
            sys.exit(f"Task #{n} out of range (1..{len(task_indices)}) in {ph['name']}")
        matched_idx = [task_indices[n - 1]]
    else:
        low = sel.lower()
        for idx in task_indices:
            if low in lines[idx].lower():
                matched_idx.append(idx)
                break
        if sum(low in lines[i].lower() for i in task_indices)>1:
            sys.exit("Ambiguous task, use the number instead")
        if not matched_idx:
            sys.exit(f"No task matching '{sel}' in {ph['name']}")

    changed_labels = []
    for idx in matched_idx:
        lines[idx] = re.sub(r"^(\s*-\s*\[)[ xX](\]\s+)", f"\\1{target_box}\\2", lines[idx], count=1)
        changed_labels.append(re.sub(r"^\s*-\s*\[[ xX]\]\s+", "", lines[idx]).strip())

    synced, next_preserved = commit_task_edit(plan, ph, lines, sync_next=getattr(args, "sync_next", False))
    updated = parse_plan(plan["dir"])
    uph = resolve_phase_file(updated, args.phase)

    if args.json:
        print(json.dumps({
            "plan": plan["name"],
            "phase": uph["name"],
            "undo": args.undo,
            "updated_tasks": changed_labels,
            "done": uph["done"],
            "total": uph["total"],
            "progress_synced": synced,
            "next_action_preserved": next_preserved,
        }, indent=2, ensure_ascii=False))
        return

    action_badge = st.yellow("↩ UNCHECKED (local)") if args.undo else st.green("🟢 CHECKED (local)")
    print(card_top("Phased Plan · done", action_badge, st))
    print(card_row("Plan", f"{st.white(plan['name'])}  ·  {st.cyan(uph['name'])}", st))
    mark = st.yellow("[ ]") if args.undo else st.green("[x]")
    for lbl in changed_labels:
        print(card_row("Task", f"{mark} {lbl}", st))
    pct = (uph["done"] / uph["total"] * 100.0) if uph["total"] else 0.0
    bar = render_bar(pct, 12, st, "green" if uph["todo"] == 0 else "yellow")
    sync_s = f"  ·  {st.green('✓ progress.md synced')}" if synced else ""
    if next_preserved:
        sync_s += f"  {st.dim('(custom Next Exact Action preserved)')}"
    print(card_row("Phase", f"{bar} {pct:3.0f}%  {uph['done']}/{uph['total']} tasks{sync_s}", st))
    print(card_end("💡 Next: run `phased-plan next` when ready for the next task or phase.", st))


def cmd_decide(args, plans_root, st):
    if not (getattr(args, "slug", None) or "").strip():
        sys.exit("Missing plan name")
    plans = match_plans(plans_root, args.slug)
    if len(plans) > 1:
        sys.exit("Ambiguous plan. Use the complete folder name.")
    if not plans:
        sys.exit(f"No plan matching '{args.slug}' in {plans_root}")
    plan = plans[0]

    decision_text = args.decision.strip()
    if not decision_text or "\n" in decision_text or "\r" in decision_text:
        sys.exit("Use a non-empty single-line decision summary")
    rationale = (args.rationale or "").strip()
    if "\n" in rationale or "\r" in rationale:
        sys.exit("Use a single-line --rationale")

    phase_tag = "plan"
    if args.phase:
        ph = resolve_phase_file(plan, args.phase)
        m = re.match(r"phase-(\d+)", ph["name"], re.I)
        phase_tag = f"Phase {int(m.group(1)):02d}" if m else ph["name"]
    elif plan["active_phase"]:
        m = re.match(r"phase-(\d+)", plan["active_phase"]["name"], re.I)
        phase_tag = f"Phase {int(m.group(1)):02d}" if m else plan["active_phase"]["name"]

    today = datetime.now().strftime("%Y-%m-%d")
    entry = f"- `[{today} · {phase_tag}]` {decision_text}"
    if rationale:
        entry += f" — _{rationale}_"

    dec_path = plan["dir"] / "decisions.md"
    if dec_path.is_symlink():
        sys.exit("Refusing symbolic decisions.md")
    if dec_path.is_file():
        existing = dec_path.read_text(encoding="utf-8", errors="replace").rstrip()
        new_text = existing + "\n" + entry + "\n"
    else:
        header = (
            f"# Delta Decisions — {plan['name']}\n\n"
            f"> Compact architectural & contract decisions locked during execution (read instead of completed phase TODOs).\n\n"
        )
        new_text = header + entry + "\n"
    save_file(dec_path, new_text)
    updated = parse_plan(plan["dir"])

    if args.json:
        print(json.dumps({
            "plan": plan["name"],
            "phase": phase_tag,
            "file": str(dec_path),
            "recorded": entry,
            "total_decisions": len(updated["decisions"]),
        }, indent=2, ensure_ascii=False))
        return

    print(card_top("Phased Plan · decide", st.green("🟢 RECORDED"), st))
    print(card_row("Plan", f"{st.white(plan['name'])}  ·  {st.cyan(phase_tag)}", st))
    print(card_row("Decision", st.white(decision_text), st))
    if rationale:
        print(card_row("Rationale", st.dim(rationale), st))
    print(card_row("Ledger", f"{dec_path.name} ({len(updated['decisions'])} decision(s))", st))
    print(card_end("💡 `phased-plan next` now points fresh sessions to decisions.md automatically.", st))


def cmd_decisions(args, plans_root, st):
    plans = match_plans(plans_root, args.slug)
    if not plans:
        sys.exit(f"No matching plan found in {plans_root}")
    if args.json:
        print(json.dumps([
            {
                "plan": p["name"],
                "file": str(p["decisions_md"]) if p["decisions_md"] else None,
                "count": len(p["decisions"]),
                "decisions": p["decisions"],
            }
            for p in plans
        ], indent=2, ensure_ascii=False))
        return

    tot = sum(len(p["decisions"]) for p in plans)
    print(card_top("Phased Plan · Delta Decisions", f"{tot} decision(s)", st))
    for p in plans:
        print(card_sec(f"{p['name']} ({len(p['decisions'])})", st))
        if not p["decisions"]:
            print(card_line(st.dim("(no delta decisions recorded yet — use `phased-plan decide`)"), st))
        else:
            for d in p["decisions"]:
                print(card_line(f"• {d}", st))
    print(card_end("💡 Record locked phase contracts via `phased-plan decide <slug> \"<decision>\" --rationale \"<why>\"`.", st))


# --- Subcommand: finish (Post-Phase Ordered Checklist) ---

HIGH_RISK_KEYWORDS_RE = re.compile(
    r"\b(migration|migrations|auth|jwt|jti|billing|refund|ledger|lock_timeout|crypto|room|cdk|security|concurrency|idempotency|deadlock|payment|payments)\b",
    re.IGNORECASE,
)


def _extract_verification_commands(todo_path):
    if not todo_path or not todo_path.is_file():
        return []
    body = todo_path.read_text(encoding="utf-8", errors="replace")
    m_sec = re.search(r"^## Verification Commands[^\n]*\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    if not m_sec:
        return []
    m_code = re.search(r"```[a-zA-Z0-9_-]*\n(.*?)```", m_sec.group(1), re.S)
    if not m_code:
        return []
    return [ln.rstrip() for ln in m_code.group(1).splitlines() if ln.strip()]


def _resolve_finish_risk(todo_path, model, risk_arg):
    if risk_arg in ("low", "high"):
        return risk_arg
    if (model or "").lower() == "high":
        return "high"
    if todo_path and todo_path.is_file():
        body = todo_path.read_text(encoding="utf-8", errors="replace")
        if HIGH_RISK_KEYWORDS_RE.search(body):
            return "high"
    return "standard"


def _quote_dir_arg(path_str):
    if any(ch in path_str for ch in (" ", "\t", "'", '"')):
        return f'"{path_str}"'
    return path_str


def cmd_finish(args, plans_root, st):
    plans = match_plans(plans_root, args.slug)
    if len(plans) > 1:
        sys.exit("Ambiguous plan. Use the complete folder name.")
    if not plans:
        sys.exit(f"No matching plan found in {plans_root}")
    p = plans[0]
    if args.phase:
        phase_info = resolve_phase_file(p, args.phase)
        todo_path = p["dir"] / "todos" / phase_info["name"] if isinstance(phase_info, dict) else phase_info
    elif p["active_phase"]:
        phase_info = p["active_phase"]
        todo_path = p["dir"] / "todos" / phase_info["name"]
    elif p["phases"]:
        phase_info = p["phases"][-1]
        todo_path = p["dir"] / "todos" / phase_info["name"]
    else:
        sys.exit(f"No phase TODO files found in {p['dir']}/todos")

    phase_name = todo_path.name
    phase_model = phase_info["model"] if isinstance(phase_info, dict) else "standard"
    risk = _resolve_finish_risk(todo_path, phase_model, args.risk)
    review_mode = "deep" if risk == "high" else "standard"
    model_hint = "high-reasoning (e.g. Neon High / Opus)" if risk == "high" else "standard (e.g. Neon Medium / Sonnet)"
    verify_cmds = _extract_verification_commands(todo_path)
    dir_arg = _quote_dir_arg(str(plans_root.parent if plans_root.name == "plans" else plans_root))
    base_flag = f" --base {args.base}" if args.base else ""
    prep_cmd = f"code-review-prep{base_flag} --no-color"
    done_cmd = f"phased-plan --dir {dir_arg} done {p['name']} {phase_name} all --confirm-all"
    next_cmd = f"phased-plan --dir {dir_arg} next {p['name']} --copy"
    review_prompt = (
        f"Use code-review ({review_mode}) to review this diff. "
        "The code-review-prep output and verification status are below — do not re-run them. "
        "Focus only on listed references/*.md, Retry/Lock, External Callers/Callees, and removed_guard."
    )
    copied = copy_to_clipboard(review_prompt) if args.copy else None

    if risk == "high":
        timing_note = "HIGH-RISK phase: review right now before starting the next phase."
    elif risk == "low":
        timing_note = "LOW-RISK phase: run checks now; AI review can wait until end of plan (--base <plan-start-sha>)."
    else:
        timing_note = "STANDARD phase: review now if diff touches shared logic, or batch at end of plan (--base <plan-start-sha>)."

    steps = [
        {
            "order": 1,
            "where": "TERMINAL",
            "tokens": "0 tokens",
            "title": "Run phase Verification Commands (build, lint, tests)",
            "commands": verify_cmds or ["<run Verification Commands from phase file>"],
            "output_action": "If any check fails, fix and re-run. Continue ONLY when every check exits 0.",
        },
        {
            "order": 2,
            "where": "TERMINAL",
            "tokens": "0 tokens",
            "title": "Run code-review-prep and copy output to clipboard",
            "commands": [f"{{ echo '=== CODE-REVIEW-PREP ==='; {prep_cmd}; echo '=== VERIFY ==='; echo 'CHECKS: PASS'; }} | pbcopy"],
            "output_action": "Do NOT paste into the heavy finished phase session — keep it in your clipboard for Step 3.",
        },
        {
            "order": 3,
            "where": "FRESH SESSION",
            "tokens": f"minimal ({review_mode})",
            "title": f"Open a NEW session, pick {model_hint}, paste prompt + clipboard",
            "commands": [review_prompt],
            "output_action": "Paste the Step 2 clipboard output right below this prompt. Collect P0/P1/P2 findings.",
        },
        {
            "order": 4,
            "where": "FIX + TERMINAL",
            "tokens": "0 tokens (verify)",
            "title": "Fix P0/P1 findings (sweep full function & callers), then re-run checks",
            "commands": verify_cmds or ["<re-run Verification Commands>"],
            "output_action": "Re-run Step 2 + Step 3 (quick) ONLY if a fix introduced new logic or new paths.",
        },
        {
            "order": 5,
            "where": "TERMINAL",
            "tokens": "0 tokens",
            "title": "Mark this phase done (ONLY after checks and review pass)",
            "commands": [done_cmd],
            "output_action": "Checks off tasks in the phase TODO and syncs progress.md atomically.",
        },
        {
            "order": 6,
            "where": "TERMINAL",
            "tokens": "0 tokens",
            "title": "Generate the next fresh-session prompt",
            "commands": [next_cmd],
            "output_action": "Open a brand-new session and paste the copied prompt as message #1.",
        },
    ]

    if args.json:
        print(json.dumps({
            "plan": p["name"],
            "phase": phase_name,
            "risk": risk,
            "review_mode": review_mode,
            "timing_note": timing_note,
            "copied_via": copied,
            "review_prompt": review_prompt,
            "done_cmd": done_cmd,
            "next_cmd": next_cmd,
            "steps": steps,
        }, indent=2, ensure_ascii=False))
        return

    if args.raw:
        lines = [
            f"Post-Phase Next Steps — {p['name']} / {phase_name} (risk: {risk}, review: {review_mode})",
            timing_note,
            "",
        ]
        for s in steps:
            lines.append(f"{s['order']}. [{s['where']} · {s['tokens']}] {s['title']}")
            for c in s["commands"]:
                lines.append(f"   $ {c}" if s["where"] != "FRESH SESSION" else f"   > {c}")
            lines.append(f"   -> {s['output_action']}")
        print("\n".join(lines))
        return

    risk_badge = st.red("HIGH RISK") if risk == "high" else (st.green("LOW RISK") if risk == "low" else st.yellow("STANDARD"))
    print(card_top(f"Post-Phase Checklist · {p['name']}", f"{phase_name} · {risk_badge}", st))
    print(card_row("Timing", timing_note, st))
    print(card_row("Review", f"code-review ({review_mode}) · {model_hint}", st))
    for s in steps:
        badge = st.green(f"{s['where']} · {s['tokens']}") if s["where"] != "FRESH SESSION" else st.yellow(f"{s['where']} · {s['tokens']}")
        print(card_sec(f"Step {s['order']}  [{badge}]  {s['title']}", st))
        for c in s["commands"]:
            prefix = st.cyan("> ") if s["where"] == "FRESH SESSION" else st.dim("$ ")
            print(card_line(f"{prefix}{c}", st))
        print(card_line(st.dim(f"↳ Output: {s['output_action']}"), st))
    foot = f"📋 Copied Step 3 review prompt via {copied}." if copied else "💡 Add --copy to copy Step 3's fresh-session review prompt, or --base <ref> for branch reviews."
    print(card_end(foot, st))


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dir", default=argparse.SUPPRESS, help="Workspace or plans/ directory (default: current directory)")
    common.add_argument("--color", action="store_const", const="always", dest="color_mode", default=argparse.SUPPRESS)
    common.add_argument("--no-color", action="store_const", const="never", dest="color_mode", default=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output JSON")

    parser = argparse.ArgumentParser(description="Local Phased-Planning CLI.", parents=[common])
    parser.add_argument("-V", "--version", action="version", version=f"phased-plan {__version__}")


    sub = parser.add_subparsers(dest="cmd")

    p_init = sub.add_parser("init", parents=[common], help="Scaffold a new plans/<NN-slug>/ structure")
    p_init.add_argument("slug", help="Feature slug (e.g. billing-refund or 02-billing-refund)")
    p_init.add_argument("--phases", type=int, default=None, help="Number of phase TODO files (default: 3, or len(--phase-repos))")
    p_init.add_argument("--title", help="Human-readable plan title")
    p_init.add_argument("--goal", help="Concise Goal statement written directly into plan.md")
    p_init.add_argument("--non-goals", dest="non_goals", help="Explicit Non-Goals written into plan.md")
    p_init.add_argument("--repo", help="Single target repository for all phases (use --phase-repos for multi-repo plans)")
    p_init.add_argument("--phase-repos", dest="phase_repos", help="Comma-separated single target repository per phase (enforces 1 phase = 1 repo, e.g. my-backend,my-web,my-mobile)")
    p_init.add_argument("--phase-naming", dest="phase_naming", default="short", choices=["short", "full", "none"], help="Optional repo suffix in phase filenames: short role default (phase-01-backend.md), full project/repo name (phase-01-my-backend.md), or none (phase-01.md)")
    p_init.add_argument("--model", default="standard", choices=["standard", "high"], help="Default phase model")
    p_init.add_argument("--overview", action="store_true", help="Also append entry to plans/OVERVIEW.md")
    p_init.add_argument("--force", action="store_true", help="Reserved. Existing plans are protected.")

    p_status = sub.add_parser("status", parents=[common], help="Show visual progress dashboard for plans & phases")
    p_status.add_argument("slug", nargs="?", help="Optional substring filter for plan name")

    sub.add_parser("list", parents=[common], help="Compact table of all plans")

    p_next = sub.add_parser("next", parents=[common], help="Generate ready-to-paste fresh-session prompt for next phase")
    p_next.add_argument("slug", nargs="?", help="Optional substring filter for plan name")
    p_next.add_argument("--copy", action="store_true", help="Copy prompt to clipboard")
    p_next.add_argument("--raw", action="store_true", help="Print only raw prompt text")

    p_check = sub.add_parser("check", parents=[common], help="Validate plan line budgets, sections, and relative links")
    p_check.add_argument("slug", nargs="?", help="Optional substring filter for plan name")

    p_add = sub.add_parser("add-task", parents=[common], help="Append a new task to a phase's Atomic Checklist")
    p_add.add_argument("slug", help="Plan slug or substring (e.g. billing)")
    p_add.add_argument("phase", help="Phase number or filename (e.g. 1, 02, phase-02.md, phase-02-backend.md)")
    p_add.add_argument("task", help="Task description text")
    p_add.add_argument("--sync-next", action="store_true", help="Also overwrite a custom Next Exact Action in progress.md")

    p_done = sub.add_parser("done", parents=[common], help="Check off (or --undo) a task in a phase and sync progress.md")
    p_done.add_argument("slug", help="Plan slug or substring (e.g. billing)")
    p_done.add_argument("phase", help="Phase number or filename (e.g. 1, 02, phase-02.md, phase-02-backend.md)")
    p_done.add_argument("task", help="1-based task number, 'all', or substring match")
    p_done.add_argument("--confirm-all",action="store_true")
    p_done.add_argument("--undo", action="store_true", help="Uncheck task(s) back to [ ] and recalculate checklist counts")
    p_done.add_argument("--sync-next", action="store_true", help="Also overwrite a custom Next Exact Action in progress.md")

    p_decide = sub.add_parser("decide", parents=[common], help="Record a compact locked architectural/contract decision in decisions.md")
    p_decide.add_argument("slug", help="Plan slug or substring (e.g. billing)")
    p_decide.add_argument("decision", help="Concise single-line decision locked during this phase")
    p_decide.add_argument("--phase", help="Optional phase number/name (default: active phase)")
    p_decide.add_argument("--rationale", help="Optional short rationale explaining why")

    p_decisions = sub.add_parser("decisions", parents=[common], help="Show compact delta decisions recorded for plan(s)")
    p_decisions.add_argument("slug", nargs="?", help="Optional substring filter for plan name")

    p_finish = sub.add_parser("finish", parents=[common], help="Print ordered post-phase checklist (terminal vs fresh session, outputs & commands)")
    p_finish.add_argument("slug", nargs="?", help="Plan slug or substring (e.g. billing)")
    p_finish.add_argument("phase", nargs="?", help="Optional phase number/name (default: active phase)")
    p_finish.add_argument("--base", help="Optional git base ref for code-review-prep (default: uncommitted diff)")
    p_finish.add_argument("--risk", default="auto", choices=["auto", "low", "standard", "high"], help="Override risk tier (default: auto-detect from phase file)")
    p_finish.add_argument("--copy", action="store_true", help="Copy Step 3 fresh-session code-review prompt to clipboard")
    p_finish.add_argument("--raw", action="store_true", help="Print plain text checklist without box drawing")

    args = parser.parse_args(namespace=argparse.Namespace(dir=".", color_mode="auto", json=False))
    st = make_style(args.color_mode)
    plans_root = resolve_plans_root(args.dir)

    if args.cmd == "init":
        cmd_init(args, plans_root, st)
    elif args.cmd == "list":
        cmd_list(args, plans_root, st)
    elif args.cmd == "next":
        cmd_next(args, plans_root, st)
    elif args.cmd == "check":
        cmd_check(args, plans_root, st)
    elif args.cmd == "add-task":
        cmd_add_task(args, plans_root, st)
    elif args.cmd == "done":
        cmd_done(args, plans_root, st)
    elif args.cmd == "decide":
        cmd_decide(args, plans_root, st)
    elif args.cmd == "decisions":
        cmd_decisions(args, plans_root, st)
    elif args.cmd == "finish":
        cmd_finish(args, plans_root, st)
    else:
        if not hasattr(args, "slug"):
            args.slug = None
        cmd_status(args, plans_root, st)


if __name__ == "__main__":
    main()
