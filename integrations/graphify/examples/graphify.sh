set -eu
cd integrations/graphify/examples
export GRAPHIFY_BACKEND=none
graphify extract . --code-only
graphify query "show_profile"
graphify explain "profile_state"
