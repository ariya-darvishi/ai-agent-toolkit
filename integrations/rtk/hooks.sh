set -eu
# Choose one client after reviewing `rtk init --help` and backing up its configuration.
case "${1:-}" in
  codex|codex-preview)
    rtk init -g --codex --dry-run
    echo "Preview only. After reviewing the output above, apply with: sh integrations/rtk/hooks.sh codex-apply" >&2
    ;;
  codex-apply)
    rtk init -g --codex
    ;;
  claude|claude-preview)
    rtk init -g --agent claude --dry-run
    echo "Preview only. After reviewing the output above, apply with: sh integrations/rtk/hooks.sh claude-apply" >&2
    ;;
  claude-apply)
    rtk init -g --agent claude
    ;;
  cursor) rtk init -g --agent cursor ;;
  agy) rtk init -g --agent antigravity ;;
  *) echo "Use: sh integrations/rtk/hooks.sh codex|codex-apply|claude|claude-apply|cursor|agy" >&2; exit 1 ;;
esac
