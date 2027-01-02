#!/usr/bin/env python3
"""Offline integration checks using disposable homes, project files and usage records."""
import json
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
PY=sys.executable
if not __debug__ or sys.version_info<(3,10):
    raise SystemExit("Use Python >=3.10 without -O")
with tempfile.TemporaryDirectory(prefix="guide tests ") as tmp:
    home=Path(tmp).resolve()
    env=dict(HOME=str(home),PATH=str(Path(PY).parent)+os.pathsep+os.environ['PATH'],
             GIT_CONFIG_NOSYSTEM="1",PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",TZ="UTC")
    def run(*cmd,data=None,fail=False,cwd=ROOT):
        p=subprocess.run(cmd,cwd=cwd,env=env,input=data,capture_output=True,text=True,timeout=180)
        if bool(p.returncode)!=fail or "Traceback" in p.stderr:
            raise AssertionError((cmd,p.returncode,p.stdout,p.stderr))
        return p.stdout
    def tool(name,*args,**kw):
        return run(PY,ROOT/"tools"/name/(name+".py"),*args,**kw)
    def write(file,rows):
        file.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    run("sh","install.sh","--only","clis")
    run("sh","install.sh","--only","clis",fail=True)
    loc=home/".local/share/token-guide-v2/bin"
    for client,agent in [("antigravity","agy"),("codex","codex"),("cursor","cursor"),("claude","claude")]:
        d=json.loads(run(PY,"tools/step-budget/config.py",agent))
        e=d['step-budget-v2']['PreInvocation'][0] if agent=='agy' else d['hooks']['PostToolUse'][0]['hooks'][0] if agent in ('codex','claude') else d['hooks']['preToolUse'][0]
        cmd=shlex.split(e['command'])
        assert Path(cmd[1])==loc/'step-budget-hook.py'
        e['command']=shlex.join(['/usr/bin/python3','/home/reader/.local/share/token-guide-v2/bin/step-budget-hook.py']+cmd[2:])
        assert d==json.loads((ROOT/'tools/step-budget'/client/'hooks.json').read_text())
        run("sh","install.sh","--only","skills","--clients",agent)
        assert "Already exists" in run("sh","install.sh","--only","skills","--clients",agent)
    assert "L2-L4 | fun two()" in run("sh","tools/file-outline/examples/smoke.sh")
    assert "L1 | fun one()" in run(loc/"file-outline","tools/file-outline/examples/Tiny.kt")
    assert run(loc/"file-outline","--version").strip()=="file-outline 1.1.0"
    fo_doc=json.loads(run(loc/"file-outline","--doctor","--json"))
    assert fo_doc["ctags_extensions_count"]>=35
    fo_re=json.loads(run(loc/"file-outline","tools/file-outline/examples/Tiny.kt","--engine","regex","--json"))
    assert fo_re["engine"]=="regex" and len(fo_re["symbols"])==2
    if fo_doc["universal_ctags"]:
        fo_tmp=home/"outline-poly"
        fo_tmp.mkdir()
        (fo_tmp/"Sample.swift").write_text("struct BillingClient {\n  func charge(amount: Int) -> Int {\n    return amount\n  }\n}\n")
        (fo_tmp/"sample.py").write_text("class RefundEngine:\n    def execute(self, x):\n        return x + 1\n")
        (fo_tmp/"sample.go").write_text("package billing\ntype Client struct{}\nfunc (c *Client) Charge() int {\n\treturn 1\n}\n")
        sw_j=json.loads(run(loc/"file-outline",fo_tmp/"Sample.swift","--json"))
        py_j=json.loads(run(loc/"file-outline",fo_tmp/"sample.py","--json"))
        go_j=json.loads(run(loc/"file-outline",fo_tmp/"sample.go","--json"))
        assert any("BillingClient" in s["signature"] for s in sw_j["symbols"]) and any("charge" in s["signature"] for s in sw_j["symbols"])
        assert py_j["engine"]=="universal-ctags" and py_j["exact_spans"] is True and any("execute" in s["signature"] for s in py_j["symbols"])
        assert go_j["engine"]=="universal-ctags" and any("Charge" in s["signature"] for s in go_j["symbols"])
    assert run(loc/"rgx","--version").strip()=="rgx 1.1.0"
    assert "BillingService.kt" in run("sh","tools/rgx/examples/smoke.sh")
    print("OK  isolated installation, skills, generated hook commands, file-outline v1.1.0 and rgx v1.1.0")
    demo=ROOT/'tests/fixtures/rollout-demo.jsonl'
    price=ROOT/'tools/session-monitor/pricing.example.json'
    rows=[json.loads(line) for line in demo.read_text().splitlines()]
    def monitor(*args,source=demo,agent="codex"):
        return json.loads(tool("session-monitor","--agent",agent,"--file",source,"--json",*args))
    assert "0.400000" in tool("session-monitor","--file",demo,"--pricing",price)
    assert monitor()["estimated_api_usd"] is None
    changed=home/"rollout-changed.jsonl"
    write(changed,[dict(timestamp=rows[0]["timestamp"],type="turn_context",payload=dict(model="demo-model-new")),rows[1]])
    assert monitor("--pricing",price,source=changed)["estimated_api_usd"] is None
    assert monitor("--soft-tokens","9000","--hard-tokens","20000")["status"]=="REVIEW"
    invalid=home/"invalid.json"
    invalid.write_text('{"demo-model": {}}')
    tool("session-monitor","--file",demo,"--pricing",invalid,fail=True)
    r=monitor("--price","2.5,0.25,15")
    assert r["estimated_api_usd"]==0.4 and r["last_turn_usd"]==0.1
    assert r["current_ctx"]==10000 and r["cum_input"]==100000 and r["peak_ctx"]==90000
    assert r["cum_reasoning"] is None  # missing reasoning must stay null, never 0
    with_reason=home/"rollout-reason.jsonl"
    r_row=dict(timestamp=rows[1]["timestamp"],type="event_msg",payload=dict(type="token_count",info=dict(
        last_token_usage=dict(input_tokens=1000,cached_input_tokens=200,output_tokens=100,reasoning_output_tokens=40))))
    write(with_reason,[rows[0],r_row])
    assert monitor(source=with_reason)["cum_reasoning"]==40
    day=datetime.now(timezone.utc).replace(hour=12,minute=0,second=0,microsecond=0)
    rows[0]["timestamp"]=rows[1]["timestamp"]=(day-timedelta(days=1)).isoformat()
    rows[2]["timestamp"]=day.isoformat()
    fixture=home/"rollout-temp.jsonl"
    write(fixture,rows+[rows[-1]])
    today=monitor("--today","--by-model","--pricing",price,source=fixture)["by_agent"]["codex"]
    assert today["cum_input"]==10000 and today["estimated_api_usd"]==0.1 and today["complete"] is True
    assert today["sessions_with_data"]==1 and today["sessions_without_data"]==0
    assert today["by_model"]["demo-model (low)"]["cum_output"]==5000
    # Partial daily aggregation: one valid session + one session without token data
    codex_dir=home/".codex/sessions"
    codex_dir.mkdir(parents=True,exist_ok=True)
    s_ok=codex_dir/"rollout-2026-12-25-11111111-1111-1111-1111-111111111111.jsonl"
    s_nodata=codex_dir/"rollout-2026-12-25-22222222-2222-2222-2222-222222222222.jsonl"
    write(s_ok,rows)
    write(s_nodata,[dict(timestamp=day.isoformat(),type="turn_context",payload=dict(model="demo-model"))])
    partial=json.loads(tool("session-monitor","--agent","codex","--today","--pricing",price,"--json"))["by_agent"]["codex"]
    assert partial["complete"] is False and partial["coverage_status"]=="partial"
    assert partial["sessions_with_data"]==1 and partial["sessions_without_data"]==1
    assert partial["cum_input"] is None and partial["calculable"]["cum_input"]==10000
    s_ok.unlink(); s_nodata.unlink()
    assert monitor(source=fixture)["cum_input"]==100000
    write(fixture,[rows[0]])
    assert monitor(source=fixture)["status"]=="UNKNOWN" and monitor(source=fixture)["cum_input"] is None
    private="FAKE_PRIVATE_ARGUMENT"
    call=dict(type="response_item",payload=dict(type="function_call",name="exec",arguments=private))
    write(fixture,[rows[0],rows[2],call,rows[1]])
    report=monitor(source=fixture)
    assert report["spikes"] and private not in str(report) and report["issues"]["counter_reset"]
    write(fixture,[dict(role="user",message=dict(content=private))])
    c=monitor(source=fixture,agent="cursor")
    assert c["current_ctx"] is None and c["transcript_chars"]>0 and private not in str(c)
    write(fixture,[
        dict(type="PLANNER_RESPONSE",input_tokens=5,cache_read_tokens=20,output_tokens=2,
             tool_calls=[dict(name="call_mcp_tool",args=dict(ServerName="context-mode",ToolName="ctx_search")),
                         dict(name="read_file",args=dict(Path=str(home/"secret/doc.html")))]),
        dict(type="PLANNER_RESPONSE",input_tokens=30000,cache_read_tokens=20,output_tokens=5),
    ])
    agy_rep=monitor(source=fixture,agent="agy")
    assert agy_rep["cum_input"]==30045 and agy_rep["mcp_calls"]==1
    assert agy_rep["top_mcps"]==[["mcp:context-mode/ctx_search",1]]
    assert agy_rep["spikes"] and "mcp:context-mode/ctx_search" in agy_rep["spikes"][0]["preceding_tools"]
    assert "read_file(doc.html)" in agy_rep["spikes"][0]["preceding_tools"] and "secret" not in str(agy_rep)
    # Claude Code JSONL: streaming message.id dedup, sidechain skip, compact_boundary, tool_result error, cache_creation guard
    claude_dir=home/".claude/projects/-tmp-demo"
    claude_dir.mkdir(parents=True,exist_ok=True)
    claude_sid="cc111111-1234-1234-1234-123456789012"
    claude_tr=claude_dir/(claude_sid+".jsonl")
    write(claude_dir/"agent-sidechain.jsonl",[dict(type="assistant",message=dict(id="m_sub",model="claude-sonnet-4-6",usage=dict(input_tokens=999999,output_tokens=1)))])
    write(claude_tr,[
        dict(type="user",timestamp=day.isoformat(),sessionId=claude_sid,cwd=str(home),message=dict(role="user",content="Audit billing retries")),
        dict(type="assistant",timestamp=day.isoformat(),requestId="req_1",message=dict(
            id="msg_1",model="claude-sonnet-4-6",content=[dict(type="text",text="Checking")],
            usage=dict(input_tokens=1000,cache_read_input_tokens=9000,cache_creation_input_tokens=0,output_tokens=15))),
        dict(type="assistant",timestamp=day.isoformat(),requestId="req_1",message=dict(
            id="msg_1",model="claude-sonnet-4-6",
            content=[dict(type="tool_use",name="Read",input=dict(file_path=str(home/"secret/billing.py"))),
                     dict(type="tool_use",name="mcp__context-mode__ctx_search",input=dict(q="retry"))],
            usage=dict(input_tokens=1000,cache_read_input_tokens=9000,cache_creation_input_tokens=0,output_tokens=40))),
        dict(type="user",timestamp=day.isoformat(),message=dict(role="user",content=[dict(type="tool_result",is_error=True,content="err")])),
        dict(type="assistant",isSidechain=True,timestamp=day.isoformat(),requestId="req_side",message=dict(
            id="msg_side",model="claude-sonnet-4-6",usage=dict(input_tokens=500000,output_tokens=999))),
        dict(type="assistant",timestamp=day.isoformat(),requestId="req_2",message=dict(
            id="msg_2",model="claude-sonnet-4-6",content=[dict(type="text",text="Found issue")],
            usage=dict(input_tokens=5000,cache_read_input_tokens=35000,cache_creation_input_tokens=5000,output_tokens=100))),
        dict(type="system",subtype="compact_boundary",timestamp=day.isoformat()),
        dict(type="assistant",timestamp=day.isoformat(),requestId="req_3",message=dict(
            id="msg_3",model="claude-sonnet-4-6",content=[dict(type="text",text="Post compact")],
            usage=dict(input_tokens=2000,cache_read_input_tokens=10000,cache_creation_input_tokens=0,output_tokens=30))),
    ])
    cl_rep=json.loads(tool("session-monitor","--agent","claude","--sid",claude_sid[:8],"--price","3,0.3,15","--json"))
    assert cl_rep["turns"]==3 and cl_rep["cum_input"]==67000 and cl_rep["cum_cached"]==54000 and cl_rep["cum_output"]==170
    assert cl_rep["user_prompts"]==1 and cl_rep["errors"]==1 and cl_rep["mcp_calls"]==1 and cl_rep["exact_tokens"] is True
    assert cl_rep["cum_reasoning"] is None and cl_rep["estimated_api_usd"] is None  # cache_creation_input_tokens present
    assert cl_rep["checkpoints"]==[[45000,12000]]
    assert cl_rep["spikes"] and "Read(billing.py)" in cl_rep["spikes"][0]["preceding_tools"]
    assert "mcp:context-mode/ctx_search" in cl_rep["spikes"][0]["preceding_tools"] and "secret" not in str(cl_rep)
    print("OK  local-day attribution, repeated readings, resets, pricing, Claude dedup, MCP/spike attribution, unknown data and redaction")
    rec=dict(type="event_msg",payload=dict(type="token_count",info={}))
    def hook(sid,n,c,*args):
        rec["payload"]["info"]["last_token_usage"]=dict(input_tokens=n,cached_input_tokens=c)
        with fixture.open('a') as f: f.write(json.dumps(rec)+'\n')
        payload=dict(session_id=sid,transcript_path=str(fixture),hook_event_name="PostToolUse")
        return run(PY,loc/"step-budget-hook.py","--agent","codex",*args,data=json.dumps(payload))
    assert tool("session-monitor","--version").strip()=="session-monitor 1.1.0"
    assert run(PY,loc/"step-budget-hook.py","--version").strip()=="step-budget-hook 1.1.0"
    assert json.loads(hook("repeat",70000,0))==json.loads(hook("repeat",70000,0))=={}
    assert "APPROACHING BUDGET" in hook("jump",81000,78000)
    assert "LARGE SINGLE-STEP JUMP + CEILING" in hook("jump",115000,111000)
    cl_over = json.loads(run(PY,loc/"step-budget-hook.py","--agent","claude","--soft-tokens","5000","--hard-tokens","8000",data=json.dumps(dict(session_id="cl-over",transcript_path=str(fixture),hook_event_name="PostToolUse"))))
    assert "]▓" in cl_over.get("systemMessage","") and "over" in cl_over.get("systemMessage","")
    over_mon = tool("session-monitor","--agent","codex","--file",fixture,"--soft-tokens","5000","--hard-tokens","8000","--no-color")
    assert "]▓" in over_mon and "over)" in over_mon
    # Same total input (100K) with different cache drop must fire distinct HIGH UNCACHED INPUT alerts
    assert json.loads(hook("bust",70000,60000))=={}
    assert "HIGH UNCACHED INPUT" in hook("bust",100000,20000)
    assert "HIGH UNCACHED INPUT" in hook("bust",100000,10000)
    assert json.loads(hook("bust",100000,10000))=={}  # identical repeat stays quiet
    # Older DB row without usage_marker must seed quietly without a false alert
    import sqlite3
    db=sqlite3.connect(home/".local/state/token-guide-v2/events.sqlite3")
    db.execute("UPDATE token_state SET usage_marker='' WHERE agent='codex' AND sid='bust'")
    db.commit(); db.close()
    assert json.loads(hook("bust",100000,10000))=={}
    assert "20,000" in hook("tuned",11800,2000,"--soft-tokens","10000","--hard-tokens","20000")
    run("sh","tools/step-budget/reset-codex.sh","tuned")
    run("sh","tools/step-budget/reset-claude.sh","tuned")
    print("OK  repeated hook sample, jump, custom thresholds and reset")
    project=home/"demo project"
    project.mkdir()
    shutil.copytree(ROOT/"tools/phased-plan/demo/plans",project/"plans")
    def plan(*args,**kw): return tool("phased-plan",*args,"--dir",project,**kw)
    name="01-billing-refund"
    folder=project/"plans"/name
    progress=folder/"progress.md"
    todo=folder/"todos/phase-01.md"
    assert "STRUCTURE OK" in plan("check")
    assert json.loads(plan("--json","status"))==json.loads(plan("status","--json"))
    plan("done",name,"1","1")
    prog_after_done=progress.read_text()
    assert "**Done:** 1/6" in prog_after_done
    assert "Phase 01 (`todos/phase-01.md`)" in prog_after_done
    assert "Confirm backend authorization rules and inspect the existing refund tests." in prog_after_done
    plan("done",name,"1","1","--undo")
    assert "**Done:** 0/6" in progress.read_text()
    assert "Confirm backend authorization rules and inspect the existing refund tests." in progress.read_text()
    plan("add-task",name,"1","Test retries again")
    plan("done",name,"1","test",fail=True)
    plan("done",name,"1","all",fail=True)
    plan("init","billing-v2","--phases","2")
    assert "REVIEW" in plan("check","billing-v2")
    plan("done","billing","1","1",fail=True)
    plan("done","billing-v2","1","1")
    assert "**Done:** 1/6" in (project/"plans/02-billing-v2/progress.md").read_text()
    plan("done","billing-v2","1","1","--undo")
    # Repo-suffixed phase filenames (phase-XX-<repo>.md) resolve by number, zero-padded number, prefix, and exact name
    v2_dir=project/"plans/02-billing-v2"
    (v2_dir/"todos/phase-01.md").rename(v2_dir/"todos/phase-01-backend.md")
    (v2_dir/"todos/phase-02.md").rename(v2_dir/"todos/phase-02-mobile.md")
    for doc_p in (v2_dir/"plan.md", v2_dir/"progress.md"):
        doc_p.write_text(doc_p.read_text().replace("phase-01.md","phase-01-backend.md").replace("phase-02.md","phase-02-mobile.md"))
    plan("done","billing-v2","1","1")
    assert "Phase 01 (`todos/phase-01-backend.md`)" in (v2_dir/"progress.md").read_text()
    plan("done","billing-v2","01","1","--undo")
    plan("done","billing-v2","phase-01","1")
    plan("done","billing-v2","phase-01-backend.md","1","--undo")
    plan("done","billing-v2","02","1")
    plan("done","billing-v2","2","1","--undo")
    assert "phase-01-backend.md  [" in plan("status","billing-v2","--no-color")
    # 1-phase-1-repo enforcement & optional --phase-naming (short default vs full project name vs none)
    assert tool("phased-plan","--version").strip()=="phased-plan 1.3.0"
    # Post-phase ordered checklist (`finish` subcommand: Terminal 0-token vs Fresh Session)
    fin_txt=plan("finish",name,"1","--no-color")
    assert "Post-Phase Checklist" in fin_txt and "Step 1" in fin_txt and "Step 6" in fin_txt
    assert "FRESH SESSION" in fin_txt and "code-review-prep" in fin_txt and "done 01-billing-refund phase-01.md all --confirm-all" in fin_txt
    fin_json=json.loads(plan("finish",name,"1","--json"))
    assert fin_json["risk"]=="high" and fin_json["review_mode"]=="deep" and len(fin_json["steps"])==6
    assert "python3 -m pytest tests/test_refunds.py" in fin_json["steps"][0]["commands"]
    fin_low=json.loads(plan("finish",name,"1","--risk","low","--base","dev","--json"))
    assert fin_low["risk"]=="low" and fin_low["review_mode"]=="standard" and "--base dev" in fin_low["steps"][1]["commands"][0]
    assert "Post-Phase Next Steps" in plan("finish",name,"1","--raw")
    # Delta decisions ledger (`decide` / `decisions` + fresh-session prompt integration)
    dec_res=json.loads(plan("decide",name,"Use idempotency key header","--phase","1","--rationale","Prevent duplicate refunds","--json"))
    assert dec_res["total_decisions"]==1 and (folder/"decisions.md").is_file()
    dec_list=json.loads(plan("decisions",name,"--json"))
    assert dec_list[0]["count"]==1 and "idempotency key" in dec_list[0]["decisions"][0]
    assert "decisions.md" in plan("next",name,"--raw")
    assert json.loads(plan("status",name,"--json"))[0]["decisions_count"]==1
    assert "STRUCTURE OK" in plan("check",name)
    (folder/"decisions.md").unlink()
    plan("init","multi-bad","--repo","acme-backend + acme-web",fail=True)
    plan("init","multi-both","--repo","acme-backend","--phase-repos","acme-backend,acme-web",fail=True)
    plan("init","multi-mismatch","--phases","3","--phase-repos","acme-backend,acme-web",fail=True)
    plan("init","short-default","--phase-repos","acme-backend,acme-web,/tmp/acme-mobile")
    s_dir=project/"plans/03-short-default"
    assert (s_dir/"todos/phase-01-backend.md").is_file()
    assert (s_dir/"todos/phase-02-web.md").is_file()
    assert (s_dir/"todos/phase-03-mobile.md").is_file()
    assert "Phase 01 (`todos/phase-01-backend.md`)" in (s_dir/"progress.md").read_text()
    plan("done","03-short-default","3","1")
    plan("done","03-short-default","03","1","--undo")
    plan("init","full-names","--phase-repos","acme-backend,acme-mobile","--phase-naming","full")
    f_dir=project/"plans/04-full-names"
    assert (f_dir/"todos/phase-01-acme-backend.md").is_file()
    assert (f_dir/"todos/phase-02-acme-mobile.md").is_file()
    plan("init","plain-names","--phase-repos","acme-backend,acme-web","--phase-naming","none")
    p_dir=project/"plans/05-plain-names"
    assert (p_dir/"todos/phase-01.md").is_file() and (p_dir/"todos/phase-02.md").is_file()
    # check rejects multi-repo Target Repository in a single phase, while allowing single-repo notes
    bad_phase=p_dir/"todos/phase-01.md"
    orig_bad=bad_phase.read_text()
    bad_phase.write_text(orig_bad.replace("- **Target Repository:** `acme-backend`","- **Target Repository:** `acme-backend` — auth & billing"))
    assert "REVIEW" in plan("check","05-plain-names")
    bad_phase.write_text(orig_bad.replace("- **Target Repository:** `acme-backend`","- **Target Repository:** `acme-backend` & `acme-web`"))
    plan("check","05-plain-names",fail=True)
    bad_phase.write_text(orig_bad)
    for extra in (s_dir, f_dir, p_dir):
        shutil.rmtree(extra)
    saved=progress.read_text()
    progress.write_text(saved.replace("**Done:**","Done:"))
    old=todo.read_bytes()
    plan("done",name,"1","1",fail=True)
    assert todo.read_bytes()==old
    progress.write_text(saved.replace("## Handoff","## Handoff\n- row A\n- row B\n- row C"))
    assert "exceeds 8" in plan("check",name)
    progress.write_text(saved+"\n[missing](missing.md)\n")
    plan("check",name,fail=True)
    progress.write_text(saved)
    print("OK  packaged and generated plans, flags, ambiguity, rollback and broken links")
    def git(*args): run("git",*args,cwd=project)
    git("init","-q")
    first=project/"firstfile.py"
    first.write_text("pass\n")
    (project/"old file.py").write_text("print(1)\n")
    git("add","firstfile.py","old file.py")
    git("-c","user.name=Demo","-c","user.email=demo@example.invalid","commit","-qm","fixture")
    first.write_text("pass\npass\n")
    git("mv","old file.py","new file.py")
    def handoff(*args,**kw): return tool("session-handoff","--dir",project,*args,**kw)
    sessions=home/".codex/sessions"
    sessions.mkdir(parents=True,exist_ok=True)
    sid="abcde123-1234-1234-1234-123456789012"
    sample=sessions/("rollout-demo-"+sid+".jsonl")
    def metadata(path): return dict(type="session_meta",payload=dict(cwd=str(path),id=sid))
    write(sample,[metadata(home),call])
    preview=handoff("--no-transcript","--dry-run")
    assert "firstfile.py" in preview and "new file.py" in preview and private not in preview
    handoff("--sid","abcde123","--dry-run",fail=True)
    handoff("--no-transcript","--goal","demo",fail=True)
    assert not (project/".handoffs").exists()
    (project/".gitignore").write_text(".handoffs/\n")
    write(sample,[metadata(project),call])
    assert json.loads(tool("session-monitor","--sid","abcde123","--json"))["sid"]==sid
    assert json.loads(handoff("--sid","abcde123","--dry-run","--json"))["transcript"]["sid"]==sid
    handoff("--sid",sid,"--plan",name,"--sync-progress","--goal","Review refunds","--todo","Discuss retry conditions")
    assert "Latest Handoff" in progress.read_text()
    assert "Review refunds" in handoff("--latest") and private not in handoff("--latest")
    write(sessions/("rollout-copy-"+sid+".jsonl"),[metadata(project)])
    handoff("--sid",sid,"--dry-run",fail=True)
    print("OK  Git paths, session identity, workspace match, exclusions, private handoff and explicit sync")
    # Code Review Prep v1.5.0: --version, --doctor, opt-in --run-tools, C#/.NET pre-scanner, offline SARIF 2.1.0 diff-scoping, .codereview.json token guard & SonarQube pure parser
    cr_script=ROOT/"tools/code-review/scripts/review-prep.py"
    assert run(PY,cr_script,"--version").strip()=="code-review-prep 1.5.0"
    cr_doc=json.loads(run(PY,cr_script,"--doctor","--json"))
    assert cr_doc["totalRunners"]==3 and len(cr_doc["tools"])>=7
    cr_repo=home/"cr-demo"
    (cr_repo/"src").mkdir(parents=True)
    (cr_repo/"src/refunds.ts").write_text("export async function post(req: any) { return req.body; }\n")
    (cr_repo/".codereview.json").write_text(json.dumps(dict(
        architecture="hexagonal",
        sonar=dict(url="https://sonar.example.invalid",projectKey="demo-proj",token="SUPER_SECRET_DO_NOT_LEAK")
    )))
    sarif_json=json.loads(run(
        PY,cr_script,"--dir",cr_repo,"--files","--paths","src/refunds.ts",
        "--sarif",ROOT/"tools/code-review/examples/sample.sarif","--json"
    ))
    assert "Never store SonarQube tokens" in (sarif_json.get("configWarning") or "")
    assert "SUPER_SECRET_DO_NOT_LEAK" not in json.dumps(sarif_json)
    ext=sarif_json["externalAnalysis"]
    assert ext["findingsCount"]==1 and ext["filteredOutCount"]==1
    assert ext["findings"][0]["file"]=="src/refunds.ts" and "security.md" in sarif_json["recommendedReferences"]
    sarif_all=json.loads(run(
        PY,cr_script,"--dir",cr_repo,"--files","--paths","src/refunds.ts",
        "--sarif",ROOT/"tools/code-review/examples/sample.sarif","--sarif-all","--json"
    ))
    assert sarif_all["externalAnalysis"]["findingsCount"]==2
    # Reject non-http(s) SonarQube URL safely (fail-open, zero crash)
    bad_sonar=json.loads(run(
        PY,cr_script,"--dir",cr_repo,"--files","--paths","src/refunds.ts",
        "--sonar","--sonar-url","file:///etc/passwd","--sonar-project","demo-proj","--json"
    ))
    assert any("http:// or https://" in w for w in bad_sonar["externalAnalysis"]["warnings"])
    # Pure offline SonarQube payload parser test (zero network)
    import importlib.util
    spec=importlib.util.spec_from_file_location("review_prep",cr_script)
    rp=importlib.util.module_from_spec(spec); spec.loader.exec_module(rp)
    parsed_sonar=rp.parse_sonar_payload(
        dict(total=2,issues=[
            dict(rule="typescript:S3649",severity="CRITICAL",type="VULNERABILITY",component="demo-proj:src/refunds.ts",line=1,message="Unsanitized SQL input"),
            dict(rule="typescript:S1135",severity="INFO",type="CODE_SMELL",component="demo-proj:src/other.ts",line=5,message="TODO comment"),
        ]),
        dict(projectStatus=dict(status="ERROR",conditions=[dict(metricKey="new_vulnerabilities",status="ERROR",actualValue="1",errorThreshold="0")])),
        "demo-proj",scope_files=["src/refunds.ts"],include_all=False,
    )
    assert parsed_sonar["qualityGate"]["status"]=="ERROR" and parsed_sonar["filteredOut"]==1
    assert len(parsed_sonar["findings"])==1 and parsed_sonar["findings"][0]["security"] is True and parsed_sonar["findings"][0]["severity"]=="HIGH"
    # C# / .NET first-class checklist routing, deterministic pre-scans, false-positive guards, artifact skips & removed [Authorize]
    cs_repo=home/"cs-demo"
    for sub in ("src","MyApp.Tests","bin/Debug/net8.0","obj/Debug/net8.0"):
        (cs_repo/sub).mkdir(parents=True)
    (cs_repo/"src/OrderController.cs").write_text(
        "[Authorize]\n"
        "public class OrderController {\n"
        "  public async void FireAndForget() {\n"
        "    var u = FetchUserAsync().Result;\n"
        "    var safe = validation.Result;\n"
        "    var badSql = db.Orders.FromSqlRaw($\"SELECT * FROM Orders WHERE Id = {id}\");\n"
        "    var safeSql = db.Orders.FromSqlRaw(\"SELECT * FROM Orders WHERE Id = {0}\", id);\n"
        "    var client = new HttpClient();\n"
        "    var fmt = new BinaryFormatter();\n"
        "  }\n"
        "}\n"
    )
    (cs_repo/"src/Invoice.razor").write_text("@* @Html.Raw(commented) *@\n<div>@Html.Raw(Model.Notes)</div>\n")
    (cs_repo/"src/appsettings.Production.json").write_text("{\"Logging\": {\"LogLevel\": {\"Default\": \"Warning\"}}}\n")
    (cs_repo/"MyApp.Tests/OrderServiceTests.cs").write_text("public class OrderServiceTests { void T() { var c = new HttpClient(); } }\n")
    (cs_repo/"bin/Debug/net8.0/Gen.cs").write_text("public async void IgnoredBuildArtifact() {}\n")
    (cs_repo/"obj/Debug/net8.0/App.g.cs").write_text("public async void IgnoredGenerated() {}\n")
    cs_json=json.loads(run(PY,cr_script,"--dir",cs_repo,"--files","--json"))
    assert "csharp-dotnet.md" in cs_json["recommendedReferences"] and "security.md" in cs_json["recommendedReferences"]
    assert "src/appsettings.Production.json" in cs_json["securitySignalFiles"]
    cs_files={f["path"] for f in cs_json["changedFiles"]}
    assert "bin/Debug/net8.0/Gen.cs" not in cs_files and "obj/Debug/net8.0/App.g.cs" not in cs_files
    cs_hits=cs_json["prescanHits"]
    cs_tags={h["scan"] for h in cs_hits}
    assert {"cs_async_void","cs_sync_over_async","cs_sql_raw_interp","cs_unsafe_sec","cs_xss_raw_html","cs_httpclient_new"}<=cs_tags
    # Safe parameterized FromSqlRaw("{0}") and non-task validation.Result and Razor @* comment must NOT trigger hits
    assert sum(1 for h in cs_hits if h["scan"]=="cs_sql_raw_interp")==1
    assert sum(1 for h in cs_hits if h["scan"]=="cs_sync_over_async")==1
    assert sum(1 for h in cs_hits if h["scan"]=="cs_xss_raw_html")==1
    test_hits=[h for h in cs_hits if h["file"]=="MyApp.Tests/OrderServiceTests.cs"]
    assert test_hits and all(h["is_test"] is True for h in test_hits)
    # Git diff test: removing [Authorize] must fire removed_guard
    run("git","init","-q",cwd=cs_repo)
    run("git","add","src/OrderController.cs",cwd=cs_repo)
    run("git","-c","user.name=Demo","-c","user.email=demo@example.invalid","commit","-qm","init cs",cwd=cs_repo)
    (cs_repo/"src/OrderController.cs").write_text(
        "public class OrderController {\n"
        "  public string Ping() => \"ok\";\n"
        "}\n"
    )
    cs_diff=json.loads(run(PY,cr_script,"--dir",cs_repo,"--unstaged","--json"))
    assert any(h["scan"]=="removed_guard" and "Authorize" in h["snippet"] for h in cs_diff["prescanHits"])
    # Opt-in --run-tools fail-open unknown tool + live gitleaks smoke if installed
    bad_rt=json.loads(run(PY,cr_script,"--dir",cr_repo,"--files","--paths","src/refunds.ts","--run-tools","unknown-scanner","--json"))
    assert any("Unsupported --run-tools" in w for w in bad_rt["externalAnalysis"]["warnings"])
    if shutil.which("gitleaks"):
        gl_res=json.loads(run(PY,cr_script,"--dir",cr_repo,"--files","--paths","src/refunds.ts","--run-tools","gitleaks","--offline","--json"))
        assert "gitleaks" in gl_res["externalAnalysis"].get("executedTools",[])
    print("OK  code-review-prep v1.4.0 (--version, --doctor, --run-tools, C#/.NET pre-scan & removed [Authorize], SARIF diff filtering, token guard & SonarQube parser)")
    # Code Review Prep v1.3.1: resolve missing --base refs in disposable Git repos
    base_repo=home/"base-fallback-demo"
    base_repo.mkdir()
    def bg(*args):
        return run("git","-c","user.name=Demo","-c","user.email=demo@example.invalid",
                   "-c","commit.gpgsign=false","-c","core.hooksPath=/dev/null",*args,cwd=base_repo)
    def prep(*args):
        return run(PY,cr_script,"--dir",base_repo,*args)
    def prep_json(*args):
        return json.loads(prep(*args,"--json"))
    bg("init","-q")
    bg("symbolic-ref","HEAD","refs/heads/trunk")
    (base_repo/"first.py").write_text("first = 1\n",encoding="utf-8")
    bg("add","first.py"); bg("commit","-qm","initial")
    bg("tag","initial")
    (base_repo/"second.py").write_text("second = 2\n",encoding="utf-8")
    bg("add","second.py"); bg("commit","-qm","second")

    def base_error(*args):
        p=subprocess.run([str(PY),str(cr_script),"--dir",str(base_repo),"--base","main",*args],
                         cwd=ROOT,env=env,capture_output=True,text=True,timeout=30)
        assert p.returncode!=0 and "Traceback" not in p.stderr, (p.returncode,p.stdout,p.stderr)
        assert "base 'main' not found" in p.stderr
        assert "tried: main, origin/main, master, dev" in p.stderr, p.stderr
        assert not p.stdout
    base_error(); base_error("--json")
    # --staged ignores --base, as before.
    assert "baseNotice" not in prep_json("--staged","--base","main")

    def expect_fallback(expected):
        data=prep_json("--base","main")
        assert data["base"]==expected and data["baseResolvedFrom"]=="main", data
        notice=f"base 'main' not found → using '{expected}'"
        assert data["baseNotice"]==notice, data
        direct=prep_json("--base",expected)
        for key in ("base","baseResolvedFrom","baseNotice"):
            assert key not in direct
            data.pop(key)
        assert data==direct
        human=prep("--base","main","--no-color")
        assert notice in "\n".join(human.splitlines()[:5]), human

    bg("branch","dev","initial")
    expect_fallback("dev")
    bg("branch","master")
    expect_fallback("master")
    bg("update-ref","refs/remotes/origin/trunk","initial")
    bg("symbolic-ref","refs/remotes/origin/HEAD","refs/remotes/origin/trunk")
    expect_fallback("origin/trunk")
    bg("update-ref","refs/remotes/origin/main","HEAD")
    expect_fallback("origin/main")

    # An existing base always wins and produces no fallback metadata or notice.
    bg("branch","main","initial")
    existing=prep_json("--base","main")
    assert {c["path"] for c in existing["changedFiles"]}=={"second.py"}, existing
    assert not any(k in existing for k in ("base","baseResolvedFrom","baseNotice"))
    assert "not found → using" not in prep("--base","main","--no-color")
    assert prep_json("--base","HEAD~1")==existing
    assert "baseNotice" not in prep_json()
    print("OK  code-review-prep base resolution (existing base, fallback order, unresolved error)")

    # Verify full prescanHits (>40), prod-first ordering, prescanSummary, retrySignalFiles, and external callers.
    imp_repo=home/"imp_repo"; imp_repo.mkdir()
    def ig(*a):
        return run("git","-c","user.name=Demo","-c","user.email=demo@example.invalid",
                   "-c","commit.gpgsign=false","-c","core.hooksPath=/dev/null",*a,cwd=imp_repo)
    ig("init","-q")
    (imp_repo/"src").mkdir(); (imp_repo/"tests").mkdir()
    (imp_repo/"src"/"helper.rs").write_text(
        "pub fn map_treasury_error(code: i32) -> i32 {\n    code\n}\n", encoding="utf-8"
    )
    (imp_repo/"src"/"caller.rs").write_text(
        "pub fn run_flow() -> i32 {\n    map_treasury_error(1)\n}\n", encoding="utf-8"
    )
    (imp_repo/"src"/"verifier.rs").write_text(
        "pub fn verify_approval_jti(tok: &str) -> bool {\n    !tok.is_empty()\n}\n", encoding="utf-8"
    )
    (imp_repo/".codereview.json").write_text(json.dumps({
        "customScans": [
            {"id": "tx_begin", "pattern": "pool\\.begin\\(\\)", "paths": ["src/**"], "security": True, "note": "Check lock_timeout"}
        ]
    }), encoding="utf-8")
    ig("add","."); ig("commit","-qm","init")
    # Modify helper.rs with a retry signal + 1 prod unwrap + custom scan hit + external callee; add 55 test unwraps (>40).
    (imp_repo/"src"/"helper.rs").write_text(
        "pub fn map_treasury_error(code: i32) -> i32 {\n"
        "    // 503 LOCK_RETRY on lock_timeout\n"
        "    let _ok = verify_approval_jti(\"t\");\n"
        "    let _tx = pool.begin();\n"
        "    let x = Some(code).unwrap();\n"
        "    x\n"
        "}\n", encoding="utf-8"
    )
    test_lines = ["#[test] fn t() {"] + [f"    let _v{i} = Some({i}).unwrap();" for i in range(55)] + ["}"]
    (imp_repo/"tests"/"many_tests.rs").write_text("\n".join(test_lines) + "\n", encoding="utf-8")
    imp_json=json.loads(run(PY,cr_script,"--dir",imp_repo,"--json"))
    assert imp_json["prescanHitsCount"]==57, imp_json["prescanHitsCount"]
    assert len(imp_json["prescanHits"])==57, len(imp_json["prescanHits"])
    assert imp_json["prescanHitsTruncated"] is False
    assert imp_json["prescanHits"][0]["is_test"] is False
    assert imp_json["prescanSummary"]["prodCount"]==2
    assert imp_json["prescanSummary"]["testCount"]==55
    assert any(h["scan"]=="custom:tx_begin" and "Check lock_timeout" in h["snippet"] for h in imp_json["prescanHits"])
    assert "src/helper.rs" in imp_json["retrySignalFiles"], imp_json["retrySignalFiles"]
    assert "security.md" in imp_json["recommendedReferences"]
    callers=imp_json["changedSymbolCallers"]
    assert any(c["symbol"]=="map_treasury_error" and "src/caller.rs" in c["externalCallerFiles"] for c in callers), callers
    callees=imp_json["externalCallees"]
    assert any(c["callee"]=="verify_approval_jti" and "src/verifier.rs" in c["definedIn"] for c in callees), callees
    imp_card=run(PY,cr_script,"--dir",imp_repo,"--no-color")
    assert "External Callers of Modified Symbols" in imp_card and "src/caller.rs" in imp_card
    assert "External Callees to Inspect" in imp_card and "src/verifier.rs" in imp_card
    assert "2 prod, 55 test" in imp_card
    assert "Retry/Lock" in imp_card
    print("OK  code-review-prep prescanSummary, customScans, retrySignalFiles, external callers & callees")

    # Function-scoped lock_timeout_raw_map_err_db scan: catches untouched .map_err(db) in same fn, ignores clean fn.
    lt_repo=home/"lt_repo"; lt_repo.mkdir()
    def lg(*a):
        return run("git","-c","user.name=Demo","-c","user.email=demo@example.invalid",
                   "-c","commit.gpgsign=false","-c","core.hooksPath=/dev/null",*a,cwd=lt_repo)
    lg("init","-q")
    (lt_repo/"src").mkdir()
    (lt_repo/"src"/"pg_billing.rs").write_text(
        "pub async fn settle_invoice() -> Result<(), i32> {\n"
        "    let _a = step_one().await.map_err(db)?;\n"
        "    let _b = step_two().await.map_err(db)?;\n"
        "    Ok(())\n"
        "}\n"
        "pub async fn list_invoices() -> Result<(), i32> {\n"
        "    let _c = step_three().await.map_err(db)?;\n"
        "    Ok(())\n"
        "}\n", encoding="utf-8"
    )
    lg("add","."); lg("commit","-qm","init lt")
    # Only touch step_one to add lock_timeout; step_two stays untouched in the diff.
    (lt_repo/"src"/"pg_billing.rs").write_text(
        "pub async fn settle_invoice() -> Result<(), i32> {\n"
        "    sqlx::query(\"SET LOCAL lock_timeout = '2s'\").execute(&mut *tx).await.map_err(db_lock)?;\n"
        "    let _a = step_one().await.map_err(db_lock)?;\n"
        "    let _b = step_two().await.map_err(db)?;\n"
        "    Ok(())\n"
        "}\n"
        "pub async fn list_invoices() -> Result<(), i32> {\n"
        "    let _c = step_three().await.map_err(db)?;\n"
        "    Ok(())\n"
        "}\n", encoding="utf-8"
    )
    lt_json=json.loads(run(PY,cr_script,"--dir",lt_repo,"--json"))
    lt_hits=[h for h in lt_json["prescanHits"] if h["scan"]=="lock_timeout_raw_map_err_db"]
    assert len(lt_hits)==1 and lt_hits[0]["line"]==4 and "settle_invoice" in lt_hits[0]["snippet"], lt_hits
    assert "src/pg_billing.rs" in lt_json["retrySignalFiles"], lt_json["retrySignalFiles"]
    lt_card=run(PY,cr_script,"--dir",lt_repo,"--no-color")
    assert "lock_timeout_raw_map_err_db" in lt_card and "src/pg_billing.rs:4" in lt_card, lt_card
    print("OK  code-review-prep function-scoped lock_timeout_raw_map_err_db scan")

    print(run(PY,"tests/handoff.py").strip())
    print(run(PY,"tests/mobile_review.py").strip())
    print(run(PY,"tests/rgx.py").strip())
    print(run("sh","tools/step-budget/smoke-test.sh").strip())
    print("All checks passed. Client integration remains a separate test.")
