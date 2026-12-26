set -eu
uv tool install --python 3.12 graphifyy==0.9.131
uv tool list
# Add the directory printed here to PATH for the current shell if needed.
uv tool dir --bin
