# ArchLens Copilot Instructions

## Project shape
- ArchLens is a pnpm monorepo with `apps/api` (FastAPI backend), `apps/web` (React 19 + Vite frontend), `packages/api-client` (API client package), `infra/` (Docker assets), and `docs/` (plans and design notes).
- Keep changes scoped to the owning app or package. Avoid mixing frontend, backend, and infrastructure concerns in a single change unless the task explicitly requires it.
- For major features, refactors, or architectural work, prefer updating the relevant plan or design notes under `docs/` instead of creating ad-hoc top-level documentation.

## Backend conventions
- Backend code lives in `apps/api/src/archlens` and targets Python 3.11.
- Use FastAPI, async SQLAlchemy, Pydantic v2, and Alembic patterns already present in the repo.
- Keep API route handlers thin in `api/`; put business logic in `services/`, shared configuration and security code in `core/`, database code in `db/`, and request/response models in `schemas/`.
- Preserve strict typing compatible with `mypy` and formatting compatible with `ruff` (`line-length = 100`, double quotes, sorted imports).
- When changing persistence or schema behavior, add or update Alembic migrations and keep runtime DB settings separate from migration DB settings.

## Frontend conventions
- Frontend code lives in `apps/web/src` and uses React 19, TypeScript, Vite, Tailwind, shadcn/ui, and TanStack Query.
- Prefer feature-oriented organization under `features/`; keep reusable UI primitives in `components/ui`, shared layout/common pieces in `components/`, and cross-cutting utilities in `lib/` and `hooks/`.
- Use existing path aliases such as `@/components`, `@/lib`, and `@/hooks`.
- Prefer TanStack Query for API-backed server state instead of ad-hoc data fetching in component effects.

## Testing and verification
- Add or update tests for behavior changes: backend tests in `apps/api/tests` with `pytest`, frontend tests in `apps/web/src/test` or feature-adjacent test files with Vitest and Testing Library.
- Run the narrowest relevant checks first, then broader checks for touched areas.
- Prefer existing workspace commands from the repo root when possible: `pnpm api:test`, `pnpm api:lint`, `pnpm web:test`, and `pnpm web:lint`.
- For backend type checking, use `mypy src/` in `apps/api`. For frontend type checking, use `pnpm --filter @archlens/web exec tsc -b --noEmit`.

## Safety and generated code
- Do not hardcode credentials, tokens, or connection strings. Use `.env`/`.env.example` and preserve placeholder values in checked-in files.
- Treat `packages/api-client` as generated/scaffolded surface area; avoid manual edits there unless the task is specifically about client generation or package scaffolding.
- Follow existing Docker Compose and CI expectations rather than introducing parallel tooling unless there is a clear project-wide reason.

## Useful references
- `README.md` for setup, scripts, environment variables, and local development.
- `docs/implementation-plan.md` and `docs/impl-plan/` for architecture and phased delivery context.
- `.github/workflows/ci.yml` for the baseline lint, typecheck, test, and build expectations that changes should continue to satisfy.
