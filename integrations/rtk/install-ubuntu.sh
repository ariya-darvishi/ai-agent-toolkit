set -eu
# Obtain the matching release from github.com/rtk-ai/rtk/releases.
# Verify its provenance and extract it first. Supply the trusted binary as argument 1.
src="${1:?pass the verified rtk binary path}"
dest="${TOKEN_GUIDE_HOME:-$HOME/.local/share/token-guide-v2}/bin"
test -f "$src"
mkdir -p "$dest"
test ! -e "$dest/rtk" && test ! -L "$dest/rtk" || exit 1
(set -C; cat "$src" > "$dest/rtk")
chmod 700 "$dest/rtk"
"$dest/rtk" --version
