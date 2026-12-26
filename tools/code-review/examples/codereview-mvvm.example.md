# Project Code Review Rules (Single-Module Pragmatic MVVM)

- **Architecture:** Single-module pragmatic MVVM (`Screen -> ViewModel -> Repository`). Do **not** flag missing `UseCase` classes or multi-module splits.
- **MVVM rules (P1 if violated):**
  - ViewModels expose read-only `StateFlow<UiState>`, never hold `Context`/`Activity`/`View` references, and delegate all I/O to Repositories.
  - All `MutableStateFlow` mutations use atomic `.update { it.copy(...) }`.
  - Composables / Views perform zero business logic, formatting allocations, or side effects during render.
- **Ignore / Out of scope:**
  - Ignore `kt_physical_dir` (LTR-only app) and skip KDoc/documentation nits on internal classes.
  - Do not require Compose UI tests unless the PR explicitly targets test coverage.
