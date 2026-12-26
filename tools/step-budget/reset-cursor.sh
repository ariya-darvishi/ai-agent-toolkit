set -eu
case "${1:-}" in ""|*[!0-9A-Za-z._-]*) echo "Pass one valid session ID" >&2; exit 1 ;; esac
printf '{"conversation_id":"%s"}\n' "$1" | python3 "${TOKEN_GUIDE_HOME:-$HOME/.local/share/token-guide-v2}/bin/step-budget-hook.py" --agent cursor --reset
