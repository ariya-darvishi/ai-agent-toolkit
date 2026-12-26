# TypeScript, JavaScript, Node.js, React & Next.js Review Checklist

Load when the diff touches `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`, `next.config.*`, or `package.json`.

## Mandatory Scans (Content-Changed Lines Only)
1. **XSS & code execution:** Flag `dangerouslySetInnerHTML`, `innerHTML`, `document.write`, `eval(`, `new Function(`, unsanitized `href={userUrl}` (allows `javascript:` scheme — validate `https:`/`http:`/`mailto:`), or SSRF in server `fetch(userUrl)`.
2. **Unsound TypeScript escapes:** Flag `as any`, `as unknown as T`, `@ts-ignore` / `@ts-expect-error` without justification, or trusting unvalidated `req.json()` / `JSON.parse()` at runtime boundaries (must validate with Zod/Valibot/schema).
3. **Server/Client boundary & Server Action auth (Next.js App Router):** Verify every Next.js Server Action (`'use server'`) and Route Handler (`route.ts`) enforces **auth + RBAC + input validation** (Server Actions are public HTTP POST endpoints!), and that no server secrets/internal fields leak via props into `'use client'` components!

## React & Frontend Correctness
- **Stale closures & `useEffect` race conditions (P1!):** Async fetches inside `useEffect` without an `AbortController` or `cancelled` flag cause out-of-order responses to overwrite newer state! Verify dependency arrays are complete (never suppress `exhaustive-deps` blindly).
- **Derived state & render purity:** Avoid duplicating props/state into `useState` + `useEffect` (compute during render or `useMemo`); never mutate props/state objects/arrays directly; never trigger side effects or navigation during render.
- **List keys & cleanup:** Never use array `index` as React `key` on dynamic/reorderable/filtered lists; clean up `setInterval`, `setTimeout`, `addEventListener`, WebSockets, and `ResizeObserver` in effect return callbacks.
- **i18n & RTL:** Avoid hardcoded production UI strings when `next-intl`/i18n is used; use logical CSS (`ms-*`/`me-*`/`ps-*`/`pe-*`/`start-*`/`end-*` or `margin-inline-start`) instead of physical `ml-*`/`mr-*`/`left`/`right` when RTL (`fa`/`ar`) is supported.

## Async, Concurrency & Node.js Backend
- **Unhandled promises & error swallowing:** Flag floating promises (missing `await` or `.catch`), `Promise.all` where one failure leaves partial side effects, or empty `catch {}` blocks hiding real failures.
- **Unbounded concurrency:** Flag `Promise.all(hugeArray.map(fetch...))` without concurrency limiting (can exhaust DB pools, file descriptors, or rate limits).
- **Event-loop blocking:** Flag synchronous `fs.*Sync`, heavy regexes with catastrophic backtracking (ReDoS), or synchronous crypto/compression on Node.js request paths.
- **Prototype pollution & object lookups:** Guard dynamic property writes (`obj[userKey] = val`) against `__proto__`, `constructor`, and `prototype` (prefer `Map` or `Object.create(null)` / allowlist).
- **Equality & numbers:** Prefer `===` over `==`; watch IEEE-754 floating-point math on money (`0.1 + 0.2 !== 0.3` — use integer minor units / `BigInt`) and `Number.isNaN()` instead of global `isNaN()`.

## Security & Supply Chain (Cross-check `references/security.md`)
- **Cookies & CSRF:** Verify `HttpOnly`, `Secure`, `SameSite`, and CSRF protection on cookie-authenticated mutations.
- **Server-side pricing & redirects:** Never trust client-supplied prices/roles; validate `returnUrl`/`redirect` targets against relative-path or host allowlists (prevent Open Redirect).
- **Next.js caching & data leaks:** Check `cache: 'no-store'` / `revalidate` on user-private fetches so user A's response is never cached and served to user B!
