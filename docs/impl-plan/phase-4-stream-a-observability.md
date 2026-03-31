# Phase 4 Stream A — Observability & Health

> **Phase**: 4 (Production Readiness)
> **Stream**: A — observability hardening, error-envelope consistency, and frontend crash resilience
> **Model used for planning**: GPT-5.4
> **Source of truth**: `docs/development-plan.md` §5 (Phase 4), `docs/impl-plan/phase-4-overview.md`

---

## 1. Stream Summary

This stream hardens the parts of ArchLens that operators use first when something goes wrong:

- backend error handling must always return the same envelope shape with a `request_id`
- worker logs must contain enough scan/repo context to debug failures from container logs alone
- frontend runtime crashes must fail closed with a user-visible fallback instead of a blank screen
- frontend environment configuration must be validated at startup so bad `VITE_*` values fail fast

This is production-readiness work only. It does **not** add new product features, endpoints, or UI flows.

---

## 2. Deliverables

1. `apps/api/src/archlens/main.py` — global exception handler that emits the standard error envelope and preserves `X-Request-ID`
2. `apps/api/src/archlens/api/routes/graph.py` — graph-route error responses include `request_id` and stop mixing raw FastAPI 404 details with stream-standard envelopes
3. `apps/api/src/archlens/api/routes/scans.py` — scan routes use one error-envelope helper instead of mixed `HTTPException.detail` shapes
4. `apps/api/src/archlens/services/worker.py` — repo and scan logs include `duration_ms`, `project_key`, `repo_id`, and `stage`
5. `apps/api/src/archlens/core/logging.py` — logging context supports `scan_id` binding when route or worker code needs it
6. `apps/web/src/components/errors/ErrorBoundary.tsx` — React error boundary with a small fallback UI and structured console logging
7. `apps/web/src/lib/env.ts` — central Vite environment parsing/validation
8. `apps/web/src/app/router.tsx` or `apps/web/src/app/App.tsx` — wrap the routed app with `ErrorBoundary`

---

## 3. Implementation Details

### 3.1 `apps/api/src/archlens/main.py`

**Current state**

- Request correlation already exists in the middleware at lines 64-73 via `request_id_context`.
- There is currently **no** app-level exception handler, so uncaught exceptions fall through to FastAPI's default 500 response.

**Code patterns to follow**

- Reuse `request_id_context` from `archlens.core.logging`, exactly like `bitbucket.py` and `settings.py`.
- Return `fastapi.responses.JSONResponse` with the canonical shape:

```json
{
  "error": {
    "code": "INTERNAL_SERVER_ERROR",
    "message": "An unexpected error occurred.",
    "details": {},
    "request_id": "..."
  }
}
```

**What to add / modify**

- Add a small private helper such as `_error_envelope(*, code, message, details=None, request_id=None)` near `create_app()`.
- Register a global `@app.exception_handler(Exception)` inside `create_app()` after middleware setup and before `include_router(...)`.
- Inside the handler:
  - call `get_logger(__name__)` or a module-level logger
  - log `logger.exception("unhandled_api_exception", path=str(request.url.path), method=request.method)`
  - pull `request_id` from `request_id_context.get()`
  - return `JSONResponse(status_code=500, content=...)`
- Do **not** override `HTTPException` handling globally for this stream unless needed; the route-local work in `graph.py` and `scans.py` is enough to standardize those known inconsistent cases.
- Ensure the response body includes `details: {}` rather than omitting `details`, to match the existing Bitbucket/Settings pattern.

**Testing approach**

- Add/update an API test that forces an unhandled exception from a temporary monkeypatch and asserts:
  - status code `500`
  - response JSON contains `error.code == "INTERNAL_SERVER_ERROR"`
  - `error.request_id` exists
  - response header `X-Request-ID` is still present
- Run `pnpm api:test` after targeted validation.

---

### 3.2 `apps/api/src/archlens/api/routes/graph.py`

**Current state**

- `_error_response()` lives at lines 52-63 and currently omits `request_id`.
- `get_node()` and `get_edge()` still raise raw `HTTPException(... detail=f"... not found")` at lines 112 and 198 if the service returns `None`.
- Existing route-local error handling already uses `GraphServiceError`, `NodeNotFoundError`, and `EdgeNotFoundError`.

**Code patterns to follow**

- Mirror the `_error_response()` implementation already used in:
  - `apps/api/src/archlens/api/routes/bitbucket.py` lines 28-45
  - `apps/api/src/archlens/api/routes/settings.py` lines 37-54

**What to add / modify**

- Import `request_id_context` from `archlens.core.logging`.
- Extend `_error_response(exc: GraphServiceError)` so its JSON content includes:
  - `code`
  - `message`
  - `details`
  - `request_id`
- Replace the fallback `HTTPException` branches in:
  - `get_node()`
  - `get_edge()`
  with route-local `JSONResponse` envelopes so graph endpoints never emit a plain FastAPI `"detail"` string.
- Keep `_STATUS_MAP` as the single place mapping graph service codes to status codes.
- If `detail is None` remains possible from the service layer, synthesize a small route-level error object:
  - code: `NODE_NOT_FOUND` / `EDGE_NOT_FOUND`
  - message: `"Node '<id>' not found"` / `"Edge '<id>' not found"`
  - details: `{}`

**Testing approach**

- Add/extend API tests for `GET /api/v1/nodes/{node_id}` and `GET /api/v1/edges/{edge_id}` that assert 404 bodies now match the envelope and include `request_id`.
- Add one negative-path test for a `GraphServiceError` branch to verify `request_id` is present there too.

---

### 3.3 `apps/api/src/archlens/api/routes/scans.py`

**Current state**

- This file is the most inconsistent error producer in the API.
- Problem spots include:
  - `create_scan()` lines 190-202 — nested `detail={"error": ...}` via `HTTPException`
  - `list_scans()` lines 219-223 — bare `detail={"code": ..., "message": ...}`
  - `get_scan()` line 241 — incomplete `SCAN_NOT_FOUND` envelope with no `message`, `details`, or `request_id`
  - `list_scan_repos()` lines 260-266 — same inconsistency
  - `retry_scan()` lines 286-297 — multiple envelope variants
  - `scan_events()` line 311 — same incomplete 404 shape

**Code patterns to follow**

- Use the same `_error_response(...)` helper pattern already proven in `bitbucket.py` / `settings.py`.
- Prefer returning `JSONResponse` directly from route functions instead of raising `HTTPException(detail=...)` when the response format must be exact.

**What to add / modify**

- Add a local helper such as:

```python
def _error_response(*, status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    ...
```

- Import `request_id_context` and include it in the envelope.
- Standardize every route to the required format:

```json
{
  "error": {
    "code": "...",
    "message": "...",
    "details": {},
    "request_id": "..."
  }
}
```

- Replace all `HTTPException` branches in this file with `return _error_response(...)` for the known business-error cases.
- Normalize status/code/message pairs at minimum for:
  - `CONNECTOR_NOT_CONFIGURED` → 503
  - `SCAN_CREATE_FAILED` → 422
  - `INVALID_FILTER` → 400
  - `SCAN_NOT_FOUND` → 404
  - `SCAN_CONFLICT` → 409
  - `NO_FAILED_REPOS` → 422
- Keep SSE success behavior unchanged; only the 404 path for `/scans/{scan_id}/events` needs envelope cleanup.
- While touching the file, add one shared tiny helper for `INVALID_FILTER` so scan-status and repo-status validation do not drift again.

**Testing approach**

- Add API tests covering each major error branch:
  - invalid `status` on `GET /scans`
  - unknown `scan_id` on `GET /scans/{scan_id}`
  - unknown `scan_id` on `GET /scans/{scan_id}/repos`
  - conflict / no-failed-repos on `POST /scans/{scan_id}/retry`
- Assert status code, `error.code`, `error.message`, and `error.request_id`.
- Run targeted backend tests first, then `pnpm api:test`.

---

### 3.4 `apps/api/src/archlens/services/worker.py`

**Current state**

- Repo processing logs exist, but they are not rich enough for production triage.
- Notable gaps in the current implementation:
  - `repo_cloned` at line 283 logs `scan_id` and `repo_slug` only
  - `repo_scanned` at line 334 logs `scan_id` and `repo_slug` only
  - `repo_processing_failed` at line 338 logs no `project_key`, `repo_id`, `stage`, or `duration_ms`
  - `scan_finalized` at line 407 logs no derived duration or completion metrics
- DB timestamps (`started_at`, `completed_at`) already exist, so this stream should compute metrics from existing data instead of adding schema.

**Code patterns to follow**

- Keep using `structlog` key/value logging through `logger.info(...)`, `logger.warning(...)`, `logger.exception(...)`.
- Prefer additive fields; do not change worker control flow unless needed to compute duration.

**What to add / modify**

- Capture a repo-level wall-clock start (`repo_started_at = datetime.now(UTC)`) near line 268.
- Track the active stage explicitly with a local variable such as `stage = "cloning"` then `stage = "scanning"`.
- Update all repo lifecycle log events to include, where applicable:
  - `scan_id`
  - `project_key`
  - `repo_id`
  - `repo_slug`
  - `stage`
  - `duration_ms` (for completion/failure logs)
- Recommended event shape:
  - `repo_clone_started`
  - `repo_cloned`
  - `repo_scan_started`
  - `repo_scanned`
  - `repo_processing_failed`
- When logging analysis warnings, include `project_key`, `repo_id`, and `stage="scanning"`.
- In `_finalize_scan(...)` (lines 369-407), compute scan duration from the persisted `ScanJob.started_at` if available, otherwise fall back to `scan.updated_at - scan.created_at`.
- Extend `scan_finalized` log fields to include:
  - `status`
  - `total_repos`
  - `scanned`
  - `failed`
  - `duration_ms`
- Do **not** add a new metrics endpoint in this stream; structured logs are the MVP metrics surface.

**Testing approach**

- Add unit tests around helperized duration calculation if extracted.
- Add worker-focused tests with log capture asserting `repo_processing_failed` and `scan_finalized` emit the new keys.
- Manual verification path:
  - trigger a small scan
  - inspect JSON logs from API/worker containers
  - confirm fields are present on success and failure paths

---

### 3.5 `apps/api/src/archlens/core/logging.py`

**Current state**

- `request_id_context` already exists at line 16 and is injected by the processor `add_request_id(...)`.
- There is no equivalent ContextVar for `scan_id`.

**Code patterns to follow**

- Stay within the current `structlog.configure(...)` processor chain.
- Follow the same lightweight ContextVar pattern already used for `request_id_context`.

**What to add / modify**

- Add `scan_id_context: ContextVar[str | None] = ContextVar("scan_id", default=None)` only if route/worker code will actually set/reset it.
- Add a processor such as `add_scan_id(...)` immediately after `add_request_id` in `configure_logging(...)`.
- Keep this additive: if no scan context is set, logs should remain unchanged.
- Use this only for cross-cutting correlation. Do **not** replace explicit `scan_id=...` fields in worker logs; explicit fields are still easier to grep and test.
- In the implementation plan for route work, prefer local set/reset around scan-specific request handlers only if it provides real value; otherwise leave `scan_id_context` unused until a second consumer exists.

**Testing approach**

- Add a focused unit test that binds `scan_id_context`, emits one log event through the configured processor chain, and verifies the rendered payload contains `scan_id`.
- Also verify logs without context do not grow a `scan_id: null` field.

---

### 3.6 `apps/web/src/components/errors/ErrorBoundary.tsx`

**Current state**

- There is no React error boundary anywhere in the app tree.
- A thrown render error would currently unmount the whole React tree.

**Code patterns to follow**

- Use a class component error boundary; React still requires class lifecycle methods for `componentDidCatch`.
- Keep the fallback UI consistent with the app's existing minimal/shadcn styling rather than inventing a new design system surface.

**What to add / modify**

- Create `ErrorBoundary.tsx` under `apps/web/src/components/errors/`.
- Export a component that:
  - accepts `children: React.ReactNode`
  - stores `hasError` / `error` in state
  - implements `static getDerivedStateFromError`
  - implements `componentDidCatch(error, errorInfo)`
- Fallback UI should be deliberately simple:
  - short message: “Something went wrong.”
  - show the current time or a request/support hint, not a full stack trace
  - include a “Reload page” button using `window.location.reload()`
- In `componentDidCatch`, log through `console.error` with a stable label such as `"archlens_ui_error_boundary"` and include:
  - `message`
  - `stack`
  - `componentStack`
- Do not wire Sonner toasts here; a toast is not sufficient when the render tree already crashed.

**Testing approach**

- Add a small Vitest/Testing Library test with a throw-on-render child component.
- Assert the fallback UI renders and the original child does not.
- Spy on `console.error` to verify the boundary logs once.

---

### 3.7 `apps/web/src/lib/env.ts`

**Current state**

- API base URL is duplicated in several places:
  - `apps/web/src/lib/api-client.ts` line 8
  - `apps/web/src/lib/api.ts` lines 20-22
  - `apps/web/src/lib/sse.ts` lines 21-24
  - `apps/web/src/features/graph/export.ts` lines 8-10
- There is no central validation for `import.meta.env.VITE_*`.
- `zod` is already available in `apps/web/package.json`.

**Code patterns to follow**

- Reuse the same `zod` style already used by `components/settings/BitbucketConfigForm.tsx`.
- Keep the module tiny and synchronous so import-time failure is obvious during startup and tests.

**What to add / modify**

- Create `env.ts` exporting parsed, typed values such as:
  - `apiBaseUrl`
  - optionally a frozen `env` object for future `VITE_*` expansion
- Use a Zod schema that:
  - accepts `VITE_API_BASE_URL` as optional
  - falls back to `window.location.origin` when absent
  - validates that the final value is a valid absolute URL
- Provide one normalization helper so callers always receive a string without trailing slash drift if that matters to existing URL construction.
- Update existing consumers (`api-client.ts`, `api.ts`, `sse.ts`, `features/graph/export.ts`) to import from `@/lib/env` instead of reading `import.meta.env` directly.
- Keep behavior compatible with current local dev defaults: absence of `VITE_API_BASE_URL` should still work.

**Testing approach**

- Add a unit test for:
  - explicit valid `VITE_API_BASE_URL`
  - missing env falls back to `window.location.origin`
  - invalid URL throws during module init / parser call
- Run `pnpm web:test` after targeted tests.

---

### 3.8 `apps/web/src/app/router.tsx` or `apps/web/src/app/App.tsx`

**Current state**

- `App.tsx` is intentionally thin (lines 1-8).
- `providers.tsx` currently renders `RouterProvider` directly at lines 24-30.
- `router.tsx` owns the route tree definition, not provider composition.

**Code patterns to follow**

- Prefer wrapping at the highest stable UI boundary, not inside individual pages.
- Keep `router.tsx` focused on route objects unless a route-level `errorElement` strategy is explicitly chosen.

**What to add / modify**

- Recommended approach: wrap `<Providers />` in `apps/web/src/app/App.tsx` with `<ErrorBoundary>`.
  - This keeps routing and provider composition unchanged.
  - It catches crashes from route elements, provider children, and most render-time failures below `App`.
- Alternative acceptable approach: wrap `RouterProvider` in `providers.tsx`; this is slightly less clean because the stream brief only called out `router.tsx` or `App.tsx`.
- Do **not** replace React Router route definitions with `errorElement` for this stream; that is a bigger surface-area change and does not help with non-route subtree crashes.

**Testing approach**

- Add/update a smoke test that renders `<App />` with a crashing descendant and asserts the boundary fallback appears.
- Verify normal routing still works by running the existing frontend suite afterward.

---

## 4. File Inventory

| File | Action | Risk | Why |
|---|---|---:|---|
| `apps/api/src/archlens/main.py` | Modify | 🟡 | Global handler affects every uncaught API exception |
| `apps/api/src/archlens/api/routes/graph.py` | Modify | 🟡 | Changes 404/error payload contract for graph consumers |
| `apps/api/src/archlens/api/routes/scans.py` | Modify | 🟡 | Many business-error branches; easiest place to accidentally regress response shape |
| `apps/api/src/archlens/services/worker.py` | Modify | 🟢 | Additive logging/metrics work; no intended behavior change |
| `apps/api/src/archlens/core/logging.py` | Modify | 🟢 | Additive processor/context support if kept optional |
| `apps/web/src/components/errors/ErrorBoundary.tsx` | Create | 🟢 | New isolated component |
| `apps/web/src/lib/env.ts` | Create | 🟢 | New shared config helper; additive if fallback behavior stays identical |
| `apps/web/src/app/App.tsx` **or** `apps/web/src/app/router.tsx` | Modify | 🟡 | Top-level app composition change; bad wrap point could affect render flow |

---

## 5. Testing Requirements

### Existing tests already in the repo

- **Backend**
  - `apps/api/tests/api/test_contract.py` — contract/openapi guardrails already exist
  - `apps/api/tests/api/test_graph_api.py` — graph endpoint coverage exists, but mainly for query params and response shape
  - `apps/api/tests/api/test_openapi_schema.py` — schema regression checks
- **Frontend**
  - `apps/web/src/test/smoke.test.tsx`
  - `apps/web/src/test/graph.test.tsx`
  - `apps/web/src/test/scans.test.tsx`
  - `apps/web/src/test/settings.test.tsx`
  - `apps/web/src/test/panels.test.tsx`

### Tests this stream should add or update

- **Backend**
  1. API test for global 500 handler in `main.py`
  2. Graph route negative-path tests asserting `request_id` in all envelopes
  3. Scans route negative-path tests asserting consistent envelope across create/get/list-repos/retry/events
  4. Logging unit test for optional `scan_id_context`
  5. Worker log-capture tests for `duration_ms`, `project_key`, `repo_id`, and `stage`
- **Frontend**
  1. `ErrorBoundary` component test with a throwing child
  2. `env.ts` unit tests for valid/missing/invalid configuration
  3. One top-level app smoke test confirming the error boundary wrapper does not break routing

### Commands to run

- `pnpm api:test`
- `pnpm web:test`
- If code style is touched during implementation: `pnpm api:lint` and `pnpm web:lint`

---

## 6. Verification Checklist

- [ ] `main.py` returns a 500 JSON envelope with `error.request_id` for an unhandled exception
- [ ] `X-Request-ID` response header still matches the envelope `request_id`
- [ ] `graph.py` never emits plain FastAPI `"detail"` strings for its known not-found/service-error paths
- [ ] `scans.py` uses one envelope shape for all handled error branches
- [ ] Every standardized error payload contains `code`, `message`, `details`, and `request_id`
- [ ] Worker success logs include `scan_id`, `project_key`, `repo_id`, `repo_slug`, `stage`, and `duration_ms`
- [ ] Worker failure logs include the same fields plus the sanitized error path
- [ ] `scan_finalized` log includes final status counts and `duration_ms`
- [ ] `core/logging.py` does not emit `scan_id: null` when no scan context is bound
- [ ] `ErrorBoundary` renders a fallback instead of crashing the entire UI
- [ ] `env.ts` becomes the single source of truth for API base URL resolution
- [ ] `api-client.ts`, `api.ts`, `sse.ts`, and `features/graph/export.ts` no longer read `import.meta.env.VITE_API_BASE_URL` directly
- [ ] `pnpm api:test` passes
- [ ] `pnpm web:test` passes

---

## 7. Gotchas & Warnings

- **Do not double-wrap error envelopes.** In `scans.py`, several branches currently raise `HTTPException(detail={"error": ...})`; if a future global `HTTPException` handler is added, nested envelopes become easy to create.
- **Do not lose the request header contract.** The `X-Request-ID` header added in `main.py` lines 64-73 must stay aligned with the body `request_id`.
- **Keep `details` stable.** Use `{}` for “no details” instead of `null` or omission; this keeps frontend/API client parsing predictable.
- **Avoid route-by-route drift.** `graph.py` and `scans.py` should both follow the same helper signature used by `bitbucket.py` and `settings.py`.
- **Do not treat log enrichment as metrics infrastructure.** This stream should log derived durations, not add Prometheus/OpenTelemetry or new endpoints.
- **Be careful with ContextVar lifetime.** If `scan_id_context` is introduced, every manual `set(...)` must be paired with `reset(token)` to avoid leaking context across requests/tasks.
- **Do not break local frontend startup.** `env.ts` must preserve the current fallback to `window.location.origin` when `VITE_API_BASE_URL` is missing.
- **React error boundaries do not catch everything.** They handle render/lifecycle errors below them, not async event-handler errors; existing toast/query error handling still matters.
- **Do not over-design the fallback UI.** This is an internal MVP; a small retry/reload panel is enough.
