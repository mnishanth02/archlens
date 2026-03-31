# Phase 4 — Cross-Model Errata

> **Reviewed by**: GPT-5.4, Claude Sonnet 4.6, Claude Opus 4.6
> **Documents reviewed**: phase-4-overview.md, phase-4-stream-a-observability.md, phase-4-stream-b-security.md, phase-4-stream-c-ci-testing.md, phase-4-stream-d-docs-runbooks.md
> **Cross-referenced against**: `docs/development-plan.md` (§5, §8, §10–§14), actual codebase
> **Findings**: 8 critical, 10 important, 7 minor — **must be applied during implementation**

---

## How to Use This Document

Every errata item has a resolution. Apply resolutions during implementation — do not implement the stream documents as-is without incorporating these fixes. Items are numbered E1–E25 and ordered by severity.

---

## CRITICAL (8) — Block implementation if not resolved

### E1: Smoke test checklist uses wrong API endpoints and field names
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: D
**Files**: `docs/impl-plan/phase-4-stream-d-docs-runbooks.md` (TC-04 through TC-12)

**Issue**: Multiple test cases use incorrect endpoints, field names, and response shapes:
- TC-04/TC-05: `PUT/GET /api/v1/settings` → actual is `/api/v1/settings/bitbucket`
- TC-04 body: `bitbucket_base_url` → actual is `base_url`; `bitbucket_pat` → actual is `pat`
- TC-07: `repos_total`, `repos_completed`, `progress` → actual is `total_repos`, `scanned`, no `progress` field
- TC-09/TC-10: `"curation_status": "confirmed"` → actual is `"status": "confirmed"`
- TC-11/TC-12: `/api/v1/graph/export` → actual is `/api/v1/export/graph` (and `/api/v1/export/edges`)
- TC-07: expects `status: "completed"` → actual statuses are `queued/running/succeeded/partial/failed`

**Resolution**: Rewrite every TC curl command against the actual API contract in `development-plan.md` §8 and the current Pydantic schemas. Cross-reference each endpoint with the OpenAPI spec committed in `packages/api-client/openapi.json`.

---

### E2: Runbook SQL references wrong tables, columns, and key structure
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: D
**Files**: `docs/impl-plan/phase-4-stream-d-docs-runbooks.md` (Scenarios 1–2)

**Issue**:
- Scenario 1: Queries `worker_heartbeat` table — does not exist. Heartbeat is in `app_settings` with `key='worker_heartbeat'`
- Scenario 2: Queries `scans` table → actual is `scan_jobs`. References `started_at` → actual is `created_at`/`updated_at`. References `error_message` → actual is `error_log` (JSONB array, not text)

**Resolution**: Fix all runbook SQL to use actual schema:
```sql
-- Heartbeat check
SELECT value->>'timestamp' AS last_heartbeat FROM app_settings WHERE key = 'worker_heartbeat';

-- Stuck scan check
SELECT id, status, created_at, NOW() - created_at AS elapsed FROM scan_jobs WHERE status = 'running';

-- Manual fail
UPDATE scan_jobs SET status = 'failed', error_log = '[{"message": "Manually failed by operator"}]'::jsonb WHERE id = '<scan_id>';
```

---

### E3: Coverage thresholds will immediately break CI without baseline measurement
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: C, Overview
**Files**: `phase-4-stream-c-ci-testing.md` (§4.1, §4.2)

**Issue**: Stream C sets `fail_under=80` (backend) and `statements: 70` (frontend) without measuring current coverage. With `tests/integration/` empty, golden repo fixtures missing, and only 57 backend tests, current coverage is very likely below 80%. The first CI run after merging will fail and block all other streams.

**Resolution**: **Mandatory first step**: Run coverage locally and record the baseline before setting any thresholds. Set initial `fail_under` to `max(current_baseline, current_baseline + 5)` and ratchet up as new tests are added within Phase 4. Document the ratchet targets in Stream C.

---

### E4: Web healthcheck uses `curl` but nginx:alpine image doesn't have it
**Flagged by**: GPT-5.4
**Streams affected**: D, C (smoke test depends on web healthcheck)
**Files**: `docker-compose.yml` (web service), `infra/docker/web.Dockerfile`

**Issue**: Stream D proposes `curl -f http://localhost:8080/` as the web healthcheck, but `nginx:1.27-alpine` does not include `curl`. The healthcheck will permanently fail, the web service never reaches `(healthy)`, and Stream C's `docker compose up --wait` will time out.

**Resolution**: Use `wget` which is available in Alpine:
```yaml
healthcheck:
  test: ["CMD-SHELL", "wget -qO /dev/null http://localhost:80/ || exit 1"]
  interval: 30s
  timeout: 5s
  retries: 3
```
Note: the port is **80** (standard nginx), not 8080. Verify against the actual nginx.conf.

---

### E5: Web healthcheck port mismatch (80 vs 8080)
**Flagged by**: Sonnet 4.6
**Streams affected**: D
**Files**: `docker-compose.yml`, `docker-compose.prod.yml`

**Issue**: Stream D references port 8080, but the canonical compose maps `3000:80` — nginx listens on port 80 inside the container. Using port 8080 in the healthcheck will always fail.

**Resolution**: Use port 80 in all healthcheck references. Verify by checking the nginx.conf `listen` directive.

---

### E6: `router.tsx` file ownership conflict between Stream A and Stream C
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: A, C, Overview
**Files**: `apps/web/src/app/router.tsx`

**Issue**: Stream A may modify `router.tsx` for ErrorBoundary wrapping. Stream C modifies the same file for `React.lazy()` code splitting. Overview §5 assigns `router.tsx` to Stream C only. Parallel execution will cause merge conflicts.

**Resolution**: **Lock Stream A to `App.tsx` only** for ErrorBoundary wrapping. Remove `router.tsx` from Stream A's file inventory and deliverables. Update Overview §5 to explicitly state: Stream A owns `App.tsx`, Stream C exclusively owns `router.tsx`.

---

### E7: Global exception handler doesn't cover all error response types
**Flagged by**: GPT-5.4
**Streams affected**: A, Overview
**Files**: `phase-4-stream-a-observability.md` (§3.1)

**Issue**: Overview §3 exit criterion requires "all error responses include request_id." Stream A adds a handler for unhandled exceptions but does not cover:
- `HTTPException` (used by auth 401, route-level 404s)
- `RequestValidationError` (FastAPI 422 responses)

These still return default FastAPI format without the error envelope or `request_id`.

**Resolution**: Stream A must add three global exception handlers in `main.py`:
1. `@app.exception_handler(Exception)` — for unhandled 500s (already planned)
2. `@app.exception_handler(HTTPException)` — wraps all HTTPExceptions in the error envelope with `request_id`
3. `@app.exception_handler(RequestValidationError)` — wraps 422s in the error envelope with `request_id`

---

### E8: `conftest.py` has fixture isolation issues affecting both Stream B and C
**Flagged by**: GPT-5.4
**Streams affected**: B, C
**Files**: `apps/api/tests/conftest.py`

**Issue**: Both Stream B and C add integration tests that depend on `db_session` and `client` fixtures from `conftest.py`, but:
1. `TEST_DATABASE_URL` may be hardcoded to `postgres:postgres@localhost` while CI uses different credentials
2. Per-test isolation relies on rollback but may not properly handle nested transactions

**Resolution**: Assign `conftest.py` awareness to Stream C (as the stream adding the most integration tests). Stream C must verify:
- DB URL is sourced from environment variables (not hardcoded)
- `db_session` fixture uses SAVEPOINT-based isolation for proper per-test rollback
- Stream B's security tests work with the same fixture setup

---

## IMPORTANT (10) — Fix during implementation

### E9: `curated_by` identity control (§12.1) has no test in any stream
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: B, C

**Issue**: §12 requires `curated_by` always from auth token, never from request body. Stream B explicitly excludes this test (§7.10). Stream C's integration tests don't cover edge curation. No stream tests this security control.

**Resolution**: Add to Stream B's `test_security.py` (TestAuthEnforcement):
```python
async def test_curated_by_comes_from_token_not_body(self, client, db_session):
    # Create an edge, then PATCH with curated_by in body
    # Assert response.curated_by == token subject, not the body value
```

---

### E10: §14 success criteria not operationalized anywhere
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: Overview, D

**Issue**: Exit criterion #1 requires §14 metrics "met or explicitly assessed" but no stream produces the actual measurements (precision >85%, scan time <30min for 200 repos, graph load <3s, etc.). The smoke test exercises a workflow but doesn't measure these metrics.

**Resolution**: Add a "§14 Success Criteria Assessment" section to the smoke test checklist with:
- Measurement steps for each quantitative metric (scan completion rate, scan time, graph load time)
- A sign-off table with columns: Metric | Target | Measured Value | Pass/Fail | Assessed By
- For precision/recall metrics: a manual review template in the runbook
- Explicitly document any metrics assessed as "not measurable without pilot data" with rationale

---

### E11: Stream B security controls matrix uses wrong file path
**Flagged by**: Sonnet 4.6, Opus 4.6
**Streams affected**: B

**Issue**: §2 matrix references `integrations/bitbucket.py` — the actual path is `services/bitbucket.py`. No `integrations/` directory exists.

**Resolution**: Replace all `integrations/bitbucket.py` with `services/bitbucket.py` in the §2 controls matrix.

---

### E12: Stream A references `ScanJob.started_at` which doesn't exist
**Flagged by**: Opus 4.6
**Streams affected**: A
**Files**: `phase-4-stream-a-observability.md` (§3.4)

**Issue**: §3.4 says "compute scan duration from `ScanJob.started_at`" but the model only has `created_at` and `updated_at`. `started_at` exists only on `ScanRepoStatus`.

**Resolution**: Change to: "compute scan duration from `scan.updated_at - scan.created_at`."

---

### E13: Stream A missing §13 required metrics
**Flagged by**: GPT-5.4
**Streams affected**: A

**Issue**: §13 requires tracked values including average repo duration, warning count by scan, and edge counts by confidence/status. Stream A only logs repo duration and total scan duration.

**Resolution**: Expand scan-finalization logging to include:
- `avg_repo_duration_ms` (computed from `ScanRepoStatus` timestamps)
- `warning_count` (from `scan_repo_status.warnings` arrays)
- Edge count breakdown (query DB at finalization: `SELECT confidence, status, COUNT(*) FROM edges WHERE scan_id=... GROUP BY confidence, status`)

---

### E14: Stream A error codes contradict §8 canonical enum
**Flagged by**: Sonnet 4.6
**Streams affected**: A

**Issue**: Stream A introduces `SCAN_CREATE_FAILED`, `SCAN_CONFLICT`, `NO_FAILED_REPOS`, `CONNECTOR_NOT_CONFIGURED` — none in the §8 error code enum.

**Resolution**: Before implementing, either update the §8 enum in `development-plan.md` with the new codes, or map to existing canonical codes. Document the rationale for any additions.

---

### E15: Smoke test missing scan retry workflow
**Flagged by**: Opus 4.6
**Streams affected**: D

**Issue**: The 12-step checklist omits retry (`POST /api/v1/scans/{scan_id}/retry`), which is a core feature and Phase 4 exit gate.

**Resolution**: Add TC-13: Manually fail a scan repo, retry via API, verify failed repo transitions back to queued.

---

### E16: Smoke test graph/edge queries may return empty results
**Flagged by**: Opus 4.6
**Streams affected**: D

**Issue**: TC-08 calls `GET /api/v1/graph` without `root_node_id`. The graph is subgraph-only by design — this may return empty. TC-09/TC-10 then try to extract edge IDs from potentially empty results.

**Resolution**: TC-08 should first `GET /api/v1/nodes?type=Service&page_size=1`, extract a node ID, then query `GET /api/v1/graph?root_node_id=<id>&depth=2`. TC-09/TC-10 should use `GET /api/v1/edges?page_size=1` to reliably get edge IDs.

---

### E17: `scripts/archlens-backup.sh` missing from Overview file ownership
**Flagged by**: Sonnet 4.6, GPT-5.4
**Streams affected**: D, Overview

**Issue**: Stream D creates `scripts/archlens-backup.sh` but the overview §5 ownership table doesn't list it.

**Resolution**: Add `scripts/archlens-backup.sh` to Stream D's ownership list in Overview §5.

---

### E18: CI smoke test readiness check should be a hard requirement
**Flagged by**: GPT-5.4
**Streams affected**: C

**Issue**: The smoke job treats `/health/ready` failure as warning-only, but readiness checks DB + worker heartbeat (not Bitbucket). A passing smoke test with a non-ready system is misleading.

**Resolution**: Make `/api/v1/health/ready` a hard requirement in the CI smoke job. The worker should be running and writing heartbeats in the compose stack.

---

## MINOR (7) — Apply when convenient

### E19: `scan_id_context` ContextVar is dead code
**Flagged by**: Sonnet 4.6, Opus 4.6
**Streams affected**: A

**Issue**: Stream A §3.5 adds a `scan_id_context` ContextVar but explicitly says "leave unused until a second consumer exists." Worker logs already use explicit `scan_id=...` fields.

**Resolution**: Remove `scan_id_context` from Phase 4 scope. Add it when a concrete consumer exists.

---

### E20: Dependency audit job is MVP scope creep
**Flagged by**: GPT-5.4, Sonnet 4.6, Opus 4.6 (unanimous)
**Streams affected**: C

**Issue**: `pip-audit` and `pnpm audit` are not required by §5 Phase 4. Non-blocking warnings add CI noise for an MVP.

**Resolution**: Either drop from Phase 4 or run only on `main` branch pushes (not PRs). Mark as post-Phase-4 enhancement.

---

### E21: CI smoke test uses hardcoded encryption key
**Flagged by**: Sonnet 4.6, Opus 4.6
**Streams affected**: C

**Issue**: The smoke test `.env` hardcodes `ARCHLENS_SETTINGS_ENCRYPTION_KEY`. If the startup guard is tightened to reject known test keys, the smoke test breaks.

**Resolution**: Generate the key dynamically in the smoke step:
```bash
ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
```

---

### E22: Frontend branch coverage threshold deviates from dev plan
**Flagged by**: Sonnet 4.6
**Streams affected**: C

**Issue**: Stream C sets `branches: 65` but §11 targets "70%+". The gap is pragmatic but undocumented.

**Resolution**: Either raise to 70 or update §11 to distinguish branch vs statement targets. Document the decision.

---

### E23: `detect-secrets` non-determinism affects both Stream B and C
**Flagged by**: Sonnet 4.6, Opus 4.6, GPT-5.4
**Streams affected**: B, C

**Issue**: Both streams depend on `detect-secrets` flagging patterns consistently. Stream C's `secrets-in-config` test can silently pass when detection is broken.

**Resolution**: Pin `detect-secrets` version in `pyproject.toml`. Use a known-stable pattern (AWS access key format `AKIA...` triggers reliably). Make the assertion unconditional for the canonical test; use `pytest.skip()` only for environment issues.

---

### E24: `multi-module-monorepo` child POMs lack explicit Spring Boot dependencies
**Flagged by**: Sonnet 4.6
**Streams affected**: C

**Issue**: Child module POMs inherit from parent but don't declare `spring-boot-starter-web`. The pipeline's POM parser may not detect them as Spring Boot services.

**Resolution**: Add explicit `spring-boot-starter-web` dependency to each child module's POM.

---

### E25: `test_constant_time_comparison_is_used` is source inspection, not behavioral
**Flagged by**: Sonnet 4.6
**Streams affected**: B

**Issue**: Uses `inspect.getsource()` to check for `hmac.compare_digest` string. Fragile to refactoring, can be fooled by comments.

**Resolution**: Replace with a behavioral test: call the auth endpoint with a same-length but different-bytes token, assert 401. This validates the comparison path is exercised.

---

## Summary

| Severity | Count | Issue IDs |
|----------|-------|-----------|
| **CRITICAL** | 8 | E1–E8 |
| **IMPORTANT** | 10 | E9–E18 |
| **MINOR** | 7 | E19–E25 |
| **Total** | **25** | |

### Reviewer Agreement Matrix

| Issue | GPT-5.4 | Sonnet 4.6 | Opus 4.6 | Consensus |
|-------|---------|------------|----------|-----------|
| Smoke test wrong endpoints (E1) | ✅ | ✅ | ✅ | Unanimous |
| Runbook wrong SQL (E2) | ✅ | ✅ | ✅ | Unanimous |
| Coverage breaks CI (E3) | ✅ | ✅ | ✅ | Unanimous |
| router.tsx conflict (E6) | ✅ | ✅ | ✅ | Unanimous |
| curated_by untested (E9) | ✅ | ✅ | ✅ | Unanimous |
| §14 not operationalized (E10) | ✅ | ✅ | ✅ | Unanimous |
| detect-secrets fragile (E23) | ✅ | ✅ | ✅ | Unanimous |
| Dependency audit scope creep (E20) | ✅ | ✅ | ✅ | Unanimous |
| Web curl missing (E4) | ✅ | — | — | GPT-5.4 |
| Web port mismatch (E5) | — | ✅ | — | Sonnet 4.6 |
| Global handler incomplete (E7) | ✅ | — | — | GPT-5.4 |
| conftest.py fixtures (E8) | ✅ | — | — | GPT-5.4 |

### Pre-Implementation Priority

Before starting any stream implementation:
1. **E1**: Fix all smoke test endpoint paths and field names
2. **E2**: Fix all runbook SQL against actual schema
3. **E3**: Measure coverage baseline before setting thresholds
4. **E4+E5**: Fix web healthcheck (use `wget`, port 80)
5. **E6**: Lock Stream A to App.tsx only
6. **E7**: Expand global exception handler scope
