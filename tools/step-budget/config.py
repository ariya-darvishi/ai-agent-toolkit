import argparse
import os
import json
from pathlib import Path
import shlex
import sys

parser = argparse.ArgumentParser()
def env_limit(name,default):
    try: return int(os.environ.get(name,default))
    except ValueError: parser.error("Invalid environment value: "+name)
parser.add_argument("agent", choices=["cursor", "agy", "codex", "claude"])
parser.add_argument("--soft", type=int, default=None)
parser.add_argument("--hard", type=int, default=None)
parser.add_argument("--soft-tokens", type=int, default=None)
parser.add_argument("--hard-tokens", type=int, default=None)
parser.add_argument("--critical-tokens", type=int, default=None)
parser.add_argument("--repeat-tokens", type=int, default=None)
parser.add_argument("--cooldown-steps", type=int, default=None)
parser.add_argument("--cursor-mode", choices=["ask", "deny", "post"], default="ask")
args = parser.parse_args()

default_soft, default_hard = (10, 13) if args.agent == "agy" else (20, 28)
soft = default_soft if args.soft is None else args.soft
hard = default_hard if args.hard is None else args.hard
if not 0 < soft < hard:
    parser.error("Expected 0 < soft < hard")
eff_soft = args.soft_tokens if args.soft_tokens is not None else env_limit("CTX_SOFT", 80000)
eff_hard = args.hard_tokens if args.hard_tokens is not None else env_limit("CTX_HARD", 110000)
if not 0 < eff_soft < eff_hard:
    parser.error("Expected 0 < soft-tokens < hard-tokens")
if args.critical_tokens is not None and args.critical_tokens <= eff_hard:
    parser.error("Expected critical-tokens > hard-tokens")
if args.repeat_tokens is not None and args.repeat_tokens <= 0:
    parser.error("Expected repeat-tokens > 0")
if args.cooldown_steps is not None and args.cooldown_steps < 0:
    parser.error("Expected cooldown-steps >= 0")

script = Path(os.getenv("TOKEN_GUIDE_HOME") or Path.home() / ".local/share/token-guide-v2") / "bin/step-budget-hook.py"
if not script.is_absolute(): parser.error("Use an absolute TOKEN_GUIDE_HOME")
if not script.is_file():
    parser.error("Install step-budget-hook.py first")

parts = [
    sys.executable, str(script), "--agent", args.agent,
    "--soft", str(soft), "--hard", str(hard),
]
for option, value in (
    ("--soft-tokens", args.soft_tokens),
    ("--hard-tokens", args.hard_tokens),
    ("--critical-tokens", args.critical_tokens),
    ("--repeat-tokens", args.repeat_tokens),
    ("--cooldown-steps", args.cooldown_steps),
):
    if value is not None:
        parts.extend([option, str(value)])
if args.agent == "cursor":
    parts.extend(["--cursor-mode", args.cursor_mode])
command = " ".join(shlex.quote(value) for value in parts)
entry = {"type": "command", "command": command, "timeout": 5}

if args.agent == "cursor":
    entry.update(matcher=".*", failClosed=False)
    event_key = "postToolUse" if args.cursor_mode == "post" else "preToolUse"
    config = {"version": 1, "hooks": {event_key: [entry]}}
elif args.agent in ("codex", "claude"):
    config = {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": ".*",
                    "hooks": [entry],
                }
            ]
        }
    }
else:
    config = {"step-budget-v2": {"enabled": True, "PreInvocation": [entry]}}

print(json.dumps(config, indent=2))
