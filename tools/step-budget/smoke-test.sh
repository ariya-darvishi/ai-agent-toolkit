python3 - <<'CHECK'
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

script = Path("tools/step-budget/step-budget-hook.py").resolve()
if not __debug__: raise SystemExit("Disable Python optimization to run assertions")
with tempfile.TemporaryDirectory() as folder:
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("STEP_SOFT", "STEP_HARD", "CTX_SOFT", "CTX_HARD", "CTX_CRITICAL", "CTX_REPEAT", "CTX_COOLDOWN", "CURSOR_MODE")
    }
    env["STEP_BUDGET_DIR"] = folder

    def call_raw(agent, raw_input, *flags):
        proc = subprocess.run(
            [sys.executable, str(script), "--agent", agent, *flags],
            input=raw_input, text=True, capture_output=True, env=env, check=True)
        return json.loads(proc.stdout), proc.stderr

    def call(agent, data, *flags):
        out, _ = call_raw(agent, json.dumps(data), *flags)
        return out

    def extract_text(agent, result):
        if agent == "agy":
            return result["injectSteps"][0]["systemMessage"]["systemMessage"]
        if agent in ("codex", "claude"):
            return result["hookSpecificOutput"]["additionalContext"]
        return result.get("agent_message") or result.get("additional_context")

    # 1. Step-Budget Fallback Mode (AGY, Codex, Claude Code, and Cursor legacy post mode)
    cases = [
        ("agy", "conversationId", 10, 13, 23, ()),
        ("codex", "session_id", 20, 28, 38, ()),
        ("claude", "session_id", 20, 28, 38, ()),
        ("cursor", "conversation_id", 20, 28, 38, ("--cursor-mode", "post")),
    ]
    for agent, field, soft, hard, next_hard, flags in cases:
        payload = {field: f"smoke-{agent}-post"}
        assert call(agent, {}, *flags) == {}
        for n in range(1, next_hard + 1):
            result = call(agent, payload, *flags)
            if n in (soft, hard, next_hard):
                assert f"[Event {n}]" in extract_text(agent, result)
            else:
                assert result == {}
        assert call(agent, payload, "--reset", *flags) == {}
        assert all(call(agent, payload, *flags) == {} for _ in range(soft - 1))
        assert call(agent, payload, *flags)
        print(agent, "step-fallback OK")

    # 2. Cursor preToolUse Gate: default ask mode (payload only)
    cp = {"conversation_id": "smoke-cursor-ask"}
    assert call("cursor", {}) == {"permission": "allow"}
    for n in range(1, 39):
        res = call("cursor", cp)
        if n in (20, 28, 38):
            assert res["permission"] == "ask"
            assert f"[Event {n}]" in res["agent_message"]
            assert res["user_message"]
        else:
            assert res == {"permission": "allow"}
    assert call("cursor", cp, "--reset") == {"permission": "allow"}
    print("cursor preToolUse ask-mode OK")

    # 3. Cursor preToolUse periodic deny responses at 28 and 38
    cpd = {"conversation_id": "smoke-cursor-deny"}
    for n in range(1, 40):
        res = call("cursor", cpd, "--cursor-mode", "deny")
        if n in (28, 38):
            assert res["permission"] == "deny"
            assert f"[Event {n}]" in res["agent_message"] and "session-handoff" in res["agent_message"]
            assert res["user_message"]
        else:
            assert res == {"permission": "allow"}
    print("cursor preToolUse periodic deny-mode OK")

    # 4. Usage mode + Incremental Offset (>1.5MB gap) + 4MB Cold Scan + Auto-Reset (AGY)
    agy_tr = Path(folder) / "agy-transcript.jsonl"
    def write_agy(inp, cached):
        with agy_tr.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "type": "PLANNER_RESPONSE",
                "input_tokens": inp,
                "cache_read_tokens": cached,
            }) + "\n")

    agy_payload = {"conversationId": "tok-agy", "transcriptPath": str(agy_tr)}
    write_agy(2000, 40000)  # 42K -> quiet (records prev_ctx = 42K)
    assert call("agy", agy_payload) == {}
    write_agy(3000, 82000)  # 85K (+43K single-step jump!) -> soft + LARGE SINGLE-STEP JUMP
    res_soft = call("agy", agy_payload)
    t_soft = extract_text("agy", res_soft)
    assert "85.0K" in t_soft and "Cached share 96%" in t_soft and "3.0K uncached" in t_soft
    assert "LARGE SINGLE-STEP JUMP" in t_soft and "+43.0K since last sample" in t_soft
    assert "user_markdown" in res_soft["injectSteps"][0]["systemMessage"]["metadata"]
    assert call("agy", agy_payload) == {}  # debounced

    agy_tr2 = Path(folder) / "agy-bloat.jsonl"
    def write_agy2(inp, cached):
        with agy_tr2.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": inp, "cache_read_tokens": cached}) + "\n")
    p2 = {"conversationId": "tok-agy-bloat", "transcriptPath": str(agy_tr2)}
    write_agy2(3000, 95000)  # 98K -> soft (APPROACHING BUDGET)
    assert "APPROACHING BUDGET" in extract_text("agy", call("agy", p2))
    # Append >1.5MB of noisy tool outputs: incremental offset must preserve 98K without fallback
    with agy_tr2.open("a", encoding="utf-8") as fh:
        big_line = json.dumps({"type": "TOOL_RESULT", "content": "x" * 300_000}) + "\n"
        for _ in range(5):
            fh.write(big_line)
    for _ in range(12):
        assert call("agy", p2) == {}
    write_agy2(4000, 111000)  # 115K (+17K) -> hard (SESSION BLOAT)
    res_hard = call("agy", p2)
    t_hard = extract_text("agy", res_hard)
    assert "115.0K" in t_hard and "SESSION BLOAT" in t_hard and "111.0K cached, 4.0K uncached" in t_hard
    assert "session-handoff" in t_hard and "Resume Prompt" in res_hard["injectSteps"][0]["systemMessage"]["metadata"]["user_markdown"]
    assert call("agy", p2) == {}  # same bucket -> debounced
    write_agy2(80000, 66000)  # 146K with 80K uncached (45% hit) -> HIGH UNCACHED INPUT
    t_bust = extract_text("agy", call("agy", p2))
    assert "146.0K" in t_bust and "[HIGH UNCACHED INPUT]" in t_bust and "80.0K uncached" in t_bust
    write_agy2(21000, 0)  # /compact drops to 21K -> auto-reset
    assert call("agy", p2) == {}
    write_agy2(3000, 80000)  # 83K -> soft fires cleanly again after auto-reset
    assert "83.0K" in extract_text("agy", call("agy", p2))
    print("agy token-mode + incremental offset + diagnostics + auto-reset OK")

    # 4b. Tool/MCP culprit attribution + Tier-3 escalation + per-turn cooldown
    agy_tr3 = Path(folder) / "agy-culprit.jsonl"
    p3 = {"conversationId": "tok-agy-culprit", "transcriptPath": str(agy_tr3)}
    with agy_tr3.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "type": "PLANNER_RESPONSE", "input_tokens": 5000, "cache_read_tokens": 140000,
            "tool_calls": [
                {"name": "read_file", "args": {"Path": "/tmp/secret-dir/html_prose.html"}},
                {"name": "read_file", "args": {"Path": "/tmp/secret-dir/html_prose.html"}},
                {"name": "call_mcp_tool", "args": {"ServerName": "context-mode", "ToolName": "ctx_search"}},
            ],
        }) + "\n")
    res_t2 = call("agy", p3)  # 145K -> Tier 2 COMPACT / WRAP UP
    assert "COMPACT / WRAP UP" in res_t2["injectSteps"][0]["systemMessage"]["metadata"]["user_markdown"]
    with agy_tr3.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": 41000, "cache_read_tokens": 145000}) + "\n")
    res_t3 = call("agy", p3)  # 186K (+41K, >= 176K crit) -> escalates immediately to Tier 3 HANDOFF RECOMMENDED with culprits!
    umd3 = res_t3["injectSteps"][0]["systemMessage"]["metadata"]["user_markdown"]
    assert "HANDOFF RECOMMENDED" in umd3 and "read_file(html_prose.html) ×2" in umd3 and "mcp:context-mode/ctx_search" in umd3
    assert "secret-dir" not in umd3
    # Immediately next step at 238K (same Tier 3, within cooldown=4) must be suppressed!
    with agy_tr3.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "PLANNER_RESPONSE", "input_tokens": 10000, "cache_read_tokens": 228000}) + "\n")
    assert call("agy", p3) == {}
    print("agy culprit attribution + tier-3 escalation + cooldown OK")

    # 5. Usage mode + Auto-Reset after /compact (Codex rollout-*.jsonl)
    codex_tr = Path(folder) / "codex-rollout.jsonl"
    def write_codex(inp, cached):
        with codex_tr.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"last_token_usage": {"input_tokens": inp, "cached_input_tokens": cached}},
                },
            }) + "\n")

    codex_payload = {
        "session_id": "tok-codex",
        "transcript_path": str(codex_tr),
        "hook_event_name": "PostToolUse",
    }
    write_codex(70000, 67000)  # 70K -> quiet
    assert call("codex", codex_payload) == {}
    write_codex(84000, 81000)  # 84K (+14K) -> soft (APPROACHING BUDGET)
    res = call("codex", codex_payload)
    assert res["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    t_cs = extract_text("codex", res)
    assert "84.0K" in t_cs and "Cached share 96%" in t_cs and "81.0K cached, 3.0K uncached" in t_cs
    write_codex(118000, 115000)  # 118K (+34K jump + ceiling)
    t_ch = extract_text("codex", call("codex", codex_payload))
    assert "118.0K" in t_ch and "+34.0K since last sample" in t_ch
    write_codex(19000, 0)  # /compact drops to 19K -> auto-reset
    assert call("codex", codex_payload) == {}
    write_codex(82000, 79000)  # 82K -> soft fires cleanly again
    assert "82.0K" in extract_text("codex", call("codex", codex_payload))
    print("codex token-mode + diagnostics + auto-reset OK")

    # 5b. Claude Code token mode + streaming dedup + sidechain skip + systemMessage + auto-reset
    claude_tr = Path(folder) / "claude-session.jsonl"
    def write_claude(mid, inp, c_read, c_create=0, content=None, sidechain=False):
        with claude_tr.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "type": "assistant",
                "isSidechain": sidechain,
                "message": {
                    "id": mid,
                    "content": content or [{"type": "text", "text": "ok"}],
                    "usage": {
                        "input_tokens": inp,
                        "cache_read_input_tokens": c_read,
                        "cache_creation_input_tokens": c_create,
                        "output_tokens": 50,
                    },
                },
            }) + "\n")

    claude_payload = {
        "session_id": "tok-claude",
        "transcript_path": str(claude_tr),
        "hook_event_name": "PostToolUse",
    }
    write_claude("m1", 2000, 68000, 0, content=[
        {"type": "tool_use", "name": "Read", "input": {"file_path": "/tmp/private/service.py"}},
        {"type": "tool_use", "name": "mcp__context-mode__ctx_search", "input": {"q": "x"}},
    ])  # 70K -> quiet
    assert call("claude", claude_payload) == {}
    write_claude("m_side", 190000, 0, 0, sidechain=True)  # sidechain must be ignored!
    assert call("claude", claude_payload) == {}
    write_claude("m2", 5000, 105000, 10000)  # 120K (+50K jump + ceiling) -> Tier 2 COMPACT / WRAP UP
    res_cl = call("claude", claude_payload)
    assert res_cl["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert "120.0K" in extract_text("claude", res_cl) and "Read(service.py)" in extract_text("claude", res_cl)
    assert "mcp:context-mode/ctx_search" in extract_text("claude", res_cl) and "private" not in extract_text("claude", res_cl)
    assert "COMPACT / WRAP UP" in res_cl.get("systemMessage", "") and "session-monitor --agent claude" in res_cl.get("systemMessage", "")
    # Streaming duplicate chunk with same message.id must stay quiet
    write_claude("m2", 5000, 105000, 10000)
    assert call("claude", claude_payload) == {}
    # /compact drops to 18K -> auto-reset
    write_claude("m3", 18000, 0, 0)
    assert call("claude", claude_payload) == {}
    write_claude("m4", 4000, 80000, 0)
    assert "84.0K" in extract_text("claude", call("claude", claude_payload))
    print("claude token-mode + streaming dedup + sidechain skip + systemMessage + auto-reset OK")

    # 6. Observable Fail-Open: errors.log, stderr, Cursor allow, AGY 3-streak metadata advisory, token_miss, --doctor
    out_cur, err_cur = call_raw("cursor", "{bad-json", "--cursor-mode", "ask")
    assert out_cur == {"permission": "allow"} and "JSONDecodeError" in err_cur
    assert call_raw("agy", "{bad-json")[0] == {}
    assert call_raw("agy", "{bad-json")[0] == {}
    out3, _ = call_raw("agy", "{bad-json")
    sm3 = out3["injectSteps"][0]["systemMessage"]
    assert sm3["systemMessage"] == "" and "Hook Error" in sm3["metadata"]["user_markdown"]
    assert call("agy", {"conversationId": "recover-agy"}) == {}
    assert call("cursor", {"conversation_id": "recover-cur"}) == {"permission": "allow"}
    assert not (Path(folder) / "error_streak.json").exists()

    bad_tr = Path(folder) / "no-tokens.jsonl"
    bad_tr.write_text('{"type":"OTHER"}\n' * 10, encoding="utf-8")
    pm = {"conversationId": "miss-test", "transcriptPath": str(bad_tr)}
    assert call("agy", pm) == {}
    assert call("agy", pm) == {}
    assert (Path(folder) / "errors.log").read_text(encoding="utf-8").count("token_miss") == 1

    db = sqlite3.connect(Path(folder) / "events.sqlite3")
    assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    db.close()
    doc = subprocess.check_output([sys.executable, str(script), "--doctor"], text=True, env=env)
    assert "journal_mode=wal" in doc.lower() and "Errors log:" in doc
    print("observable fail-open + token_miss + --doctor + WAL OK")
CHECK
