# Graphify Integration (`integrations/graphify/`)

Optional setup and toy demo for **[Graphify](https://github.com/Graphify-Labs/graphify)** (`graphifyy==0.9.131`), which builds a local structural code knowledge graph so agents can answer cross-module dependency questions via `graphify query` / `graphify explain` without reading raw `graphify-out/graph.json`.

> **Before indexing any real repository:** Merge [`../../templates/gitignore.fragment`](../../templates/gitignore.fragment) into `.gitignore` so `graphify-out/` is never committed.

---

## Files

| File | Purpose |
| --- | --- |
| [`install.sh`](install.sh) | Installs `graphifyy==0.9.131` via `uv` + Python 3.12 and prints the `uv` bin directory. |
| [`examples/graphify.sh`](examples/graphify.sh) | Runs a safe code-only demo (`GRAPHIFY_BACKEND=none`) against `examples/profile.py`. |
| [`examples/profile.py`](examples/profile.py) | Tiny synthetic Python module used by `examples/graphify.sh`. |
| [`examples/graphify-skill.example.md`](examples/graphify-skill.example.md) | Reference miniature Graphify skill example (not auto-installed). |

Optional tuning config: copy [`../../templates/.graphifyrc`](../../templates/.graphifyrc) (`query_budget=1500`, `query_depth=2`) to your project root.
