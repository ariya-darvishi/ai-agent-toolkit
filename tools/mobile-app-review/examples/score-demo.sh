#!/bin/sh
set -eu
DIR="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$DIR/scripts/mobile-review-prep.py" \
  --score '{"engineering":94,"security-store":96,"performance":92,"ui-ux":90,"components":88,"icons":84,"product":92,"marketing":90,"psychology":88,"a11y-rtl":91,"chaos":89,"states-lists":90,"motion":87,"database":95,"parity":93}' \
  --blockers '[]' \
  --majors '[]' \
  --minors '["icons"]'
