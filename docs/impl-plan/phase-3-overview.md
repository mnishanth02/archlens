# Phase 3 — Overview & Master Plan

> **Phase**: 3 (Integration and Contracts)
> **Goal**: Type-safe API contract between backend and frontend — generated client, CI drift checks, performance tuning
> **Prerequisite**: Phase 2 complete (all exit criteria verified)
> **Source of truth**: `docs/development-plan.md` §5 (Phase 3), §8 (API Contract), §11 (CI Pipeline)

---

## 1. What Phase 3 Delivers

Phase 3 bridges the independently built backend (Phase 1) and frontend (Phase 2) with a machine-enforced API contract. By the end of Phase 3, API shape changes are caught at compile time and in CI — eliminating an entire class of integration bugs.

### Deliverables

| # | Deliverable | Stream | Document |
|---|---|---|---|
| 1 | Clean OpenAPI schema emitted from FastAPI (custom operation IDs, single tags) | A | [OpenAPI + Codegen](./phase-3-stream-a-openapi-codegen.md) |
| 2 | `packages/api-client` populated with generated types + typed fetch client | A | [OpenAPI + Codegen](./phase-3-stream-a-openapi-codegen.md) |
| 3 | Codegen script that regenerates client from OpenAPI in one command | A | [OpenAPI + Codegen](./phase-3-stream-a-openapi-codegen.md) |
| 4 | Frontend feature modules migrated to generated client (auth, settings, scans, graph, nodes, edges) | B | [Frontend Migration](./phase-3-stream-b-frontend-migration.md) |
| 5 | Hand-written `api.ts` deprecated, replaced by type-safe `openapi-fetch` calls | B | [Frontend Migration](./phase-3-stream-b-frontend-migration.md) |
| 6 | CI drift detection: schema export + codegen + diff in pipeline | C | [CI + Contracts](./phase-3-stream-c-ci-contracts.md) |
| 7 | Contract validation tests (schema correctness, response shape conformance) | C | [CI + Contracts](./phase-3-stream-c-ci-contracts.md) |
| 8 | Graph payload optimization (evidence truncation, response size caps) | D | [Performance + Validation](./phase-3-stream-d-performance-validation.md) |
| 9 | Rescan semantics verified end-to-end (edge preservation, evidence appending) | D | [Performance + Validation](./phase-3-stream-d-performance-validation.md) |
| 10 | Export format validation (CSV/JSON correctness with large datasets) | D | [Performance + Validation](./phase-3-stream-d-performance-validation.md) |

---

## 2. Entry Criteria

Phase 3 can begin when ALL of these are true:

| # | Criterion | Source |
|---|---|---|
| 1 | Backend and frontend are functional independently | Phase 1 + Phase 2 exit criteria |
| 2 | API shapes are stable after initial end-to-end validation | Phase 2 integration testing |
| 3 | All Phase 2 exit criteria are met (settings, scans, graph, curation, export) | Phase 2 overview |
| 4 | CI pipeline passes for both backend and frontend | `.github/workflows/ci.yml` |

---

## 3. Exit Criteria

Phase 3 is complete when ALL of these are verified:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | Generated client is used for all stable endpoints (auth, settings, scans, nodes, edges, graph) | Grep for `api.get`/`api.post` in `features/` — should find zero (except SSE) |
| 2 | CI fails on OpenAPI/client drift | Push a route change without regenerating; verify CI fails with actionable message |
| 3 | Graph explorer loads pilot graph within target budget (<3s for ~200 services) | Browser performance measurement on graph page |
| 4 | Rescan behavior preserves manual curation and appends evidence correctly | `pytest tests/integration/test_rescan_semantics.py` — all green |
| 5 | Export produces valid CSV and JSON for large datasets | `pytest tests/integration/test_export_validation.py` — all green |
| 6 | All existing Phase 1 + Phase 2 tests continue to pass | Full CI pipeline green |

---

## 4. Technology Stack Additions

| Technology | Version | Purpose | Stream |
|---|---|---|---|
| openapi-typescript | ^7.6 | Generate TypeScript types from OpenAPI 3.1 schema | A |
| openapi-fetch | ^0.13 | Type-safe fetch client using generated types (~6kb) | A, B |
| (no new Python packages) | — | FastAPI already emits OpenAPI natively | — |

> **Note**: `openapi-react-query` was considered but rejected. The existing TanStack Query hooks have well-structured query key factories and custom cache invalidation logic (SSE-driven). Replacing them with auto-generated hooks would lose this control. Instead, `openapi-fetch` replaces only the HTTP fetch layer inside existing hooks.

---

## 5. Work Streams & Parallel Execution

| Stream | Agent Model | Dependencies | Files Created/Modified |
|---|---|---|---|
| A: OpenAPI + Codegen | GPT-5.4 | None (runs first) | `main.py`, `packages/api-client/*`, codegen scripts |
| B: Frontend Migration | Sonnet 4.6 | Stream A (generated client must exist) | `apps/web/src/features/*`, `lib/api-client.ts`, `types/index.ts` |
| C: CI + Contracts | Opus 4.6 | Stream A (schema + codegen scripts must exist) | `.github/workflows/ci.yml`, `scripts/*`, contract tests |
| D: Performance + Validation | Sonnet 4.6 | None (independent) | `services/graph.py`, `routes/graph.py`, integration tests |

### Dependency Graph

```
Stream A (OpenAPI + Codegen) ── must be first
    ├── Stream B (Frontend Migration) ── depends on A's generated client
    ├── Stream C (CI + Contracts) ── depends on A's scripts + schema
    │
Stream D (Performance + Validation) ── independent, can start immediately
```

**Parallel execution notes:**

- Stream D is completely independent — it touches backend services and tests only, with no dependency on codegen.
- Streams B and C both depend on Stream A but are independent of each other — they can run in parallel once A completes.
- Stream A should be implemented first; it produces the artifacts that B and C consume.
- Within Stream B, feature migrations are independent and can be parallelized (auth, settings, scans, etc.).

---

## 6. Key Architecture Decisions

### 6.1 openapi-fetch over openapi-react-query

**Decision**: Use `openapi-fetch` directly in existing TanStack Query hooks.

**Rationale**:
- Preserves query key factories (e.g., `scanKeys.detail(id)`) that drive SSE cache invalidation
- Preserves custom hook logic (debounce, graph expansion, optimistic updates)
- Smaller migration surface: only the fetch call changes, not the entire hook structure
- `openapi-react-query` would auto-generate query keys, breaking SSE invalidation patterns

### 6.2 Committed schema + committed types = drift detection

**Decision**: Both `openapi.json` and `schema.d.ts` are committed to the repository.

**Rationale**:
- CI can detect drift by regenerating and diffing against committed files
- Developers can review schema changes in PRs
- No runtime dependency on a running API server for frontend builds
- Standard pattern used by major projects (Stripe, GitHub)

### 6.3 Incremental migration, not big-bang replacement

**Decision**: Migrate feature-by-feature, keeping `api.ts` available during transition.

**Rationale**:
- Each feature can be migrated, tested, and merged independently
- SSE hook (`useSSE.ts`) continues using the old fetch pattern (SSE is not coverable by openapi-fetch)
- Rollback is easy: revert a single feature's queries/mutations files
- Risk is contained per-feature

### 6.4 SSE stays hand-written

**Decision**: The SSE endpoint (`GET /scans/{scan_id}/events`) is excluded from the OpenAPI schema and stays with native `EventSource`.

**Rationale**:
- `openapi-fetch` doesn't support `text/event-stream` responses
- The `useSSE` hook has reconnection logic, degradation handling, and query invalidation that can't be auto-generated
- SSE is a single endpoint; the cost of keeping it manual is negligible

### 6.5 Evidence truncation for list views

**Decision**: Subgraph and list responses return `evidence_count` + first evidence item only. Detail endpoints return full evidence.

**Rationale**:
- A graph with 200 services and ~600 edges, each with 5+ evidence items, produces ~15MB+ responses
- The frontend only shows evidence in detail panels, not in graph rendering
- Truncation brings the subgraph response to ~500KB-1MB for the target graph size
- Full evidence is loaded on-demand when the user opens a detail panel

---

## 7. File Inventory

### New files (~15)

**Backend:**
- `apps/api/src/archlens/openapi_config.py` — Custom OpenAPI configuration (operation ID generator, schema customization)
- `apps/api/tests/contract/test_openapi_schema.py` — Schema validity and structure tests
- `apps/api/tests/integration/test_rescan_semantics.py` — Edge preservation and evidence appending tests
- `apps/api/tests/integration/test_export_validation.py` — CSV/JSON export format validation
- `apps/api/tests/integration/test_graph_performance.py` — Performance benchmark tests

**Infrastructure:**
- `scripts/export-openapi.py` — Export OpenAPI schema from FastAPI app
- `scripts/check-drift.sh` — Combined schema + client drift check

**API Client:**
- `packages/api-client/openapi.json` — Committed OpenAPI schema (generated, version-controlled)
- `packages/api-client/src/schema.d.ts` — Generated TypeScript types (committed)
- `packages/api-client/src/client.ts` — Client factory with configurable baseUrl
- `packages/api-client/src/middleware.ts` — Auth middleware for Bearer token injection

**Frontend:**
- `apps/web/src/lib/api-client.ts` — Configured typed client instance with auth middleware

### Modified files (~15)

**Backend:**
- `apps/api/src/archlens/main.py` — Add custom `generate_unique_id_function`, OpenAPI metadata
- `apps/api/src/archlens/api/routes/graph.py` — Split multi-tag into per-route tags, evidence truncation params
- `apps/api/src/archlens/services/graph.py` — Evidence truncation in list queries, response size optimizations
- `apps/api/src/archlens/schemas/graph.py` — Add `evidence_count` to `EdgeOut`, `include_evidence` param

**Infrastructure:**
- `.github/workflows/ci.yml` — Add schema export, codegen, drift check steps
- `packages/api-client/package.json` — Add dependencies + codegen scripts
- `packages/api-client/src/index.ts` — Export client factory, types, middleware
- `packages/api-client/tsconfig.json` — TypeScript configuration updates

**Frontend:**
- `apps/web/package.json` — Add `@archlens/api-client` workspace dependency
- `apps/web/src/features/auth/*.ts` — Migrate to generated client
- `apps/web/src/features/settings/*.ts` — Migrate to generated client
- `apps/web/src/features/scans/*.ts` — Migrate to generated client
- `apps/web/src/features/nodes/*.ts` — Migrate to generated client
- `apps/web/src/features/edges/*.ts` — Migrate to generated client (preserve optimistic updates)
- `apps/web/src/features/graph/*.ts` — Migrate to generated client (handle comma-separated params)
- `apps/web/src/types/index.ts` — Reduce to re-exports from `@archlens/api-client` + UI-only types

**Root:**
- `package.json` — Add `api-client:generate` script

### Deprecated files

- `apps/web/src/lib/api.ts` — Kept only for SSE token helper; all feature modules stop importing it

### Test files (~8)

- `apps/api/tests/contract/test_openapi_schema.py`
- `apps/api/tests/integration/test_rescan_semantics.py`
- `apps/api/tests/integration/test_export_validation.py`
- `apps/api/tests/integration/test_graph_performance.py`
- Updated existing frontend test files (mock updates for new client)

---

## 8. Conventions & Rules (Phase 3 Specific)

These rules supplement Phase 0–2 conventions and are **non-negotiable** for Phase 3:

1. **Operation IDs follow `{tag}-{name}` convention** — e.g., `scans-create_scan`, `graph-get_subgraph`
2. **Each route has exactly one tag** — no multi-tag routes (fix `graph.py` which currently uses 4 tags)
3. **`openapi.json` is committed** — every route/schema change requires `pnpm api-client:generate`
4. **`schema.d.ts` is committed** — regenerated alongside `openapi.json`
5. **No manual edits to generated files** — `openapi.json` and `schema.d.ts` are output-only
6. **SSE endpoint excluded from schema** — `include_in_schema=False` on `GET /scans/{scan_id}/events`
7. **Export endpoints use StreamingResponse** — frontend handles these with raw fetch, not openapi-fetch
8. **Evidence truncation in list views** — `EdgeOut` includes `evidence_count`, full evidence only in `EdgeDetail`
9. **All query key factories preserved** — migration changes fetch layer only, not cache key structure
10. **Feature modules import from `@archlens/api-client`** — not from `@/types` for API types

---

## 9. Risk Mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| OpenAPI schema doesn't fully represent all response shapes | Medium | Audit all `response_model` before codegen; add `responses` dict for error shapes |
| Comma-separated query params generate awkward types | Medium | Use OpenAPI `style: form, explode: false` or post-process the schema |
| openapi-fetch version incompatibility with generated types | Low | Pin exact versions; test codegen output compiles before committing |
| Migration breaks optimistic update logic | Medium | Migrate edges feature last; add explicit test for curation cache updates |
| CI drift check is too strict (whitespace, ordering) | Medium | Normalize JSON before diffing; ignore non-semantic differences |
| Graph performance doesn't hit 3s target | Medium | Profile with EXPLAIN ANALYZE; add composite indexes if needed |
| Large evidence arrays cause export memory issues | Low | Exports already use streaming; verify with 1000+ edge dataset |

---

## 10. What Phase 3 Does NOT Include

These are explicitly deferred — do not implement:

- ❌ `openapi-react-query` auto-generated hooks (keep manual TanStack Query hooks)
- ❌ Full IaC parsing or new analysis detectors
- ❌ SSO/JWT auth changes
- ❌ Redis or any new infrastructure
- ❌ Migration wave planning UI
- ❌ Multi-SCM support
- ❌ Schemathesis or property-based API testing (keep contract tests simple)
- ❌ API versioning (v2 paths) — v1 is the only version in MVP
- ❌ Pre-commit hooks for drift detection (CI is sufficient)

---

## 11. Plan Documents

| Document | Model | Scope |
|---|---|---|
| [`phase-3-overview.md`](./phase-3-overview.md) | Multi-model synthesis | Master plan, entry/exit criteria, architecture decisions, file inventory |
| [`phase-3-stream-a-openapi-codegen.md`](./phase-3-stream-a-openapi-codegen.md) | GPT-5.4 | Stream A: FastAPI OpenAPI config, operation IDs, codegen pipeline, api-client package |
| [`phase-3-stream-b-frontend-migration.md`](./phase-3-stream-b-frontend-migration.md) | Sonnet 4.6 | Stream B: Feature-by-feature migration to generated client, types strategy |
| [`phase-3-stream-c-ci-contracts.md`](./phase-3-stream-c-ci-contracts.md) | Opus 4.6 | Stream C: CI drift detection, contract validation tests, developer workflow |
| [`phase-3-stream-d-performance-validation.md`](./phase-3-stream-d-performance-validation.md) | Sonnet 4.6 | Stream D: Graph performance, export validation, rescan semantics |
| [`phase-3-errata.md`](./phase-3-errata.md) | Multi-model review | Cross-review findings from GPT-5.4 + Sonnet 4.6 + Opus 4.6 |

---

## 12. Implementation Order

1. **Stream A first** (OpenAPI + Codegen) — produces the artifacts all other streams need
2. **Stream D in parallel with A** (Performance) — no dependency on codegen
3. **Streams B and C in parallel** after A completes — B migrates frontend, C adds CI checks
4. **Cross-stream validation** — run full CI pipeline after all streams merge
5. **Exit criteria verification** — manual + automated checks

Phase 2 proved the frontend works with handwritten types. Phase 3 replaces those types with a machine-enforced contract. Phase 4 hardens the system for production.
