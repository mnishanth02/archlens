# ArchLens Phase 0 — Implementation Plan

> **Phase**: 0 (Foundation)
> **Goal**: Fully scaffolded, buildable, testable monorepo — zero business logic
> **Source of Truth**: [`docs/development-plan.md`](../development-plan.md)

---

## Plan Documents

| Document | Model Used | Scope |
|---|---|---|
| [`phase-0-overview.md`](./phase-0-overview.md) | Multi-model synthesis | Master plan: exit criteria, work streams, dependencies, validation checklist |
| [`phase-0-backend-scaffold.md`](./phase-0-backend-scaffold.md) | GPT-5.4 | Python/FastAPI/SQLAlchemy/Alembic/Pydantic — exact code patterns for every file |
| [`phase-0-frontend-scaffold.md`](./phase-0-frontend-scaffold.md) | Claude Sonnet 4.6 | React/Vite/shadcn/TanStack Query/React Router — 23 sections, bootstrap sequence, gotcha register |
| [`phase-0-infrastructure.md`](./phase-0-infrastructure.md) | Claude Opus 4.6 | Docker, CI, pnpm workspace, Dockerfiles, nginx, README — 5-layer dependency build order |
| [`phase-0-errata.md`](./phase-0-errata.md) | Multi-model review | 15 issues found by GPT-5.4 + Sonnet 4.6 + Opus 4.6 cross-review — **must be applied during implementation** |
| [`upgrade-frontend-toolchain-vite-plus-1.md`](./upgrade-frontend-toolchain-vite-plus-1.md) | GPT-5.4 | Focused upgrade plan for adopting Vite+ and refreshing frontend package baselines |

---

## How to Use This Plan

1. **Read the overview** (`phase-0-overview.md`) to understand the work streams and dependencies
2. **Dispatch parallel AI agents** following the 3 work streams:
   - **Stream A**: Root tooling + pnpm workspace + web scaffold (`phase-0-frontend-scaffold.md`)
   - **Stream B**: Python app scaffold + Alembic + canonical models (`phase-0-backend-scaffold.md`)
   - **Stream C**: Compose, Dockerfiles, CI, README, `.env.example` (`phase-0-infrastructure.md`)
3. **Validate exit criteria** from the overview document before declaring Phase 0 complete

## Exit Criteria (from Development Plan)

- [ ] `docker compose up` starts `db`, `api`, `worker`, and `web`
- [ ] `alembic upgrade head` runs automatically in the API start path
- [ ] `GET /api/v1/health/live` responds `{"status": "ok"}`
- [ ] `GET /api/v1/health/ready` responds with DB + worker status
- [ ] Worker heartbeat row is written to `app_settings`
- [ ] README explains local startup, migrations, tests, and first scan flow
- [ ] CI pipeline passes for both backend and frontend
- [ ] All golden test repo placeholder directories exist

---

# ArchLens Phase 1 — Implementation Plan

> **Phase**: 1 (Backend Core)
> **Goal**: Fully functional backend — Bitbucket scanning, dependency detection, graph persistence, REST APIs
> **Source of Truth**: [`docs/development-plan.md`](../development-plan.md) §5–§8

---

## Plan Documents

| Document | Model Used | Scope |
|---|---|---|
| [`phase-1-overview.md`](./phase-1-overview.md) | Multi-model synthesis | Master plan: schema migration, exit criteria, work streams, file inventory |
| [`phase-1-bitbucket-settings.md`](./phase-1-bitbucket-settings.md) | GPT-5.4 | Stream A: SCM connector, settings CRUD, Bitbucket project/repo catalog |
| [`phase-1-scan-orchestration.md`](./phase-1-scan-orchestration.md) | Sonnet 4.6 | Stream B: Scan CRUD, worker loop, APScheduler, SSE progress streaming |
| [`phase-1-stream-c-graph-service.md`](./phase-1-stream-c-graph-service.md) | Opus 4.6 | Stream C: Graph upsert, subgraph query, curation, CSV/JSON export |
| [`phase-1-stream-d-analysis-pipeline.md`](./phase-1-stream-d-analysis-pipeline.md) | Sonnet 4.6 | Stream D: Analysis pipeline, secret scrubbing, golden test fixtures |
| [`phase-1-errata.md`](./phase-1-errata.md) | Multi-model review | Cross-review findings from GPT-5.4 + Sonnet 4.6 + Opus 4.6 |

## How to Use This Plan

1. **Read the overview** (`phase-1-overview.md`) to understand the schema migration, work streams, and dependencies
2. **Run schema migration first** — all streams depend on the canonical schema alignment
3. **Dispatch parallel AI agents** following the 4 work streams:
   - **Stream A**: Bitbucket connector + settings CRUD (`phase-1-bitbucket-settings.md`)
   - **Stream B**: Scan orchestration + worker + SSE (`phase-1-scan-orchestration.md`)
   - **Stream C**: Graph persistence + query + export (`phase-1-stream-c-graph-service.md`)
   - **Stream D**: Analysis pipeline + golden tests (`phase-1-stream-d-analysis-pipeline.md`)
4. **Validate exit criteria** from the overview document before declaring Phase 1 complete

## Exit Criteria (from Development Plan §5)

- [ ] A real scan can be created from the API
- [ ] Worker clones repos, analyzes them, and persists nodes/edges
- [ ] Failed repos can be retried within the same scan ID
- [ ] Secret-bearing files are skipped and warnings appear in `scan_repo_status`
- [ ] Scan progress streams over SSE
- [ ] Golden backend integration tests pass

---

# ArchLens Phase 2 — Implementation Plan

> **Phase**: 2 (Frontend Core)
> **Goal**: Fully functional web UI — settings, scan management with SSE, interactive graph explorer, detail panels, curation, export
> **Source of Truth**: [`docs/development-plan.md`](../development-plan.md) §5–§9

---

## Plan Documents

| Document | Model Used | Scope |
|---|---|---|
| [`phase-2-overview.md`](./phase-2-overview.md) | Multi-model synthesis | Master plan: entry/exit criteria, shared types, shadcn installs, patterns, file inventory, conventions |
| [`phase-2-stream-a-settings-shell.md`](./phase-2-stream-a-settings-shell.md) | GPT-5.4 | Stream A: Settings page, Bitbucket config form, test connection, auth refinements |
| [`phase-2-stream-b-scan-management.md`](./phase-2-stream-b-scan-management.md) | Sonnet 4.6 | Stream B: Scan list, create dialog, SSE progress, retry, repo status table |
| [`phase-2-stream-c-graph-explorer.md`](./phase-2-stream-c-graph-explorer.md) | Opus 4.6 | Stream C: Graph canvas, search, filters, legend, expand-on-demand, tooltips |
| [`phase-2-stream-d-panels-export.md`](./phase-2-stream-d-panels-export.md) | Sonnet 4.5 | Stream D: Node/edge detail panels, curation with optimistic updates, export modal |
| [`phase-2-errata.md`](./phase-2-errata.md) | Multi-model review | 21 cross-stream issues found by GPT-5.4 + Sonnet 4.6 + Opus 4.6 — **must be applied during implementation** |

## How to Use This Plan

1. **Read the overview** (`phase-2-overview.md`) to understand shared types, patterns, and dependencies
2. **Apply errata first** — all stream implementations must incorporate the fixes in `phase-2-errata.md`
3. **Dispatch parallel AI agents** following the 4 work streams:
   - **Stream A**: Settings page + auth (`phase-2-stream-a-settings-shell.md`)
   - **Stream B**: Scan management + SSE (`phase-2-stream-b-scan-management.md`)
   - **Stream C**: Graph explorer + search + filters (`phase-2-stream-c-graph-explorer.md`)
   - **Stream D**: Detail panels + curation + export (`phase-2-stream-d-panels-export.md`)
4. **Validate exit criteria** from the overview document before declaring Phase 2 complete

## Exit Criteria (from Development Plan §5)

- [ ] Settings page saves and loads Bitbucket configuration
- [ ] Test Connection button works and displays results
- [ ] Scan list displays with pagination, create scan dialog works
- [ ] SSE progress updates the scan detail view in real time
- [ ] Graph renders nodes and edges with correct colors and labels
- [ ] Search and filter controls affect the displayed graph
- [ ] Node and edge detail panels open in sheets with full data
- [ ] Edge curation (confirm/reject) works with optimistic UI
- [ ] Export modal downloads CSV/JSON for the current graph
- [ ] All 68+ named test cases pass

---

## Multi-Model Validation

Each section was drafted by a different AI model and cross-reviewed by all three:
- **Stream A** (GPT-5.4): Settings precision, form validation patterns
- **Stream B** (Claude Sonnet 4.6): SSE streaming, real-time cache updates
- **Stream C** (Claude Opus 4.6): Graph rendering, force-graph integration, filter encoding
- **Stream D** (Claude Sonnet 4.5): Panel UX, curation optimistic updates, export
- **Review**: Cross-model validation by GPT-5.4 + Sonnet 4.6 + Opus 4.6 caught 21 issues (7 critical, 6 important, 8 minor)

---

# ArchLens Phase 3 — Implementation Plan

> **Phase**: 3 (Integration and Contracts)
> **Goal**: Type-safe API client via OpenAPI codegen, CI drift detection, contract tests, performance tuning
> **Source of Truth**: [`docs/development-plan.md`](../development-plan.md) §5, §8–§9

---

## Plan Documents

| Document | Model Used | Scope |
|---|---|---|
| [`phase-3-overview.md`](./phase-3-overview.md) | Multi-model synthesis | Master plan: deliverables, entry/exit criteria, tech stack, work streams, architecture decisions, file inventory |
| [`phase-3-stream-a-openapi-codegen.md`](./phase-3-stream-a-openapi-codegen.md) | GPT-5.4 | Stream A: FastAPI OpenAPI cleanup, operation IDs, tag splitting, export script, `@archlens/api-client` package |
| [`phase-3-stream-b-frontend-migration.md`](./phase-3-stream-b-frontend-migration.md) | Sonnet 4.6 | Stream B: Feature-by-feature migration from hand-written `api.ts` to generated `openapi-fetch` client |
| [`phase-3-stream-c-ci-contracts.md`](./phase-3-stream-c-ci-contracts.md) | Opus 4.6 | Stream C: CI pipeline changes, OpenAPI drift detection, schema contract tests, response envelope validation |
| [`phase-3-stream-d-performance-validation.md`](./phase-3-stream-d-performance-validation.md) | Sonnet 4.6 | Stream D: Graph query optimization, evidence truncation, export validation, rescan semantics |
| [`phase-3-errata.md`](./phase-3-errata.md) | Multi-model review | 35 cross-stream issues found by GPT-5.4 + Sonnet 4.6 + Opus 4.6 — **must be applied during implementation** |

## How to Use This Plan

1. **Read the overview** (`phase-3-overview.md`) to understand architecture decisions, tech stack, and dependencies
2. **Read the errata first** — all stream implementations must incorporate the 35 fixes in `phase-3-errata.md`
3. **Apply errata E3, E4, E5 before starting** — these resolve export script conflicts, codegen pipeline ownership, and error envelope normalization
4. **Recommended implementation order**:
   - **Stream D schema changes** (evidence truncation, new fields) — merge first
   - **Stream A** (OpenAPI cleanup + codegen) — depends on Stream D schemas
   - **Stream C** (CI drift checks + contract tests) — can run in parallel with Stream A
   - **Stream B** (frontend migration) — depends on Stream A delivering generated types
5. **Validate exit criteria** from the overview document before declaring Phase 3 complete

## Key Architecture Decisions

- **`openapi-fetch` over `openapi-react-query`**: Preserves existing TanStack Query hooks and query key factories that drive SSE cache invalidation
- **Committed schema + committed types**: Both `openapi.json` and `schema.d.ts` committed to repo for CI drift detection
- **Incremental migration**: Feature-by-feature (auth → settings → scans → nodes → edges → graph), not big-bang
- **SSE stays hand-written**: `openapi-fetch` doesn't support `text/event-stream`; SSE endpoint excluded via `include_in_schema=False`
- **Evidence truncation**: List views return `evidence_count` + preview only; full evidence on-demand in detail panels

## Exit Criteria (from Development Plan §5)

- [ ] `openapi.json` committed, CI drift check passes
- [ ] `schema.d.ts` generated and committed in `packages/api-client`
- [ ] All frontend features migrated from `api.ts` to generated `openapi-fetch` client
- [ ] Contract tests validate all endpoint paths, tags, and response shapes
- [ ] Error responses conform to `{ error: { code, message, details, request_id } }` envelope
- [ ] Graph query performance meets targets (subgraph <500ms, neighbors <200ms)
- [ ] Evidence truncation reduces list payload by ≥70%
- [ ] Old `apps/web/src/lib/api.ts` deleted

## Multi-Model Validation

Each section was drafted by a different AI model and cross-reviewed by all three:
- **Stream A** (GPT-5.4): OpenAPI configuration, operation IDs, codegen pipeline
- **Stream B** (Claude Sonnet 4.6): Frontend migration patterns, error handling, type extraction
- **Stream C** (Claude Opus 4.6): CI drift detection, contract testing, cross-platform scripting
- **Stream D** (Claude Sonnet 4.6): Performance optimization, schema evolution, export validation
- **Review**: Cross-model validation by GPT-5.4 + Sonnet 4.6 + Opus 4.6 caught 35 issues (8 critical, 15 important, 12 minor)

---

# ArchLens Phase 4 — Implementation Plan

> **Phase**: 4 (Production Readiness)
> **Goal**: Harden observability, security, CI, and documentation to make ArchLens deployable, operable, and handoff-ready
> **Source of Truth**: [`docs/development-plan.md`](../development-plan.md) §5, §10–§14

---

## Plan Documents

| Document | Model Used | Scope |
|---|---|---|
| [`phase-4-overview.md`](./phase-4-overview.md) | Multi-model synthesis | Master plan: codebase audit, entry/exit criteria, work streams, file ownership, risk classification, validation checklist |
| [`phase-4-stream-a-observability.md`](./phase-4-stream-a-observability.md) | GPT-5.4 | Stream A: Global exception handler, error envelope standardization, scan logging, frontend error boundary |
| [`phase-4-stream-b-security.md`](./phase-4-stream-b-security.md) | Claude Sonnet 4.6 | Stream B: Security controls test suite — encryption, startup guards, SSRF, secret scrubbing, auth validation |
| [`phase-4-stream-c-ci-testing.md`](./phase-4-stream-c-ci-testing.md) | Claude Opus 4.6 | Stream C: Coverage enforcement, golden repo fixtures, integration tests, CI smoke test, code splitting |
| [`phase-4-stream-d-docs-runbooks.md`](./phase-4-stream-d-docs-runbooks.md) | Claude Sonnet 4.6 | Stream D: Production compose, deployment guide, backup/restore, operational runbook, smoke test checklist |
| [`phase-4-errata.md`](./phase-4-errata.md) | Multi-model review | 25 issues found by GPT-5.4 + Sonnet 4.6 + Opus 4.6 cross-review — **must be applied during implementation** |

## How to Use This Plan

1. **Read the overview** (`phase-4-overview.md`) to understand the codebase audit, work streams, and file ownership
2. **Read the errata first** — all stream implementations must incorporate the 25 fixes in `phase-4-errata.md`
3. **Apply critical errata before starting** — E1–E8 resolve endpoint mismatches, SQL errors, CI risks, and file conflicts
4. **Dispatch parallel AI agents** following the 4 work streams:
   - **Stream A**: Observability & health (`phase-4-stream-a-observability.md`)
   - **Stream B**: Security validation tests (`phase-4-stream-b-security.md`)
   - **Stream C**: CI hardening & testing (`phase-4-stream-c-ci-testing.md`)
   - **Stream D**: Documentation & runbooks (`phase-4-stream-d-docs-runbooks.md`)
5. **Validate exit criteria** from the overview document before declaring Phase 4 complete

## Key Design Decisions

- **No new runtime dependencies**: All work uses existing libraries (structlog, pytest-cov, vitest v8 coverage)
- **Test-only changes in Stream B**: Security validation adds tests, not source code changes
- **Coverage ratchet**: Measure baseline first, set thresholds at current + 5%, increase as tests are added
- **Practical documentation**: Target audience is a new developer or AI agent — not security auditors

## Exit Criteria (from Development Plan §5)

- [ ] Success criteria in §14 are met or explicitly assessed
- [ ] Compose deployment is reproducible (`git clone` → `.env` → `docker compose up` → healthy)
- [ ] Docs are complete enough for handoff to a new developer or AI agent
- [ ] All error responses include `request_id` and conform to error envelope
- [ ] Coverage thresholds enforced and passing in CI
- [ ] All 9 golden repo tests pass with real fixture files
- [ ] Smoke test checklist executed and signed off
- [ ] Backup/restore procedure tested

## Multi-Model Validation

Each section was drafted by a different AI model and cross-reviewed by all three:
- **Stream A** (GPT-5.4): Observability hardening, error handling, frontend error boundary
- **Stream B** (Claude Sonnet 4.6): Security test suite, controls validation, encryption testing
- **Stream C** (Claude Opus 4.6): CI pipeline, coverage enforcement, golden fixtures, integration tests
- **Stream D** (Claude Sonnet 4.6): Production deployment, backup/restore, runbooks, smoke checklist
- **Review**: Cross-model validation by GPT-5.4 + Sonnet 4.6 + Opus 4.6 caught 25 issues (8 critical, 10 important, 7 minor)
