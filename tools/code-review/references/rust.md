# Rust Review Checklist

Load when the diff touches `.rs`, `Cargo.toml`, or SQL migrations coupled to a Rust backend.

## Mandatory Scans (Content-Changed Lines Only)
1. **Production panics (`.unwrap()`, `.expect()`, `panic!`, `todo!`, `unimplemented!`, unchecked `slice[i]`):** Flag any reachable panic path in non-test production code (P0/P1 in HTTP handlers, parsers, or deserializers). Prefer `?`, `.get()`, `ok_or_else`, or explicit error types.
2. **`unsafe` blocks & soundness invariants:** Every `unsafe` block MUST have a concrete `// SAFETY:` comment proving aliasing, lifetime, alignment, validity, and thread-safety invariants. Reject undocumented or unsound `unsafe` (P0).
3. **Async runtime starvation & lock hazards:** Flag `std::sync::Mutex`/`RwLock` guards held across `.await` points (deadlock/non-`Send`), blocking calls (`std::fs`, `std::thread::sleep`, synchronous DNS/crypto/heavy CPU) directly on Tokio async worker threads (must use `tokio::task::spawn_blocking` or async equivalents).

## Ownership, Concurrency & Async Correctness
- **Cancellation safety (`tokio::select!`):** In `select!` loops, dropping an incomplete future can lose buffered data or leave partial state! Verify branches are cancellation-safe (e.g., avoid partially-read streams or half-applied mutations inside `select!`).
- **Task leaks & error swallowing:** Flag `tokio::spawn` whose `JoinHandle` is dropped without structured logging/supervision (silent panics and lost errors) or unbounded `tokio::spawn` inside request loops (OOM/DoS — enforce `Semaphore` or `buffer_unordered(limit)`).
- **Reference cycles & drops:** Watch `Arc<Mutex<...>>` cycles (use `Weak` to break cycles) and large stack frames inside `async fn` (box large futures/variants if needed).
- **Lock ordering:** Holding two locks simultaneously without strict global order risks deadlocks; minimize lock critical sections and never do I/O while holding a lock.

## Numerics, Money & Parsing
- **Integer overflow & casts (P0/P1 in financial/quota code!):** In `--release`, integer overflow wraps silently! For money micros, revenue shares, timestamps, and counters, use `checked_add`/`checked_sub`/`checked_mul`/`saturating_*` and `i128` intermediates before division to prevent overflow (`(net as i128 * bps as i128) / 10_000`).
- **Lossy `as` casts:** Flag `usize as i64`, `i64 as u64`, `i64 as i32`, or `f64 as i64` on untrusted/external inputs — prefer `TryFrom`/`try_into()`.
- **String slicing:** Byte-index slicing (`&s[..n]`) panics on multi-byte UTF-8 characters (like Persian/Arabic/emoji)! Use `.chars().take(n)` or `.is_char_boundary()`.

## Database (SQLx / Diesel) & API Architecture
- **Transactions & atomicity:** Multi-statement writes (e.g., insert purchase + update balance + record ledger) MUST share a single `Transaction<'_, Postgres>` (`tx.commit().await?`), with `FOR UPDATE` or atomic `WHERE` guards for concurrent mutations.
- **SQL injection & dynamic queries:** Never interpolate user input with `format!` into `sqlx::query(&sql)`. Use `$1`/`$2` bind parameters and strict allowlists for dynamic `ORDER BY`/column names.
- **Hexagonal / clean boundaries:** Keep domain logic pure (zero `sqlx::PgPool`, `axum::http`, or env-var reads inside `domain` crates); enforce `#[serde(rename_all = "camelCase")]` consistency across API DTOs.
- **Error leakage:** Internal `sqlx::Error` / IO / stack details must be logged server-side and mapped to safe generic HTTP error responses — never returned raw to clients.
- **Zero-copy / perf:** Avoid unnecessary `.clone()` in hot loops, N+1 queries inside `for` loops (batch with `ANY($1)` / `UNNEST`), and unbounded `SELECT` without `LIMIT`/cursor pagination.
