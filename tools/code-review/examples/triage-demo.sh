#!/bin/sh
# Run zero-token code-review triage & pre-scanner on a sample file (no Git diff required)
python3 tools/code-review/scripts/review-prep.py --files --paths tools/file-outline/examples/Tiny.kt
