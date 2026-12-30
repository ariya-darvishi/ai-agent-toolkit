#!/bin/sh
# Unified installer for AI Agent Toolkit (8 zero-dependency CLIs + 6 Agent Skills).
# Works BOTH from a local clone (`./install.sh`) AND online (`curl -fsSL ... | sh -s -- --repo OWNER/ai-agent-toolkit`).
set -eu

REPO="${AI_TOOLKIT_REPO:-ariya-darvishi/ai-agent-toolkit}"
REF="${AI_TOOLKIT_REF:-main}"
ONLY="all"
CLIENTS="agy cursor"
FORCE=0

usage() {
  cat <<'EOF'
Usage: sh install.sh [options]

Options:
  --only MODULE         What to install:
                          all (default), core, clis, skills,
                          code-review, mobile-app-review, file-outline, phased-plan,
                          rgx, session-handoff, session-monitor, step-budget
  --clients LIST        Space- or comma-separated clients: cli, agy, cursor, codex, claude, all (default: "agy cursor")
  -f, --force           Overwrite existing CLI or skill installations (default: safe non-overwrite)
  --repo OWNER/REPO     GitHub repo for online (curl | sh) installs (or set $AI_TOOLKIT_REPO)
  --ref BRANCH_OR_TAG   Git ref for online installs (default: main or $AI_TOOLKIT_REF)
  -h, --help            Show this help message and exit

Environment overrides:
  TOKEN_GUIDE_HOME      Core CLI root (default: ~/.local/share/token-guide-v2 -> installs into $TOKEN_GUIDE_HOME/bin)
  CODE_REVIEW_BIN_DIR   code-review-prep CLI dir (default: ~/.local/bin)
  MOBILE_REVIEW_BIN_DIR mobile-review-prep CLI dir (default: ~/.local/bin)
  CLAUDE_CONFIG_DIR     Claude Code config dir (default: ~/.claude)

Examples:
  # Local clone: install all 8 CLIs + 6 Skills for Antigravity, Cursor, and Claude Code
  ./install.sh --clients agy,cursor,claude

  # Local clone: install only one tool (CLI + its skill if applicable)
  ./install.sh --only code-review --clients all --force
  ./install.sh --only session-handoff --clients claude

  # Online one-liner install (no clone required; optionally pin a release tag with --ref v1.2.0)
  curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/main/install.sh \
    | sh -s -- --clients agy,cursor,claude
  curl -fsSL https://raw.githubusercontent.com/ariya-darvishi/ai-agent-toolkit/v1.2.0/install.sh \
    | sh -s -- --ref v1.3.0 --clients agy,cursor,claude
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --only)
      [ "$#" -ge 2 ] || { echo "Missing value for --only" >&2; exit 1; }
      ONLY="$2"; shift 2 ;;
    --clients)
      [ "$#" -ge 2 ] || { echo "Missing value for --clients" >&2; exit 1; }
      CLIENTS="$(printf '%s' "$2" | tr ',' ' ')"; shift 2 ;;
    --force|-f) FORCE=1; shift ;;
    --repo)
      [ "$#" -ge 2 ] || { echo "Missing value for --repo" >&2; exit 1; }
      REPO="$2"; shift 2 ;;
    --ref)
      [ "$#" -ge 2 ] || { echo "Missing value for --ref" >&2; exit 1; }
      REF="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Unknown argument: $1 (run with --help for usage)" >&2
      exit 1 ;;
  esac
done

case "$ONLY" in
  all|core|clis|skills|code-review|mobile-app-review|file-outline|phased-plan|rgx|session-handoff|session-monitor|step-budget) ;;
  *) echo "Invalid --only value: $ONLY (run with --help for choices)" >&2; exit 1 ;;
esac

RESOLVED_CLIENTS=""
CLI_ONLY_REQUESTED=0
for c in $CLIENTS; do
  case "$c" in
    all) RESOLVED_CLIENTS="agy cursor codex claude"; break ;;
    cli) CLI_ONLY_REQUESTED=1 ;;
    agy|cursor|codex|claude) RESOLVED_CLIENTS="$RESOLVED_CLIENTS $c" ;;
    *) echo "Unknown client: $c (expected: cli, agy, cursor, codex, claude, all)" >&2; exit 1 ;;
  esac
done

# Locate local repo root when run from a cloned checkout
ROOT_DIR=""
case "$0" in
  /*|./*|../*|*/*)
    cand="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
    if [ -n "$cand" ] && [ -f "$cand/tools/code-review/install.sh" ] && [ -f "$cand/tools/session-monitor/session-monitor.py" ]; then
      ROOT_DIR="$cand"
    fi
    ;;
esac
if [ -z "$ROOT_DIR" ] && [ -f "./tools/code-review/install.sh" ] && [ -f "./tools/session-monitor/session-monitor.py" ]; then
  ROOT_DIR="$(pwd)"
fi

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT INT TERM

if [ -z "$ROOT_DIR" ]; then
  if [ -z "$REPO" ]; then
    echo "Local ai-agent-toolkit files not found. For online (curl | sh) installs, pass --repo ariya-darvishi/ai-agent-toolkit (or set AI_TOOLKIT_REPO)." >&2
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
  for cand in "$TMP_DIR"/*; do
    if [ -f "$cand/tools/code-review/install.sh" ] && [ -f "$cand/tools/session-monitor/session-monitor.py" ]; then
      ROOT_DIR="$cand"
      break
    fi
  done
  if [ -z "$ROOT_DIR" ]; then
    echo "Could not locate toolkit files inside downloaded archive from ${ARCHIVE_URL}" >&2
    exit 1
  fi
fi

cd "$ROOT_DIR"

CORE_BIN="${TOKEN_GUIDE_HOME:-$HOME/.local/share/token-guide-v2}/bin"
CR_BIN="${CODE_REVIEW_BIN_DIR:-$HOME/.local/bin}"

install_core_clis() {
  case "$CORE_BIN" in /*) ;; *) echo "Use an absolute TOKEN_GUIDE_HOME directory" >&2; exit 1 ;; esac
  if [ "$#" -eq 1 ] && [ "$1" = "rgx" ]; then
    python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ required for rgx"'
  else
    python3 -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ required for core CLIs"'
  fi
  umask 077
  mkdir -p "$CORE_BIN"
  if [ "$FORCE" -ne 1 ]; then
    for tool do
      if [ -e "$CORE_BIN/$tool" ] || [ -L "$CORE_BIN/$tool" ]; then
        echo "Keeping existing installation: $CORE_BIN/$tool (pass --force or select a fresh TOKEN_GUIDE_HOME)." >&2
        exit 1
      fi
    done
  fi
  for tool do
    case "$tool" in
      file-outline) src="tools/file-outline/file-outline.py" ;;
      step-budget-hook.py) src="tools/step-budget/step-budget-hook.py" ;;
      *) src="tools/$tool/$tool.py" ;;
    esac
    if [ "$FORCE" -eq 1 ]; then
      rm -f "$CORE_BIN/$tool"
    fi
    (set -C; cat "$src" > "$CORE_BIN/$tool")
    chmod 700 "$CORE_BIN/$tool"
    printf 'Created %s\n' "$CORE_BIN/$tool"
  done
}

skill_root_for() {
  case "$1" in
    agy) printf '%s' "$HOME/.gemini/config/skills" ;;
    cursor) printf '%s' "$HOME/.cursor/skills" ;;
    codex) printf '%s' "$HOME/.agents/skills" ;;
    claude) printf '%s' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills" ;;
    *) return 1 ;;
  esac
}

install_core_skills() {
  for c in $RESOLVED_CLIENTS; do
    root="$(skill_root_for "$c")"
    for spec do
      skill_name="${spec%%:*}"
      src_file="${spec#*:}"
      target="$root/$skill_name/SKILL.md"
      if [ -e "$root/$skill_name" ] || [ -L "$root/$skill_name" ]; then
        if [ "$FORCE" -ne 1 ]; then
          echo "Already exists ($c): $target (pass --force to overwrite)"
          continue
        fi
        rm -rf "$root/$skill_name"
      fi
      mkdir -p "$root/$skill_name"
      cp "$src_file" "$target"
      chmod 644 "$target"
      echo "Installed skill ($c): $target"
    done
  done
}

install_code_review_cli_only() {
  python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ required"'
  mkdir -p "$CR_BIN"
  if [ -e "$CR_BIN/code-review-prep" ] || [ -L "$CR_BIN/code-review-prep" ]; then
    if [ "$FORCE" -ne 1 ]; then
      echo "CLI already exists: $CR_BIN/code-review-prep (pass --force to overwrite)"
    else
      rm -f "$CR_BIN/code-review-prep"
      cp tools/code-review/scripts/review-prep.py "$CR_BIN/code-review-prep"
      chmod 755 "$CR_BIN/code-review-prep"
      echo "Installed CLI: $CR_BIN/code-review-prep"
    fi
  else
    cp tools/code-review/scripts/review-prep.py "$CR_BIN/code-review-prep"
    chmod 755 "$CR_BIN/code-review-prep"
    echo "Installed CLI: $CR_BIN/code-review-prep"
  fi
}

install_code_review() {
  if [ -z "$RESOLVED_CLIENTS" ] && [ "$CLI_ONLY_REQUESTED" -eq 1 ]; then
    install_code_review_cli_only
    return 0
  fi
  if [ "$FORCE" -eq 1 ]; then
    # shellcheck disable=SC2086
    sh tools/code-review/install.sh --force $RESOLVED_CLIENTS
  else
    # shellcheck disable=SC2086
    sh tools/code-review/install.sh $RESOLVED_CLIENTS
  fi
}

install_mobile_app_review() {
  mar_targets="$RESOLVED_CLIENTS"
  if [ -z "$mar_targets" ] && [ "$CLI_ONLY_REQUESTED" -eq 1 ]; then
    mar_targets="cli"
  fi
  if [ "$FORCE" -eq 1 ]; then
    # shellcheck disable=SC2086
    sh tools/mobile-app-review/install.sh --force $mar_targets
  else
    # shellcheck disable=SC2086
    sh tools/mobile-app-review/install.sh $mar_targets
  fi
}

case "$ONLY" in
  all)
    echo "==> Installing 6 core CLIs (file-outline, rgx, session-monitor, step-budget-hook.py, session-handoff, phased-plan)..."
    install_core_clis session-monitor session-handoff phased-plan file-outline rgx step-budget-hook.py
    echo "==> Installing 4 core workflow skills (phased-planning, rgx, session-handoff, session-monitor)..."
    install_core_skills \
      "phased-planning:tools/phased-plan/SKILL.md" \
      "rgx:tools/rgx/SKILL.md" \
      "session-handoff:tools/session-handoff/SKILL.md" \
      "session-monitor:tools/session-monitor/SKILL.md"
    echo "==> Installing code-review skill & code-review-prep CLI..."
    install_code_review
    echo "==> Installing mobile-app-review skill & mobile-review-prep CLI..."
    install_mobile_app_review
    ;;
  core)
    echo "==> Installing 6 core CLIs..."
    install_core_clis session-monitor session-handoff phased-plan file-outline rgx step-budget-hook.py
    echo "==> Installing 4 core workflow skills..."
    install_core_skills \
      "phased-planning:tools/phased-plan/SKILL.md" \
      "rgx:tools/rgx/SKILL.md" \
      "session-handoff:tools/session-handoff/SKILL.md" \
      "session-monitor:tools/session-monitor/SKILL.md"
    ;;
  clis)
    echo "==> Installing all 8 CLIs..."
    install_core_clis session-monitor session-handoff phased-plan file-outline rgx step-budget-hook.py
    # Install code-review-prep CLI via code-review installer (skills skipped only in pure CLI mode -> copy binary directly)
    python3 -c 'import sys; assert sys.version_info >= (3, 9), "Python 3.9+ required"'
    mkdir -p "$CR_BIN"
    if [ -e "$CR_BIN/code-review-prep" ] || [ -L "$CR_BIN/code-review-prep" ]; then
      if [ "$FORCE" -ne 1 ]; then
        echo "CLI already exists: $CR_BIN/code-review-prep (pass --force to overwrite)"
      else
        rm -f "$CR_BIN/code-review-prep"
        cp tools/code-review/scripts/review-prep.py "$CR_BIN/code-review-prep"
        chmod 755 "$CR_BIN/code-review-prep"
        echo "Installed CLI: $CR_BIN/code-review-prep"
      fi
    else
      cp tools/code-review/scripts/review-prep.py "$CR_BIN/code-review-prep"
      chmod 755 "$CR_BIN/code-review-prep"
      echo "Installed CLI: $CR_BIN/code-review-prep"
    fi
    if [ "$FORCE" -eq 1 ]; then
      sh tools/mobile-app-review/install.sh --force cli
    else
      sh tools/mobile-app-review/install.sh cli
    fi
    ;;
  skills)
    echo "==> Installing 6 Agent Skills (phased-planning, rgx, session-handoff, session-monitor, code-review, mobile-app-review)..."
    install_core_skills \
      "phased-planning:tools/phased-plan/SKILL.md" \
      "rgx:tools/rgx/SKILL.md" \
      "session-handoff:tools/session-handoff/SKILL.md" \
      "session-monitor:tools/session-monitor/SKILL.md"
    install_code_review
    install_mobile_app_review
    ;;
  code-review)
    install_code_review
    ;;
  mobile-app-review)
    install_mobile_app_review
    ;;
  file-outline)
    install_core_clis file-outline
    ;;
  step-budget)
    install_core_clis step-budget-hook.py
    ;;
  phased-plan)
    install_core_clis phased-plan
    install_core_skills "phased-planning:tools/phased-plan/SKILL.md"
    ;;
  rgx)
    install_core_clis rgx
    install_core_skills "rgx:tools/rgx/SKILL.md"
    ;;
  session-handoff)
    install_core_clis session-handoff
    install_core_skills "session-handoff:tools/session-handoff/SKILL.md"
    ;;
  session-monitor)
    install_core_clis session-monitor
    install_core_skills "session-monitor:tools/session-monitor/SKILL.md"
    ;;
esac

echo ""
echo "Done! Add installed CLI paths to your shell profile (~/.zshrc or ~/.bashrc):"
echo "  export PATH=\"${CORE_BIN}:${CR_BIN}:\$PATH\""
echo "Verify with:"
echo "  command -v file-outline rgx session-monitor session-handoff phased-plan step-budget-hook.py code-review-prep mobile-review-prep"
