#!/bin/sh
# Run deterministic A-F Quality Grade demo (1 P1 Major + N/A security -> Grade C 70/100 FIX BEFORE MERGE)
python3 tools/code-review/scripts/review-prep.py \
  --score '{"correctness":92,"security":"N/A","architecture":94,"tests":90,"performance":96,"maintainability":95}' \
  --blockers '[]' --majors '["correctness"]' --minors '[]'
