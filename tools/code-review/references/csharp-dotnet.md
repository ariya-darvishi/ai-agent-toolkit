# C# & .NET Review Checklist (ASP.NET Core, EF Core, Blazor/Razor, Desktop)

Load when the diff touches `.cs`, `.csx`, `.razor`, `.cshtml`, `.csproj`, `.props`, `.targets`, `.sln`, `.slnx`, or `appsettings*.json`.

## Mandatory Scans (Content-Changed Lines Only)
1. **Async & concurrency hazards (`async void`, `.Result`, `.Wait()`, `.GetAwaiter().GetResult()`):**
   - Flag `async void` outside top-level UI event handlers — unobserved exceptions cannot be awaited and crash the process (`P0`/`P1`).
   - Flag blocking sync-over-async (`.Result`, `.Wait()`, `.GetAwaiter().GetResult()`, `Task.WaitAll`/`WaitAny`) — causes thread-pool starvation and `SynchronizationContext` deadlocks (`P1`/`P0` under load).
   - Verify `CancellationToken` is accepted and propagated through async controller/service/DB/HTTP calls; flag fire-and-forget `Task.Run` or unawaited `Task` calls lacking error handling/supervision.
2. **Injection, deserialization & ASP.NET Core security (Cross-check `references/security.md`):**
   - **SQL injection:** Flag interpolated/concatenated SQL in `FromSqlRaw($"...")`, `ExecuteSqlRaw($"...")`, `SqlQueryRaw`, or `SqlCommand` (`P0`). Require `FromSql` / `FromSqlInterpolated` or parameterized `@p` / `{0}` placeholders.
   - **Unsafe deserialization & XML/XSS:** Reject `BinaryFormatter`, `SoapFormatter`, `NetDataContractSerializer`, `LosFormatter`, `ObjectStateFormatter`, Newtonsoft `TypeNameHandling` != `None`, `DtdProcessing.Parse` (XXE), unsanitized `Process.Start`, and unencoded Razor `@Html.Raw(...)` (`P0`).
   - **TLS & AuthN/AuthZ:** Reject `ServerCertificateCustomValidationCallback => true` / `DangerousAcceptAnyServerCertificateValidator` (`P0`). Verify new/modified endpoints & Minimal APIs enforce `[Authorize]` / `.RequireAuthorization()`, policy/role checks, resource ownership (IDOR/BOLA), `[ValidateAntiForgeryToken]` on cookie-auth mutations, and strict DTOs (never bind EF entities directly — mass assignment/over-posting!). Audit every newly added `[AllowAnonymous]`.
3. **Resource, DI lifetime & socket leaks:**
   - **Socket exhaustion:** Flag `new HttpClient()` instantiated per request/method — require `IHttpClientFactory` or a long-lived `SocketsHttpHandler` with `PooledConnectionLifetime` (`P1`).
   - **Captive dependencies (P0/P1):** Never inject a **Scoped** service (especially `DbContext`) into a **Singleton** or pass a request-scoped `DbContext` into background `Task.Run` (use `IServiceScopeFactory.CreateAsyncScope()`).
   - **Disposal:** Ensure `IDisposable`/`IAsyncDisposable` handles (`DbConnection`, `HttpResponseMessage`, `Stream`, `CancellationTokenSource`, `SemaphoreSlim`, `IServiceScope`) use `using` / `await using`.

## EF Core, Data Access & Financial Math
- **Client-side evaluation & N+1:** Flag `.ToList()` / `.AsEnumerable()` before `.Where()` / `.Skip()` / `.Take()`, lazy loading or `FindAsync` inside loops (batch with `.Where(x => ids.Contains(x.Id))`), and unbounded list queries missing pagination/`.Take()`.
- **Tracking & thread safety:** Prefer `.AsNoTracking()` on read-only queries. Never execute concurrent queries (`Task.WhenAll`) against the same `DbContext` instance (not thread-safe — throws `InvalidOperationException`).
- **Transactions & exact money math:** Wrap multi-step state/ledger writes in an explicit transaction (`BeginTransactionAsync` or a single atomic `SaveChangesAsync`) with optimistic concurrency (`[Timestamp]` / `IsConcurrencyToken()`) or conditional SQL updates. Always use `decimal` (never `float`/`double`) for money/currency and watch arithmetic overflow.

## Correctness, Nullability, Exceptions & Config Hygiene
- **Null-forgiving (`!`) & casts:** Question `!` suppressions and `default!` on external DTOs/DB lookups; prefer pattern matching (`is` / `as`) over blind `(T)obj` casts.
- **Exception handling:** Flag empty `catch (Exception) {}`, swallowing `OperationCanceledException`, `throw ex;` (destroys original stack trace — must be bare `throw;`), and leaking `ex.ToString()` or enabling `UseDeveloperExceptionPage()` in production.
- **LINQ, time & crypto:** Avoid multiple enumeration of `IEnumerable<T>` parameters (materialize once or accept `IReadOnlyCollection<T>`); use `DateTimeOffset.UtcNow` / `TimeProvider` (not `DateTime.Now`) for business timestamps; use `RandomNumberGenerator` (never `new Random()` / `Random.Shared`) for security tokens/OTPs.
- **Configuration & NuGet:** Never commit real passwords, JWT keys, or production connection strings in `appsettings*.json` (use User Secrets, env vars, or a secret manager); inspect new `.csproj` / `Directory.Packages.props` dependencies for unpinned or untrusted packages.
