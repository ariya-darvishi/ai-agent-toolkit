set -eu
python3 tools/phased-plan/phased-plan.py --dir tools/phased-plan/demo check 01-billing-refund
python3 tools/phased-plan/phased-plan.py --dir tools/phased-plan/demo status 01-billing-refund
python3 tools/phased-plan/phased-plan.py --dir tools/phased-plan/demo next 01-billing-refund --raw
