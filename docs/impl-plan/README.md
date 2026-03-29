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

## Multi-Model Validation

Each section was drafted by a different AI model and will be cross-reviewed:
- **Backend** (GPT-5.4): Precise dependency versions, exact code patterns
- **Frontend** (Claude Sonnet 4.6): React ecosystem expertise, gotcha register
- **Infrastructure** (Claude Opus 4.6): Docker, CI, operational concerns
- **Review**: Cross-model validation catches blind spots from any single model
