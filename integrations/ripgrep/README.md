# ripgrep (`rg`) Integration (`integrations/ripgrep/`)

Optional installation scripts and literal-search demo for **[ripgrep](https://github.com/BurntSushi/ripgrep)** (`rg`).

---

## Files

| File | Purpose |
| --- | --- |
| [`install-macos.sh`](install-macos.sh) | Installs `ripgrep` via Homebrew on macOS. |
| [`install-ubuntu.sh`](install-ubuntu.sh) | Installs `ripgrep` via `apt` on Ubuntu. |
| [`examples/search.sh`](examples/search.sh) | Searches the synthetic Gradle log fixture (`rg -n -C 1 'Unresolved reference' integrations/context-mode/fixtures/gradle-debug.log`). |

## Recommended Agent Patterns

```sh
rg -n -F "symbol_or_literal" src/   # Fast literal content search with line numbers
rg --files -g "*Billing*"           # Fast filename search respecting .gitignore
```
