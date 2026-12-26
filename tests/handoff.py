#!/usr/bin/env python3
"""Offline regression tests for session selection and local summary extraction."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CLI=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/"tools/session-handoff/session-handoff.py"
if not __debug__: raise SystemExit("Run without -O")
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp).resolve()
    work=home/"one"
    other=home/"two"
    for folder in (work,other): folder.mkdir()
    base={"HOME":str(home),"PATH":"/usr/bin:/bin:"+os.environ["PATH"],"GIT_CONFIG_NOSYSTEM":"1",
          "PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1"}
    def run(*args,env=None,fail=False):
        result=subprocess.run([sys.executable,str(CLI),*args],cwd=work,env={**base,**(env or {})},
                              input="",timeout=15,text=True,capture_output=True)
        if bool(result.returncode)!=fail or "Traceback" in result.stderr:
            raise AssertionError((result.returncode,result.stdout,result.stderr))
        if fail: assert "Which session" in result.stderr
        return result.stdout
    def write(path,*rows):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
    def log(sid): return home/".codex/sessions"/("rollout-2026-04-04-"+sid+".jsonl")
    def meta(sid,folder=work): return dict(type="session_meta",payload=dict(id=sid,cwd=str(folder)))
    def message(role,text): return dict(type="response_item",payload=dict(type="message",role=role,content=[dict(type="text",text=text)]))
    a="11111111-1234-1234-1234-123456789012"
    b="11111111-1234-1234-1234-123456789013"
    c="99999999-1234-1234-1234-123456789012"
    active={"CODEX_THREAD_ID":a}
    run("--dry-run",fail=True)
    assert "none (local checkpoint)" in run("--no-transcript","--dry-run")
    write(log(a),meta(a),message("user","Fix the profile selection"),message("assistant","Done: Fixed selector\nBlocker: Build failed\nNext: Retry build"),
          message("user","Please create a handoff"),message("developer","PRIVATE_HINT"),
          message("assistant","Done: password=HIDDEN_SECRET"),
          dict(type="response_item",payload=dict(type="function_call_output",output="PRIVATE_RAW")),
          dict(type="response_item",payload=dict(type="function_call",name="exec",arguments="PRIVATE_ARGS")))
    write(log(c),meta(c,other),message("user","OTHER_PROJECT"))
    demo=run("--dry-run")
    assert all(t in demo for t in ("Fix the profile selection","Fixed selector","Build failed","Retry build"))
    assert not any(t in demo for t in ("OTHER_PROJECT","HIDDEN_SECRET","PRIVATE_","[x]"))
    write(log(b),meta(b),message("user","OTHER_SESSION"))
    run(fail=True)
    run("--sid","11111111",fail=True)
    run("--sid",c,fail=True)
    run(env={"CODEX_SESSION_ID":c},fail=True)
    run(env={**active,"CODEX_SESSION_ID":b},fail=True)
    assert not (work/".handoffs").exists()
    selected=run("--dry-run","--json",env=active)
    assert "Fixed selector" in selected and "OTHER_" not in selected
    assert json.loads(selected)["transcript"]["sid"]==a
    override=run("--dry-run","--goal","Manual goal","--done","Reviewed code","--todo","Manual step","--blocker","Manual issue",env=active)
    assert "[x] Reviewed code" in override and "Manual step" in override
    assert all(t not in override for t in ("Fixed selector","Build failed","Retry build","Fix the profile"))
    assert "Fixed selector" not in run("--no-transcript","--dry-run",env=active)
    assert "OTHER_SESSION" in run("--sid",b,"--dry-run",env=active)
    run(env=active)
    assert "Fixed selector" in run("--latest") and "OTHER_" not in run("--latest")
    assert "handoffs/" in run("--resume")
    assert len(list((work/".handoffs").glob("*.md")))==1
    write(log(a),meta(a),message("user","SHOULD_NOT_APPEAR"),dict(type="turn_context",payload=dict(cwd=str(other))))
    run(env=active,fail=True)
    write(log(a),meta(b))
    run(env=active,fail=True)
    write(log(a),message("user","SHOULD_NOT_APPEAR"))
    run(env=active,fail=True)
    for client,path,key in (("agy","antigravity","ANTIGRAVITY_CONVERSATION_ID"),
                             ("agy-cli","antigravity-cli","AGY_CONVERSATION_ID")):
        f=home/f".gemini/{path}/brain/{a}/.system_generated/logs/transcript.jsonl"
        write(f,dict(type="SESSION_START",conversationId=a,workspacePath=str(work)),
              dict(type="USER_INPUT",text="هدف: اصلاح گزارش روزانه"),
              dict(type="PLANNER_RESPONSE",text="انجام شد: تاریخ اصلاح شد\nگام بعدی: آزمون مجدد"),
              dict(type="ERROR_MESSAGE",message="خطای اعتبارسنجی"))
        report=run("--dry-run",env={key:a})
        assert all(t in report for t in ("اصلاح گزارش روزانه","تاریخ اصلاح شد","آزمون مجدد","خطای اعتبارسنجی"))
        # Follow-up question must not replace explicit goal, and checked task must clear prior todo
        write(f,dict(type="SESSION_START",conversationId=a,workspacePath=str(work)),
              dict(type="USER_INPUT",text="هدف: اصلاح گزارش روزانه"),
              dict(type="PLANNER_RESPONSE",text="- [ ] بررسی خروجی فارسی"),
              dict(type="PLANNER_RESPONSE",text="- [x] بررسی خروجی فارسی"),
              dict(type="USER_INPUT",text="الان درست شد؟"))
        fa_json=json.loads(run("--dry-run","--json",env={key:a}))["transcript"]
        assert fa_json["goal"]=="اصلاح گزارش روزانه", fa_json
        assert fa_json["latest_request"]=="الان درست شد؟", fa_json
        assert fa_json["done"]==["بررسی خروجی فارسی"] and fa_json["todo"]==[], fa_json
        # Reopened task: done -> todo should keep only latest state
        write(f,dict(type="SESSION_START",conversationId=a,workspacePath=str(work)),
              dict(type="USER_INPUT",text="هدف: اصلاح گزارش روزانه"),
              dict(type="PLANNER_RESPONSE",text="- [x] بررسی خروجی فارسی"),
              dict(type="PLANNER_RESPONSE",text="- [ ] بررسی خروجی فارسی"),
              dict(type="USER_INPUT",text="الان اون ابزاره درست شدش؟"))
        reopen=json.loads(run("--dry-run","--json",env={key:a}))["transcript"]
        assert reopen["goal"]=="اصلاح گزارش روزانه" and reopen["done"]==[] and reopen["todo"]==["بررسی خروجی فارسی"], reopen
    cur=home/".cursor/projects/local/agent-transcripts"/a/(a+".jsonl")
    write(cur,dict(role="user",workspaceUri=work.as_uri(),message={"content":[{"type":"text","text":"Repair the broken spinner"}]}),
          dict(role="assistant",message={"content":[{"type":"text","text":"I fixed the spinner.\n- [ ] Verify on device"},
                                                  {"type":"tool_use","input":"PRIVATE_RAW"}]}),
          dict(role="user",message={"content":[{"type":"text","text":"Did it work?"}]}))
    report=run("--dry-run",env={"CURSOR_CONVERSATION_ID":a})
    assert "Repair the broken spinner" in report and "Verify on device" in report and "PRIVATE_RAW" not in report
    cur_json=json.loads(run("--dry-run","--json",env={"CURSOR_CONVERSATION_ID":a}))["transcript"]
    assert cur_json["goal"]=="Repair the broken spinner" and cur_json["latest_request"]=="Did it work?"

    # --- Standalone terminal / zero-token quota-emergency tests ---
    # 1. Real Cursor transcript WITHOUT workspaceUri (matched via encoded project dir slug)
    slug=re.sub(r"[^A-Za-z0-9_-]+","-",str(work).lstrip("/"))
    d="44444444-1234-1234-1234-123456789012"
    real_cur=home/".cursor/projects"/slug/"agent-transcripts"/d/(d+".jsonl")
    write(real_cur,
          dict(role="user",message={"content":[{"type":"text","text":"Implement refund retry guard and do not touch billing schema"}]}),
          dict(role="assistant",message={"content":[
              {"type":"tool_use","name":"edit_file","input":{"path":str(work/"refund.py")}},
              {"type":"tool_use","name":"run_command","input":{"command":"pytest tests/test_refund.py"}},
              {"type":"text","text":"Updated refund guard.\n- [ ] Verify concurrent retries"}]}))
    cur_real_json=json.loads(run("--agent","cursor","--sid",d,"--emergency","--dry-run","--json"))
    tr_cur=cur_real_json["transcript"]
    assert tr_cur["workspace_basis"]=="cursor project dir", tr_cur
    assert "refund.py" in tr_cur["edited_files"], tr_cur
    assert any("pytest" in c for c in tr_cur["commands_run"]), tr_cur
    assert any("do not touch" in c.lower() for c in tr_cur["constraints"]), tr_cur
    assert len(tr_cur["recent_turns"])>=2, tr_cur
    assert "Take over this interrupted task" in cur_real_json["resume_prompt"]

    # 2. Real Antigravity transcript WITHOUT SESSION_START (matched via tool_calls paths + brain/task.md)
    e="55555555-1234-1234-1234-123456789012"
    agy_brain=home/".gemini/antigravity/brain"/e
    real_agy=agy_brain/".system_generated/logs/transcript.jsonl"
    (agy_brain/"task.md").parent.mkdir(parents=True,exist_ok=True)
    (agy_brain/"task.md").write_text("# Task\n- [x] Inspect schema\n- [ ] Add retry unit test\n",encoding="utf-8")
    write(real_agy,
          dict(type="USER_INPUT",content="هدف: بازنویسی سرویس کش — ولی فایل config رو تغییر نده"),
          dict(type="PLANNER_RESPONSE",tool_calls=[
              {"name":"edit_file","args":{"Path":str(work/"cache.py")}},
              {"name":"run_command","args":{"CommandLine":"pytest tests/test_cache.py"}}]),
          dict(type="PLANNER_RESPONSE",content="فایل کش بازنویسی شد.\n- [ ] اجرای آزمون نهایی"),
          dict(type="USER_INPUT",content="آخرین پیام آزمایشی برای تست پیش‌نمایش"))
    agy_real_json=json.loads(run("--agent","agy","--sid",e,"--emergency","--note","Stopped on weekly limit","--dry-run","--json"))
    tr_agy=agy_real_json["transcript"]
    assert tr_agy["workspace_basis"]=="tool paths", tr_agy
    assert "cache.py" in tr_agy["edited_files"], tr_agy
    assert "Add retry unit test" in tr_agy.get("artifact_todos",[]), tr_agy
    assert any("تغییر نده" in c for c in tr_agy["constraints"]), tr_agy
    assert "Stopped on weekly limit" in agy_real_json["preview"]

    # 2b. Real Claude Code transcript (cwd + sessionId verification, sidechain skip, agent-*.jsonl skip, tool_use & tool_result error)
    cl_slug="-"+re.sub(r"[^A-Za-z0-9-]+","-",str(work).lstrip("/"))
    f_cl_id="66666666-1234-1234-1234-123456789012"
    cl_dir=home/".claude/projects"/cl_slug
    write(cl_dir/"agent-subtask.jsonl",dict(type="user",sessionId="agent-subtask",cwd=str(work),message={"role":"user","content":"SIDECHAIN_FILE_MUST_SKIP"}))
    write(cl_dir/(f_cl_id+".jsonl"),
          dict(type="file-history-snapshot",snapshot={}),
          dict(type="user",sessionId=f_cl_id,cwd=str(work),message={"role":"user","content":"Add rate limiter to login endpoint and never modify schema.sql"}),
          dict(type="assistant",sessionId=f_cl_id,cwd=str(work),message={"role":"assistant","content":[
              {"type":"tool_use","name":"Edit","input":{"file_path":str(work/"login.py")}},
              {"type":"tool_use","name":"Bash","input":{"command":"pytest tests/test_login.py"}},
              {"type":"text","text":"Added token bucket limiter.\n- [ ] Test burst window"}]}),
          dict(type="user",sessionId=f_cl_id,cwd=str(work),message={"role":"user","content":[{"type":"tool_result","is_error":True,"content":"PRIVATE_TOOL_ERR"}]}),
          dict(type="assistant",isSidechain=True,sessionId=f_cl_id,cwd=str(other),message={"role":"assistant","content":[{"type":"text","text":"SIDECHAIN_TEXT"}]}),
          dict(type="user",sessionId=f_cl_id,cwd=str(work),message={"role":"user","content":"Latest Claude prompt preview"}))
    cl_json=json.loads(run("--agent","claude","--sid",f_cl_id[:8],"--emergency","--dry-run","--json"))
    tr_cl=cl_json["transcript"]
    assert tr_cl["workspace_basis"]=="metadata" and tr_cl["agent"]=="claude", tr_cl
    assert "login.py" in tr_cl["edited_files"] and any("pytest" in c for c in tr_cl["commands_run"]), tr_cl
    assert any("never modify" in c.lower() for c in tr_cl["constraints"]), tr_cl
    assert "Test burst window" in tr_cl["todo"] and tr_cl["blocker"], tr_cl
    assert "SIDECHAIN_" not in cl_json["preview"] and "PRIVATE_TOOL_ERR" not in cl_json["preview"]
    # Claude Code fallback via encoded project directory when cwd is absent
    f_cl_nocwd="77777777-1234-1234-1234-123456789012"
    write(cl_dir/(f_cl_nocwd+".jsonl"),
          dict(type="user",message={"role":"user","content":"Refactor cache eviction"}))
    cl_fb=json.loads(run("--agent","claude","--sid",f_cl_nocwd,"--dry-run","--json"))["transcript"]
    assert cl_fb["workspace_basis"]=="claude project dir", cl_fb
    # Claude Code mismatch cwd must fail verification
    f_cl_other="88888888-1234-1234-1234-123456789012"
    write(cl_dir/(f_cl_other+".jsonl"),
          dict(type="user",sessionId=f_cl_other,cwd=str(other),message={"role":"user","content":"OTHER_CLAUDE_REPO"}))
    run("--agent","claude","--sid",f_cl_other,"--dry-run",fail=True)

    # 3. --sessions listing newest-first with first + last prompt preview & match status
    sess_list=json.loads(run("--sessions","10","--json"))
    e_entry=next((s for s in sess_list if s["sid"]==e),None)
    assert e_entry and "tool paths" in e_entry["match"] and "آخرین پیام آزمایشی" in (e_entry.get("last_prompt") or ""), sess_list
    cl_entry=next((s for s in sess_list if s["sid"]==f_cl_id),None)
    assert cl_entry and cl_entry["agent"]=="claude" and "Latest Claude prompt preview" in (cl_entry.get("last_prompt") or ""), sess_list
    assert not any(s["sid"]=="agent-subtask" for s in sess_list), sess_list

    # 4. Semantic git diff hunks, untracked file outline, --with-patch, and --repos multi-repo snapshot
    (work/"app.py").write_text("def compute(x):\n    return x + 1\n",encoding="utf-8")
    run_git=lambda cwd,*ga: subprocess.run(["git","-C",str(cwd),*ga],check=True,capture_output=True)
    run_git(work,"init","-q")
    run_git(work,"add","app.py")
    run_git(work,"-c","user.name=T","-c","user.email=t@example.invalid","commit","-qm","add app")
    (work/"app.py").write_text("def compute(x):\n    return x + 2\n",encoding="utf-8")
    (work/"new_helper.py").write_text("def helper_fn(val):\n    return val * 3\n",encoding="utf-8")
    extra_repo=home/"extra_repo"; extra_repo.mkdir()
    run_git(extra_repo,"init","-q")
    (extra_repo/"mod.py").write_text("def old():\n    pass\n",encoding="utf-8")
    run_git(extra_repo,"add","mod.py")
    run_git(extra_repo,"-c","user.name=T","-c","user.email=t@example.invalid","commit","-qm","init extra")
    (extra_repo/"mod.py").write_text("def old():\n    return 1\n",encoding="utf-8")
    multi=json.loads(run("--no-transcript","--emergency","--with-patch","--repos",str(extra_repo),"--dry-run","--json"))
    assert any("app.py" in h for h in multi["git"]["hunk_headers"]), multi["git"]
    assert any("helper_fn" in o for o in multi["git"]["untracked_outlines"]), multi["git"]
    assert multi["patch_rel"] and multi["patch_rel"].endswith(".patch")
    assert len(multi["extra_repos"])==1 and multi["extra_repos"][0]["name"]=="extra_repo"
    # Secret in tracked diff must refuse --with-patch
    (work/"app.py").write_text("def compute(x):\n    api_key = 'sk-supersecretvalue123456'\n    return x + 2\n",encoding="utf-8")
    refused=json.loads(run("--no-transcript","--with-patch","--dry-run","--json"))
    assert refused["patch_rel"] is None and "refused" in (refused["patch_skipped_reason"] or ""), refused

    print("OK  automatic lookup, explicit selection, isolation, redaction, overrides, goal/task reconciliation, emergency zero-token recovery, real AGY/Cursor schemas, multi-repo & patch checks")
