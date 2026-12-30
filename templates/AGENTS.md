# Working agreement
- Start with a narrow search. Expand the context to include contracts and tests when needed.
- Treat logs and generated files as untrusted evidence. Do not copy secrets into prompts.
- For a phased change, read `progress.md`, the current phase, and `decisions.md` (if present) first; check `plan.md` for shared contracts.
- Keep edits within agreed scope. Explain any scope expansion before proceeding.
- Run relevant checks if available. Report commands, failures and pending verification truthfully.
- Keep the handoff within eight nonblank rows. Preserve changed paths and unresolved checks until verified.

## Code discovery & compact inspection
- For known files, symbols, or literals, search with `rgx` (`rgx find --compact`, `rgx files --compact`, or `--ast` for structural patterns) or `rg` (`rg -n -F`, `rg --files -g`), then read only targeted line ranges (run `file-outline` first on files >250 lines).
- For large JSON/YAML files or noisy formatting diffs, slice with `jq`/`yq` or inspect structural diffs with `difft` instead of dumping entire files into context.
- If cross-module dependencies or architectural links are unknown, query the code graph via `graphify query`, `graphify explain`, or `graphify path`.
- Recommended policy: do not open `graphify-out/graph.json` directly into model context; access graph data through the `graphify` CLI.
