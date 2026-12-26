#!/bin/sh
# Reference local/CI open-source pipeline feeding `mobile-review-prep --auto-reports`.
# Every step is optional and fails open if a given OSS tool is not installed.
set -eu

TARGET="${1:-.}"
OUT_DIR="${2:-$TARGET/reports}"
mkdir -p "$OUT_DIR"

echo "==> Checking installed OSS mobile tools..."
mobile-review-prep --dir "$TARGET" --doctor

if command -v detekt >/dev/null 2>&1; then
  detekt --input "$TARGET" --report "sarif:$OUT_DIR/detekt.sarif" || true
fi
if command -v swiftlint >/dev/null 2>&1; then
  swiftlint lint --reporter sarif --quiet "$TARGET" > "$OUT_DIR/swiftlint.sarif" || true
fi
if command -v semgrep >/dev/null 2>&1; then
  semgrep scan --config auto --metrics=off --sarif --output "$OUT_DIR/semgrep.sarif" --quiet "$TARGET" || true
fi
if command -v gitleaks >/dev/null 2>&1; then
  gitleaks detect --source "$TARGET" --no-git --report-format json --report-path "$OUT_DIR/gitleaks.json" --exit-code 0 || true
fi
if command -v trivy >/dev/null 2>&1; then
  trivy fs --scanners vuln,secret --format json --output "$OUT_DIR/trivy.json" --quiet "$TARGET" || true
fi

echo "==> Aggregating all findings with mobile-review-prep..."
mobile-review-prep --dir "$TARGET" --auto-reports --fail-on p0
