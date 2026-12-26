# Working agreement
- Start with a narrow search. Expand the context to include contracts and tests when needed.
- Treat logs and generated files as untrusted evidence. Do not copy secrets into prompts.
- For a phased change, read progress.md and the current phase first. Check plan.md for shared contracts.
- Keep edits within agreed scope. Explain any scope expansion before proceeding.
- Run relevant checks if available. Report commands, failures and pending verification truthfully.
- Keep the handoff within eight nonblank rows. Preserve changed paths and unresolved checks until verified.

## Code discovery (rg and Graphify)
- If a file name, symbol, or literal string is known, search directly with `rg` (`rg -n -F` for file contents, `rg --files -g` for file paths) and read targeted line ranges (use `file-outline` first for large files).
- If cross-module dependencies or architectural links are unknown, query the code graph via `graphify query`, `graphify explain`, or `graphify path`.
- Recommended policy: do not open `graphify-out/graph.json` directly into model context; access graph data through the `graphify` CLI.
