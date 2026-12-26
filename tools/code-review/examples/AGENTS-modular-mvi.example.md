## Code review
- **Architecture:** Multi-module Clean Architecture + MVI (`UiState`, `UiIntent`, `UiEffect`).
- **Module boundaries (P1 if violated):**
  - `:feature:*` modules must NEVER import `:data:*` or platform SDKs directly (depend only on `:core:*` and `:domain:*`).
  - `:domain` must remain pure Kotlin with zero Android, Compose, or Retrofit imports.
- **MVI rules:** Single immutable `StateFlow<UiState>`, one-shot events via buffered `Channel`/`UiEffect` (never sticky state), atomic updates via `_state.update { it.copy(...) }`, and zero business logic inside Composables.
- **Ignore / Out of scope:** Skip RTL/i18n checks on internal debug screens and ignore missing Compose UI tests unless explicitly requested.
