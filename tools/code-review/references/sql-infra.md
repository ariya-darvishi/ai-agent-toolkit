# SQL Migrations, Docker & CI/CD Review Checklist

Load ONLY when the diff touches `.sql`, migrations, `Dockerfile*`, `compose*.yml`, `nginx.conf`, `.github/workflows/*.yml`, `.gitlab-ci.yml`, or `.tf`.

## Zero-Downtime SQL Migrations (Postgres / MySQL / SQLite)
- **Destructive DDL (P0/P1):** Flag `DROP COLUMN`, `DROP TABLE`, `TRUNCATE`, or column renames applied in the same deploy where running app replicas still read/write them — require **expand-and-contract** (add new → dual-write/backfill → deploy readers → drop old in a later migration).
- **Table-locking DDL (P0/P1 on prod tables):**
  - Postgres `CREATE INDEX` / `DROP INDEX` without `CONCURRENTLY` locks writes on large tables!
  - `ADD COLUMN ... NOT NULL` without `DEFAULT` (or with volatile default / `ALTER COLUMN TYPE` table rewrite) causes locks or fails on existing rows.
  - Adding `CHECK`/`FOREIGN KEY` constraints on large tables without `NOT VALID` + separate `VALIDATE CONSTRAINT` acquires `ACCESS EXCLUSIVE` lock.
- **Data integrity & performance:** Verify foreign keys have matching indexes (prevents full table scans on parent deletes/joins), uniqueness/idempotency constraints exist where concurrent writes race, and `UPDATE`/`DELETE` backfill scripts have explicit `WHERE` bounds & batching.
- **Idempotency & reversibility:** Check `IF NOT EXISTS`/`IF EXISTS` where applicable, verify migration numbering/ordering doesn't collide, and flag schema changes missing application DTO/model updates.

## Docker & Container Hardening
- **Root user & privileges (P1):** Flag missing non-root `USER` in runtime stage, `privileged: true`, host network/PID sharing, or mounting `/var/run/docker.sock` unnecessarily.
- **Secrets in image layers (P0):** Flag secrets/tokens/passwords passed via `ARG`, `ENV`, or `COPY .env` (persisted forever in image history — use BuildKit `--mount=type=secret` or runtime secret injection).
- **Supply chain & hygiene:** Flag unpinned `:latest` base images in prod, `curl ... | sh` without checksum verification, missing `.dockerignore` leaking `.git`/`.env`, or exposing debug ports on `0.0.0.0`.

## CI/CD Pipelines (GitHub Actions / GitLab CI)
- **Untrusted PR execution (P0!):** Flag `on: pull_request_target` combined with `actions/checkout` of PR head (`github.event.pull_request.head.sha` / `head.ref`) — grants untrusted fork code access to repo secrets and write tokens!
- **Script injection (P0!):** Flag direct `${{ github.event.pull_request.title }}`, `body`, `head.ref`, or `comment.body` interpolated inside `run:` shell commands (must bind via `env:` and double-quote `"$VAR"`).
- **Least privilege & pinning:** Flag overly broad `permissions: write-all` (declare minimal explicit `permissions:`), unpinned third-party actions (`@main` or mutable tags on release/deploy workflows — pin full commit SHA), and leaked secrets printed to CI logs.
