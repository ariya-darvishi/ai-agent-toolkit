#!/bin/sh
# Standalone installer for `mobile-app-review` Agent Skill & `mobile-review-prep` CLI.
# Works BOTH from a local clone (`./install.sh`) AND piped online (`curl -fsSL ... | sh`).
# Supports plain terminal CLI-only (`cli`) AND Antigravity (`agy`), Cursor, Codex, and Claude Code.
set -eu

BIN_DIR="${MOBILE_REVIEW_BIN_DIR:-$HOME/.local/bin}"
REPO="${MOBILE_REVIEW_REPO:-ariya-darvishi/ai-agent-toolkit}"
REF="${MOBILE_REVIEW_REF:-main}"
FORCE=0
CLIENTS=""

usage() {
  cat <<'EOF'
Usage: sh install.sh [options] [cli|agy|cursor|codex|claude|all ...]

Options:
  -f, --force           Overwrite an existing skill or CLI installation
  --bin-dir DIR         CLI install directory (default: ~/.local/bin or $MOBILE_REVIEW_BIN_DIR)
  --repo OWNER/REPO     GitHub repo for online (curl | sh) installs (or set $MOBILE_REVIEW_REPO)
  --ref BRANCH_OR_TAG   Git ref for online installs (default: main or $MOBILE_REVIEW_REF)
  -h, --help            Show this help message and exit

Targets (default if omitted: agy cursor):
  cli    Install standalone `mobile-review-prep` terminal CLI + offline checklists only (no AI agent files)
  agy    Antigravity (App & `agy` CLI) + standalone CLI
  cursor Cursor + standalone CLI
  codex  Codex CLI + standalone CLI
  claude Claude Code CLI + standalone CLI
  all    All 4 AI clients (agy, cursor, codex, claude) + standalone CLI

Examples:
  # Plain terminal CLI only (zero AI agent needed)
  ./install.sh cli

  # All AI clients + standalone terminal CLI
  ./install.sh --force all

  # Online one-liner install (no clone required)
  curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/mobile-app-review/install.sh \
    | sh -s -- all
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --force|-f) FORCE=1; shift ;;
    --bin-dir)
      [ "$#" -ge 2 ] || { echo "Missing value for --bin-dir" >&2; exit 1; }
      BIN_DIR="$2"; shift 2 ;;
    --repo)
      [ "$#" -ge 2 ] || { echo "Missing value for --repo (expected OWNER/REPO)" >&2; exit 1; }
      REPO="$2"; shift 2 ;;
    --ref)
      [ "$#" -ge 2 ] || { echo "Missing value for --ref" >&2; exit 1; }
      REF="$2"; shift 2 ;;
    cli|agy|cursor|codex|claude|all) CLIENTS="$CLIENTS $1"; shift ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Unknown argument: $1 (run with --help for usage)" >&2
      exit 1 ;;
  esac
done

if [ -z "$CLIENTS" ]; then
  CLIENTS="agy cursor"
fi

RESOLVED=""
for c in $CLIENTS; do
  if [ "$c" = "all" ]; then
    RESOLVED="agy cursor codex claude"
    break
  elif [ "$c" = "cli" ]; then
    continue
  fi
  RESOLVED="$RESOLVED $c"
done

python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ required"'

SRC_DIR=""
case "$0" in
  /*|./*|../*|*/*)
    cand="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
    if [ -n "$cand" ] && [ -f "$cand/SKILL.md" ] && [ -f "$cand/scripts/mobile-review-prep.py" ]; then
      SRC_DIR="$cand"
    fi
    ;;
esac
if [ -z "$SRC_DIR" ] && [ -f "./SKILL.md" ] && [ -f "./scripts/mobile-review-prep.py" ]; then
  SRC_DIR="$(pwd)"
elif [ -z "$SRC_DIR" ] && [ -f "./tools/mobile-app-review/SKILL.md" ] && [ -f "./tools/mobile-app-review/scripts/mobile-review-prep.py" ]; then
  SRC_DIR="$(pwd)/tools/mobile-app-review"
elif [ -z "$SRC_DIR" ] && [ -f "./mobile-app-review/SKILL.md" ] && [ -f "./mobile-app-review/scripts/mobile-review-prep.py" ]; then
  SRC_DIR="$(pwd)/mobile-app-review"
fi

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT INT TERM

if [ -z "$SRC_DIR" ]; then
  if [ -z "$REPO" ]; then
    echo "Local mobile-app-review files not found. Pass --repo OWNER/REPO for online installs." >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d)"
  ARCHIVE_URL="https://github.com/${REPO}/archive/${REF}.tar.gz"
  echo "Downloading ${REPO}@${REF} ..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$ARCHIVE_URL" | tar -xz -C "$TMP_DIR"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO- "$ARCHIVE_URL" | tar -xz -C "$TMP_DIR"
  else
    echo "Either curl or wget is required for online installs." >&2
    exit 1
  fi
  for cand in "$TMP_DIR"/*/tools/mobile-app-review "$TMP_DIR"/*/mobile-app-review "$TMP_DIR"/*; do
    if [ -f "$cand/SKILL.md" ] && [ -f "$cand/scripts/mobile-review-prep.py" ]; then
      SRC_DIR="$cand"
      break
    fi
  done
  if [ -z "$SRC_DIR" ]; then
    echo "Could not locate mobile-app-review/SKILL.md inside archive from ${ARCHIVE_URL}" >&2
    exit 1
  fi
fi

install_skill() {
  client="$1"
  case "$client" in
    agy) target="$HOME/.gemini/config/skills/mobile-app-review" ;;
    cursor) target="$HOME/.cursor/skills/mobile-app-review" ;;
    codex) target="$HOME/.agents/skills/mobile-app-review" ;;
    claude) target="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/mobile-app-review" ;;
    *) return 1 ;;
  esac

  if [ -e "$target" ]; then
    if [ "$FORCE" -ne 1 ]; then
      echo "Already exists ($client): $target (pass --force to overwrite)"
      return 0
    fi
    rm -rf "$target"
  fi

  mkdir -p "$target/references" "$target/scripts"
  cp "$SRC_DIR/SKILL.md" "$target/SKILL.md"
  cp "$SRC_DIR/references/"*.md "$target/references/"
  cp "$SRC_DIR/scripts/mobile-review-prep.py" "$target/scripts/mobile-review-prep.py"
  chmod 644 "$target/SKILL.md" "$target/references/"*.md
  chmod 755 "$target/scripts/mobile-review-prep.py"
  echo "Installed skill ($client): $target"
}

for c in $RESOLVED; do
  install_skill "$c"
done

# Install standalone terminal CLI + offline references bundle
CLI_SHARE="${MOBILE_REVIEW_SHARE_DIR:-$HOME/.local/share/mobile-app-review}"
mkdir -p "$BIN_DIR" "$CLI_SHARE/references" "$CLI_SHARE/scripts"
if [ -e "$CLI_SHARE/scripts/mobile-review-prep.py" ] && [ "$FORCE" -ne 1 ]; then
  echo "CLI bundle already exists: $CLI_SHARE (pass --force to overwrite)"
else
  cp "$SRC_DIR/references/"*.md "$CLI_SHARE/references/"
  cp "$SRC_DIR/scripts/mobile-review-prep.py" "$CLI_SHARE/scripts/mobile-review-prep.py"
  chmod 644 "$CLI_SHARE/references/"*.md
  chmod 755 "$CLI_SHARE/scripts/mobile-review-prep.py"
fi

if [ -e "$BIN_DIR/mobile-review-prep" ] || [ -L "$BIN_DIR/mobile-review-prep" ]; then
  if [ "$FORCE" -ne 1 ]; then
    echo "CLI already exists: $BIN_DIR/mobile-review-prep (pass --force to overwrite)"
  else
    rm -f "$BIN_DIR/mobile-review-prep"
    ln -s "$CLI_SHARE/scripts/mobile-review-prep.py" "$BIN_DIR/mobile-review-prep"
    echo "Installed CLI: $BIN_DIR/mobile-review-prep"
  fi
else
  ln -s "$CLI_SHARE/scripts/mobile-review-prep.py" "$BIN_DIR/mobile-review-prep"
  echo "Installed CLI: $BIN_DIR/mobile-review-prep"
fi

echo ""
echo "Done! Verify in any terminal (no AI agent required):"
echo "  mobile-review-prep --version"
echo "  mobile-review-prep --dir . --mode full"
echo "  mobile-review-prep --dir . --focus icons"
echo "  mobile-review-prep --checklist components"
echo "If 'mobile-review-prep' is not found, add to your shell profile (~/.zshrc or ~/.bashrc):"
echo "  export PATH=\"$BIN_DIR:\$PATH\""
