---
goal: Adopt Vite+ for the frontend toolchain and refresh frontend/backend library baselines to current stable releases
version: 1.0
date_created: 2026-03-29
last_updated: 2026-03-29
owner: GitHub Copilot
tags: [upgrade, frontend, tooling, vite-plus, dependencies]
---

# Introduction

This plan captures the upgrade work needed to move ArchLens Phase 0 planning from a plain Vite 6 / Vitest 2 assumption to a Vite+ based workflow backed by Vite 8 and Vitest 4.1+, while also refreshing the documented Python and TypeScript dependency baselines to the latest stable releases checked on 2026-03-29.

## 1. Requirements & Constraints

- **REQ-001**: Replace the outdated `Vite 6.x` recommendation in Phase 0 planning with a Vite+ recommendation.
- **REQ-002**: Preserve the existing frontend file layout based on `vite.config.ts`, `@vitejs/plugin-react`, and `@tailwindcss/vite` unless a later task explicitly redesigns it.
- **REQ-003**: Refresh documented package versions using live upstream registry metadata rather than model memory.
- **REQ-004**: Keep the monorepo structure unchanged: `apps/web` and `packages/api-client` remain the only pnpm workspace packages.
- **REQ-005**: Ensure any Vite+ recommendation remains compatible with Docker, CI, and shadcn/ui initialization steps.
- **CON-001**: Do not introduce business logic changes; this is a tooling and documentation upgrade only.
- **CON-002**: Do not partially rewrite CI/Docker/package scripts to `vp` unless the surrounding docs are updated coherently in the same change set.
- **GUD-001**: Prefer stable releases over alpha releases when the feature is not yet wired into runtime behavior.
- **GUD-002**: Keep the plan deterministic and implementation-ready for AI agents.

## 2. Implementation Steps

### Implementation Phase 1

- GOAL-001: Refresh the Phase 0 source-of-truth documents so they stop advertising stale library versions.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-001 | Update `docs/impl-plan/phase-0-overview.md` technology tables with current stable library baselines and a Vite+ recommendation | ✅ | 2026-03-29 |
| TASK-002 | Update `docs/impl-plan/phase-0-frontend-scaffold.md` exact dependency pins to current npm releases | ✅ | 2026-03-29 |
| TASK-003 | Update `docs/impl-plan/phase-0-backend-scaffold.md` exact dependency pins to current PyPI releases | ✅ | 2026-03-29 |

### Implementation Phase 2

- GOAL-002: Define the concrete migration path from the existing Vite-centric plan to a Vite+ workflow.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-004 | Record the Vite+ adoption strategy in a dedicated implementation plan instead of scattering partial migration notes across unrelated sections | ✅ | 2026-03-29 |
| TASK-005 | Capture the recommended Vite+ creation/migration flow: `vp create vite -- --template react-ts` for fresh scaffolds or `vp migrate --no-interactive` for existing Vite apps | ✅ | 2026-03-29 |
| TASK-006 | Note that full adoption should consolidate command usage, CI setup, and test configuration coherently before removing plain `vite` / `vitest` assumptions | ✅ | 2026-03-29 |

### Implementation Phase 3

- GOAL-003: Identify the exact follow-up edits needed if the repository decides to fully standardize on Vite+ execution semantics.

| Task | Description | Completed | Date |
|------|-------------|-----------|------|
| TASK-007 | Update `apps/web/package.json` scaffolding guidance to prefer `vp dev`, `vp check`, `vp test`, and `vp build` |  |  |
| TASK-008 | Merge any standalone `vitest.config.ts` guidance into the `test` block in `vite.config.ts` per Vite+ docs |  |  |
| TASK-009 | Update CI guidance to evaluate `voidzero-dev/setup-vp@v1` and replace manual Node/package-manager caching if the project adopts `vp` end-to-end |  |  |

## 3. Alternatives

- **ALT-001**: Keep plain Vite and only bump from Vite 6 to Vite 8. Rejected because the user explicitly asked to evaluate Vite+ rather than only a version bump.
- **ALT-002**: Fully rewrite every frontend, Docker, and CI instruction immediately. Rejected for now because that would be a much larger, cross-document migration and risks leaving the Phase 0 plan in a half-converted state if not done atomically.
- **ALT-003**: Leave all versions untouched and defer the review. Rejected because multiple documented pins were materially behind current stable releases.

## 4. Dependencies

- **DEP-001**: Vite+ docs: Getting Started, Create, Migrate, Install, Dev, Check, Test, and CI pages on `viteplus.dev`
- **DEP-002**: npm registry metadata for frontend packages
- **DEP-003**: PyPI metadata for backend packages
- **DEP-004**: Existing Phase 0 docs under `docs/impl-plan/`

## 5. Files

- **FILE-001**: `docs/impl-plan/phase-0-overview.md` — master stack table and Phase 0 framing
- **FILE-002**: `docs/impl-plan/phase-0-frontend-scaffold.md` — exact frontend dependency versions and Vite+ note
- **FILE-003**: `docs/impl-plan/phase-0-backend-scaffold.md` — exact backend dependency versions
- **FILE-004**: `docs/impl-plan/README.md` — plan index entry for this upgrade
- **FILE-005**: `docs/impl-plan/upgrade-frontend-toolchain-vite-plus-1.md` — this implementation plan

## 6. Testing

- **TEST-001**: Verify all changed markdown files remain internally consistent and reference valid local document paths.
- **TEST-002**: Re-run workspace searches for stale `Vite 6.x`, `Vitest 2.x`, and superseded exact dependency pins in Phase 0 docs.
- **TEST-003**: When the actual scaffold is generated later, validate with `vp install`, `vp check`, `vp test`, and `vp build` if Vite+ is adopted end-to-end.

## 7. Risks & Assumptions

- **RISK-001**: Vite+ is still early (`vite-plus` `0.1.x`), so a full runtime migration should be applied in one coherent pass across app scripts, CI, and Docker.
- **RISK-002**: Some ecosystem docs still assume direct `vite` / `vitest` usage, so Phase 0 should keep the Vite-compatible config shape even if `vp` becomes the preferred command surface.
- **ASSUMPTION-001**: The project prefers current stable package baselines over older, known-good pins during the planning phase.
- **ASSUMPTION-002**: The repository owners want the Vite+ adoption documented now, even if the full execution-path migration happens in a later change set.

## 8. Related Specifications / Further Reading

- `docs/impl-plan/phase-0-overview.md`
- `docs/impl-plan/phase-0-frontend-scaffold.md`
- `docs/impl-plan/phase-0-backend-scaffold.md`
- https://viteplus.dev/guide/
- https://viteplus.dev/guide/create
- https://viteplus.dev/guide/migrate
- https://viteplus.dev/guide/install
- https://viteplus.dev/guide/check
- https://viteplus.dev/guide/test
- https://viteplus.dev/guide/ci