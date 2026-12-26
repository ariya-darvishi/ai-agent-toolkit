#!/bin/sh
# Standalone installer for the `code-review` Agent Skill & `code-review-prep` CLI.
# Works BOTH from a local clone (`./install.sh`) AND piped online (`curl -fsSL ... | sh -s -- --repo OWNER/ai-agent-toolkit`).
set -eu

BIN_DIR="${CODE_REVIEW_BIN_DIR:-$HOME/.local/bin}"
REPO="${CODE_REVIEW_REPO:-ariya-darvishi/ai-agent-toolkit}"
REF="${CODE_REVIEW_REF:-main}"
FORCE=0
CLIENTS=""

usage() {
  cat <<'EOF'
Usage: sh install.sh [options] [agy|cursor|codex|claude|all ...]

Options:
  -f, --force           Overwrite an existing skill or CLI installation
  --bin-dir DIR         CLI install directory (default: ~/.local/bin or $CODE_REVIEW_BIN_DIR)
  --repo OWNER/REPO     GitHub repo for online (curl | sh) installs (or set $CODE_REVIEW_REPO)
  --ref BRANCH_OR_TAG   Git ref for online installs (default: main or $CODE_REVIEW_REF)
  -h, --help            Show this help message and exit

Clients (default if omitted: agy cursor):
  agy | cursor | codex | claude | all

Examples:
  # Local clone install (offline, zero network)
  ./install.sh agy cursor claude
  ./install.sh --force all

  # Online one-liner install (no clone required; optionally pin with --ref code-review/v1.0.0)
  curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/tools/code-review/install.sh \
    | sh -s -- agy cursor claude
  curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/code-review/v1.0.0/tools/code-review/install.sh \
    | sh -s -- --ref code-review/v1.0.0 agy cursor claude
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
    agy|cursor|codex|claude|all) CLIENTS="$CLIENTS $1"; shift ;;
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
  fi
  RESOLVED="$RESOLVED $c"
done

python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ required"'

# Locate local source directory when run from a cloned repo
SRC_DIR=""
case "$0" in
  /*|./*|../*|*/*)
    cand="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
    if [ -n "$cand" ] && [ -f "$cand/SKILL.md" ] && [ -f "$cand/scripts/review-prep.py" ]; then
      SRC_DIR="$cand"
    fi
    ;;
esac
if [ -z "$SRC_DIR" ] && [ -f "./SKILL.md" ] && [ -f "./scripts/review-prep.py" ]; then
  SRC_DIR="$(pwd)"
elif [ -z "$SRC_DIR" ] && [ -f "./tools/code-review/SKILL.md" ] && [ -f "./tools/code-review/scripts/review-prep.py" ]; then
  SRC_DIR="$(pwd)/tools/code-review"
elif [ -z "$SRC_DIR" ] && [ -f "./code-review/SKILL.md" ] && [ -f "./code-review/scripts/review-prep.py" ]; then
  SRC_DIR="$(pwd)/code-review"
fi

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT INT TERM

# Online mode: fetch GitHub tarball if local source files are not present
if [ -z "$SRC_DIR" ]; then
  if [ -z "$REPO" ]; then
    echo "Local code-review files not found. For online (curl | sh) installs, pass --repo ariya-darvishi/ai-agent-toolkit (or set CODE_REVIEW_REPO)." >&2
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
  for cand in "$TMP_DIR"/*/tools/code-review "$TMP_DIR"/*/code-review "$TMP_DIR"/*; do
    if [ -f "$cand/SKILL.md" ] && [ -f "$cand/scripts/review-prep.py" ]; then
      SRC_DIR="$cand"
      break
    fi
  done
  if [ -z "$SRC_DIR" ]; then
    echo "Could not locate code-review/SKILL.md inside downloaded archive from ${ARCHIVE_URL}" >&2
    exit 1
  fi
fi

install_skill() {
  client="$1"
  case "$client" in
    agy) target="$HOME/.gemini/config/skills/code-review" ;;
    cursor) target="$HOME/.cursor/skills/code-review" ;;
    codex) target="$HOME/.agents/skills/code-review" ;;
    claude) target="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/code-review" ;;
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
  cp "$SRC_DIR/scripts/review-prep.py" "$target/scripts/review-prep.py"
  chmod 755 "$target/scripts/review-prep.py"
  echo "Installed skill ($client): $target"
}

for c in $RESOLVED; do
  install_skill "$c"
done

mkdir -p "$BIN_DIR"
cli_dst="$BIN_DIR/code-review-prep"
if [ -e "$cli_dst" ] || [ -L "$cli_dst" ]; then
  if [ "$FORCE" -ne 1 ]; then
    echo "CLI already exists: $cli_dst (pass --force to overwrite)"
    exit 0
  fi
  rm -f "$cli_dst"
fi

cp "$SRC_DIR/scripts/review-prep.py" "$cli_dst"
chmod 755 "$cli_dst"
echo "Installed CLI: $cli_dst"
echo "Verify with: code-review-prep --help"
