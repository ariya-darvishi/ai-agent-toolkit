#!/bin/sh
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WS="$ROOT/examples/demo-workspace"

python3 "$ROOT/rgx.py" files "*Billing*" --in "$WS" --no-color
python3 "$ROOT/rgx.py" find "loadUserProfile" --in "$WS" --package com.demo.billing --with-importers --no-color
python3 "$ROOT/rgx.py" rename userProfile accountSettings --in "$WS/android-app" --preserve-case --no-color
