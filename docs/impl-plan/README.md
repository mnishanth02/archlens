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
