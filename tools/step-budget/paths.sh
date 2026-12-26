set -eu
command -v python3
printf '%s\n' "${TOKEN_GUIDE_HOME:-$HOME/.local/share/token-guide-v2}/bin/step-budget-hook.py"
printf '%s\n' "${STEP_BUDGET_DIR:-$HOME/.local/state/token-guide-v2}/events.sqlite3"
