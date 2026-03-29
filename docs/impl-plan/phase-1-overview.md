# Phase 1 — Overview & Master Plan

> **Phase**: 1 (Backend Core)
> **Goal**: Fully functional backend that can scan Bitbucket repos, detect dependencies, persist an architecture graph, and serve it via REST APIs
> **Prerequisite**: Phase 0 complete (all exit criteria verified)
> **Source of truth**: `docs/development-plan.md` §5 (Phase 1), §6 (Work Streams), §7-8 (Features & API)

---

## 1. What Phase 1 Delivers

Phase 1 fills the Phase 0 skeleton with backend business logic across four parallel work streams. By the end of Phase 1, a user can configure Bitbucket credentials, trigger a scan, watch progress over SSE, and query the resulting architecture graph via REST APIs.

### Deliverables

| # | Deliverable | Stream | Document |
|---|---|---|---|
| 1 | SCM connector abstraction + Bitbucket DC client | A | [Bitbucket + Settings](./phase-1-bitbucket-settings.md) |
| 2 | Encrypted credential storage + settings CRUD | A | [Bitbucket + Settings](./phase-1-bitbucket-settings.md) |
| 3 | Bitbucket project/repo catalog endpoints | A | [Bitbucket + Settings](./phase-1-bitbucket-settings.md) |
| 4 | Scan CRUD endpoints (create, list, detail, retry) | B | [Scan Orchestration](./phase-1-scan-orchestration.md) |
| 5 | Background worker with job claiming + repo processing | B | [Scan Orchestration](./phase-1-scan-orchestration.md) |
| 6 | APScheduler integration for cron-based scans | B | [Scan Orchestration](./phase-1-scan-orchestration.md) |
| 7 | SSE endpoint for live scan progress | B | [Scan Orchestration](./phase-1-scan-orchestration.md) |
| 8 | Graph node/edge upsert from analysis results | C | [Graph Service](./phase-1-stream-c-graph-service.md) |
| 9 | Subgraph query + neighbor expansion endpoints | C | [Graph Service](./phase-1-stream-c-graph-service.md) |
| 10 | Edge curation (confirm/reject) + CSV/JSON export | C | [Graph Service](./phase-1-stream-c-graph-service.md) |
| 11 | Spring Boot analysis pipeline (Feign, RestTemplate, DB, Kafka, cloud) | D | [Analysis Pipeline](./phase-1-stream-d-analysis-pipeline.md) |
| 12 | Secret scrubbing via detect-secrets | D | [Analysis Pipeline](./phase-1-stream-d-analysis-pipeline.md) |
| 13 | Evidence collection + confidence scoring | D | [Analysis Pipeline](./phase-1-stream-d-analysis-pipeline.md) |
| 14 | Golden repo test fixtures (9 repos) + integration tests | D | [Analysis Pipeline](./phase-1-stream-d-analysis-pipeline.md) |
| 15 | Schema migration to align Phase 0 models with canonical DDL | Cross-cutting | This document §3 |

---

## 2. Exit Criteria

Phase 1 is complete when ALL of these are verified:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | A real scan can be created from the API | `POST /api/v1/scans` with valid Bitbucket settings returns 201 + scan ID |
| 2 | Worker clones repos, analyzes them, and persists nodes/edges | Query `nodes` and `edges` tables after scan completes; verify rows match golden expectations |
| 3 | Failed repos can be retried within the same scan ID | `POST /api/v1/scans/{id}/retry` re-enqueues failed repos; worker processes them |
| 4 | Secret-bearing files are skipped and warnings appear in `scan_repo_status` | Run scan against `secrets-in-config` golden repo; verify skip + warning in status JSON |
| 5 | Scan progress streams over SSE | `GET /api/v1/scans/{id}/events` returns `text/event-stream` with progress events |
| 6 | Golden backend integration tests pass | `cd apps/api && pytest tests/golden/ -v` — all tests green |

---

## 3. Schema Migration (Critical Pre-requisite)

This is the **first** thing to implement before any stream begins. The Phase 0 ORM models use placeholder enum values that differ from the canonical DDL in `development-plan.md` §3.

### Gap Summary

| Table.field | Phase 0 | Canonical | Change |
|---|---|---|---|
| `scan_jobs.status` | `pending/running/completed/failed` | `queued/running/succeeded/failed/partial` | Enum replacement + data migration |
| `scan_jobs.trigger_type` | `manual/scheduled/webhook` | `manual/scheduled/retry` | Enum replacement |
| `scan_repo_status.status` | `pending/cloning/scanning/done/error` | `queued/running/succeeded/failed` | Enum replacement + data migration |
| `edges.type` | `calls/publishes/subscribes/connects/depends_on` | `CONTAINS/CALLS/USES_DB/PUBLISHES_TO/CONSUMES_FROM/USES_CLOUD_RESOURCE` | Full enum replacement |
| `edges.status` | `active/removed/suspected` | `discovered/confirmed/rejected` | Enum replacement + data migration |
| `node_aliases.source` | `manifest/import/annotation/manual` | `canonical/config/repo/module/match-rule/manual` | Full enum replacement |
| `scan_jobs.name` | `VARCHAR(255) NOT NULL` | `TEXT NULL` | Type + nullability |
| Multiple columns | `VARCHAR(255)` | `TEXT` | Type widening (safe in PG) |
| `nodes.repo_id` | No FK | FK → `nodes(id)` | Add FK |
| `scan_repo_status.retries` | No CHECK | `CHECK (0..3)` | Add constraint |
| Missing indexes | — | `idx_nodes_name_lower`, `idx_edges_confidence` | Add indexes |

### Migration Strategy

1. **Single Alembic migration**: `202603290100_phase1_canonical_schema_alignment.py`
2. **Execution order**: Drop old constraints → Update data values → Alter column types/defaults → Add new constraints (`NOT VALID`) → Validate → Add missing indexes
3. **Safe for empty databases**: Phase 0 just scaffolded; unlikely to have real data. Migration includes safe data value mapping regardless.
4. **Data value mapping** for any existing rows:

   ```sql
   -- scan_jobs.status
   UPDATE scan_jobs SET status = 'queued' WHERE status = 'pending';
   UPDATE scan_jobs SET status = 'succeeded' WHERE status = 'completed';

   -- scan_repo_status.status
   UPDATE scan_repo_status SET status = 'queued' WHERE status = 'pending';
   UPDATE scan_repo_status SET status = 'succeeded' WHERE status = 'done';
   UPDATE scan_repo_status SET status = 'failed' WHERE status = 'error';

   -- edges.type (lowercase → UPPER_CASE canonical)
   UPDATE edges SET type = 'CALLS' WHERE type = 'calls';
   UPDATE edges SET type = 'PUBLISHES_TO' WHERE type = 'publishes';
   -- ... etc.

    -- edges.status
    UPDATE edges SET status = 'discovered' WHERE status = 'active';
    UPDATE edges SET status = 'rejected' WHERE status = 'removed';
    -- 'suspected' → 'discovered' (no curated data exists yet)
    UPDATE edges SET status = 'discovered' WHERE status = 'suspected';
   ```

### ORM Model Updates

After migration runs, update `db/models.py` to match canonical enum values. This must happen **atomically** with the migration — same commit, same PR.

---

## 4. Work Streams & Parallel Execution

| Stream | Agent Model | Dependencies | Files Created |
|---|---|---|---|
| Schema Migration | Any | None (runs first) | Alembic migration + `models.py` update |
| A: Bitbucket + Settings | GPT-5.4 | Schema migration | `scm.py`, `bitbucket.py`, `settings.py` routes, `bitbucket.py` routes, `settings.py` schemas |
| B: Scan Orchestration | Sonnet 4.6 | Schema migration; worker integration depends on Stream A (repo expansion) + Stream D (`analyze_repo`) | `scans.py` routes, `scanning.py`, `worker.py`, `sse.py`, `scans.py` schemas |
| C: Graph Service | Opus 4.6 | Schema migration | `graph.py` routes, `graph.py` service, `graph.py` schemas |
| D: Analysis Pipeline | Sonnet 4.6 | Schema migration; Stream C graph upsert function signatures | `pipeline.py`, golden test fixtures + test files |

### Dependency Graph

```
Schema Migration (must be first)
    ├── Stream A (Bitbucket + Settings)
    ├── Stream C (Graph Service)
    │       └── Stream D (Analysis Pipeline) — depends on C's graph upsert signatures
    └── Stream B (routes/schemas/SSE)
            └── Worker integration — depends on A for repo expansion and D for analyze_repo()
```

**Parallel execution notes:**

- Streams A and C can start immediately after schema migration and run **truly in parallel**.
- Stream D can start once Stream C's graph upsert function signatures are defined; it does **not** need Stream C fully complete.
- Stream B's route/schema/SSE work can proceed in parallel right after schema migration.
- Only Stream B's worker integration depends on A (`BitbucketDCConnector` for repo expansion) and D (`analyze_repo` for processing).

---

## 5. Technology Stack Additions

All dependencies are already installed in Phase 0. No new packages required.

| Technology | Version | Purpose | Stream |
|---|---|---|---|
| httpx | 0.28.1 (already installed) | Bitbucket DC REST API client | A |
| cryptography/Fernet | 46.0.6 (already installed) | PAT encryption/decryption | A |
| apscheduler | 3.11.2 (already installed) | Scheduled scan execution | B |
| detect-secrets | 1.5.0 (already installed) | Secret scrubbing in analysis | D |
| PyYAML | transitive dep | `application.yml` parsing | D |
| respx | 0.22.0 (dev dep, already installed) | HTTP mocking for Bitbucket tests | A |

---

## 6. Plan Documents

| Document | Model | Scope |
|---|---|---|
| [`phase-1-overview.md`](./phase-1-overview.md) | Multi-model synthesis | Master plan, schema migration, exit criteria, work streams |
| [`phase-1-bitbucket-settings.md`](./phase-1-bitbucket-settings.md) | GPT-5.4 | Stream A: SCM connector, settings CRUD, Bitbucket catalog |
| [`phase-1-scan-orchestration.md`](./phase-1-scan-orchestration.md) | Sonnet 4.6 | Stream B: Scan APIs, worker loop, scheduler, SSE |
| [`phase-1-stream-c-graph-service.md`](./phase-1-stream-c-graph-service.md) | Opus 4.6 | Stream C: Graph upsert, query, curation, export |
| [`phase-1-stream-d-analysis-pipeline.md`](./phase-1-stream-d-analysis-pipeline.md) | Sonnet 4.6 | Stream D: Analysis pipeline, golden tests |
| [`phase-1-errata.md`](./phase-1-errata.md) | Multi-model review | Cross-review findings from GPT-5.4 + Sonnet 4.6 + Opus 4.6 |

---

## 7. File Inventory

### New files (~15)

- `apps/api/src/archlens/services/scm.py` — SCM connector abstraction
- `apps/api/src/archlens/services/bitbucket.py` — Bitbucket DC client
- `apps/api/src/archlens/services/scanning.py` — Scan lifecycle service
- `apps/api/src/archlens/services/worker.py` — Background worker loop
- `apps/api/src/archlens/services/sse.py` — SSE event bus + DB poll
- `apps/api/src/archlens/services/graph.py` — Graph persistence + query
- `apps/api/src/archlens/services/analysis/pipeline.py` — Analysis pipeline
- `apps/api/src/archlens/api/routes/settings.py` — Settings CRUD endpoints
- `apps/api/src/archlens/api/routes/bitbucket.py` — Bitbucket catalog endpoints
- `apps/api/src/archlens/api/routes/scans.py` — Scan lifecycle endpoints
- `apps/api/src/archlens/api/routes/graph.py` — Graph query + curation endpoints
- `apps/api/src/archlens/schemas/settings.py` — Settings request/response models
- `apps/api/src/archlens/schemas/scans.py` — Scan request/response models
- `apps/api/src/archlens/schemas/graph.py` — Graph request/response models
- `apps/api/src/archlens/db/migrations/versions/202603290100_phase1_canonical_schema_alignment.py` — Schema alignment migration

### Modified files (~3)

- `apps/api/src/archlens/main.py` — Add routers, bootstrap settings
- `apps/api/src/archlens/worker_main.py` — Replace heartbeat-only loop with full worker
- `apps/api/src/archlens/db/models.py` — Update CHECK constraint enum values

### Test files (~20+)

- Unit tests for each service module
- API tests for each route file
- Golden repo test files + fixture content
- Updated `conftest.py` with new fixtures

### Golden repo fixtures (~9 directories)

- `testdata/golden-repos/single-service-feign/` — Feign client detection
- `testdata/golden-repos/resttemplate-config-url/` — RestTemplate + config URL
- `testdata/golden-repos/webclient-external/` — WebClient external call
- `testdata/golden-repos/datasource-postgres/` — DataSource + PostgreSQL
- `testdata/golden-repos/kafka-producer-consumer/` — Kafka producer/consumer
- `testdata/golden-repos/multi-module-monorepo/` — Multi-module Maven repo
- `testdata/golden-repos/ambiguous-low-confidence/` — Low-confidence edge case
- `testdata/golden-repos/secrets-in-config/` — Secret scrubbing validation
- `testdata/golden-repos/cloud-resource-stub/` — Cloud resource detection

---

## 8. Conventions & Rules (Phase 1 Specific)

These rules supplement the Phase 0 conventions and are **non-negotiable** for Phase 1:

1. All new route files must be registered in `main.py` under `/api/v1`
2. All endpoints require `Depends(get_current_user)` except health endpoints
3. Pagination follows the common envelope: `{"items": [...], "page": N, "page_size": N, "total": N}`
4. Error responses use `{"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}`
5. All service functions are `async` and accept `AsyncSession` as parameter
6. No business logic in route handlers — delegate to service functions
7. One analysis file only: `services/analysis/pipeline.py`
8. `curated_by` always from auth token, never from request body
9. Tests use existing conftest fixtures (`client`, `db_session`)

---

## 9. Risk Mitigations

| Risk | Mitigation |
|---|---|
| Schema migration breaks existing data | Phase 0 has no real data; migration includes safe data mapping regardless |
| Bitbucket DC API version differences | Version check in connection test; stick to stable v1 REST API |
| SSE across separate processes | API polls DB for state changes; documented latency tradeoff |
| Worker crash mid-scan | Stale job recovery on startup; heartbeat monitoring |
| detect-secrets false positives | File-level skip only; repo scan continues |
| Large golden repo fixtures | Minimal but realistic file contents |

---

## 10. What Phase 1 Does NOT Include

These are explicitly deferred — do not implement:

- ❌ Frontend integration (Phase 2)
- ❌ OpenAPI client generation (Phase 3)
- ❌ Full IaC parsing (out of MVP scope)
- ❌ Shared config repo resolution (deferred)
- ❌ Multi-SCM support (only Bitbucket DC)
- ❌ SSO / JWT auth (MVP uses shared token)
- ❌ Migration wave planning

Phase 0 proved the skeleton works. Phase 1 fills it with backend logic. Phase 2 fills it with frontend.
