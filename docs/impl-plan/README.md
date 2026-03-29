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

## Multi-Model Validation

Each section was drafted by a different AI model and will be cross-reviewed:
- **Backend** (GPT-5.4): Precise dependency versions, exact code patterns
- **Frontend** (Claude Sonnet 4.6): React ecosystem expertise, gotcha register
- **Infrastructure** (Claude Opus 4.6): Docker, CI, operational concerns
- **Review**: Cross-model validation catches blind spots from any single model
