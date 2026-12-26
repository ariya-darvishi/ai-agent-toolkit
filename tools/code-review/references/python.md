# Python Review Checklist

Load when the diff touches `.py`, `pyproject.toml`, or `requirements*.txt`.

## Mandatory Scans (Content-Changed Lines Only)
1. **Code/command/deserialization injection (P0!):** Flag `eval(`, `exec(`, `pickle.loads`/`load`, `yaml.load(` without `SafeLoader` (`yaml.safe_load`), `subprocess.*(..., shell=True)` with dynamic input, `os.system`, or `marshal.loads` on untrusted data.
2. **SQL & path traversal injection:** Flag f-strings / `%` / `.format()` / `+` building SQL queries (must pass parameterized tuple/dict args); flag user-supplied paths joined via `os.path.join` or `Path / name` without `.resolve()` prefix containment + symlink checks (note: `os.path.join("/base", "/etc/passwd")` silently discards `"/base"`!).
3. **Exception swallowing & bare `except:`:** Flag `except:` or `except Exception: pass` that hides real failures, catches `KeyboardInterrupt`/`SystemExit`, or silently skips auth/validation errors.

## Python Correctness & Subtle Traps
- **Mutable default arguments (classic P1!):** `def f(items=[], cfg={}):` shares one mutable object across every call! Must use `None` default + `items = [] if items is None else items`.
- **Late-binding closures in loops:** `[lambda: x for x in items]` binds every lambda to the final loop value of `x` (fix with default arg `lambda x=x: x` or `functools.partial`).
- **Boolean/None truthiness bugs:** `if count:` or `if value:` treats `0`, `0.0`, `""`, and `False` the same as `None`! Use explicit `if value is not None:` for optional numeric/boolean/string fields (especially token counts, prices, and offsets).
- **Resource leaks:** Open files, sockets, DB cursors, HTTP clients, and temp files MUST use `with` / `async with` context managers; use atomic write (`NamedTemporaryFile` + `os.replace`) when updating critical state files.
- **Subtle string/regex/encoding bugs:** Always specify `encoding="utf-8"` on `open()` / `read_text()` / `write_text()`; guard against ReDoS on nested quantifiers; check `re.fullmatch` vs `re.match` (which only anchors the start, not end!).

## Asyncio & Concurrency
- **Blocking the event loop (P0/P1!):** Never call `time.sleep`, `requests.*`, synchronous `sqlite3`/`psycopg2`, heavy CPU compression, or synchronous `subprocess.run` directly inside `async def` handlers — use `asyncio.sleep`, `httpx.AsyncClient`, async drivers, or `asyncio.to_thread()`.
- **Task leaks & cancellation:** Storing no reference to `asyncio.create_task()` allows tasks to be garbage-collected mid-execution and drops unhandled exceptions; never swallow `asyncio.CancelledError`.
- **Thread/process safety:** Shared module-level mutable caches/dicts under multi-threaded WSGI/FastAPI `def` endpoints need locking or per-request state.

## Performance, Data & Security (Cross-check `references/security.md`)
- **ORM / DB N+1 queries:** Accessing lazy relationships inside loops (Django/SQLAlchemy) — require `select_related`/`prefetch_related` or `selectinload`/`joinedload`; enforce pagination limits on list endpoints.
- **Memory & streaming:** Avoid `.read()` / `list(huge_query)` loading multi-MB/GB files or tables into RAM when line-by-line iteration or chunked streaming works.
- **Crypto & secrets:** Use `secrets.token_urlsafe` / `secrets.compare_digest` (never `random` or `==` for tokens/HMACs); use `Decimal` or integer minor units for money (never `float`).
- **FastAPI / Django / Flask boundaries:** Verify dependency-injected auth/RBAC on every route, Pydantic response models don't leak password hashes/internal columns, and `DEBUG=False` / safe CORS in production configs.
