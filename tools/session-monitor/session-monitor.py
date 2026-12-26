#!/usr/bin/env python3
"""Read-only local usage summary for supported JSONL variants. No model or billing API."""

__version__ = "1.1.0"
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

STATE = Path(os.getenv("STEP_BUDGET_DIR") or Path.home() / ".local/state/token-guide-v2")
SPIKE = 25_000


def discover(agent="all", prefix=None):
    """Select by agent and unambiguous prefix. mtime is a sorting key only."""
    home = Path.home()
    found = {}
    claude_dir = Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude")
    locations = [
        ("agy", home / ".gemini/antigravity/brain", "*/.system_generated/logs/transcript.jsonl"),
        ("agy-cli", home / ".gemini/antigravity-cli/brain", "*/.system_generated/logs/transcript.jsonl"),
        ("codex", Path(os.getenv("CODEX_HOME") or home / ".codex") / "sessions", "**/rollout-*.jsonl"),
        ("cursor", home / ".cursor/projects", "*/agent-transcripts/*/*.jsonl"),
        ("cursor", home / ".cursor/projects", "*/agent-transcripts/*.jsonl"),
        ("claude", claude_dir / "projects", "*/*.jsonl"),
    ]
    for kind, root, pattern in locations:
        if agent not in ("auto", "all", kind):
            continue
        for path in root.glob(pattern):
            if path.is_symlink() or not path.is_file():
                continue
            if kind == "claude" and path.stem.startswith("agent-"):
                continue
            sid = session_id(kind, path)
            if prefix and not sid.startswith(prefix):
                continue
            try:
                found[path.resolve()] = (path.stat().st_mtime, kind, sid, path)
            except OSError:
                continue
    if prefix and len(found) != 1:
        sys.exit(f"Session prefix matched {len(found)} files. Use the full ID and the agent name.")
    return sorted(found.values(), reverse=True)


def session_id(kind, path):
    if kind.startswith("agy") and len(path.parents) > 2 and path.parent.name == "logs":
        return path.parents[2].name
    if kind == "codex":
        match = re.search(r"([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$", path.stem, re.I)
        if match:
            return match[1]
    return path.stem


def stamp(value):
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value).astimezone()
        if isinstance(value, str):
            if value.isdigit():
                return stamp(int(value))
            # Normalize fractional seconds to 6 digits for broad Python compatibility.
            value = re.sub(r"(?<=:\d\d)\.(\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), value.strip())
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    return None


def label(value):
    return re.sub("[^a-zA-Z0-9._:/-]", "_", str(value or "unknown"))[:85]


def model_id(value):
    return value if isinstance(value, str) and value == label(value) else "unknown"


def valid(n):
    return type(n) is int and n >= 0


def rates(nums):
    if not isinstance(nums, (list, tuple)) or len(nums) != 3 or any(isinstance(v, bool) for v in nums):
        raise ValueError()
    v = [float(n) for n in nums]
    if not all(math.isfinite(x) and x >= 0 for x in v):
        raise ValueError()
    return v


def get_prices(path):
    if not path.is_file():
        return {}
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(records, dict):
            raise ValueError()
        result = {}
        for name, record in records.items():
            if not isinstance(record, dict) or not record.get("service") or not record.get("source") or not record.get("as_of"):
                raise ValueError()
            if label(name) != name or name == "unknown":
                raise ValueError()
            datetime.strptime(record["as_of"], "%Y-%m-%d")
            result[name] = rates(record["usd_per_million"])
        return result
    except (ValueError, TypeError, KeyError, OSError):
        sys.exit("Invalid pricing file. Each exact model ID requires usd_per_million [input,cached,output], as_of YYYY-MM-DD, source and service.")


def stats():
    return dict(
        turns=0,
        cum_input=0,
        cum_cached=0,
        cum_output=0,
        cum_reasoning=0,
        peak_ctx=None,
        missing_cache=False,
        missing_output=False,
        missing_reasoning=False,
        has_cache_write=False,
    )


def add(bucket, usage, current):
    inp, cache, out, reason, write = usage
    bucket["turns"] += 1
    bucket["cum_input"] += inp
    bucket["missing_cache"] |= cache is None
    bucket["missing_output"] |= out is None
    bucket["missing_reasoning"] |= reason is None
    bucket["has_cache_write"] |= bool(write)
    bucket["cum_cached"] += cache or 0
    bucket["cum_output"] += out or 0
    bucket["cum_reasoning"] += reason or 0
    if current is not None:
        bucket["peak_ctx"] = max(current, bucket["peak_ctx"] or 0)


def price(usage, r):
    if not r or usage is None:
        return None
    inp, cache, out, _, write = usage
    if inp is None or cache is None or out is None or write or cache > inp:
        return None
    normal, reuse, output = r
    return ((inp - cache) * normal + cache * reuse + out * output) / 1e6


def finish(bucket, r):
    if not bucket["turns"]:
        for name in ("cum_input", "cum_cached", "cum_output", "cum_reasoning"):
            bucket[name] = None
    if bucket["missing_cache"]:
        bucket["cum_cached"] = None
    if bucket["missing_output"]:
        bucket["cum_output"] = None
    if bucket["missing_reasoning"]:
        bucket["cum_reasoning"] = None
    inp, cache, out = [bucket[k] for k in ("cum_input", "cum_cached", "cum_output")]
    bucket["cum_new"] = inp - cache if inp is not None and cache is not None else None
    bucket["cached_share_pct"] = round(100 * cache / inp, 1) if inp and cache is not None else None
    amount = price((inp, cache, out, bucket["cum_reasoning"], bucket["has_cache_write"]), r)
    bucket["estimated_api_usd"] = None if amount is None else round(amount, 8)
    bucket["hypothetical_cache_difference_usd"] = round(cache * (r[0] - r[1]) / 1e6, 8) if amount is not None else None


def amounts(d):
    if not isinstance(d, dict) or not valid(d.get("input_tokens")):
        return None
    i = d["input_tokens"]
    c, o, r, w = [d.get(k) for k in ("cached_input_tokens", "output_tokens", "reasoning_output_tokens", "cache_write_input_tokens")]
    return (
        i,
        c if valid(c) and c <= i else None,
        o if valid(o) else None,
        r if valid(r) else None,
        w if valid(w) else 0,
    )


def step_count(sid):
    db_path = STATE / "events.sqlite3"
    if not db_path.is_file():
        return None
    try:
        db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = db.execute("SELECT n FROM counts WHERE agent=? AND sid=?", ("cursor", sid)).fetchone()
            return row[0] if row else None
        finally:
            db.close()
    except sqlite3.Error:
        return None


def parse(entry, day, prices, override, soft, hard):
    _, agent, sid, path = entry
    total = stats()
    groups = {}
    tools = Counter()
    mcp_tools = Counter()
    reads = Counter()
    edits = set()
    issues = Counter()
    models = []
    spikes = []
    switches = []
    cuts = []
    high = []
    seen_line = False
    dt_first = dt_last = None
    previous = None
    last = None
    last_model = None
    context_window = None
    cumulative = None
    last_key = None
    last_aggregate = None
    compaction = False
    current_model, effort = "unknown", ""
    tool_history = []
    claude_seen_msgs = {}
    prompts = errors = chars = 0
    safe_ident_re = re.compile(r"[^A-Za-z0-9._:/-]")
    mcp_prefix_re = re.compile(r"^mcp__(.+?)__(.+)$")

    def safe_ident(text, max_len=36):
        return safe_ident_re.sub("", str(text or "").strip())[:max_len]

    def safe_cmd(raw_cmd):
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

    def collapse_tools(items, max_items=5):
        counts, order = {}, []
        for it in items:
            if not it:
                continue
            if it not in counts:
                counts[it] = 0
                order.append(it)
            counts[it] += 1
        out = [f"{k} ×{counts[k]}" if counts[k] > 1 else k for k in order[:max_items]]
        if len(order) > max_items:
            out.append(f"+{len(order) - max_items} more")
        return out

    def tool(name, args):
        if not name:
            return
        raw_name = label(name)
        parsed = args
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except ValueError:
                parsed = None
        args_dict = parsed if isinstance(parsed, dict) else {}

        norm_name = raw_name
        if raw_name == "call_mcp_tool":
            srv = safe_ident(args_dict.get("ServerName") or args_dict.get("server_name") or args_dict.get("server"), 24)
            tn = safe_ident(args_dict.get("ToolName") or args_dict.get("tool_name") or args_dict.get("tool"), 28)
            if srv and tn:
                norm_name = f"mcp:{srv}/{tn}"
        else:
            m_mcp = mcp_prefix_re.match(raw_name)
            if m_mcp:
                norm_name = f"mcp:{safe_ident(m_mcp.group(1), 24)}/{safe_ident(m_mcp.group(2), 28)}"

        tools[norm_name] += 1
        if norm_name.startswith("mcp:"):
            mcp_tools[norm_name] += 1

        desc = norm_name
        lname = norm_name.lower()
        target_path = None
        for key in ("Path", "TargetFile", "AbsolutePath", "file_path", "path", "target_file", "notebook_path"):
            if isinstance(args_dict.get(key), str) and args_dict[key].strip():
                target_path = args_dict[key].strip()
                break
        if target_path:
            digest = hashlib.sha256(target_path.encode()).digest()
            if "read" in lname or "view" in lname:
                reads[digest] += 1
            if any(k in lname for k in ("edit", "write", "replace", "patch")):
                edits.add(digest)
            if not norm_name.startswith("mcp:"):
                base = safe_ident(Path(target_path).name, 28)
                if base:
                    desc = f"{norm_name}({base})"
        elif not norm_name.startswith("mcp:") and any(k in lname for k in ("command", "shell", "exec", "bash", "terminal")):
            cmd = safe_cmd(args_dict.get("CommandLine") or args_dict.get("command") or args_dict.get("cmd"))
            if cmd:
                desc = f"{norm_name}({cmd})"

        tool_history.append(desc)
        del tool_history[:-8]

    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                if line.strip():
                    issues["unparseable_rows"] += 1
                continue
            if not isinstance(row, dict):
                continue
            typ = row.get("type")
            pl = row.get("payload")
            if not isinstance(pl, dict):
                pl = {}
            ts = stamp(row.get("timestamp") or row.get("created_at"))
            include = not day or bool(ts and ts.date() == day)
            if day and not ts:
                issues["undated_rows_skipped"] += 1
            if include:
                seen_line = True
                chars += len(line)
                if ts:
                    dt_first = min(ts, dt_first or ts)
                    dt_last = max(ts, dt_last or ts)
            if agent == "cursor":
                if not include:
                    continue
                prompts += int(row.get("role") == "user")
                msg = row.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), list):
                    for blk in msg["content"]:
                        if isinstance(blk, dict) and blk.get("type") == "tool_use":
                            tool(blk.get("name"), blk.get("input"))
                continue

            if typ in ("CHECKPOINT", "compacted"):
                if include:
                    compaction = True
                continue
            if agent == "claude":
                if row.get("isSidechain") is True:
                    continue
                if (typ == "system" and row.get("subtype") == "compact_boundary") or row.get("isCompactSummary") is True:
                    if include:
                        compaction = True
                    continue
                if typ == "user":
                    if not include or row.get("isMeta") is True:
                        continue
                    msg = row.get("message")
                    content = msg.get("content") if isinstance(msg, dict) else row.get("content")
                    if isinstance(content, str) and content.strip():
                        prompts += 1
                    elif isinstance(content, list):
                        has_text = False
                        for blk in content:
                            if not isinstance(blk, dict):
                                continue
                            if blk.get("type") == "tool_result" and blk.get("is_error") is True:
                                errors += 1
                            elif blk.get("type") == "text" and isinstance(blk.get("text"), str) and blk["text"].strip():
                                has_text = True
                        if has_text:
                            prompts += 1
                    continue
                if typ == "error" or (typ == "system" and row.get("subtype") in ("api_error", "error")):
                    if include:
                        errors += 1
                    continue
                if typ != "assistant":
                    continue
                msg = row.get("message")
                if not isinstance(msg, dict):
                    continue
                content = msg.get("content")
                def _claude_extract_tools():
                    if isinstance(content, list):
                        for blk in content:
                            if isinstance(blk, dict) and blk.get("type") == "tool_use":
                                tool(blk.get("name"), blk.get("input"))
                if not include:
                    continue
                usage = msg.get("usage")
                msg_id = msg.get("id")
                req_id = row.get("requestId")
                dedup_key = (msg_id or "", req_id or "") if (msg_id or req_id) else None
                if dedup_key and dedup_key in claude_seen_msgs:
                    prev_group, prev_out = claude_seen_msgs[dedup_key]
                    if isinstance(usage, dict):
                        o_new = usage.get("output_tokens")
                        if valid(o_new) and prev_out is not None and o_new > prev_out:
                            delta_out = o_new - prev_out
                            total["cum_output"] += delta_out
                            prev_group["cum_output"] += delta_out
                            claude_seen_msgs[dedup_key] = (prev_group, o_new)
                    _claude_extract_tools()
                    continue
                if not isinstance(usage, dict):
                    _claude_extract_tools()
                    continue
                current_model = model_id(msg.get("model"))
                i = usage.get("input_tokens")
                c_read = usage.get("cache_read_input_tokens", 0)
                c_create = usage.get("cache_creation_input_tokens", 0)
                o = usage.get("output_tokens")
                if not (valid(i) and valid(c_read) and valid(c_create)):
                    issues["incomplete_claude_input"] += 1
                    _claude_extract_tools()
                    continue
                single = use = (
                    i + c_read + c_create,
                    c_read,
                    o if valid(o) else None,
                    None,
                    c_create,
                )
            elif agent == "codex":
                if typ == "turn_context":
                    current_model, effort = "unknown", ""
                    if pl.get("model"):
                        current_model, effort = model_id(pl["model"]), label(pl.get("effort")) if pl.get("effort") else ""
                    continue
                if include and typ == "response_item":
                    prompts += int(pl.get("type") == "message" and pl.get("role") == "user")
                    if pl.get("type") in ("function_call", "custom_tool_call"):
                        tool(pl.get("name"), pl.get("arguments") or pl.get("input"))
                if typ != "event_msg":
                    continue
                if include:
                    errors += int(pl.get("type") == "turn_aborted")
                if pl.get("type") != "token_count":
                    continue
                info = pl.get("info")
                if not isinstance(info, dict):
                    if include:
                        issues["missing_usage"] += 1
                    continue
                if valid(info.get("model_context_window")):
                    context_window = info["model_context_window"]
                agg = amounts(info.get("total_token_usage"))
                single = amounts(info.get("last_token_usage"))
                marker = (agg, single) if agg else (row.get("timestamp"), single)
                if (agg and agg == last_aggregate) or (row.get("timestamp") and marker == last_key):
                    continue
                last_key = marker
                use = single
                if agg:
                    if cumulative and agg[0] >= cumulative[0] and all(x is None or y is None or x >= y for x, y in zip(agg, cumulative)):
                        delta = tuple(x - y if x is not None and y is not None else None for x, y in zip(agg, cumulative))
                        if delta[1] is not None and delta[1] > delta[0]:
                            issues["invalid_cache_delta"] += 1
                        else:
                            use = delta
                            if include and single and single[0] != delta[0]:
                                issues["delta_differs_from_last"] += 1
                    elif cumulative and include:
                        issues["counter_reset"] += 1
                    elif not single and not day:
                        use = agg
                        issues["aggregate_only"] += 1
                    elif single and single[0] != agg[0] and include:
                        issues["incomplete_start"] += 1
                    cumulative = last_aggregate = agg
                else:
                    cumulative = last_aggregate = None
                if not include:
                    continue
                if use is None:
                    issues["missing_usage"] += 1
                    continue
            else:
                if include:
                    prompts += int(typ == "USER_INPUT")
                    errors += int(typ == "ERROR_MESSAGE")
                if typ != "PLANNER_RESPONSE":
                    continue
                current_model = model_id(row.get("model"))
                if not include:
                    continue
                i, c, o = [row.get(k) for k in ("input_tokens", "cache_read_tokens", "output_tokens")]
                if not (valid(i) and valid(c)):
                    issues["incomplete_agy_input"] += 1
                    continue
                r = row.get("reasoning_output_tokens")
                if not valid(r):
                    r = row.get("thoughts_token_count")
                single = use = (
                    i + c,
                    c,
                    o if valid(o) else None,
                    r if valid(r) else None,
                    row.get("cache_write_tokens") or 0,
                )
            model = current_model + (" (" + effort + ")" if effort else "")
            if not models or models[-1] != model:
                if models:
                    switches.append({"sample": total["turns"] + 1, "from": models[-1], "to": model})
                models.append(model)
            current = single[0] if single else None
            add(total, use, current)
            group = groups.setdefault(model, stats())
            group["model_id"] = current_model
            add(group, use, current)
            if agent == "claude":
                msg_c = row.get("message") if isinstance(row.get("message"), dict) else {}
                mid_c = msg_c.get("id")
                rid_c = row.get("requestId")
                if mid_c or rid_c:
                    claude_seen_msgs[(mid_c or "", rid_c or "")] = (group, use[2])
            if compaction:
                cuts.append([previous, current])
                compaction = False
            if previous is not None and current is not None and current - previous >= SPIKE:
                c_val = single[1] if single else None
                spikes.append({
                    "sample": total["turns"],
                    "delta": current - previous,
                    "after_ctx": current,
                    "uncached": (current - c_val) if c_val is not None else None,
                    "cache_pct": round(100 * c_val / current) if (current and c_val is not None) else None,
                    "preceding_tools": collapse_tools(tool_history),
                })
            if previous is not None and single and single[1] is not None and current - single[1] >= 50000 and single[1] < .75 * current:
                high.append(total["turns"])
            previous = current
            last = single
            last_model = current_model
            tool_history = []
            if agent.startswith("agy"):
                for tc in (row["tool_calls"] if isinstance(row.get("tool_calls"), list) else []):
                    if not isinstance(tc, dict):
                        continue
                    fn = tc.get("function")
                    if not isinstance(fn, dict):
                        fn = {}
                    tool(tc.get("name") or fn.get("name"), tc.get("args") or tc.get("arguments") or fn.get("arguments"))
            elif agent == "claude":
                msg_c = row.get("message") if isinstance(row.get("message"), dict) else {}
                content_c = msg_c.get("content")
                if isinstance(content_c, list):
                    for blk in content_c:
                        if isinstance(blk, dict) and blk.get("type") == "tool_use":
                            tool(blk.get("name"), blk.get("input"))
    if day and not seen_line:
        return None, issues
    for g in groups.values():
        finish(g, override or prices.get(g["model_id"]))
    finish(total, None)
    amounts_usd = [g["estimated_api_usd"] for g in groups.values()]
    if groups and None not in amounts_usd:
        total["estimated_api_usd"] = round(sum(amounts_usd), 8)
        total["hypothetical_cache_difference_usd"] = round(sum(g["hypothetical_cache_difference_usd"] for g in groups.values()), 8)
    current = last[0] if last else None
    flag = "UNKNOWN" if current is None else ("ABOVE BUDGET" if current >= hard else "REVIEW" if current >= soft else "BELOW WARNING")
    if high and high[-1] == total["turns"]:
        flag += " · HIGH UNCACHED INPUT"
    last_cost = price(last, override or prices.get(last_model)) if last else None
    total.update(
        context_window=context_window,
        exact_tokens=bool(agent in ("codex", "claude") and current is not None),
        first_ts=dt_first.timestamp() if dt_first else None,
        last_ts=dt_last.timestamp() if dt_last else None,
        duration_s=(dt_last - dt_first).total_seconds() if dt_last and dt_first else None,
        cost=(
            {
                "total_usd": total["estimated_api_usd"],
                "last_turn_usd": round(last_cost, 8) if last_cost is not None else None,
                "saved_usd": total["hypothetical_cache_difference_usd"],
                "is_api_equiv": True,
            }
            if total["estimated_api_usd"] is not None
            else None
        ),
        agent=agent,
        sid=sid,
        status=flag,
        current_ctx=current,
        current_cached=last[1] if last else None,
        current_new=last[0] - last[1] if last and last[1] is not None else None,
        last_turn_usd=round(last_cost, 8) if last_cost is not None else None,
        models=models,
        by_model=groups,
        model_switches=len(switches),
        switch_events=switches,
        user_prompts=prompts,
        errors=errors,
        tool_calls=sum(tools.values()),
        top_tools=tools.most_common(8),
        mcp_calls=sum(mcp_tools.values()),
        top_mcps=mcp_tools.most_common(6),
        repeated_read_targets=sum(n > 1 for n in reads.values()),
        edited_targets=len(edits),
        checkpoints=cuts,
        spikes=spikes,
        high_uncached_samples=high,
        issues=dict(issues),
        first_activity=dt_first.isoformat() if dt_first else None,
        last_activity=dt_last.isoformat() if dt_last else None,
        input_basis={
            "codex": "usage records",
            "claude": "usage records (input + cache_read + cache_creation)",
            "cursor": "no token telemetry",
        }.get(agent, "assumes separate input and cache reads"),
        hook_steps=step_count(sid) if agent == "cursor" and not day else None,
        transcript_chars=chars if agent == "cursor" else None,
        soft=soft,
        hard=hard,
    )
    return total, issues


def summary(rows):
    out = {}
    calculable = {}
    fields = ("cum_input", "cum_cached", "cum_new", "cum_output", "cum_reasoning", "estimated_api_usd")
    for field in fields:
        vals = [row.get(field) for row in rows]
        present = [v for v in vals if v is not None]
        is_usd = field == "estimated_api_usd"
        out[field] = (round(sum(vals), 8) if is_usd else sum(vals)) if vals and None not in vals else None
        calculable[field] = (round(sum(present), 8) if is_usd else sum(present)) if present else None
    diffs = [row.get("hypothetical_cache_difference_usd") for row in rows]
    present_diffs = [v for v in diffs if v is not None]
    out["cache_saved_usd"] = round(sum(diffs), 8) if diffs and None not in diffs else None
    calculable["cache_saved_usd"] = round(sum(present_diffs), 8) if present_diffs else None

    with_data = sum(row.get("cum_input") is not None for row in rows)
    without_data = len(rows) - with_data
    out["turns"] = out["samples"] = sum(row.get("turns", 0) for row in rows)
    out["peak_ctx"] = max((row.get("peak_ctx") for row in rows if row.get("peak_ctx") is not None), default=None)
    out["est_cost_usd"] = out["estimated_api_usd"]
    out["calculable"] = calculable
    out["sessions_total"] = len(rows)
    out["sessions_with_data"] = with_data
    out["sessions_without_data"] = without_data
    out["complete"] = bool(rows) and without_data == 0
    out["coverage_status"] = "complete" if out["complete"] else ("partial" if with_data > 0 else "no_data")
    return out


def num(x):
    return f"{x:,}" if x is not None else "n/a"


def usd(x):
    return f"~${x:.6f}" if x is not None else "n/a"


def one_line(row):
    return f"In {num(row['cum_input'])} · Cached {num(row['cum_cached'])} · Out {num(row['cum_output'])} · API estimate {usd(row['estimated_api_usd'])}"


def fmt_dur(seconds):
    if seconds is None or seconds < 0:
        return "n/a"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {sec:02d}s"
    return f"{sec}s"


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(text):
    clean = ANSI_RE.sub("", str(text))
    return sum(2 if (ord(c) >= 0x1F300 or c in "⚪⚡") else 1 for c in clean)


class Style:
    """Zero-dependency ANSI styler (auto-enabled on TTY, clean plain Unicode otherwise)."""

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
    def magenta(self, s): return self._wrap("1;35", s)
    def white(self, s): return self._wrap("1;37", s)


def make_style(color_mode):
    if color_mode == "always":
        return Style(True)
    if color_mode == "never":
        return Style(False)
    is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    no_color = os.getenv("NO_COLOR") is not None or os.getenv("TERM") == "dumb"
    return Style(is_tty and not no_color)


def status_badge(status, st):
    if "ABOVE BUDGET" in status:
        return st.red("🔴 " + status)
    if "REVIEW" in status or "HIGH UNCACHED" in status:
        return st.yellow("🟡 " + status)
    if "BELOW WARNING" in status:
        return st.green("🟢 " + status)
    return st.dim("⚪ " + status)


def render_bar(pct, width=14, st=None, color="green", max_over=4):
    if pct > 100.0:
        raw_over = (pct - 100.0) / 100.0 * width
        over_cells = max(1, min(max_over, int(round(raw_over))))
        over_s = ("▓" * over_cells) + ("+" if raw_over > max_over else "")
        full_s = "█" * width
        if st and st.enabled:
            fn = getattr(st, color, st.red)
            return st.gray("[") + fn(full_s) + st.gray("]") + st.red(over_s)
        return f"[{full_s}]{over_s}"
    clamped = max(0.0, min(100.0, pct))
    filled = int(round(clamped / 100.0 * width))
    full_s = "█" * filled
    empty_s = "░" * (width - filled)
    if st and st.enabled:
        fn = getattr(st, color, st.green)
        return st.gray("[") + fn(full_s) + st.gray(empty_s + "]")
    return f"[{full_s}{empty_s}]"


def card_top(title, right_text, st, width=76):
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('╭─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_sec(title, st, width=76):
    dashes = max(3, width - vis_len(title) - 4)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)}"


def card_sec_badge(title, right_text, st, width=76):
    dashes = max(3, width - vis_len(title) - vis_len(right_text) - 5)
    return f"{st.gray('├─')} {st.cyan(title)} {st.gray('─' * dashes)} {right_text}"


def card_row(label_, value, st, label_w=10):
    return f"{st.gray('│')}  {st.dim(f'{label_:<{label_w}}')} {value}"


def card_line(text, st):
    return f"{st.gray('│')}  {text}"


def card_end(text, st):
    return f"{st.gray('╰─')} {text}"


def render_session(row, a, st):
    title = "Session Monitor · " + row["agent"]
    print(card_top(title, status_badge(row["status"], st), st, width=76))
    stamp_ = (row["last_activity"] or "")[:16].replace("T", " ") or "undated"
    print(card_row(
        "Session",
        f"{st.white(label(row['sid']))}  {st.gray('·')}  {st.dim(stamp_)}  {st.gray('·')}  {st.cyan(fmt_dur(row['duration_s']))}",
        st,
    ))
    if a.recent:
        print(card_end(one_line(row), st))
        return
    models_s = st.cyan(" → ".join(row["models"][-5:])) if row["models"] else st.dim("n/a")
    print(card_row("Model", models_s, st))
    print(card_sec("Context & API Estimates", st, width=76))
    ctx = row["current_ctx"]
    if ctx is not None:
        pct = 100 * ctx / row["hard"]
        color = "red" if ctx >= row["hard"] else "yellow" if ctx >= row["soft"] else "green"
        pct_s = getattr(st, color)(f"{pct:3.0f}%")
        limit = f"{st.white(num(ctx))} / {num(row['hard'])} · Peak {st.white(num(row['peak_ctx']))}"
        if row["context_window"]:
            limit += f" · Window {num(row['context_window'])}"
        over_s = st.red(f" (+{num(ctx - row['hard'])} over)") if ctx > row["hard"] else ""
        print(card_row("Budget", f"{render_bar(pct, st=st, color=color)} {pct_s}{over_s}  {limit}", st))
        cache = row["current_cached"]
        if cache is not None and ctx:
            share = 100 * cache / ctx
            print(card_row("Cache", f"{render_bar(share, st=st, color='cyan')} {st.cyan(f'{share:3.0f}%')}  {num(cache)} cached · {num(row['current_new'])} uncached", st))
        print(card_row("Limits", f"{num(row['soft'])} warning · {num(row['hard'])} budget", st))
    else:
        print(card_row("Input", st.dim("No current token sample available"), st))
    if row["agent"] == "cursor":
        print(card_row("Observed", f"{st.white(num(row['transcript_chars']))} transcript characters · {st.white(num(row['hook_steps']))} hook events", st))
    else:
        print(card_row("Total", one_line(row), st))
        print(card_row("Uncached", num(row["cum_new"]) + " · Reasoning " + num(row["cum_reasoning"]), st))
        print(card_row("Cost", f"Last {st.white(usd(row['last_turn_usd']))} · Hypothetical cache difference {usd(row['hypothetical_cache_difference_usd'])}", st))
        if row["estimated_api_usd"] is None:
            print(card_line(st.dim("Estimates require complete usage and exact model prices (--pricing or --price)."), st))
        print(card_row("Basis", st.dim(row["input_basis"]), st))
    if a.by_model or row["model_switches"]:
        print(card_sec("By Model / Effort", st, width=76))
        for name, g in row["by_model"].items():
            print(card_line(f"{st.cyan('▸')} {st.white(name)}  {st.gray('·')}  {one_line(g)}", st))
    print(card_sec("Activity", st, width=76))
    err_s = st.red(f"{row['errors']} errors") if row["errors"] else f"{row['errors']} errors"
    print(card_row("Events", f"{st.white(str(row['turns']))} usage samples · {row['tool_calls']} tools · {row['user_prompts']} prompts · {err_s}", st))
    print(card_row("Tools", ", ".join(f"{n} ×{v}" for n, v in row["top_tools"]) or st.dim("none recorded"), st))
    if row.get("top_mcps"):
        print(card_row("MCP", st.cyan(", ".join(f"{n} ×{v}" for n, v in row["top_mcps"])), st))
    print(card_row("Targets", f"{row['repeated_read_targets']} repeatedly read · {row['edited_targets']} edited", st))
    for before, after in row["checkpoints"][-3:]:
        print(card_row("Compact", f"{st.green('↻')} {num(before)} → {st.green(num(after))}", st))
    if row["high_uncached_samples"]:
        print(card_row("Uncached", st.yellow(f"⚠ High samples {row['high_uncached_samples'][-5:]}"), st))
    for spike in row["spikes"][-3:]:
        ctx_meta = ""
        if spike.get("after_ctx") is not None:
            cp = f" · {spike['cache_pct']}% cached" if spike.get("cache_pct") is not None else ""
            ctx_meta = st.dim(f" (→ {num(spike['after_ctx'])}{cp})")
        tools_s = ", ".join(spike["preceding_tools"]) or "unknown"
        print(card_row("Spike", f"{st.yellow('⚡ +' + num(spike['delta']))}{ctx_meta} · {tools_s}", st))
    if row["issues"]:
        print(card_row("Coverage", st.dim(str(row["issues"])), st))
    short_sid = label(row["sid"])[:12]
    if ctx is None:
        advice = st.dim("Check usage in the client.")
    elif ctx >= int(row["hard"] * 1.6):
        advice = st.red(f"🚨 High load ({num(ctx)}). Run session-handoff --agent {row['agent']} --sid {short_sid} --emergency --copy.")
    elif ctx >= row["hard"]:
        advice = st.yellow("🟠 Above budget. Save a checkpoint, then consider /compact or session-handoff --dry-run.")
    elif ctx >= row["soft"] or "HIGH UNCACHED" in row["status"]:
        advice = st.yellow("⚠ Watch closely: review recent tool/MCP output and narrow reads before budget.")
    else:
        advice = st.green("✓ Below your warning threshold. Check usage before long steps.")
    print(card_end(advice, st))


def health(a, st):
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    claude_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    hook = Path(__file__).resolve().with_name("step-budget-hook.py")
    checks = {
        "hook": hook,
        "state": STATE / "events.sqlite3",
        "cursor": home / ".cursor/hooks.json",
        "codex": codex / "hooks.json",
        "claude": claude_dir / "settings.json",
        "agy": home / ".gemini/config/hooks.json",
        "agy plugins": home / ".gemini/config/plugins",
        "agy MCP": home / ".gemini/config/mcp_config.json",
    }
    flags = {k: p.exists() for k, p in checks.items()}
    roots = [
        home / ".agents/skills",
        home / ".cursor/skills",
        home / ".gemini/config/skills",
        claude_dir / "skills",
    ]
    skills = {}
    for name in ("session-handoff", "session-monitor", "phased-planning"):
        present = []
        for root in roots:
            p = root / name / "SKILL.md"
            if p.is_file():
                try:
                    present.append(p.read_bytes())
                except OSError:
                    pass
        if not present:
            skills[name] = "missing"
        elif len(present) < len(roots):
            skills[name] = f"installed in {len(present)}/{len(roots)} clients"
        else:
            skills[name] = "match" if len(set(present)) == 1 else "different"
    if a.json:
        print(json.dumps({**flags, "skills": skills, "integration_verified": False}))
        return
    present_n = sum(flags.values())
    top_badge = st.green(f"✓ {present_n}/{len(flags)} local checks") if present_n == len(flags) else st.cyan(f"{present_n}/{len(flags)} local checks")
    print(card_top("Ecosystem Health", top_badge, st, width=76))
    print(card_sec("Hooks & Configuration", st, width=76))
    for name, ok in flags.items():
        val = st.green("✓ present") if ok else st.gray("○ absent")
        print(card_row(name, val, st, 18))
    print(card_sec("Installed Skills", st, width=76))
    for name, s in skills.items():
        if s == "match":
            val = st.green("✓ " + s)
        elif s == "missing":
            val = st.gray("○ " + s)
        else:
            val = st.yellow("⚠ " + s)
        print(card_row(name, val, st, 18))
    if hook.is_file() and not hook.is_symlink():
        print(card_sec("Step-Budget Hook (--doctor)", st, width=76))
        try:
            report = subprocess.run([sys.executable, str(hook), "--doctor"], text=True, capture_output=True, timeout=6)
            if report.returncode:
                print(card_line(st.red("✕ Diagnostic failed"), st))
            for raw_line in report.stdout.splitlines():
                clean = ANSI_RE.sub("", raw_line).lstrip("│ ").strip()
                if clean.startswith(("Database ", "Errors log:", "Streaks ")):
                    key, _, val = clean.split(" -> ")[0].partition(":")
                    key_s = key.strip()
                    val_s = val.strip()
                    if key_s == "Database":
                        val_out = st.green("✓ " + val_s) if val_s.startswith("OK") else st.yellow(val_s)
                    elif key_s == "Streaks":
                        val_out = st.red("✕ " + val_s)
                    else:
                        val_out = st.green(val_s) if ("clean" in val_s or "(0 in last 24h)" in val_s) else st.yellow(val_s)
                    print(card_row(key_s, val_out, st, 18))
        except (OSError, subprocess.TimeoutExpired):
            print(card_line(st.yellow("⚠ Diagnostic unavailable"), st))
    print(card_end(st.dim("Client integration requires a live test."), st))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-V", "--version", action="version", version=f"session-monitor {__version__}")
    parser.add_argument("--agent", choices=("all", "auto", "agy", "agy-cli", "codex", "cursor", "claude"), default="auto")
    parser.add_argument("--sid", help="Select exactly one session by unique ID or prefix")
    parser.add_argument("--file", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--recent", nargs="?", const=8, type=int)
    modes.add_argument("--today", action="store_true")
    modes.add_argument("--health", action="store_true")
    parser.add_argument("--price", help="One rate for ALL models: input,cached,output per million USD")
    parser.add_argument(
        "--pricing",
        type=Path,
        help="Exact model IDs with usd_per_million, as_of, source and service. Default: ~/.local/state/token-guide-v2/pricing.json",
    )
    parser.add_argument("--by-model", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--soft-tokens", type=int, default=os.getenv("CTX_SOFT", "80000"))
    parser.add_argument("--hard-tokens", type=int, default=os.getenv("CTX_HARD", "110000"))
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--color", action="store_true")
    a = parser.parse_args()
    if a.price and a.pricing:
        parser.error("Choose either --price or --pricing")
    if a.pricing and not a.pricing.is_file():
        parser.error("Pricing file missing")
    if not a.pricing:
        a.pricing = STATE / "pricing.json"
    if not 0 < a.soft_tokens < a.hard_tokens:
        parser.error("Expected 0 < soft < hard")
    st = make_style("never" if a.no_color else "always" if a.color else "auto")
    if a.health:
        health(a, st)
        return
    if a.file and a.sid:
        parser.error("Choose --file or --sid")
    if a.sid is not None and not a.sid.strip():
        parser.error("Empty ID")
    if a.recent is not None and a.recent <= 0:
        parser.error("Use a positive count")
    try:
        override = rates(a.price.split(",")) if a.price else None
    except (ValueError, TypeError):
        parser.error("Supply three nonnegative rates")
    prices = get_prices(a.pricing) if not override else {}
    if a.file:
        path = a.file.expanduser().resolve()
        kind = a.agent
        if kind in ("auto", "all"):
            if "rollout-" in path.name or ".codex" in path.parts:
                kind = "codex"
            elif "antigravity-cli" in path.parts:
                kind = "agy-cli"
            elif "antigravity" in path.parts:
                kind = "agy"
            elif ".cursor" in path.parts:
                kind = "cursor"
            elif ".claude" in path.parts:
                kind = "claude"
            else:
                parser.error("Specify --agent for this file")
        if not path.is_file():
            parser.error("File missing")
        entries = [(path.stat().st_mtime, kind, session_id(kind, path), path)]
    else:
        entries = discover(a.agent, a.sid)
    day = datetime.now().astimezone().date() if a.today else None
    if not day:
        entries = entries[: a.recent or 1]
    if not entries:
        sys.exit("No matching transcripts")
    rows = []
    issues = Counter()
    for entry in entries:
        try:
            row, notes = parse(entry, day, prices, override, a.soft_tokens, a.hard_tokens)
        except OSError:
            issues["unreadable_files"] += 1
            continue
        issues.update(notes)
        if row:
            rows.append(row)
    if a.today:
        result = dict(date=str(day), by_agent={}, issues=dict(issues), zone="machine local")
        for agent in sorted({r["agent"] for r in rows}):
            chosen = [r for r in rows if r["agent"] == agent]
            item = result["by_agent"][agent] = summary(chosen)
            item.update(
                exact=all(r["exact_tokens"] for r in chosen),
                sessions=len(chosen),
                tools=sum(r["tool_calls"] for r in chosen),
            )
            if a.by_model:
                labels = sorted({m for r in chosen for m in r["by_model"]})
                item["by_model"] = {m: summary([r["by_model"][m] for r in chosen if m in r["by_model"]]) for m in labels}
        if a.json:
            print(json.dumps(result, indent=2))
        else:
            print(card_top("Today's Usage Summary", st.dim(f"{day} · local dates"), st, width=78))
            if not rows:
                print(card_line(st.dim("No dated activity found."), st))
            for ag, row in result["by_agent"].items():
                if row["coverage_status"] == "complete":
                    cov_badge = st.green("🟢 COMPLETE")
                elif row["coverage_status"] == "partial":
                    cov_badge = st.yellow(f"🟡 PARTIAL ({row['sessions_with_data']}/{row['sessions_total']} with data · {row['sessions_without_data']} missing)")
                else:
                    cov_badge = st.dim(f"⚪ NO TOKEN DATA (0/{row['sessions_total']} with data)")
                display_src = row if row["complete"] else row["calculable"]
                print(card_sec_badge(ag, cov_badge, st, width=78))
                print(card_row(
                    "Tokens",
                    f"In {st.white(num(display_src['cum_input']))} · Cached {st.cyan(num(display_src['cum_cached']))} · "
                    f"Out {st.white(num(display_src['cum_output']))} · Uncached {num(display_src['cum_new'])}",
                    st,
                    10,
                ))
                print(card_row(
                    "Activity",
                    f"{row['sessions_total']} sessions ({row['sessions_with_data']} with data · {row['sessions_without_data']} missing) · "
                    f"{row['turns']} samples · {row['tools']} tools · Peak {st.white(num(row['peak_ctx']))}",
                    st,
                    10,
                ))
                est_note = "" if row["complete"] else st.dim(" (calculable subset)")
                print(card_row("Estimate", f"API estimate {st.white(usd(display_src['estimated_api_usd']))}{est_note}", st, 10))
                for label_, g in row.get("by_model", {}).items():
                    g_src = g if g["complete"] else g["calculable"]
                    g_tag = "" if g["complete"] else st.yellow(" [partial]")
                    print(card_line(f"  {st.cyan('▸')} {st.white(label_)}{g_tag} · {one_line(g_src)}", st))
            if override:
                print(card_line(st.dim("One manual price applied to all models."), st))
            if issues:
                print(card_line(st.dim("Coverage: " + str(dict(issues))), st))
            print(card_end(st.dim("Totals reflect dated observations only. Check incomplete records."), st))
        return
    if not rows:
        sys.exit("No readable transcripts")
    if a.json:
        print(json.dumps(rows if a.recent else rows[0], indent=2, ensure_ascii=False))
        return
    if override:
        print("One manual price applied to all models.")
    for row in rows:
        render_session(row, a, st)


if __name__ == "__main__":
    main()
