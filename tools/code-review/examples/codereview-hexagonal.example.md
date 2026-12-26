# Project Code Review Rules (Hexagonal / Clean Architecture Backend)

- **Architecture:** Hexagonal (`domain -> application -> infrastructure -> presentation/routes`).
- **Layer boundaries (P1 if violated):**
  - `domain/` must stay pure: zero SQL drivers (`sqlx`, `prisma`, `sqlalchemy`), HTTP frameworks (`axum`, `express`, `fastapi`), or `env` lookups.
  - `presentation/` handlers validate inputs, enforce AuthN/RBAC middleware, and delegate business logic to `application/` use cases.
- **Financial & DB invariants (P0 if violated):**
  - All monetary values and balances use exact integer minor units (`i64` / `BigInt` / `Decimal`), never binary `float`/`double`.
  - Multi-table mutations share a single DB transaction (`FOR UPDATE` or atomic `WHERE` guards) with idempotency keys on retries.
  - Production SQL migrations follow expand-and-contract and use `CREATE INDEX CONCURRENTLY`.
- **Ignore / Out of scope:**
  - Ignore seed scripts under `scripts/seed/` and test fixtures under `tests/fixtures/`.
