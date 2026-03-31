# Phase 4 — Overview & Master Plan

> **Phase**: 4 (Production Readiness)
> **Goal**: Harden observability, security, CI, and documentation to make ArchLens deployable, operable, and handoff-ready
> **Prerequisite**: Phase 3 complete (all exit criteria verified)
> **Source of truth**: `docs/development-plan.md` §5 (Phase 4), §10–§14

---

## 1. What Phase 4 Delivers

Phase 4 is not a feature phase — it closes the gap between "it works on my machine" and "a new developer or AI agent can deploy, operate, and troubleshoot this system independently." Every deliverable either hardens existing behavior or creates operational documentation.

### Deliverables

| # | Deliverable | Stream | Document |
|---|---|---|---|
| 1 | Global exception handler with standardized error envelope | A | [Observability & Health](./phase-4-stream-a-observability.md) |
| 2 | Error response consistency across all routes (request_id everywhere) | A | [Observability & Health](./phase-4-stream-a-observability.md) |
| 3 | Enhanced scan/repo logging (project_key, repo_id, stage, duration_ms) | A | [Observability & Health](./phase-4-stream-a-observability.md) |
| 4 | Scan completion metrics logging | A | [Observability & Health](./phase-4-stream-a-observability.md) |
| 5 | Frontend error boundary and environment variable validation | A | [Observability & Health](./phase-4-stream-a-observability.md) |
| 6 | Security audit verification (all §12 controls validated) | B | [Security Validation](./phase-4-stream-b-security.md) |
| 7 | Settings encryption round-trip test | B | [Security Validation](./phase-4-stream-b-security.md) |
| 8 | Secret scrubbing integration test with golden fixture | B | [Security Validation](./phase-4-stream-b-security.md) |
| 9 | Startup guard tests (missing/placeholder token rejection) | B | [Security Validation](./phase-4-stream-b-security.md) |
| 10 | Coverage thresholds enforced in CI (backend 80%, frontend 70%) | C | [CI Hardening & Testing](./phase-4-stream-c-ci-testing.md) |
| 11 | Golden repo fixture files created (all 9 repos) | C | [CI Hardening & Testing](./phase-4-stream-c-ci-testing.md) |
| 12 | Integration tests for critical backend flows | C | [CI Hardening & Testing](./phase-4-stream-c-ci-testing.md) |
| 13 | Docker Compose smoke test in CI | C | [CI Hardening & Testing](./phase-4-stream-c-ci-testing.md) |
| 14 | Frontend route-level code splitting | C | [CI Hardening & Testing](./phase-4-stream-c-ci-testing.md) |
| 15 | Production compose overrides | D | [Documentation & Runbooks](./phase-4-stream-d-docs-runbooks.md) |
| 16 | Deployment guide | D | [Documentation & Runbooks](./phase-4-stream-d-docs-runbooks.md) |
| 17 | Backup/restore procedures | D | [Documentation & Runbooks](./phase-4-stream-d-docs-runbooks.md) |
| 18 | Operational runbook (troubleshooting + scaling) | D | [Documentation & Runbooks](./phase-4-stream-d-docs-runbooks.md) |
| 19 | Scripted smoke test checklist | D | [Documentation & Runbooks](./phase-4-stream-d-docs-runbooks.md) |

---

## 2. Entry Criteria

Phase 4 can begin when ALL of these are true:

| # | Criterion | Source |
|---|---|---|
| 1 | End-to-end MVP workflow proven against real repos | Phase 3 exit criteria |
| 2 | Generated client used for all stable endpoints | Phase 3 deliverable 4 |
| 3 | CI pipeline passes for backend, frontend, and contracts | `.github/workflows/ci.yml` |
| 4 | OpenAPI drift detection and contract tests green | Phase 3 deliverable 6–7 |
| 5 | Graph query performance within budget (<500ms subgraph, <200ms neighbors) | Phase 3 deliverable 8 |

---

## 3. Exit Criteria

Phase 4 is complete when ALL of these are verified:

| # | Criterion | Verification Method |
|---|---|---|
| 1 | Success criteria in §14 are met or explicitly assessed | Manual validation against each metric in §14 |
| 2 | Compose deployment is reproducible | Fresh `git clone` → `.env` setup → `docker compose up` → all 4 services healthy |
| 3 | Docs are complete enough for handoff | New developer can deploy and operate without asking the original team |
| 4 | All error responses include request_id and conform to error envelope | Grep + contract test |
| 5 | Coverage thresholds enforced and passing in CI | CI pipeline green with `--cov-fail-under` |
| 6 | All 9 golden repo tests pass with real fixture files | `pytest tests/golden/` — all green |
| 7 | Smoke test checklist executed and signed off | Documented pass/fail per checklist item |
| 8 | Backup/restore procedure tested | Documented test of pg_dump + restore cycle |

---

## 4. Codebase Audit Summary (Current State)

Based on thorough analysis of every backend module, frontend component, Docker setup, CI pipeline, and test suite, here is the current production-readiness assessment:

### What's Already Done ✅

| Area | Status | Details |
|---|---|---|
| Structured JSON logging | ✅ Complete | structlog + JSONRenderer, request_id via ContextVar |
| Health endpoints | ✅ Complete | `/health/live` (process), `/health/ready` (DB + worker heartbeat) |
| Worker safeguards | ✅ Complete | Stale-job recovery, heartbeat, healthcheck script, signal handlers |
| Secret scrubbing | ✅ Complete | detect-secrets integration, file skipping, warnings |
| Credential encryption | ✅ Complete | Fernet encryption, masked GET response, env var bootstrap |
| Auth + curation identity | ✅ Complete | HMAC constant-time comparison, curated_by from token |
| Data handling | ✅ Complete | Shallow ephemeral clones, cleanup, log redaction |
| SSRF protection | ✅ Complete | Private IP validation on Bitbucket URL |
| Startup guards | ✅ Complete | Token + encryption key validation, placeholder rejection |
| Docker multi-stage builds | ✅ Complete | Non-root users, minimal images, layer caching |
| CI pipeline | ✅ Complete | Lint, type-check, test (backend + frontend), contracts |
| OpenAPI drift detection | ✅ Complete | Schema export + codegen diff in CI |
| Frontend API client | ✅ Complete | openapi-fetch migration done, legacy api.ts deprecated |
| Frontend loading states | ✅ Complete | Skeletons, loading flags, graceful degradation |
| Toast notifications | ✅ Complete | Sonner integration with error/success feedback |

### What Needs Work ❌

| Area | Gap | Priority | Stream |
|---|---|---|---|
| Global exception handler | Missing — unhandled exceptions leak default 500 | HIGH | A |
| Error envelope consistency | Graph + Scans routes missing request_id | HIGH | A |
| Scan logging context | Missing project_key, repo_id, stage, duration_ms | HIGH | A |
| Scan completion metrics | Duration not calculated or logged at finalization | MEDIUM | A |
| Frontend error boundary | Missing — React crashes not caught | HIGH | A |
| Frontend env validation | No Zod schema for VITE_* variables | MEDIUM | A |
| Security test coverage | No tests for encryption round-trip, startup guards | HIGH | B |
| Secret scrubbing test | No integration test with golden fixture | MEDIUM | B |
| Coverage thresholds | pytest-cov and vitest coverage installed but not enforced | HIGH | C |
| Golden repo fixtures | All 9 repos have READMEs only — no source files | HIGH | C |
| Integration tests | `tests/integration/` directory empty | HIGH | C |
| Compose smoke test | Not in CI — no end-to-end health verification | MEDIUM | C |
| Frontend code splitting | Static imports only — no lazy loading | MEDIUM | C |
| Production compose | No `docker-compose.prod.yml` with resource limits | HIGH | D |
| Web healthcheck | Missing in docker-compose.yml for web service | MEDIUM | D |
| Deployment guide | README covers dev only — no production instructions | HIGH | D |
| Backup/restore docs | No procedures documented | HIGH | D |
| Operational runbook | No troubleshooting or scaling guide | MEDIUM | D |
| Smoke test checklist | Required per §11 — does not exist | HIGH | D |

---

## 5. Work Streams & Parallel Execution

| Stream | Agent Model | Dependencies | Scope |
|---|---|---|---|
| A: Observability & Health | GPT-5.4 | None (independent) | Logging, error handling, frontend error boundary |
| B: Security Validation | Claude Sonnet 4.6 | None (independent) | Security tests, encryption validation, startup guards |
| C: CI Hardening & Testing | Claude Opus 4.6 | None (independent) | Coverage, golden fixtures, integration tests, CI jobs |
| D: Documentation & Runbooks | Claude Sonnet 4.6 | None (independent) | Prod compose, deploy guide, backup, runbooks, smoke checklist |

### Dependency Graph

```
Phase 3 complete
       │
       ▼
  ┌─────────────────────────────────────────────┐
  │           Phase 4 (all parallel)            │
  │                                             │
  │  Stream A ─────┐                            │
  │  Stream B ─────┤── all must pass ──► Exit   │
  │  Stream C ─────┤   criteria check           │
  │  Stream D ─────┘                            │
  │                                             │
  └─────────────────────────────────────────────┘
```

All four streams can execute in parallel. There are no inter-stream data dependencies because:
- Stream A modifies backend route/logging code and frontend error handling — no overlap with B/C/D files
- Stream B writes security-focused tests — no overlap with A/C/D implementation files
- Stream C modifies CI config and test infrastructure — no overlap with A/B/D code changes
- Stream D creates new documentation files and compose overrides — no overlap with A/B/C

### File Ownership Boundaries

| Stream | Owns (creates/modifies) | Does NOT touch |
|---|---|---|
| A | `main.py`, `routes/graph.py`, `routes/scans.py`, `services/worker.py`, `core/logging.py`, `apps/web/src/components/errors/`, `apps/web/src/lib/env.ts` | Tests, CI, docs |
| B | `tests/integration/test_security.py`, `tests/unit/test_startup_guards.py`, `tests/unit/test_encryption.py` | Source code, CI, docs |
| C | `.github/workflows/ci.yml`, `pyproject.toml` (coverage config), `vitest.config.ts` (thresholds), `testdata/golden-repos/*/`, `tests/integration/`, `apps/web/src/app/router.tsx` | Backend source, docs |
| D | `docker-compose.prod.yml`, `docs/deployment.md`, `docs/backup-restore.md`, `docs/runbook.md`, `docs/smoke-test-checklist.md`, `docker-compose.yml` (web healthcheck) | Backend source, tests, CI |

---

## 6. Risk Classification

| File/Area | Risk Level | Justification |
|---|---|---|
| `main.py` (exception handler) | 🟡 | Modifying global middleware — affects all routes |
| `routes/graph.py`, `routes/scans.py` | 🟡 | Changing error response format — existing consumers affected |
| `services/worker.py` (logging) | 🟢 | Additive logging — no behavior change |
| Frontend error boundary | 🟢 | New component, additive |
| Frontend code splitting | 🟡 | Changes route imports — could affect loading |
| CI workflow changes | 🟡 | Must not break existing passing jobs |
| Golden repo fixtures | 🟢 | New test files, additive |
| Integration tests | 🟢 | New test files, additive |
| docker-compose.prod.yml | 🟢 | New file, additive |
| Documentation files | 🟢 | New files, no code impact |
| Coverage thresholds | 🟡 | Could fail CI if current coverage is below threshold |

---

## 7. Validation Checklist

Before declaring Phase 4 complete, verify every item:

### §14 Success Criteria Assessment

| Metric | Target | How Measured |
|---|---|---|
| Service detection precision | >85% | Pilot repo manual validation |
| Service-to-service edge precision | >80% | Architect review of detected edges |
| False positive rate | <20% | Rejected edges / total edges |
| Scan completion rate | >95% | Succeeded repos / total repos |
| Scan time (200 repos) | <30 minutes | Wall-clock measurement |
| Graph load time | <3 seconds for ~200 services | Browser measurement |
| Edge curation UX | <2 clicks to confirm/reject | Manual UX test |

### MVP Done Criteria

| # | Criterion | Verification |
|---|---|---|
| 1 | A real pilot scan completes successfully | Smoke test checklist item 2 |
| 2 | Graph represents known architecture with acceptable precision | Manual review + §14 metrics |
| 3 | An architect can inspect evidence and curate edges | Smoke test checklist item 6 |
| 4 | Graph data exports to CSV and JSON | Smoke test checklist item 7 |
| 5 | Full system starts from `docker compose up` | Reproducible deployment test |

---

## 8. Conventions

### Commit Message Convention

All Phase 4 commits use the prefix `phase4:` followed by stream identifier:

```
phase4(obs): add global exception handler with error envelope
phase4(sec): add encryption round-trip integration test
phase4(ci): enforce 80% backend coverage threshold
phase4(docs): add deployment guide and backup procedures
```

### Test File Naming

- Security tests: `tests/integration/test_security.py`, `tests/unit/test_startup_guards.py`
- Golden fixtures: `testdata/golden-repos/<name>/` with minimal Spring Boot files
- Smoke checklist: `docs/smoke-test-checklist.md`

### No New Dependencies

Phase 4 introduces **zero new runtime dependencies**. All work uses existing libraries:
- `structlog` for logging enhancements
- `pytest-cov` for coverage enforcement (already installed)
- `vitest` v8 coverage provider (already configured)
- Standard Docker/nginx features for production overrides

---

## 9. Implementation Order

While all streams can run in parallel, the recommended priority for sequential execution is:

1. **Stream C** (CI Hardening) — creates the safety net (coverage, golden fixtures) that validates other streams
2. **Stream A** (Observability) — standardizes error handling that Stream B tests will verify
3. **Stream B** (Security) — writes tests that validate existing + new code
4. **Stream D** (Documentation) — captures final state after code changes settle

For parallel AI agent execution, all four streams can run simultaneously with the file ownership boundaries defined in §5.
