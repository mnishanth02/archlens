# Phase 3 — Errata (Cross-Model Review)

> **Date**: 2026-03-30
> **Reviewers**: GPT-5.4, Claude Sonnet 4.6, Claude Opus 4.6
> **Documents reviewed**: phase-3-overview.md, phase-3-stream-a-openapi-codegen.md, phase-3-stream-b-frontend-migration.md, phase-3-stream-c-ci-contracts.md, phase-3-stream-d-performance-validation.md
> **Status**: All issues resolved — fixes must be applied during implementation

---

## Issue Summary

| Total | 🔴 Critical | 🟡 Important | 🟢 Minor |
|-------|-------------|--------------|----------|
| 35    | 8           | 15           | 12       |

---

## 🔴 Critical Issues

### E1: All parameterised paths in Stream B use `{id}` instead of the actual FastAPI parameter names

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C2) ✅ Sonnet 4.6 (C1) ✅ Opus 4.6 (C3) — **unanimous**
- **Documents affected**: stream-b §6.3, §6.4, §6.5, §6.6
- **Problem**: Stream B writes every parameterised call as `/api/v1/scans/{id}`, `/api/v1/nodes/{id}`, `/api/v1/edges/{id}` with `params: { path: { id } }`. The actual FastAPI routes use `{scan_id}`, `{node_id}`, and `{edge_id}` respectively. The generated `paths` type will be keyed by the real OpenAPI path literal (e.g. `"/api/v1/scans/{scan_id}"`), so every single parameterised call in Stream B will fail TypeScript compilation. This is a systematic error affecting ~10 call sites.
- **Resolution**: Replace every path template and `path` object key in Stream B §6.3–§6.6 with the correct FastAPI names. Sonnet 4.6 provided the most complete fix covering all affected call sites:
  ```typescript
  // §6.3 scans
  client.GET("/api/v1/scans/{scan_id}", { params: { path: { scan_id: id } } })
  client.POST("/api/v1/scans/{scan_id}/retry", { params: { path: { scan_id: scanId } } })
  client.GET("/api/v1/scans/{scan_id}/repos", { params: { path: { scan_id: scanId }, query: params } })
  // §6.4 nodes
  client.GET("/api/v1/nodes/{node_id}", { params: { path: { node_id: nodeId } } })
  client.GET("/api/v1/nodes/{node_id}/neighbors", { params: { path: { node_id: nodeId }, query } })
  // §6.5 edges
  client.GET("/api/v1/edges/{edge_id}", { params: { path: { edge_id: edgeId } } })
  client.PATCH("/api/v1/edges/{edge_id}", { params: { path: { edge_id: edgeId } }, body })
  ```

---

### E2: Stream B hard-codes a nonexistent `POST /settings/bitbucket` fallback

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C3) ✅ Sonnet 4.6 (C2) ✅ Opus 4.6 (C5) — **unanimous**
- **Documents affected**: stream-b §6.2; stream-a §6 (operation table)
- **Problem**: Stream B §6.2 preserves the legacy PUT-then-POST fallback for settings save, calling `client.POST("/api/v1/settings/bitbucket", ...)`. The backend only defines `GET`, `PUT` on `/settings/bitbucket` and `POST` on `/settings/bitbucket/test`. There is no `POST /settings/bitbucket` route. The backend PUT already performs an upsert (development-plan §7.2), meaning the POST fallback is dead code. With the generated client, this dead code becomes a **TypeScript compile error** because the path does not exist in the generated `paths` type.
- **Resolution**: Remove the POST fallback entirely. The PUT endpoint upserts and never returns 404. Sonnet 4.6's fix is cleanest:
  ```typescript
  mutationFn: async (data: BitbucketConfigUpdate) => {
    const { data: putData, error, response } = await client.PUT(
      "/api/v1/settings/bitbucket",
      { body: data },
    );
    if (error) throw toApiError(error, response);
    return putData!;
  },
  ```

---

### E3: Two conflicting OpenAPI export scripts with incompatible implementations

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C7) ✅ Sonnet 4.6 (I1) ✅ Opus 4.6 (C1, C2) — **unanimous**
- **Documents affected**: stream-a §4.5; stream-c §4.1/§8.2; overview §7
- **Problem**: Stream A creates `apps/api/src/archlens/scripts/export_openapi.py` using `from archlens.main import create_app` and `Path(__file__).parents[5]` for root resolution. Stream C creates `scripts/export-openapi.py` using `from archlens.main import app` (module-level singleton) with `argparse`, `--check` mode, and dummy env vars. The CI workflow references Stream C's path, while root `package.json` scripts reference Stream A's module path. Additionally, Opus 4.6 identified that Stream C's `from archlens.main import app` triggers `create_app()` at import time, and the `@lru_cache` on `get_settings()` makes this fragile if the script runs within an existing Python session.
- **Resolution**: Keep **one** script at `scripts/export-openapi.py` (Stream C's location — root-level, CI-adjacent, has `argparse` with `--check`). **But** use `create_app()` factory import (Stream A's approach) instead of the module-level `app` singleton. Delete `apps/api/src/archlens/scripts/export_openapi.py`. Update root `package.json` to call `python scripts/export-openapi.py`. The canonical script should:
  1. Set dummy env vars via `os.environ.setdefault()` before any imports
  2. Import and call `create_app()` to get a fresh app instance
  3. Extract the OpenAPI schema from that instance
  4. Support `--output` and `--check` flags

---

### E4: Generated artifact contract diverges across streams — file names, script commands, and schema source

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C1) ✅ Sonnet 4.6 (C3, I6) ✅ Opus 4.6 (I10, M4) — **unanimous**
- **Documents affected**: overview §6.2/§8; stream-a §4.5/§5.1–5.3; stream-b §2/§4.2/§9.1/§12; stream-c §8.2
- **Problem**: Multiple inconsistencies compound into an integration-blocking conflict:
  1. **Output filename**: Stream A generates `schema.d.ts`; Stream B says `schema.ts` in §2 prerequisites and §9.1 `generate` script.
  2. **Schema source**: Stream A uses committed `openapi.json`; Stream B §9.1 uses `http://localhost:8000/openapi.json` (requires live server, fails in CI).
  3. **Script names**: Stream A uses `codegen:openapi` / `codegen:client`; Overview and Stream C use `api-client:generate`; Stream B uses its own `generate` script.
  4. **Package ownership**: Stream B §9.1 redefines `packages/api-client/package.json` with different versions, exports format, and scripts than Stream A §5.1.
- **Resolution**: Standardize on one pipeline:
  1. **Stream A owns `packages/api-client/package.json`** — delete §9.1 from Stream B entirely and add a note: "Stream A owns this file."
  2. **Output is `schema.d.ts`** (the `openapi-typescript` v7 default). Update Stream B §2 prerequisite to `schema.d.ts`.
  3. **Source is committed `openapi.json`**, never a live server URL.
  4. **Root commands**: `api-client:generate` (matches overview convention) and `api-client:check`. Update Stream A's proposed `codegen:*` names to match.
  5. **Package script**: `"codegen": "openapi-typescript ./openapi.json -o ./src/schema.d.ts"` in `packages/api-client/package.json`.

---

### E5: Error envelope normalization is assumed everywhere but no stream owns making runtime responses conform

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C6) — **single reviewer**
- **Documents affected**: overview §8; stream-a §4.4; stream-b §4.4–§4.6; stream-c §7.2; stream-d §6
- **Problem**: development-plan.md §8 requires `{ error: { code, message, details, request_id } }`, but the current backend is inconsistent: `core/security.py` raises plain-string `HTTPException(detail=...)`, `scans.py` mixes `detail={"error": ...}` with other shapes, and `graph.py` omits `request_id`. All four streams reference or depend on this error envelope, but none explicitly owns normalizing backend runtime error responses. If implemented as written, the generated contract and real responses will diverge.
- **Resolution**: Add a dedicated Phase 3 task (before Stream B migration) to normalize error handling:
  1. Create a shared `error_response()` helper or exception handler that wraps all error responses in the `{ error: { code, message, details, request_id } }` envelope.
  2. Apply it to all route modules via a FastAPI exception handler middleware.
  3. Add contract tests (Stream C) for 401, 403, 404, 422, and 500 error bodies.
  4. This task must complete before Stream B's `toApiError()` adapter can be finalized.

---

### E6: Stream D references nonexistent `/trigger` endpoint and wrong `routes/graph.py` path

- **Severity**: 🔴 Critical
- **Found by**: ✅ GPT-5.4 (C5) — **single reviewer**
- **Documents affected**: stream-d §2, §3
- **Problem**: The prerequisites require `POST /api/v1/scans/{scan_id}/trigger`, but the source of truth and current API expose `POST /api/v1/scans/{scan_id}/retry`. The file inventory also says `apps/api/src/archlens/routes/graph.py`, but the real module is `apps/api/src/archlens/api/routes/graph.py`. An implementer following this plan will target the wrong endpoint and edit a nonexistent path.
- **Resolution**: Change the prerequisite endpoint to `/api/v1/scans/{scan_id}/retry`. Fix every file reference in Stream D to use `apps/api/src/archlens/api/routes/graph.py` (add the `api/` segment).

---

### E7: Stream B passes `Record<string, string>` where openapi-fetch expects specific typed query schemas

- **Severity**: 🔴 Critical
- **Found by**: ✅ Sonnet 4.6 (C4) — **single reviewer**
- **Documents affected**: stream-b §6.3, §6.6
- **Problem**: In `scanReposQuery` (§6.3), `params` is typed as `Record<string, string>`. In `subgraphOptions` and `neighborOptions` (§6.6), a `Record<string, string | number | undefined>` is constructed. The generated schema types these query parameters as specific interfaces (e.g. `{ page?: number; page_size?: number; status?: string }`). TypeScript will reject the generic `Record` types as not assignable.
- **Resolution**: Type query parameters using the generated schema types:
  ```typescript
  import type { paths } from "@archlens/api-client";
  type RepoQueryParams = paths["/api/v1/scans/{scan_id}/repos"]["get"]["parameters"]["query"];

  const scanReposQuery = (scanId: string, params: RepoQueryParams) => ...
  ```
  For `subgraphOptions`/`neighborOptions`, replace the `Record` construction with a typed object matching the generated schema interface after Stream A delivers.

---

### E8: Retry endpoint returns `ScanSummary`, not `ScanDetail` — Stream B assumes wrong return type

- **Severity**: 🔴 Critical
- **Found by**: ✅ Opus 4.6 (C6) — **single reviewer**
- **Documents affected**: stream-b §6.3 (mutations.ts); actual route at `scans.py` line 250
- **Problem**: `POST /{scan_id}/retry` has `response_model=ScanSummary`, but Stream B's BEFORE code shows `api.post<ScanDetail>(...)`. The generated type will correctly type the response as `ScanSummary`. If downstream code (consumers of `useRetryScan()`) accesses `ScanDetail`-specific fields like `parameters` or `error_log`, it will break at runtime.
- **Resolution**: Update Stream B's AFTER mutation to expect `ScanSummary` as the return type. Audit all consumers of `useRetryScan()` to ensure they only access fields present on `ScanSummary` (not `ScanDetail`-specific fields like `parameters`, `error_log`, `metrics`).

---

## 🟡 Important Issues

### E9: Package version drift — openapi-typescript and openapi-fetch disagree across all streams

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I1) ✅ Sonnet 4.6 (C5) ✅ Opus 4.6 (I1, I2) — **unanimous**
- **Documents affected**: overview §4; stream-a §5.1; stream-b §4.2/§9.1; stream-c §8.2
- **Problem**: Four different version combinations are specified:
  - Overview: `openapi-typescript ^7.6` / `openapi-fetch ^0.13`
  - Stream A: `openapi-typescript 7.13.0` / `openapi-fetch 0.12.5`
  - Stream B: `openapi-typescript ^7.8.0` / `openapi-fetch ^0.13.4`
  - Stream C: `openapi-typescript ^7.6.1`

  The `0.12.x` → `0.13.x` jump in openapi-fetch includes API changes (middleware type import path changed). Different openapi-typescript versions can produce different `schema.d.ts` output, causing drift detection false positives.
- **Resolution**: Pin a single exact version pair in all documents. Use `openapi-typescript 7.13.0` (Stream A's choice — most specific and latest) and `openapi-fetch 0.13.4` (matches overview `^0.13` range and Stream B's tested version). Update Stream A §5.1 to change openapi-fetch from `0.12.5` to `0.13.4`.

---

### E10: Stream D schema changes (evidence nullable, SubgraphResponse new fields) not reflected in Streams A or B

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I5) ✅ Sonnet 4.6 (C6, M6) ✅ Opus 4.6 (I6) — **unanimous**
- **Documents affected**: overview §5/§6.5; stream-d §4.1/§4.2; stream-b §5.2/§6.5
- **Problem**: Stream D makes `EdgeOut.evidence` nullable (`list[EvidenceItem] | None`) and adds `evidence_count`, `evidence_preview` to `EdgeOut`, plus `truncated`, `total_nodes_matched` to `SubgraphResponse`. After Stream D, the generated TypeScript `EdgeOut` will have `evidence: ... | null`. Any frontend code doing `edge.evidence.map()` or `edge.evidence.length` without a null guard will throw `TypeError` at runtime. Overview §6.5 and Stream D §4.1 also disagree on the truncation shape (first item vs preview with up to 2 items). The overview declares Stream D "independent," but it has a hidden downstream impact on Streams A and B.
- **Resolution**:
  1. Pick one evidence truncation shape for Phase 3 and propagate through Overview, Stream D, and Stream B. Use Stream D's `evidence_preview: list[EvidenceItem]` (up to 2 items) + `evidence_count: int` as it is more informative.
  2. Add null guards to all Stream B migration code that accesses `edge.evidence`: `const evidenceList = edge.evidence ?? [];`
  3. Update Stream B §6.5 optimistic update to handle nullable evidence.
  4. Update the overview dependency graph: Stream D schema changes should merge before Stream A runs codegen, so Streams A and B use the updated schemas.
  5. Add a note to Stream B §5.2 that `SubgraphResponse` will include `truncated` and `total_nodes_matched` after Stream D, and update the graph component's truncation check to use `response.truncated` instead of `nodes.length > 200`.

---

### E11: Schema completeness test asserts a wrong path and omits most of the contract surface

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (C4) ✅ Sonnet 4.6 (I2, I3) ✅ Opus 4.6 (I4, I5) — **unanimous**
- **Documents affected**: stream-c §7.1
- **Problem**: `EXPECTED_PATHS` includes `"/api/v1/graph/nodes"` which does not exist (nodes live at `/api/v1/nodes`). It also omits most of the actual contract surface (~25 endpoints). `EXPECTED_TAGS` lists only `{"health", "auth", "settings", "bitbucket", "scans", "graph"}`, missing `nodes`, `edges`, and `export` that Stream A's tag cleanup introduces.
- **Resolution**: Replace `EXPECTED_PATHS` with the complete Phase 3 contract from development-plan.md §8 (excluding the SSE route). Update `EXPECTED_TAGS` to all 9 tags:
  ```python
  EXPECTED_TAGS = {
      "health", "auth", "settings", "bitbucket",
      "scans", "nodes", "edges", "graph", "export",
  }
  ```

---

### E12: `createArchLensClient` factory captures auth token at creation time — won't reflect login/logout

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I2) ✅ Sonnet 4.6 (I8) — **2 of 3 reviewers**
- **Documents affected**: stream-a §5.4; stream-b §4.5
- **Problem**: `createArchLensClient(options)` installs middleware with `createAuthMiddleware(() => options.token)`, but `options.token` is the value at instantiation. After login/logout, the middleware still reads the stale initial value. Stream B correctly solves this by reading `getToken()` lazily, but bypasses the factory entirely to do so, creating three overlapping client setup patterns across the docs.
- **Resolution**: Change the factory to accept a getter function (Sonnet 4.6's approach is most complete):
  ```typescript
  export interface ArchLensClientOptions {
    baseUrl: string;
    getToken?: () => string | null | undefined;
    fetch?: typeof globalThis.fetch;
  }

  export function createArchLensClient(options: ArchLensClientOptions) {
    const client = createClient<paths>({ baseUrl: options.baseUrl, fetch: options.fetch });
    client.use(createAuthMiddleware(options.getToken ?? (() => null)));
    return client;
  }
  ```
  Stream B's `api-client.ts` should then consume this factory instead of importing `createClient` directly:
  ```typescript
  import { createArchLensClient } from "@archlens/api-client";
  export const client = createArchLensClient({ baseUrl: ..., getToken });
  ```

---

### E13: Frontend error handling is incomplete — `toApiError()` shape mismatch and undefined 401/403 behavior

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I3, I4) — **single reviewer (two related findings)**
- **Documents affected**: stream-b §4.4–§4.6, §7.3
- **Problem**: Two interrelated gaps:
  1. `toApiError()` only looks for a top-level `detail` string, but the intended contract uses `error.message`, and FastAPI validation errors are `detail: [...]`. Most migrated errors will degrade to generic `"401 Unauthorized"` / `"400 Bad Request"` instead of the backend's structured message.
  2. The new client middleware only attaches the token on requests. It never reacts to 401/403 responses, never clears stale auth, and never surfaces a dedicated auth error for the app to handle.
- **Resolution**:
  1. Update `toApiError()` to read `error.message` from the `{ error: ... }` envelope, fall back to FastAPI validation `detail` array, and explicitly document the extraction precedence.
  2. Add an `onResponse` middleware callback for 401/403 that clears the stored token and triggers logout or surfaces a dedicated auth error event. Define this behavior in the migration contract.

---

### E14: Stream D adds undocumented query parameters not in the source of truth

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I6) — **single reviewer**
- **Documents affected**: stream-d §5.2–§5.3; development-plan.md §8
- **Problem**: Stream D adds `scan_id` to `/nodes`, and `sort_by` / `sort_dir` to node/edge queries, but development-plan.md §8 does not define these query parameters and no other stream models them. This quietly expands the public API during a client-generation migration.
- **Resolution**: Update development-plan.md §8 to include these new query parameters first, then reflect the change in Streams A, B, and C. If the parameters are not yet justified, remove them from the Phase 3 scope and defer to Phase 4.

---

### E15: Stream C contract response tests are too shallow to support the stated invariant

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I7) — **single reviewer**
- **Documents affected**: stream-c §7.2
- **Problem**: The proposed `test_api_contracts.py` only exercises health and auth endpoints. It does not validate response shapes for settings, bitbucket, scans, nodes, edges, graph, exports, or any concrete error envelope. This is insufficient to support the document's claim that "API response shapes are being enforced."
- **Resolution**: Add representative success and error contract tests for each resource group: settings, bitbucket, scans (list/create/detail/retry), nodes (list/detail/neighbors), edges (list/detail/curate), graph (subgraph), and at least one export endpoint. Include error envelope validation for 401, 404, and 422 responses.

---

### E16: Stream B re-export uses nonexistent `TokenResponse` schema name

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I8) — **single reviewer**
- **Documents affected**: stream-b §5.2
- **Problem**: The type re-export example says `export type TokenResponse = components["schemas"]["TokenResponse"]`, but the backend schema class is `AuthTokenResponse`. The generated types will not contain a `TokenResponse` key, causing a TypeScript error.
- **Resolution**: Use the real generated name: `export type TokenResponse = components["schemas"]["AuthTokenResponse"]`, or define an explicit local alias with a comment explaining the rename.

---

### E17: Export endpoint strategy is contradictory across streams and routes lack response metadata

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I9) ✅ Opus 4.6 (I9) — **2 of 3 reviewers**
- **Documents affected**: overview §8 rule 7; stream-a §4.4/§6/§7.2/§7.5; stream-b (no export migration); stream-d §7
- **Problem**: Overview says export endpoints stay on raw `fetch`. Stream A recommends `client.GET(..., { parseAs: "blob" })`. Stream B leaves `features/graph/export.ts` untouched. Stream D changes the JSON export payload shape. Additionally, the three export routes in `routes/graph.py` currently have no `response_model`, no `tags`, and no `operation_id`. Without Stream A's proposed `responses={200: {...}}` metadata, `openapi-typescript` will generate `void` or `unknown` for export responses.
- **Resolution**: Declare one Phase 3 strategy — exports remain **manual file-download helpers** using raw `fetch` (matching the overview). Stream A must still add explicit `responses` metadata and `tags=["export"]` to each export route so the OpenAPI schema documents them correctly, even though the frontend won't use the generated client for downloads. Stream B's `export.ts` is explicitly out of scope. Update Stream D to not change export payload shapes unless coordinated with this strategy.

---

### E18: Stream D references `request.state.request_id` but the app uses a contextvar

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I10) — **single reviewer**
- **Documents affected**: stream-d §6.1
- **Problem**: The doc says error handlers should read `request.state.request_id`, but the current app stores request IDs in `request_id_context` (a contextvar) and never writes to `request.state`.
- **Resolution**: Update Stream D §6.1 to reference the existing `request_id_context` contextvar, or explicitly add `request.state.request_id = ...` to the request ID middleware as part of Phase 3. The contextvar approach is already in place and tested — prefer referencing it directly.

---

### E19: Local developer workflows rely on Unix-only tooling and `/tmp` paths

- **Severity**: 🟡 Important
- **Found by**: ✅ GPT-5.4 (I11) ✅ Opus 4.6 (I7) — **2 of 3 reviewers**
- **Documents affected**: stream-c §3/§5/§8.2; stream-b §9.3/§10.1
- **Problem**: Required local commands use `bash`, `diff`, `head`, `ls`, `grep`, and Stream C's export script writes to `ARCHLENS_WORKDIR=/tmp/...`. CI runs on `ubuntu-latest`, but these are also presented as local developer workflows. On a Windows dev machine (where this repo is actively used), these commands are fragile or fail.
- **Resolution**: Make all required developer entry points `pnpm` + Python commands only. Keep shell-specific snippets clearly marked as "CI/Linux examples." Add a note in developer workflow docs that drift checks require bash (Git Bash or WSL on Windows). Consider wrapping shell scripts in a cross-platform Node.js script for local use.

---

### E20: `typescript: "6.0.2"` in `packages/api-client` — this version does not exist on npm

- **Severity**: 🟡 Important
- **Found by**: ✅ Sonnet 4.6 (I5) — **single reviewer**
- **Documents affected**: stream-a §5.1
- **Problem**: `packages/api-client/package.json` specifies `"typescript": "6.0.2"` in `devDependencies`. TypeScript's latest major is 5.x. `pnpm install` will fail with `ERR_PNPM_NO_MATCHING_VERSION`.
- **Resolution**: Use the same TypeScript version already declared in `apps/web/package.json`. If that is a `5.x` version, use it; otherwise pin `"typescript": "^5.4.0"`.

---

### E21: `apps/web` imports `openapi-fetch` directly without declaring it as a dependency

- **Severity**: 🟡 Important
- **Found by**: ✅ Sonnet 4.6 (I7) — **single reviewer**
- **Documents affected**: stream-b §4.5, §9.2
- **Problem**: Stream B's `apps/web/src/lib/api-client.ts` imports `createClient` and `Middleware` directly from `openapi-fetch`, which is only a dependency of `packages/api-client`, not `apps/web`. While pnpm hoisting may resolve this today, strict hoisting configurations (`hoist-pattern=[]`) or `shamefully-hoist=false` will break the import.
- **Resolution**: With E12's fix (factory accepts `getToken` callback), Stream B should import from `@archlens/api-client` instead of `openapi-fetch` directly. If direct `openapi-fetch` import is still needed, add it as an explicit dependency in `apps/web/package.json`.

---

### E22: `from_orm_truncated` bypasses `model_validate` alias handling

- **Severity**: 🟡 Important
- **Found by**: ✅ Opus 4.6 (I8) — **single reviewer**
- **Documents affected**: stream-d §4.1
- **Problem**: Stream D introduces `EdgeOut.from_orm_truncated(edge, include_evidence=False)` as a classmethod that manually maps fields like `metadata=edge.metadata_json or {}`. But `EdgeOut` uses `Field(alias="metadata_json")` with `from_attributes=True`, so `model_validate()` handles this mapping automatically. The custom constructor must replicate all alias mappings correctly or it will silently break.
- **Resolution**: Use `EdgeOut.model_validate(edge)` first to get the full model with correct alias mapping, then override evidence-related fields:
  ```python
  @classmethod
  def from_orm_truncated(cls, edge, include_evidence=False):
      full = cls.model_validate(edge)
      if not include_evidence:
          full.evidence = None
          full.evidence_preview = (full.evidence or [])[:2]
          full.evidence_count = len(edge.evidence_items) if hasattr(edge, 'evidence_items') else 0
      return full
  ```

---

### E23: Stream D test code has schema dependency and function signature issues

- **Severity**: 🟡 Important
- **Found by**: ✅ Opus 4.6 (I11, I12) — **single reviewer (two related findings)**
- **Documents affected**: stream-d §9.1, §9.3
- **Problem**: Two issues in Stream D test code:
  1. `test_graph_performance.py` creates `GraphQueryParams(max_nodes=250, include_evidence=False)`, but `max_nodes` and `include_evidence` don't exist on `GraphQueryParams` yet — they're proposed additions in Stream D §4.1. The test file cannot be committed before the schema change.
  2. The test calls `await get_neighbors(session, hub_id, params)` passing a `NeighborParams` object, but the actual `get_neighbors` signature in `services/graph.py` takes individual keyword arguments: `get_neighbors(session, node_id, direction="both", depth=1, edge_types=None)`.
- **Resolution**:
  1. Document in Stream D's implementation sequence that `GraphQueryParams` field additions must be committed before the test file.
  2. Change the test to use the actual function signature: `await get_neighbors(session, hub_id, direction="out", depth=3)`.

---

## 🟢 Minor Issues

### E24: Stream C misassigns api-client/codegen prerequisites to "From Stream B"

- **Severity**: 🟢 Minor
- **Found by**: ✅ GPT-5.4 (I12) — **single reviewer**
- **Documents affected**: stream-c §2
- **Problem**: The prerequisites table says `openapi-typescript` in `packages/api-client` and initial generated files come "From Stream B", but Overview and Stream A assign package/codegen ownership to Stream A.
- **Resolution**: Change all api-client/codegen prerequisites in Stream C §2 to "From Stream A".

---

### E25: `openapi_config.py` listed in overview §7 file inventory but never created

- **Severity**: 🟢 Minor
- **Found by**: ✅ GPT-5.4 (M1) ✅ Sonnet 4.6 (I4) — **2 of 3 reviewers**
- **Documents affected**: overview §7; stream-a §3
- **Problem**: Overview lists `apps/api/src/archlens/openapi_config.py` as a new file, but Stream A places `generate_operation_id` and `OPENAPI_TAGS` directly in `main.py`. No stream creates `openapi_config.py`.
- **Resolution**: Extract OpenAPI config to `openapi_config.py` as the overview implies, and import into `main.py`. This keeps `main.py` focused on app setup:
  ```python
  # openapi_config.py
  OPENAPI_TAGS = [...]
  def generate_operation_id(route: APIRoute) -> str: ...
  ```
  Update Stream A §3 to include this file.

---

### E26: Operation ID fallback generator not tested — no guard against implicit mismatches

- **Severity**: 🟢 Minor
- **Found by**: ✅ Opus 4.6 (C4) — **single reviewer (downgraded from Critical — inconsistency risk, not a runtime bug)**
- **Documents affected**: stream-a §4.1, §6
- **Problem**: Stream A sets both `generate_unique_id_function=generate_operation_id` on the app and explicit `operation_id=` on every route. If someone adds a route without an explicit `operation_id`, the fallback generator may produce IDs that don't match the `tag-action` convention.
- **Resolution**: Add a test in `test_openapi_schema.py` that asserts all operations have explicit operation IDs matching `r"^[a-z]+-[a-z-]+$"`, preventing implicit fallback from going unnoticed.

---

### E27: Contract test file paths are inconsistent across documents

- **Severity**: 🟢 Minor
- **Found by**: ✅ GPT-5.4 (M2) — **single reviewer**
- **Documents affected**: overview §7; stream-a §3/§8.1; stream-c §3/§7.1
- **Problem**: Overview says `apps/api/tests/contract/test_openapi_schema.py`, Stream A says `apps/api/tests/unit/test_openapi_schema.py`, Stream C says `apps/api/tests/test_openapi_schema.py`.
- **Resolution**: Standardize on `apps/api/tests/contract/` for all contract tests. Update all documents to use this path.

---

### E28: Export filename convention conflicts — hyphens vs underscores

- **Severity**: 🟢 Minor
- **Found by**: ✅ GPT-5.4 (M3) ✅ Opus 4.6 (M5) — **2 of 3 reviewers**
- **Documents affected**: stream-d §7.5; actual `routes/graph.py`
- **Problem**: Current backend uses hyphens (`archlens-nodes-{timestamp}.json`). Stream D §7.5 specifies underscores (`archlens_nodes_{YYYYMMDD_HHMMSS}.json`) and tests use underscore-based regex. The timestamp format also differs (`{timestamp}` vs `{YYYYMMDD_HHMMSS}`).
- **Resolution**: Adopt Stream D's underscore convention (`archlens_nodes_20260330_143022.json`) and update the backend code to match. This is cleaner for filenames and aligns with the test expectations.

---

### E29: Stream D §4.3 uses non-existent `apiClient.getEdge()` method

- **Severity**: 🟢 Minor
- **Found by**: ✅ Sonnet 4.6 (M1) — **single reviewer**
- **Documents affected**: stream-d §4.3
- **Problem**: The lazy evidence loading snippet calls `apiClient.getEdge(edgeId)`, which doesn't exist in any described module.
- **Resolution**: Replace with the existing `edgeDetailOptions` pattern from `features/edges/queries.ts`:
  ```typescript
  const { data: edgeDetail, isLoading } = useQuery(edgeDetailOptions(edgeId));
  ```

---

### E30: Temp file `.schema.d.ts.fresh` not in `.gitignore`

- **Severity**: 🟢 Minor
- **Found by**: ✅ Sonnet 4.6 (M2) — **single reviewer**
- **Documents affected**: stream-c §5.2
- **Problem**: The drift-check script writes `.schema.d.ts.fresh` inside the working tree. If CI is interrupted, the `trap` cleanup may not run, leaving an untracked file.
- **Resolution**: Add `src/.schema.d.ts.fresh` to `packages/api-client/.gitignore`.

---

### E31: Double-base64-encoded `ARCHLENS_SETTINGS_ENCRYPTION_KEY` dummy value

- **Severity**: 🟢 Minor
- **Found by**: ✅ Sonnet 4.6 (M3) — **single reviewer**
- **Documents affected**: stream-c §4.1
- **Problem**: The export script's dummy encryption key is double-base64-encoded. Decoding it gives another base64 string. If Pydantic validates the key as a 32-byte Fernet key at import time, validation could fail.
- **Resolution**: Use the single-encoded 32-byte key directly:
  ```python
  os.environ.setdefault(
      "ARCHLENS_SETTINGS_ENCRYPTION_KEY",
      "txIn4GHQRIhKtLXMn9cY27zaliE9Ly76qaR21MHzBNM=",
  )
  ```

---

### E32: SSE invalidation uses hard-coded string arrays instead of `scanKeys` factory

- **Severity**: 🟢 Minor
- **Found by**: ✅ Sonnet 4.6 (M4) — **single reviewer**
- **Documents affected**: `apps/web/src/hooks/useSSE.ts`; stream-b §7
- **Problem**: `useSSE.ts` invalidates queries using hard-coded `["scans", "detail", scanId]` strings. If the query key factory ever changes, `useSSE.ts` would silently stop invalidating.
- **Resolution**: Import and use `scanKeys` from `features/scans/queries`. Stream B can defer this fix (not blocking), but should add a note acknowledging the coupling.

---

### E33: `EdgeOut.evidence` typed as `list[dict[str, Any]]` — loses type info in generated types

- **Severity**: 🟢 Minor
- **Found by**: ✅ Opus 4.6 (M2, M6) — **single reviewer**
- **Documents affected**: `schemas/graph.py`; stream-d §9.1
- **Problem**: `EdgeOut.evidence` is `list[dict[str, Any]]` (untyped dicts), making the generated TypeScript type `Record<string, unknown>[]` instead of a proper interface. Test fixtures also use plain dicts instead of `EvidenceItem` models.
- **Resolution**: Change `EdgeOut.evidence` to `list[EvidenceItem]` for better OpenAPI output. Use `EvidenceItem(...)` in test fixtures. This requires ensuring `EvidenceItem` handles ORM dict→model coercion via a Pydantic model validator.

---

### E34: Router-level `tags=["health", "auth"]` will merge with per-route tags

- **Severity**: 🟢 Minor
- **Found by**: ✅ Opus 4.6 (M3) — **single reviewer**
- **Documents affected**: `health.py`; stream-a §4.2
- **Problem**: `router = APIRouter(tags=["health", "auth"])`. FastAPI **merges** router-level tags with route-level tags (it doesn't replace). If Stream A adds per-route `tags=["health"]`, health endpoints would get `["health", "auth"]`.
- **Resolution**: When adding per-route tags, also change the router to `APIRouter()` (no tags) to prevent tag duplication.

---

### E35: `POST /api/v1/scans` returns 201, not 200 — generated schema structure difference

- **Severity**: 🟢 Minor
- **Found by**: ✅ Opus 4.6 (M8) — **single reviewer**
- **Documents affected**: stream-b §6.3; `routes/scans.py` line 178
- **Problem**: `create_scan` returns `status_code=201`. The generated schema will have the response under `201` instead of `200`. `openapi-fetch` handles this correctly (unions all 2xx into `data`), so code works, but implementers may be surprised.
- **Resolution**: No code change needed. Add a note in Stream B's edge cases section documenting that `POST /scans` returns 201 and the generated schema reflects this.

---

## Consensus Matrix

| Errata | Severity | GPT-5.4 | Sonnet 4.6 | Opus 4.6 | Consensus | Resolution Summary |
|--------|----------|---------|------------|----------|-----------|-------------------|
| E1 | 🔴 | C2 | C1 | C3 | 3/3 | Fix all path params to `{scan_id}`, `{node_id}`, `{edge_id}` |
| E2 | 🔴 | C3 | C2 | C5 | 3/3 | Remove POST /settings/bitbucket fallback; PUT upserts |
| E3 | 🔴 | C7 | I1 | C1+C2 | 3/3 | One script at `scripts/export-openapi.py` using `create_app()` factory |
| E4 | 🔴 | C1 | C3+I6 | I10+M4 | 3/3 | Stream A owns package.json; `schema.d.ts`; committed `openapi.json`; `api-client:generate` |
| E5 | 🔴 | C6 | — | — | 1/3 | Add error envelope normalization task before Stream B |
| E6 | 🔴 | C5 | — | — | 1/3 | Change `/trigger` → `/retry`; fix file path to `api/routes/graph.py` |
| E7 | 🔴 | — | C4 | — | 1/3 | Type query params from generated schema, not `Record<string, string>` |
| E8 | 🔴 | — | — | C6 | 1/3 | Update retry mutation to expect `ScanSummary`, audit consumers |
| E9 | 🟡 | I1 | C5 | I1+I2 | 3/3 | Pin `openapi-typescript 7.13.0` + `openapi-fetch 0.13.4` everywhere |
| E10 | 🟡 | I5 | C6+M6 | I6 | 3/3 | Pick one evidence shape; add null guards; sequence D before A codegen |
| E11 | 🟡 | C4 | I2+I3 | I4+I5 | 3/3 | Replace with complete path/tag sets from development-plan.md §8 |
| E12 | 🟡 | I2 | I8 | — | 2/3 | Factory takes `getToken` callback, not static token |
| E13 | 🟡 | I3+I4 | — | — | 1/3 | Fix `toApiError()` shape parsing; add 401/403 response handler |
| E14 | 🟡 | I6 | — | — | 1/3 | Update source-of-truth contract first, or defer params to Phase 4 |
| E15 | 🟡 | I7 | — | — | 1/3 | Add contract tests for all resource groups |
| E16 | 🟡 | I8 | — | — | 1/3 | Use `AuthTokenResponse` (the real schema name) |
| E17 | 🟡 | I9 | — | I9 | 2/3 | Exports stay on raw fetch; Stream A adds `responses` metadata only |
| E18 | 🟡 | I10 | — | — | 1/3 | Reference existing `request_id_context` contextvar |
| E19 | 🟡 | I11 | — | I7 | 2/3 | Entry points via pnpm/Python only; shell scripts marked CI-only |
| E20 | 🟡 | — | I5 | — | 1/3 | Use actual published TypeScript 5.x version |
| E21 | 🟡 | — | I7 | — | 1/3 | Import from `@archlens/api-client` or add explicit dependency |
| E22 | 🟡 | — | — | I8 | 1/3 | Use `model_validate` first, then override evidence fields |
| E23 | 🟡 | — | — | I11+I12 | 1/3 | Fix schema dependency order; use actual function signature |
| E24 | 🟢 | I12 | — | — | 1/3 | Change Stream C prereqs from "Stream B" to "Stream A" |
| E25 | 🟢 | M1 | I4 | — | 2/3 | Create `openapi_config.py` per overview or remove from inventory |
| E26 | 🟢 | — | — | C4 | 1/3 | Add test asserting all operation IDs match `tag-action` pattern |
| E27 | 🟢 | M2 | — | — | 1/3 | Standardize on `apps/api/tests/contract/` for all contract tests |
| E28 | 🟢 | M3 | — | M5 | 2/3 | Adopt underscore convention; update backend code |
| E29 | 🟢 | — | M1 | — | 1/3 | Replace with `edgeDetailOptions(edgeId)` pattern |
| E30 | 🟢 | — | M2 | — | 1/3 | Add `.schema.d.ts.fresh` to `.gitignore` |
| E31 | 🟢 | — | M3 | — | 1/3 | Use single-encoded 32-byte Fernet key |
| E32 | 🟢 | — | M4 | — | 1/3 | Import `scanKeys` factory into `useSSE.ts` (deferrable) |
| E33 | 🟢 | — | — | M2+M6 | 1/3 | Change to `list[EvidenceItem]`; use models in tests |
| E34 | 🟢 | — | — | M3 | 1/3 | Remove router-level tags when adding per-route tags |
| E35 | 🟢 | — | — | M8 | 1/3 | Document 201 status in Stream B edge cases (no code change) |

---

## Implementation Notes

### Fix ordering and cross-stream coordination

1. **E5 (error envelope) blocks Stream B migration.** Normalizing error responses across all routes is a prerequisite for `toApiError()` (E13) and contract tests (E15). Implement this as a standalone PR before Stream B migration begins.

2. **Stream D schema changes must merge before Stream A codegen.** E10 establishes that `EdgeOut` and `SubgraphResponse` changes in Stream D affect the generated types that Streams A and B consume. Recommended sequence: **D schema changes → A codegen → B migration**.

3. **E3 and E4 should be the first fixes applied.** Consolidating the export script (E3) and standardizing the codegen pipeline (E4) removes ambiguity for every other stream. Apply these fixes to the plan documents before starting any implementation.

4. **E1 is mechanical find-and-replace.** Use Stream A's operation table as the single source of truth for path templates. Every `{id}` in Stream B §6.3–§6.6 maps to a specific FastAPI parameter name.

5. **E9 (version pinning) should be resolved in the first Stream A PR** that creates `packages/api-client/package.json`, since all other streams depend on these versions.

6. **E12 (factory token) and E21 (dependency declaration) are co-dependent.** Fixing the factory to accept `getToken` (E12) allows Stream B to import from `@archlens/api-client` instead of `openapi-fetch` directly (E21), resolving both issues simultaneously.

7. **Minor issues (E24–E35) are documentation or polish fixes** that can be applied in any order alongside the main implementation work.
