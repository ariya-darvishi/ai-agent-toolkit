#!/bin/sh
# Offline demo: combine zero-token file triage with a SARIF 2.1.0 static analysis report.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/src"
printf 'export function handleRefund(req: any) { return req.body; }\n' > "$TMP/src/refunds.ts"
python3 "$ROOT/scripts/review-prep.py" \
  --dir "$TMP" --files --paths src/refunds.ts \
  --sarif "$ROOT/examples/sample.sarif" --no-color
