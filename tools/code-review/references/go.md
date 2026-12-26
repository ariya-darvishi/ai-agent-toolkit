# Go Review Checklist

Load when the diff touches `.go` or `go.mod`.

## Mandatory Scans (Content-Changed Lines Only)
1. **Unchecked errors (`_` on error returns):** Flag ignored errors on I/O, DB, `Close()` on writable files, JSON/encoding, or auth/crypto calls.
2. **Goroutine & `context.Context` leaks:** Every spawned `go func()` MUST have a clear exit path (via `ctx.Done()` or closed channel) — flag fire-and-forget goroutines, blocked channel sends with no receiver, or missing `defer cancel()` after `context.WithTimeout`/`WithCancel`.
3. **HTTP client/server timeouts & resource leaks:** Flag default `http.Get`/`http.Post`/`&http.Client{}` (infinite timeout — P1 in prod!), unclosed `resp.Body` (`defer resp.Body.Close()` after checking `err == nil`), or `http.Server` missing `ReadHeaderTimeout`/`ReadTimeout`/`WriteTimeout`.

## Concurrency & Memory Safety
- **Data races:** Shared maps (concurrent read+write panics fatally in Go!), slices, or struct fields accessed across goroutines without `sync.Mutex`/`RWMutex`/`atomic`/channels.
- **Copying locks:** Passing `sync.Mutex`, `sync.RWMutex`, `sync.WaitGroup`, or structs embedding them **by value** (must use pointer receivers).
- **Deadlocks & `WaitGroup`:** Calling `wg.Add(1)` *inside* the goroutine instead of *before* `go func()` (race!); holding a mutex while calling external callbacks or I/O.
- **Channels:** Closing a channel from the receiver side or closing an already-closed channel (panics!).

## Go-Specific Correctness Traps
- **`defer` inside loops:** `defer f.Close()` inside a `for` loop holds every handle open until the enclosing function returns — extract loop body to a helper function or close explicitly.
- **Typed `nil` interface trap:** Returning a typed `nil` pointer (`var err *MyError = nil; return err`) as an `error` interface produces a **non-nil** interface (`err != nil` is `true`!). Always return literal `nil`.
- **Slice aliasing & capacity mutation:** Sub-slicing (`s[:n]`) shares the backing array; `append` on a sub-slice can silently overwrite elements in the parent slice unless full slice expression (`s[:n:n]`) or `slices.Clone` is used.
- **Map iteration order:** Map iteration in Go is intentionally randomized — never rely on map order for deterministic output, hashing, tests, or pagination.
- **Time & timers:** Use `time.NewTimer` + `Stop()` (not `time.After` inside long-running `select` loops, which leaks timers in Go <1.23); always handle UTC vs local timezone explicitly.

## Database, Errors & Security (Cross-check `references/security.md`)
- **`database/sql` discipline:** Always `defer rows.Close()`, check `rows.Err()` after `for rows.Next()` loop, pass `ctx` (`QueryContext`/`ExecContext`), use parameterized placeholders (`$1`/`?` — zero `fmt.Sprintf` SQL!), and `defer tx.Rollback()` safely before `tx.Commit()`.
- **Error wrapping & matching:** Use `%w` when callers need `errors.Is`/`errors.As`; never compare wrapped errors with `==` or leak internal DB/file error details in HTTP JSON responses.
- **Crypto & paths:** Use `crypto/rand` (never `math/rand`) for secrets/tokens, `subtle.ConstantTimeCompare` for HMAC/signatures, and `filepath.Clean` + containment check (`filepath.Rel` / prefix check) to prevent path traversal.
