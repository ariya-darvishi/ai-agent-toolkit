# 15 · Local Database Tables, Schema Design & Migrations (Room · SQLDelight · CoreData · SwiftData)

Load for `--focus database` (or `tech` / `release` / `full`). Audits every local database table, index, relation, encryption boundary, and migration path across Android, iOS, KMP, and Swift-Android.

## 1. Table & Schema Design Audit
- **Primary Keys & Foreign Keys (`P1`):**
  - Every table MUST have a stable, immutable Primary Key (avoid mutable user emails/phone numbers as PKs).
  - Declare explicit `ForeignKey` / `REFERENCES` constraints with intentional `ON DELETE` policy (`CASCADE`, `SET NULL`, or `RESTRICT`) and enable `PRAGMA foreign_keys = ON` so orphan records never accumulate.
- **Indexing Discipline (`P1`/`P2`):**
  - **Every Foreign Key column** and every frequent `WHERE`, `JOIN`, or `ORDER BY` column MUST have an index (`@Index`, `CREATE INDEX`) — missing FK indices trigger full table scans and slow cascades.
  - Avoid over-indexing high-churn write-only log/analytics tables.
- **Safe Column Data Types (`P0`/`P1`):**
  - **Money / currency (`P1`):** NEVER use `REAL` / `FLOAT` / `DOUBLE` for prices, balances, or fees — use integer minor units (`INTEGER`/`BIGINT`/`Long`) or fixed-scale string/decimal!
  - **Timestamps:** Store canonical UTC epoch integers or ISO-8601 UTC strings (never ambiguous local date strings without timezone).
  - **Large media (`P2`):** Never store multi-MB images/PDFs/videos as `BLOB` / `ByteArray` / `Data` directly in SQLite tables — store file paths on disk and clean up files on row deletion.
- **Offline-First Sync & Disk Hygiene:**
  - Synced tables should track `updated_at`, `synced_at`, `sync_status`/`dirty`, and conflict resolution strategy (server timestamp / version vector).
  - Cache tables MUST have a TTL / eviction policy so local DB size cannot grow unboundedly.
- **Security & Privacy (`P0` for sensitive/fintech apps):**
  - Encrypt sensitive databases (SQLCipher / CoreData `NSFileProtectionComplete` / SwiftData encrypted store) and wipe all user tables completely on Logout.

## 2. Migration Safety & Zero-Data-Loss Rules
- **No Destructive Fallbacks in Production (`P0`):**
  - NEVER ship `fallbackToDestructiveMigration()`, `fallbackToDestructiveMigrationOnDowngrade()`, or code that deletes the `.sqlite` file on schema mismatch in production builds!
- **SQLite `ALTER TABLE` Traps (`P0`/`P1`):**
  - `ALTER TABLE ... ADD COLUMN ... NOT NULL` **without `DEFAULT`** crashes upgrade on every existing device (`P0`)!
  - Renaming or dropping columns on older SQLite versions (Android `minSdk < 30`) MUST use the atomic 4-step table-rebuild pattern (`CREATE TABLE new` → `INSERT INTO new SELECT ...` → `DROP TABLE old` → `ALTER TABLE new RENAME TO old` + recreate all indices & triggers inside ONE transaction).
  - Never mutate an already-shipped migration (`*.sqm`, `Migration(1, 2)`, or shipped `VersionedSchema`) in place — always append a new schema version.
- **Platform-Specific Mandatory Checks:**
  - **Android Room:** Require `exportSchema = true`, committed JSON schemas (`schemas/<db>/<version>.json`), zero `allowMainThreadQueries()` in production (`P0`), `@Transaction` on multi-table queries/writes, and `MigrationTestHelper` tests covering `v1→v2`, `v(N-1)→vN`, and `v1→vN`.
  - **KMP SQLDelight:** Require sequential `*.sqm` files (`1.sqm`, `2.sqm`, ...), `verifyMigrations = true` in Gradle, and `deriveSchemaFromMigrations` consistency across Android & iOS SQLite drivers (`AndroidSqliteDriver` / `NativeSqliteDriver`).
  - **iOS CoreData / SwiftData / GRDB:** Require versioned `.xcdatamodeld` or SwiftData `VersionedSchema` + `SchemaMigrationPlan` (`MigrationStage.lightweight` / `.custom`), explicit background `ModelActor` / `newBackgroundContext()` for heavy migrations (avoiding iOS Watchdog launch kills!), and `WAL` journal mode.
- **Concurrency & Transactions:** Enable `WAL` (Write-Ahead Logging) mode for concurrent reads during writes, batch bulk inserts inside a single transaction (100x faster, zero UI jank), and test upgrade from the **oldest live store version** to the current build!
- **KMP Room Lockstep Parity (`P0`/`P1`):** When sharing Room across Android and iOS (`AndroidDatabase` + `IosDatabase`), BOTH platform builders MUST register the exact same `MIGRATION_X_Y` chain and shared SQL statements (`commonMain`), apply the same `onOpen` PRAGMAs (`busy_timeout`, `synchronous = NORMAL`, `auto_vacuum = INCREMENTAL`), and preserve iOS Application Support relocation + `NSURLIsExcludedFromBackupKey`.
- **Pre-Store `v1` Launch Reset Guard (`P0`):** Collapsing an internal development migration chain back to `version = 1` is **strictly forbidden** once ANY Play Store, Internal Testing, or TestFlight binary has created the database on external devices. When performed strictly pre-launch:
  - Audit every historical migration and move **all non-`@Entity` SQLite objects** (FTS5 virtual tables, `AFTER INSERT/UPDATE/DELETE` sync triggers, partial `CREATE UNIQUE INDEX ... WHERE ...`, and seed rows) into a shared `onCreate()` callback executed on BOTH Android & iOS.
  - Export a fresh canonical `1.json` schema snapshot and run a fresh-install `v1` test proving `PRAGMA foreign_key_check`, FTS5 `MATCH` queries + trigger sync, partial unique constraints, and `onOpen` PRAGMAs all succeed on a brand-new database.
