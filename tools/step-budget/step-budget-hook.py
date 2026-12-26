#!/usr/bin/env python3
"""Advisory budget hook. Uses fresh transcript samples or counts local events. Never compacts a chat."""

__version__ = "1.1.0"

import argparse
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

TAIL_WINDOWS = (262_144, 1_048_576, 4_194_304)
SPIKE_DELTA_TOKENS = 25_000
HIGH_UNCACHED_TOKENS = 50_000
DEFAULT_REPEAT_TOKENS = 50_000
DEFAULT_COOLDOWN_STEPS = 4
ERROR_LOG_MAX_BYTES = 262_144
ERROR_NOTIFY_STREAK = 3
SAFE_IDENT_RE = re.compile(r"[^A-Za-z0-9._:/-]")
MCP_PREFIX_RE = re.compile(r"^mcp__(.+?)__(.+)$")


def state_dir():
    root = Path(os.getenv("STEP_BUDGET_DIR") or Path.home() / ".local/state/token-guide-v2")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def log_error(agent, sid, kind, detail):
    """Append a structured JSONL error entry (rotating at 256KB) and mirror one line to stderr."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {
        "ts": ts,
        "agent": agent or "unknown",
        "sid": sid or "",
        "kind": kind,
        "detail": str(detail)[:400],
    }
    try:
        sys.stderr.write(f"[step-budget-hook] {entry['agent']} {kind}: {entry['detail']}\n")
    except OSError:
        pass
    try:
        root = state_dir()
        log_path = root / "errors.log"
        if log_path.exists() and log_path.stat().st_size >= ERROR_LOG_MAX_BYTES:
            backup = root / "errors.log.1"
            try:
                log_path.replace(backup)
            except OSError:
                pass
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def record_error_streak(agent):
    """Increment consecutive error streak for agent; returns new streak count."""
    try:
        path = state_dir() / "error_streak.json"
        data = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except ValueError:
                data = {}
        streak = int(data.get(agent, 0)) + 1
        data[agent] = streak
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)
        return streak
    except (OSError, ValueError, TypeError):
        return 1


def clear_error_streak(agent):
    """Clear consecutive error streak only when a streak file exists (zero writes on healthy runs)."""
    try:
        root = Path(os.getenv("STEP_BUDGET_DIR") or Path.home() / ".local/state/token-guide-v2")
        path = root / "error_streak.json"
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            path.unlink(missing_ok=True)
            return
        if not isinstance(data, dict) or agent not in data:
            return
        del data[agent]
        if not data:
            path.unlink(missing_ok=True)
        else:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            tmp.replace(path)
    except OSError:
        pass


def open_db():
    root = state_dir()
    db = sqlite3.connect(root / "events.sqlite3", timeout=2)
    db.execute("PRAGMA busy_timeout=2000")
    try:
        db.execute("PRAGMA journal_mode=WAL")
    except sqlite3.OperationalError:
        pass
    db.execute(
        "CREATE TABLE IF NOT EXISTS counts "
        "(agent TEXT, sid TEXT, n INTEGER, PRIMARY KEY(agent, sid))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS token_state ("
        "agent TEXT, sid TEXT, soft_sent INTEGER, hard_bucket INTEGER, "
        "usage_marker TEXT DEFAULT '', "
        "last_ctx INTEGER DEFAULT 0, last_bust_ctx INTEGER DEFAULT 0, "
        "last_bust_cached INTEGER DEFAULT -1, "
        "last_cached INTEGER DEFAULT 0, last_offset INTEGER DEFAULT 0, "
        "last_tr_path TEXT DEFAULT '', miss_logged INTEGER DEFAULT 0, "
        "last_alert_step INTEGER DEFAULT 0, last_alert_tier INTEGER DEFAULT 0, "
        "updated_at INTEGER DEFAULT 0, "
        "PRIMARY KEY(agent, sid))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS health ("
        "agent TEXT PRIMARY KEY, last_ok_at INTEGER DEFAULT 0, "
        "last_sid TEXT DEFAULT '', last_ctx INTEGER DEFAULT 0, "
        "last_step INTEGER DEFAULT 0)"
    )
    existing={row[1] for row in db.execute("PRAGMA table_info(token_state)")}
    for col in (
        "usage_marker TEXT DEFAULT ''",
        "last_ctx INTEGER DEFAULT 0",
        "last_bust_ctx INTEGER DEFAULT 0",
        "last_bust_cached INTEGER DEFAULT -1",
        "last_cached INTEGER DEFAULT 0",
        "last_offset INTEGER DEFAULT 0",
        "last_tr_path TEXT DEFAULT ''",
        "miss_logged INTEGER DEFAULT 0",
        "last_alert_step INTEGER DEFAULT 0",
        "last_alert_tier INTEGER DEFAULT 0",
        "updated_at INTEGER DEFAULT 0",
    ):
        try:
            if col.split()[0] in existing: continue
            db.execute(f"ALTER TABLE token_state ADD COLUMN {col}")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower(): raise
    return db


def count_event(db, agent, sid, reset):
    with db:
        db.execute("BEGIN IMMEDIATE")
        key = (agent, sid)
        if reset:
            db.execute("DELETE FROM counts WHERE agent=? AND sid=?", key)
            db.execute("DELETE FROM token_state WHERE agent=? AND sid=?", key)
            return 0
        db.execute("INSERT OR IGNORE INTO counts VALUES (?, ?, 0)", key)
        db.execute("UPDATE counts SET n=n+1 WHERE agent=? AND sid=?", key)
        return db.execute(
            "SELECT n FROM counts WHERE agent=? AND sid=?", key
        ).fetchone()[0]


def _safe_ident(text, max_len=36):
    cleaned = SAFE_IDENT_RE.sub("", str(text or "").strip())
    return cleaned[:max_len]


def _extract_safe_cmd(raw_cmd):
    if not isinstance(raw_cmd, str):
        return ""
    for tok in raw_cmd.strip().split():
        if "=" in tok and not tok.startswith("-"):
            continue
        base = Path(tok.strip("'\"")).name
        if re.fullmatch(r"[A-Za-z0-9._-]{1,20}", base):
            return base
        return ""
    return ""


def _format_tool_descriptor(name, args):
    raw_name = _safe_ident(name, 48)
    if not raw_name:
        return ""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = None
    if not isinstance(args, dict):
        args = {}

    # Normalize MCP tool calls to mcp:<server>/<tool>
    if raw_name == "call_mcp_tool":
        srv = _safe_ident(args.get("ServerName") or args.get("server_name") or args.get("server"), 24)
        tn = _safe_ident(args.get("ToolName") or args.get("tool_name") or args.get("tool"), 28)
        if srv and tn:
            return f"mcp:{srv}/{tn}"
        return "call_mcp_tool"
    m_mcp = MCP_PREFIX_RE.match(raw_name)
    if m_mcp:
        return f"mcp:{_safe_ident(m_mcp.group(1), 24)}/{_safe_ident(m_mcp.group(2), 28)}"

    lname = raw_name.lower()
    if any(k in lname for k in ("read", "view", "open", "edit", "write", "replace", "patch", "outline")):
        for key in ("Path", "TargetFile", "AbsolutePath", "file_path", "path", "target_file"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                base = _safe_ident(Path(val.strip()).name, 28)
                if base:
                    return f"{raw_name}({base})"
                break
    elif any(k in lname for k in ("command", "shell", "exec", "bash", "terminal")):
        cmd = _extract_safe_cmd(args.get("CommandLine") or args.get("command") or args.get("cmd"))
        if cmd:
            return f"{raw_name}({cmd})"
    return raw_name


def _collapse_tools(items, max_items=4):
    counts = {}
    order = []
    for item in items:
        if not item:
            continue
        if item not in counts:
            counts[item] = 0
            order.append(item)
        counts[item] += 1
    out = [f"{k} ×{counts[k]}" if counts[k] > 1 else k for k in order[:max_items]]
    if len(order) > max_items:
        out.append(f"+{len(order) - max_items} more")
    return out


def _extract_agy_tool_calls(obj):
    out = []
    tcs = obj.get("tool_calls")
    if isinstance(tcs, list):
        for tc in tcs:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
            desc = _format_tool_descriptor(
                tc.get("name") or fn.get("name"),
                tc.get("args") or tc.get("arguments") or fn.get("arguments"),
            )
            if desc:
                out.append(desc)
    return out


def _extract_claude_tool_calls(obj):
    out = []
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return out
    content = msg.get("content")
    if not isinstance(content, list):
        return out
    for blk in content:
        if not isinstance(blk, dict) or blk.get("type") != "tool_use":
            continue
        desc = _format_tool_descriptor(blk.get("name"), blk.get("input"))
        if desc:
            out.append(desc)
    return out


def _parse_token_lines(lines):
    for idx in range(len(lines) - 1, -1, -1):
        raw = lines[idx]
        if b"PLANNER_RESPONSE" not in raw and b"last_token_usage" not in raw and b'"usage"' not in raw:
            continue
        try:
            obj = json.loads(raw.decode("utf-8", errors="ignore"))
        except ValueError:
            continue

        if not isinstance(obj, dict):
            continue
        # Antigravity transcript.jsonl: PLANNER_RESPONSE (input_tokens is uncached, cache_read_tokens is cached)
        if obj.get("type") == "PLANNER_RESPONSE":
            inp = obj.get("input_tokens")
            cached = obj.get("cache_read_tokens")
            if type(inp) is int and inp >= 0 and type(cached) is int and cached >= 0:
                total = inp + cached
                if total > 0:
                    # Collect tool_calls from the immediately preceding PLANNER_RESPONSE (the turn whose outputs fed this sample)
                    prev_tools = []
                    for j in range(idx - 1, -1, -1):
                        praw = lines[j]
                        if b"PLANNER_RESPONSE" not in praw:
                            continue
                        try:
                            pobj = json.loads(praw.decode("utf-8", errors="ignore"))
                        except ValueError:
                            continue
                        if isinstance(pobj, dict) and pobj.get("type") == "PLANNER_RESPONSE":
                            prev_tools = _extract_agy_tool_calls(pobj)
                            break
                    return total, cached, hashlib.sha256(raw).hexdigest(), _collapse_tools(prev_tools)

        # Claude Code projects/<encoded>/<sid>.jsonl: type == "assistant" with message.usage
        # Total input context = input_tokens + cache_read_input_tokens + cache_creation_input_tokens
        if obj.get("type") == "assistant" and not obj.get("isSidechain"):
            msg = obj.get("message")
            usage = msg.get("usage") if isinstance(msg, dict) else None
            if isinstance(usage, dict):
                inp = usage.get("input_tokens")
                c_read = usage.get("cache_read_input_tokens", 0)
                c_create = usage.get("cache_creation_input_tokens", 0)
                if (
                    type(inp) is int and inp >= 0
                    and type(c_read) is int and c_read >= 0
                    and type(c_create) is int and c_create >= 0
                ):
                    total = inp + c_read + c_create
                    if total > 0:
                        cur_mid = msg.get("id") or obj.get("requestId") or ""
                        marker_src = f"claude:{cur_mid}:{total}:{c_read}".encode() if cur_mid else raw
                        prev_tools = []
                        prev_mid = None
                        for j in range(idx - 1, -1, -1):
                            praw = lines[j]
                            if b'"assistant"' not in praw:
                                continue
                            try:
                                pobj = json.loads(praw.decode("utf-8", errors="ignore"))
                            except ValueError:
                                continue
                            if not isinstance(pobj, dict) or pobj.get("type") != "assistant" or pobj.get("isSidechain"):
                                continue
                            pmsg = pobj.get("message") if isinstance(pobj.get("message"), dict) else {}
                            pmid = pmsg.get("id") or pobj.get("requestId") or ""
                            if cur_mid and pmid == cur_mid:
                                continue
                            if prev_mid is None:
                                prev_mid = pmid or f"row:{j}"
                            elif pmid != prev_mid:
                                break
                            prev_tools.extend(reversed(_extract_claude_tool_calls(pobj)))
                        prev_tools.reverse()
                        return total, c_read, hashlib.sha256(marker_src).hexdigest(), _collapse_tools(prev_tools)

        # Codex rollout-*.jsonl: event_msg payload.type == "token_count" (input_tokens includes cached_input_tokens)
        payload = obj.get("payload")
        if isinstance(payload, dict) and payload.get("type") == "token_count":
            info = payload.get("info")
            last = info.get("last_token_usage") if isinstance(info, dict) else None
            if isinstance(last, dict):
                inp = last.get("input_tokens")
                cached = last.get("cached_input_tokens")
                if type(inp) is int and inp > 0 and type(cached) is int and 0 <= cached <= inp:
                    prev_tools = []
                    for j in range(idx - 1, -1, -1):
                        praw = lines[j]
                        if b"token_count" in praw:
                            try:
                                pobj = json.loads(praw.decode("utf-8", errors="ignore"))
                                if isinstance(pobj, dict) and isinstance(pobj.get("payload"), dict) and pobj["payload"].get("type") == "token_count":
                                    break
                            except ValueError:
                                pass
                        if b"function_call" not in praw and b"custom_tool_call" not in praw:
                            continue
                        try:
                            pobj = json.loads(praw.decode("utf-8", errors="ignore"))
                        except ValueError:
                            continue
                        ppl = pobj.get("payload") if isinstance(pobj, dict) else None
                        if isinstance(ppl, dict) and ppl.get("type") in ("function_call", "custom_tool_call"):
                            desc = _format_tool_descriptor(ppl.get("name"), ppl.get("arguments") or ppl.get("input"))
                            if desc:
                                prev_tools.append(desc)
                    prev_tools.reverse()
                    return inp, cached, hashlib.sha256(raw).hexdigest(), _collapse_tools(prev_tools)
    return None


def _read_slice_lines(path, start, length):
    with path.open("rb") as fh:
        if start > 0:
            fh.seek(start - 1)
            prev_byte = fh.read(1)
            partial_first = prev_byte != b"\n"
        else:
            fh.seek(0)
            partial_first = False
        chunk = fh.read(length)
    lines = chunk.splitlines()
    if partial_first and lines:
        lines = lines[1:]
    return lines


def read_latest_tokens(transcript_path, prev_tr_path="", prev_offset=0, prev_ctx=0, prev_cached=0):
    """Return (token_info, new_offset, file_nonempty) from an AGY, Codex, or Claude Code JSONL transcript.

    Uses incremental byte-offset reading when the same file has grown since last run;
    falls back to stepped tail windows (256KB -> 1MB -> 4MB) on first read or file shrink.
    """
    if not isinstance(transcript_path, str) or not transcript_path.strip():
        return None, 0, False
    path = Path(transcript_path).expanduser()
    if not path.is_file():
        return None, 0, False
    size = path.stat().st_size
    if size <= 0:
        return None, 0, False

    same_file = prev_tr_path == transcript_path and 0 < prev_offset <= size
    if same_file:
        if size == prev_offset:
            if prev_ctx > 0:
                return (prev_ctx, prev_cached, None, []), size, True
        else:
            delta = size - prev_offset
            read_len = min(delta, TAIL_WINDOWS[-1])
            start = max(0, size - read_len - 32768)
            read_len = size - start
            found = _parse_token_lines(_read_slice_lines(path, start, read_len))
            if found is not None:
                return found, size, True
            if prev_ctx > 0:
                return (prev_ctx, prev_cached, None, []), size, True

    for window in TAIL_WINDOWS:
        read_len = min(size, window)
        start = size - read_len
        found = _parse_token_lines(_read_slice_lines(path, start, read_len))
        if found is not None:
            return found, size, True
        if read_len >= size:
            break
    return None, size, True


def _budget_bar(ctx_tokens, hard_tok, width=10, max_over=6):
    pct = (ctx_tokens / hard_tok * 100.0) if hard_tok > 0 else 0.0
    if pct <= 100.0:
        filled = int(round(max(0.0, pct) / 100.0 * width))
        return "[" + ("█" * filled) + ("░" * (width - filled)) + "]", pct
    raw_over = (pct - 100.0) / 100.0 * width
    over_cells = max(1, min(max_over, int(round(raw_over))))
    cap_mark = "+" if raw_over > max_over else ""
    return "[" + ("█" * width) + "]" + ("▓" * over_cells) + cap_mark, pct


def diagnose(ctx_tokens, cached_tokens, uncached_tokens, prev_ctx, step_n, level, cmd, soft_tok, hard_tok, crit_tok, agent, sid):
    delta = ctx_tokens - prev_ctx if prev_ctx else 0
    delta_str = f" | +{delta / 1000:.1f}K since last sample" if delta >= SPIKE_DELTA_TOKENS else ""
    tier = 3 if ctx_tokens >= crit_tok else (2 if ctx_tokens >= hard_tok else 1)
    short_sid = _safe_ident(sid, 12) or "latest"

    if prev_ctx and uncached_tokens >= HIGH_UNCACHED_TOKENS and cached_tokens < ctx_tokens * 0.75:
        cause = "HIGH UNCACHED INPUT"
        model_advice = "Check new data, model and prefix changes. Cache invalidation cannot be inferred."
    elif delta >= SPIKE_DELTA_TOKENS:
        cause = "LARGE SINGLE-STEP JUMP" + (" + CEILING" if level == "hard" else "")
        model_advice = "Review recent tool output. Save a checkpoint before reducing context."
    elif level == "hard":
        cause = "SESSION BLOAT"
        model_advice = (
            f"Above the chosen {hard_tok:,} token budget. Save a checkpoint, then consider {cmd} "
            f"or session-handoff and review its Resume Prompt."
        )
    else:
        cause = "APPROACHING BUDGET"
        model_advice = f"Input reached the {soft_tok:,} warning. Review before {hard_tok:,} tokens."

    if tier == 3:
        tier_icon, tier_label = "🔴", "HANDOFF RECOMMENDED"
        user_action = (
            f"Let this reply finish, then stop expanding this chat. Save a checkpoint with "
            f"`session-handoff --agent {agent} --sid {short_sid} --emergency --copy` "
            f"and review its Resume Prompt before starting a fresh session."
        )
    elif tier == 2:
        tier_icon, tier_label = "🟠", "COMPACT / WRAP UP"
        user_action = (
            f"Let this reply finish, then run `{cmd}` (for a small remaining step) or save a checkpoint "
            f"with `session-handoff --agent {agent} --sid {short_sid} --dry-run` and review its Resume Prompt."
        )
    else:
        tier_icon, tier_label = "🟡", "WATCH"
        if cause == "HIGH UNCACHED INPUT":
            user_action = (
                f"No need to stop yet (context is still under `{hard_tok / 1000:.0f}K`). After this reply finishes, "
                f"check why `{uncached_tokens / 1000:.1f}K` uncached tokens were sent (large tool output, new files, or model/prefix change)."
            )
        else:
            user_action = (
                f"Continue this step, but avoid starting a new task here; narrow large reads before hitting `{hard_tok / 1000:.0f}K`."
            )

    return cause, model_advice, delta_str, tier, tier_icon, tier_label, user_action, short_sid


def eval_token_budget(
    db, agent, sid, ctx_tokens, cached_tokens, step_n, soft_tok, hard_tok, repeat_tok,
    tr_path="", new_offset=0, marker=None, crit_tok=0, cooldown_steps=DEFAULT_COOLDOWN_STEPS,
    recent_tools=(),
):
    reset_below = int(soft_tok * 0.75)
    crit_tok = crit_tok if crit_tok > hard_tok else int(hard_tok * 1.6)
    uncached_tokens = max(0, ctx_tokens - cached_tokens)
    cache_pct = (cached_tokens / ctx_tokens * 100.0) if ctx_tokens > 0 else 0.0
    cmd = "/summarize" if agent == "cursor" else "/compact"
    now = int(time.time())

    with db:
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute(
            "SELECT usage_marker,last_offset,last_tr_path,last_ctx,last_cached "
            "FROM token_state WHERE agent=? AND sid=?",
            (agent, sid),
        ).fetchone()
        # Older installations have an offset but no usage digest. Seed it without a false alert.
        if (saved and saved[2] == tr_path and not saved[0] and marker
                and (ctx_tokens, cached_tokens) == (saved[3], saved[4])):
            db.execute(
                "UPDATE token_state SET usage_marker=?,last_offset=? WHERE agent=? AND sid=?",
                (marker, new_offset, agent, sid),
            )
            return None, None
        if saved and saved[2] == tr_path and (marker is None or marker == saved[0]):
            if new_offset > saved[1]:
                db.execute("UPDATE token_state SET last_offset=? WHERE agent=? AND sid=?", (new_offset, agent, sid))
            return None, None
        db.execute("INSERT OR IGNORE INTO token_state(agent,sid,soft_sent,hard_bucket) VALUES(?,?,0,-1)", (agent, sid))
        db.execute("UPDATE token_state SET usage_marker=? WHERE agent=? AND sid=?", (marker, agent, sid))
        row = db.execute(
            "SELECT soft_sent, hard_bucket, last_ctx, last_bust_ctx, last_bust_cached, "
            "last_alert_step, last_alert_tier "
            "FROM token_state WHERE agent=? AND sid=?",
            (agent, sid),
        ).fetchone()
        soft_sent, hard_bucket, prev_ctx, last_bust_ctx, last_bust_cached, last_alert_step, last_alert_tier = (
            row if row else (0, -1, 0, 0, -1, 0, 0)
        )
        last_alert_step = last_alert_step or 0
        last_alert_tier = last_alert_tier or 0

        if ctx_tokens < reset_below and not (prev_ctx and uncached_tokens >= HIGH_UNCACHED_TOKENS and cache_pct < 75):
            if soft_sent or hard_bucket >= 0 or last_bust_ctx or last_bust_cached >= 0 or last_alert_step or last_alert_tier:
                db.execute(
                    "INSERT INTO token_state "
                    "(agent, sid, soft_sent, hard_bucket, last_ctx, last_bust_ctx, last_bust_cached, "
                    "last_cached, last_offset, last_tr_path, miss_logged, last_alert_step, last_alert_tier, updated_at) "
                    "VALUES (?, ?, 0, -1, ?, 0, -1, ?, ?, ?, 0, 0, 0, ?) "
                    "ON CONFLICT(agent, sid) DO UPDATE SET soft_sent=0, hard_bucket=-1, "
                    "last_ctx=excluded.last_ctx, last_bust_ctx=0, last_bust_cached=-1, last_cached=excluded.last_cached, "
                    "last_offset=excluded.last_offset, last_tr_path=excluded.last_tr_path, "
                    "miss_logged=0, last_alert_step=0, last_alert_tier=0, updated_at=excluded.updated_at",
                    (agent, sid, ctx_tokens, cached_tokens, new_offset, tr_path, now),
                )
                db.execute("UPDATE counts SET n=1 WHERE agent=? AND sid=?", (agent, sid))
            else:
                db.execute(
                    "INSERT INTO token_state "
                    "(agent, sid, soft_sent, hard_bucket, last_ctx, last_bust_ctx, last_bust_cached, "
                    "last_cached, last_offset, last_tr_path, miss_logged, updated_at) "
                    "VALUES (?, ?, 0, -1, ?, 0, -1, ?, ?, ?, 0, ?) "
                    "ON CONFLICT(agent, sid) DO UPDATE SET last_ctx=excluded.last_ctx, "
                    "last_cached=excluded.last_cached, last_offset=excluded.last_offset, "
                    "last_tr_path=excluded.last_tr_path, miss_logged=0, updated_at=excluded.updated_at",
                    (agent, sid, ctx_tokens, cached_tokens, new_offset, tr_path, now),
                )
            return None, None

        # Deduplicate HIGH UNCACHED INPUT on the exact (ctx_tokens, cached_tokens) pair so a cache drop
        # at the same total input still raises a distinct alert while identical repeats stay quiet.
        is_bust = (
            prev_ctx > 0
            and uncached_tokens >= HIGH_UNCACHED_TOKENS
            and cache_pct < 75.0
            and (ctx_tokens, cached_tokens) != (last_bust_ctx, last_bust_cached)
        )

        level = None
        new_soft = soft_sent
        new_bucket = hard_bucket
        new_bust_ctx = last_bust_ctx
        new_bust_cached = last_bust_cached
        new_alert_step = last_alert_step
        new_alert_tier = last_alert_tier

        spike = prev_ctx and ctx_tokens - prev_ctx >= SPIKE_DELTA_TOKENS
        crossed_critical = ctx_tokens >= crit_tok and last_alert_tier < 3
        if ctx_tokens >= hard_tok:
            bucket = (ctx_tokens - hard_tok) // repeat_tok
            if bucket > hard_bucket or crossed_critical or is_bust or spike:
                level = "hard"
                cand_soft = 1
                cand_bucket = max(hard_bucket, bucket)
        elif ctx_tokens >= soft_tok and (not soft_sent or is_bust or spike):
            level = "soft"
            cand_soft = 1
            cand_bucket = hard_bucket
        elif is_bust:
            level = "bust"
            cand_soft = soft_sent
            cand_bucket = hard_bucket

        tier = 3 if ctx_tokens >= crit_tok else (2 if ctx_tokens >= hard_tok else 1)
        if level:
            escalated = tier > last_alert_tier
            cooldown_ok = (last_alert_step <= 0) or (cooldown_steps <= 0) or ((step_n - last_alert_step) >= cooldown_steps)
            if not (escalated or is_bust or cooldown_ok):
                level = None
            else:
                new_soft = cand_soft
                new_bucket = cand_bucket
                new_alert_step = step_n
                new_alert_tier = tier
                if is_bust:
                    new_bust_ctx = ctx_tokens
                    new_bust_cached = cached_tokens

        db.execute(
            "INSERT INTO token_state "
            "(agent, sid, soft_sent, hard_bucket, last_ctx, last_bust_ctx, last_bust_cached, "
            "last_cached, last_offset, last_tr_path, miss_logged, last_alert_step, last_alert_tier, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?) "
            "ON CONFLICT(agent, sid) DO UPDATE SET soft_sent=excluded.soft_sent, "
            "hard_bucket=excluded.hard_bucket, last_ctx=excluded.last_ctx, "
            "last_bust_ctx=excluded.last_bust_ctx, last_bust_cached=excluded.last_bust_cached, "
            "last_cached=excluded.last_cached, last_offset=excluded.last_offset, "
            "last_tr_path=excluded.last_tr_path, miss_logged=0, "
            "last_alert_step=excluded.last_alert_step, last_alert_tier=excluded.last_alert_tier, "
            "updated_at=excluded.updated_at",
            (agent, sid, new_soft, new_bucket, ctx_tokens, new_bust_ctx, new_bust_cached,
             cached_tokens, new_offset, tr_path, new_alert_step, new_alert_tier, now),
        )

        if not level:
            return None, None

        cause, model_advice, delta_str, tier, tier_icon, tier_label, user_action, short_sid = diagnose(
            ctx_tokens, cached_tokens, uncached_tokens, prev_ctx, step_n, level, cmd,
            soft_tok, hard_tok, crit_tok, agent, sid,
        )
        tools_inline = ", ".join(recent_tools) if recent_tools else ""
        tag = (
            f"[Context {ctx_tokens / 1000:.1f}K | "
            f"Cached share {cache_pct:.0f}% ({cached_tokens / 1000:.1f}K cached, "
            f"{uncached_tokens / 1000:.1f}K uncached){delta_str} | event {step_n}]"
        )
        tools_suffix = f" [Recent tools: {tools_inline}]" if tools_inline else ""
        model_msg = f"{tag} [{cause}]{tools_suffix} {model_advice}"

        bar, pct_budget = _budget_bar(ctx_tokens, hard_tok)
        over_md = f" · `+{((ctx_tokens - hard_tok) / 1000):.1f}K` over" if ctx_tokens > hard_tok else ""
        jump_md = f" · **Jump:** `+{((ctx_tokens - prev_ctx) / 1000):.1f}K`" if (prev_ctx and ctx_tokens - prev_ctx >= SPIKE_DELTA_TOKENS) else ""
        md_lines = [
            "",
            "---",
            f"> {tier_icon} **Step-Budget Hook · `{tier_label}`** (`{cause}` · Event `{step_n}`)",
            f"> **Context:** `{bar}` `{ctx_tokens / 1000:.1f}K / {hard_tok / 1000:.0f}K` (`{pct_budget:.0f}%`{over_md}) · "
            f"**Cache:** `{cache_pct:.0f}%` (`{cached_tokens / 1000:.1f}K` cached · `{uncached_tokens / 1000:.1f}K` uncached){jump_md}",
        ]
        if recent_tools:
            tools_md = " · ".join(f"`{t}`" for t in recent_tools)
            md_lines.append(f"> **Recent tools:** {tools_md}")
        md_lines.extend([
            ">",
            f"> 💡 **What to do:** {user_action}",
            f"> 🔍 **Inspect:** `session-monitor --agent {agent} --sid {short_sid}`",
        ])
        user_md = "\n".join(md_lines)
        return model_msg, user_md


def record_health(db, agent, sid, ctx_tokens, step_n):
    now = int(time.time())
    with db:
        db.execute(
            "INSERT INTO health (agent, last_ok_at, last_sid, last_ctx, last_step) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(agent) DO UPDATE SET last_ok_at=excluded.last_ok_at, "
            "last_sid=excluded.last_sid, last_ctx=excluded.last_ctx, last_step=excluded.last_step",
            (agent, now, sid, ctx_tokens, step_n),
        )


def _plain_terminal_notice(user_md, fallback):
    if not user_md:
        return fallback
    cleaned = []
    for ln in user_md.splitlines():
        s = ln.strip()
        if not s or s == "---" or s == ">":
            continue
        if s.startswith("> "):
            s = s[2:]
        s = s.replace("**", "").replace("`", "")
        cleaned.append(s)
    return "\n".join(cleaned) or fallback


def format_output(agent, message, hook_event_name, user_md=None, cursor_mode="ask", is_hard=False):
    if agent == "agy":
        step = {"systemMessage": message}
        if user_md:
            step["metadata"] = {"user_markdown": user_md}
        return {"injectSteps": [{"systemMessage": step}]}
    if agent == "codex":
        return {
            "hookSpecificOutput": {
                "hookEventName": hook_event_name or "PostToolUse",
                "additionalContext": message,
            }
        }
    if agent == "claude":
        out = {
            "hookSpecificOutput": {
                "hookEventName": hook_event_name or "PostToolUse",
                "additionalContext": message,
            }
        }
        notice = _plain_terminal_notice(user_md, message)
        if notice:
            out["systemMessage"] = notice
        return out
    # Client support for ask and message delivery varies.
    if cursor_mode in ("ask", "deny"):
        icon = "🟠" if is_hard else "🟡"
        title = "Context Budget Ceiling" if is_hard else "Context Budget Notice"
        user_msg = user_md.strip() if user_md else f"{icon} {title}: {message}"
        return {
            "permission": cursor_mode,
            "user_message": user_msg,
            "agent_message": message,
        }
    return {"additional_context": message}


def quiet_output(agent, cursor_mode):
    if agent == "cursor" and cursor_mode in ("ask", "deny"):
        return {"permission": "allow"}
    return {}


def resolve_cursor_mode(args):
    cursor_mode = args.cursor_mode or os.getenv("CURSOR_MODE", "ask")
    return cursor_mode if cursor_mode in ("ask", "deny", "post") else "ask"


def agy_health_notice(streak, kind):
    script_name = Path(sys.argv[0]).name or "step-budget-hook.py"
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "",
                    "metadata": {
                        "user_markdown": (
                            "\n---\n"
                            "> ⚠️ **Context Monitor · Hook Error**\n"
                            f"> Hook failed `{streak}` times in a row (`{kind}`). "
                            "Execution continues normally (fail-open).\n"
                            ">\n"
                            f"> 💡 **Inspect:** `python3 ~/.local/share/token-guide-v2/bin/{script_name} --doctor`"
                        )
                    },
                }
            }
        ]
    }


def _doc_vis_len(text):
    clean = re.sub(r"\x1b\[[0-9;]*m", "", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡") else 1 for c in clean)


class _DocStyle:
    """Zero-dependency ANSI styler for --doctor terminal output only."""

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


def _make_doc_style(color_mode="auto"):
    if color_mode == "always":
        return _DocStyle(True)
    if color_mode == "never":
        return _DocStyle(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return _DocStyle(is_tty and not no_color)


def _doc_top(title, right_text, st, width=78):
    dashes = max(3, width - _doc_vis_len(title) - _doc_vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def _doc_sec(title, st, width=78):
    dashes = max(3, width - _doc_vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def _doc_line(text, st):
    return f"{st.gray('│')}  {text}"


def _doc_end(text, st):
    return f"{st.gray('╰─')} {text}"


def run_doctor(color_mode="auto"):
    st = _make_doc_style(color_mode)
    root = Path(os.getenv("STEP_BUDGET_DIR") or Path.home() / ".local/state/token-guide-v2")
    db_path = root / "events.sqlite3"
    log_path = root / "errors.log"
    streak_path = root / "error_streak.json"

    db_info = None
    agent_rows = []
    if db_path.is_file():
        db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            mode = db.execute("PRAGMA journal_mode").fetchone()[0]
            db_info = (db_path.stat().st_size, mode)
            tables = {
                r[0] for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            counts = {}
            if "counts" in tables:
                for ag, cnt, max_n in db.execute(
                    "SELECT agent, COUNT(*), MAX(n) FROM counts GROUP BY agent"
                ):
                    counts[ag] = (cnt, max_n)
            tokens = {}
            if "token_state" in tables:
                for ag, max_ctx in db.execute(
                    "SELECT agent, MAX(last_ctx) FROM token_state GROUP BY agent"
                ):
                    tokens[ag] = max_ctx or 0
            health = {}
            if "health" in tables:
                for ag, ts, sid, ctx, step in db.execute(
                    "SELECT agent, last_ok_at, last_sid, last_ctx, last_step FROM health"
                ):
                    health[ag] = (ts, sid, ctx, step)
            for ag in sorted(set(counts) | set(tokens) | set(health)):
                sess, max_n = counts.get(ag, (0, 0))
                max_ctx = tokens.get(ag, 0)
                h = health.get(ag)
                if h and h[0]:
                    last_ts = datetime.fromtimestamp(h[0], timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
                    last_sample = f"{h[2] / 1000:.1f}K · step {h[3]}"
                else:
                    last_ts = "n/a"
                    last_sample = "n/a"
                agent_rows.append((ag, sess, max_n, max_ctx, last_ts, last_sample))
        finally:
            db.close()

    streaks = None
    if streak_path.is_file():
        try:
            loaded = json.loads(streak_path.read_text(encoding="utf-8"))
            if loaded:
                streaks = loaded
        except (OSError, ValueError):
            pass

    err_lines = []
    recent_24h = 0
    if log_path.is_file():
        err_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        cutoff = time.time() - 86400
        for line in err_lines:
            try:
                obj = json.loads(line)
                dt = datetime.strptime(obj["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                if dt.timestamp() >= cutoff:
                    recent_24h += 1
            except (ValueError, KeyError, TypeError):
                pass

    if streaks:
        badge = st.red("🔴 ERROR STREAK")
    elif recent_24h > 0:
        badge = st.yellow(f"🟡 {recent_24h} ERROR(S) IN 24H")
    elif db_info is None:
        badge = st.dim("⚪ NOT INITIALIZED")
    else:
        badge = st.green("🟢 HEALTHY")

    print(_doc_top("Step-Budget Hook · Diagnostics", badge, st, width=78))
    print(_doc_line(f"{st.dim('State dir :')} {st.white(str(root))}", st))
    if db_info is None:
        print(_doc_line(f"{st.dim('Database  :')} {st.yellow('NOT FOUND (hook has not recorded any events yet)')}", st))
    else:
        size_b, mode = db_info
        mode_col = st.green(f"journal_mode={mode}") if str(mode).lower() == "wal" else st.yellow(f"journal_mode={mode}")
        print(_doc_line(f"{st.dim('Database  :')} {st.green('OK')} ({size_b:,} bytes, {mode_col})", st))
        print(_doc_sec(f"Recorded Agents ({len(agent_rows)})", st, width=78))
        if not agent_rows:
            print(_doc_line(st.dim("No recorded sessions yet."), st))
        else:
            hdr = f"{'CLIENT':8s} {'SESSIONS':>8s} {'MAX STEP':>9s} {'MAX CTX':>9s}  {'LAST OK (UTC)':20s}  LAST SAMPLE"
            print(_doc_line(st.dim(hdr), st))
            print(_doc_line(st.gray("─" * 74), st))
            for ag, sess, max_n, max_ctx, last_ts, last_sample in agent_rows:
                ctx_s = f"{max_ctx / 1000:.1f}K"
                print(_doc_line(
                    f"{st.cyan(f'{ag:8s}')} {sess:8d} {max_n:9d} {st.white(f'{ctx_s:>9s}')}  "
                    f"{st.dim(f'{last_ts:20s}')}  {last_sample}",
                    st,
                ))

    print(_doc_sec("Health & Errors", st, width=78))
    if streaks:
        print(_doc_line(f"{st.dim('Streaks   :')} {st.red(f'ACTIVE ERROR STREAK {streaks}')}", st))
    if not log_path.is_file():
        print(_doc_line(f"{st.dim('Errors log:')} {st.green('✓ clean (no errors recorded)')}", st))
    else:
        summary_s = f"{len(err_lines)} total ({recent_24h} in last 24h)"
        colored_s = st.yellow(summary_s) if recent_24h else st.green(summary_s)
        print(_doc_line(f"{st.dim('Errors log:')} {colored_s} -> {st.dim(str(log_path))}", st))
        for line in err_lines[-5:]:
            try:
                obj = json.loads(line)
                ts_s = obj.get("ts", "?")
                ag_s = obj.get("agent", "?")
                kd_s = obj.get("kind", "error")
                msg_s = str(obj.get("detail") or obj.get("msg") or "")[:96]
                print(_doc_line(f"  {st.gray('•')} {st.dim(ts_s)} {st.cyan('[' + ag_s + ']')} {st.yellow(kd_s)}: {msg_s}", st))
            except (ValueError, TypeError, AttributeError):
                print(_doc_line(f"  {st.gray('•')} {line[:110]}", st))

    print(_doc_end(st.dim("Fail-open hook · run `sh tools/step-budget/smoke-test.sh` for offline verification"), st))


def handle(args):
    cursor_mode = resolve_cursor_mode(args)

    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        raise ValueError("Hook stdin payload must be a JSON object")
    sid = (
        payload.get("conversationId")
        or payload.get("conversation_id")
        or payload.get("session_id")
    )
    if not isinstance(sid, str) or not sid.strip():
        return quiet_output(args.agent, cursor_mode)
    sid = sid.strip()

    default_soft, default_hard = (10, 13) if args.agent == "agy" else (20, 28)
    soft = args.soft if args.soft is not None else int(os.getenv("STEP_SOFT", str(default_soft)))
    hard = args.hard if args.hard is not None else int(os.getenv("STEP_HARD", str(default_hard)))
    soft_tok = (
        args.soft_tokens
        if args.soft_tokens is not None
        else int(os.getenv("CTX_SOFT", "80000"))
    )
    hard_tok = (
        args.hard_tokens
        if args.hard_tokens is not None
        else int(os.getenv("CTX_HARD", "110000"))
    )
    crit_tok = (
        args.critical_tokens
        if args.critical_tokens is not None
        else int(os.getenv("CTX_CRITICAL", str(int(hard_tok * 1.6))))
    )
    repeat_tok = (
        args.repeat_tokens
        if args.repeat_tokens is not None
        else int(os.getenv("CTX_REPEAT", str(DEFAULT_REPEAT_TOKENS)))
    )
    cooldown_steps = (
        args.cooldown_steps
        if args.cooldown_steps is not None
        else int(os.getenv("CTX_COOLDOWN", str(DEFAULT_COOLDOWN_STEPS)))
    )
    if not (0 < soft < hard and 0 < soft_tok < hard_tok < crit_tok and repeat_tok > 0 and cooldown_steps >= 0):
        raise ValueError("Invalid budget limits")

    db = open_db()
    try:
        n = count_event(db, args.agent, sid, args.reset)
        if args.reset:
            return quiet_output(args.agent, cursor_mode)

        hook_event_name = payload.get("hook_event_name") or payload.get("hookEventName")
        transcript_path = payload.get("transcriptPath") or payload.get("transcript_path")

        prev_row = db.execute(
            "SELECT last_tr_path, last_offset, last_ctx, last_cached, miss_logged "
            "FROM token_state WHERE agent=? AND sid=?",
            (args.agent, sid),
        ).fetchone()
        prev_tr_path, prev_offset, prev_ctx, prev_cached, miss_logged = (
            prev_row if prev_row else ("", 0, 0, 0, 0)
        )

        token_info, new_offset, file_nonempty = read_latest_tokens(
            None if args.agent=="cursor" else transcript_path,
            prev_tr_path=prev_tr_path or "",
            prev_offset=prev_offset or 0,
            prev_ctx=prev_ctx or 0,
            prev_cached=prev_cached or 0,
        )

        if token_info is not None:
            ctx_tokens, cached_tokens, marker, recent_tools = token_info
            model_msg, user_md = eval_token_budget(
                db, args.agent, sid, ctx_tokens, cached_tokens, n,
                soft_tok, hard_tok, repeat_tok,
                tr_path=transcript_path or "", new_offset=new_offset, marker=marker,
                crit_tok=crit_tok, cooldown_steps=cooldown_steps, recent_tools=recent_tools,
            )
            record_health(db, args.agent, sid, ctx_tokens, n)
            clear_error_streak(args.agent)
            if not model_msg:
                return quiet_output(args.agent, cursor_mode)
            return format_output(
                args.agent, model_msg, hook_event_name, user_md,
                cursor_mode=cursor_mode, is_hard=(ctx_tokens >= hard_tok),
            )

        if file_nonempty and n >= 2 and not miss_logged:
            log_error(
                args.agent, sid, "token_miss",
                f"No compatible token telemetry (size={new_offset}, step={n}); using step fallback",
            )
            now = int(time.time())
            with db:
                db.execute(
                    "INSERT INTO token_state "
                    "(agent, sid, soft_sent, hard_bucket, last_ctx, last_bust_ctx, "
                    "last_cached, last_offset, last_tr_path, miss_logged, updated_at) "
                    "VALUES (?, ?, 0, -1, 0, 0, 0, ?, ?, 1, ?) "
                    "ON CONFLICT(agent, sid) DO UPDATE SET last_offset=excluded.last_offset, "
                    "last_tr_path=excluded.last_tr_path, miss_logged=1, updated_at=excluded.updated_at",
                    (args.agent, sid, new_offset, transcript_path or "", now),
                )

        record_health(db, args.agent, sid, 0, n)
        clear_error_streak(args.agent)

        # Step-Budget Fallback Mode (e.g., Cursor or missing transcript telemetry)
        cmd = "/summarize" if args.agent == "cursor" else "/compact"
        if n == soft:
            # In Cursor deny at each hard interval mode, skip blocking at soft so only hard ceiling triggers a deny
            if args.agent == "cursor" and cursor_mode == "deny":
                return quiet_output(args.agent, cursor_mode)
            message = (
                f"[Event {n}] Review event count. Narrow large reads "
                f"(try file-outline with source verification) and prepare a checkpoint."
            )
            return format_output(
                args.agent, message, hook_event_name, cursor_mode=cursor_mode, is_hard=False
            )
        if n >= hard and (n - hard) % 10 == 0:
            message = (
                f"[Event {n}] Event threshold reached. Save progress and pending checks. "
                f"Consider {cmd} if supported, or preview with session-handoff --dry-run "
                f"and review it before resuming in a fresh session."
            )
            return format_output(
                args.agent, message, hook_event_name, cursor_mode=cursor_mode, is_hard=True
            )
        return quiet_output(args.agent, cursor_mode)
    finally:
        db.close()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("-V", "--version", action="version", version=f"step-budget-hook {__version__}")
    parser.add_argument("--agent", choices=["cursor", "agy", "codex", "claude"])
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--soft", type=int)
    parser.add_argument("--hard", type=int)
    parser.add_argument("--soft-tokens", type=int)
    parser.add_argument("--hard-tokens", type=int)
    parser.add_argument("--critical-tokens", type=int)
    parser.add_argument("--repeat-tokens", type=int)
    parser.add_argument("--cooldown-steps", type=int)
    parser.add_argument("--cursor-mode", choices=["ask", "deny", "post"])
    parser.add_argument("--color", action="store_const", const="always", dest="color_mode", default="auto")
    parser.add_argument("--no-color", action="store_const", const="never", dest="color_mode")
    args = parser.parse_args()
    if args.doctor:
        run_doctor(args.color_mode)
        sys.exit(0)
    if not args.agent:
        parser.error("--agent is required unless --doctor is specified")
    cursor_mode = resolve_cursor_mode(args)
    try:
        print(json.dumps(handle(args)))
    except (OSError, sqlite3.Error, ValueError, AttributeError, TypeError) as exc:
        kind = type(exc).__name__
        log_error(args.agent, "", kind, exc)
        streak = record_error_streak(args.agent)
        if args.agent == "agy" and (
            streak == ERROR_NOTIFY_STREAK
            or (streak > ERROR_NOTIFY_STREAK and (streak - ERROR_NOTIFY_STREAK) % 10 == 0)
        ):
            print(json.dumps(agy_health_notice(streak, kind)))
        else:
            print(json.dumps(quiet_output(args.agent, cursor_mode)))
