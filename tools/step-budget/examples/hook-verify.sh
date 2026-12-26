set -eu
sh tools/step-budget/smoke-test.sh
python3 tools/step-budget/step-budget-hook.py --doctor
