# Deep Security & Privacy Review Checklist (Web, API, Backend & Mobile)

Load when the diff touches auth, sessions, RBAC, APIs, SQL/DB, webhooks, billing/money, crypto, secrets, shell/process execution, file I/O, HTML/templates, manifests, WebViews, deep links, or in `deep`/`security` mode.

## Mandatory Checks (Report Clean / Confirmed / Safe / Needs Context)
1. **Secrets & Credentials:** API keys, bearer/JWT tokens, private keys, DB DSNs, signing secrets, `.env` values, hardcoded passwords, or internal private endpoints committed in source, tests, configs, or build scripts.
2. **PII & Secret Leakage in Logs/Errors/Routes:** Logging tokens, passwords, cookies, Authorization headers, full user payloads, payment details, or passing secrets/PII in URL query strings or serializable navigation/route arguments.
3. **AuthN / AuthZ / IDOR (BOLA & BFLA):** Every new/modified endpoint, Server Action, GraphQL resolver, MCP tool, or admin handler MUST enforce:
   - Authentication check (reject unauthenticated/anonymous by default — fail closed).
   - Role/permission check (BFLA: regular user cannot call admin/staff mutations).
   - Resource ownership / tenant isolation check (IDOR/BOLA: `WHERE id = $1 AND user_id = $2` or org/tenant scope — never trust client-supplied `userId`/`orgId`/`role`).
4. **Injection Surfaces:**
   - **SQL/NoSQL:** String interpolation/concatenation (`format!`, f-strings, template literals, `+`) into queries or `ORDER BY`/column names without allowlist validation. Must use parameterized queries.
   - **Command/Shell:** Passing untrusted input to `sh -c`, `exec`, `subprocess(shell=True)`, `os.system`, or unsanitized CLI arguments (argument injection via leading `-`).
   - **XSS / Template / HTML:** `dangerouslySetInnerHTML`, `innerHTML`, `v-html`, unescaped template output, `javascript:` URLs in `href`/`src`.
   - **SSRF:** Fetching user-supplied URLs without strict scheme (`https`), DNS/IP allowlist, and blocking link-local/private ranges (`127.0.0.0/8`, `169.254.169.254`, `10.0.0.0/8`, `::1`, IPv6-mapped IPv4) **after** redirect resolution.
   - **Path Traversal / Zip-Slip:** Joining user-controlled filenames/paths (`path.join`, `Path / name`) without canonicalizing (`resolve()`) and verifying prefix containment + rejecting symlinks.
   - **Unsafe Deserialization:** `pickle.loads`, `yaml.load` (without `SafeLoader`), Java `ObjectInputStream`, .NET `BinaryFormatter`/`TypeNameHandling`, PHP `unserialize`, untrusted protobuf/JSON polymorphic types.

## Financial, Business Logic & Concurrency Integrity
- **Server-authoritative math:** Prices, discounts, tax, revenue shares, entitlements, and quota checks MUST be computed strictly server-side — never accept `price`, `total`, `discount`, `isPro`, or `role` from clients.
- **Exact integer arithmetic:** Money/credits/shares must use integer minor units/micros (`i64`/`BigInt`/`Decimal`), never binary `float`/`double`. Check overflow and rounding direction.
- **Idempotency & Race Conditions (TOCTOU):** Payment, refund, credit debit, promo redemption, and payout mutations MUST use DB transactions + unique idempotency keys or atomic conditional updates (`UPDATE ... WHERE balance >= $1`) — never check-then-act outside a lock/transaction.
- **Retry, Recovery & One-Time Token Contracts:** Whenever a diff adds or documents retryable responses (`503`, `LOCK_RETRY`, "retry the same request") or recovery branches (`is_*_retry`), trace the **entire** retry path from handler entry through auth/replay checks, DB/cache writes, audit logs, and reconcilers:
  - Open and verify one-time token/JTI/nonce checks (`verify()`, `claim_jti`, `set_nx`) to confirm a retried request is not blocked by a JTI consumed before the retry branch or before a rolled-back DB lock timeout.
  - Check both pre-commit and post-commit failure windows: ensure retries neither duplicate nor silently skip required audit/ledger rows.
  - Verify `lock_timeout`, retryable error mapping, and OpenAPI/contract docs are applied consistently across all sibling write endpoints.
- **Webhook verification:** Verify HMAC/Ed25519 signatures using **constant-time comparison** over the **raw request body**, enforce timestamp replay windows, and deduplicate event IDs.

## Cryptography & Session Hygiene
- **Password hashing:** Argon2id, scrypt, or bcrypt only — NEVER MD5, SHA-1, or bare SHA-256.
- **Randomness:** Cryptographically secure RNG (`crypto.randomBytes`, `secrets`, `SecureRandom`, `OsRng`, `crypto/rand`) for tokens, nonces, OTPs, and session IDs — NEVER `Math.random`, `random.random`, or `rand::thread_rng()` if non-CSPRNG.
- **JWT / Cookies:** Reject `alg: none`, pin expected algorithm & issuer/audience, validate `exp`/`nbf`. Session cookies: `HttpOnly`, `Secure`, `SameSite=Lax|Strict`.
- **CORS / CSRF:** Never combine `Access-Control-Allow-Origin: *` (or reflected arbitrary `Origin`) with `Access-Control-Allow-Credentials: true`. Protect cookie-authenticated state-changing endpoints against CSRF.

## Mobile Security (OWASP MASVS)
- **Android:** `android:exported="true"` activities/services/receivers/providers require explicit intent validation & permission checks; never `allowBackup="true"` with unencrypted secrets; block cleartext HTTP (`usesCleartextTraffic="false"`); never disable TLS certificate/hostname verification (`TrustAll` / `ALLOW_ALL_HOSTNAME_VERIFIER`); guard `WebView` (`setJavaScriptEnabled`, `@JavascriptInterface`, `setAllowFileAccess(false)`, origin allowlist); validate Deep Links / App Links.
- **iOS:** Store secrets in Keychain with appropriate `kSecAttrAccessible` (never `UserDefaults` or unencrypted plist); keep App Transport Security (ATS) enabled; validate Universal Links and custom URL schemes; keep `PrivacyInfo.xcprivacy` accurate.
- **Client storage & screenshots:** Avoid caching sensitive tokens/PII in unencrypted SQLite/SharedPreferences/logs; clear sensitive in-memory state on logout.

## Supply Chain & Permissions
- Flag newly added unpinned/typosquatted packages, suspicious install scripts, overly broad IAM/OAuth scopes (`*`), or disabled security checks/linters (`// nolint`, `@Suppress`, `# noqa`) hiding real security issues.
