# Phase 1 — Cross-Model Review Errata

> **Reviewers**: GPT-5.4, Claude Sonnet 4.6, Claude Opus 4.6
> **Documents reviewed**: All Phase 1 plan documents + development-plan.md + source code
> **Status**: All critical issues resolved; important issues documented with resolutions

---

## Summary

The cross-model review found several high-impact cross-stream inconsistencies: enum drift after schema migration, evidence-shape mismatches, and an `analyze_repo()` interface mismatch between orchestration and analysis. These were material implementation risks, but they were all localized to document contracts rather than architecture.

Those targeted revisions have now been applied. The architecture, stream boundaries, and dependency directions remain sound, and the remaining items are documentation-quality improvements rather than blockers.

---

## Critical Issues (🔴)

| Issue | Resolution Status | Fixed In |
|---|---|---|
| C1 | Fixed | `phase-1-scan-orchestration.md` |
| C2 | Fixed | `phase-1-stream-c-graph-service.md` |
| C3 | Fixed | `phase-1-stream-c-graph-service.md` |
| C4 | Fixed | `phase-1-scan-orchestration.md`, `phase-1-stream-d-analysis-pipeline.md` |
| C5 | Fixed | `phase-1-stream-c-graph-service.md` |
| C6 | Fixed | `phase-1-overview.md`, `phase-1-scan-orchestration.md` |

### C1: `scan_jobs.status` uses `completed` instead of canonical `succeeded`
- **Documents**: phase-1-scan-orchestration.md (§2, §4.5), vs development-plan.md (§3 DDL)
- **Problem**: Stream B's migration adds `CHECK (status IN ('queued','running','completed','partial','failed','cancelled'))`. The canonical DDL specifies `('queued','running','succeeded','failed','partial')`. Stream B's `_finalize_scan()` sets `final_status = "completed"`, but after the overview's schema migration runs (which maps `completed→succeeded` and drops `completed`), this will violate the CHECK constraint.
- **Evidence**:
  - Stream B line 53: `'queued','running','completed','partial','failed','cancelled'`
  - Canonical DDL (dev-plan line 239): `'queued','running','succeeded','failed','partial'`
  - Overview line 79-80: `UPDATE scan_jobs SET status = 'succeeded' WHERE status = 'completed'`
  - Stream B line 845: `final_status = "completed"`
- **Fix**: Stream B must use `succeeded` everywhere instead of `completed`. Remove `cancelled` (deferred per dev-plan). The migration in Stream B is redundant — the overview's single migration handles all enum changes.

### C2: Stream C codes against Phase 0 enums, contradicting the schema migration
- **Documents**: phase-1-stream-c-graph-service.md (§0), vs phase-1-overview.md (§3)
- **Problem**: Stream C explicitly decides: "This spec codes against the ORM as-is." It defines `EdgeType = Literal["calls", "publishes", "subscribes", "connects", "depends_on"]` and `EdgeStatus = Literal["active", "removed", "suspected"]`. The overview declares the canonical schema migration as a **critical prerequisite** that runs before any stream. After migration, these values won't exist in the database.
- **Evidence**:
  - Stream C line 22-26: "If an Alembic migration is needed to align enums with the dev plan, that is a separate migration task."
  - Overview line 53: "This is the **first** thing to implement before any stream begins."
  - Stream C line 54: `EdgeType = Literal["calls", "publishes", "subscribes", "connects", "depends_on"]`
  - Canonical DDL: `'CONTAINS','CALLS','USES_DB','PUBLISHES_TO','CONSUMES_FROM','USES_CLOUD_RESOURCE'`
- **Fix**: Stream C must use canonical enum values throughout. Replace all edge type/status literals, update `EdgeCurationRequest` status values to `discovered/confirmed/rejected`, update test fixtures, and update the `upsert_edge` default status from `"active"` to `"discovered"`.

### C3: Evidence object shape is incompatible between Stream C and Stream D
- **Documents**: phase-1-stream-c-graph-service.md (§1.1 `EvidenceItem`), phase-1-stream-d-analysis-pipeline.md (§2.1 `EvidenceItem`)
- **Problem**: Two completely different evidence schemas with different field names:
  - Stream C: `{source, confidence, file_path, line_number, snippet, scan_id, details}`
  - Stream D: `{kind, file, locator, detail, source_scan_id, confidence}`
  - Dev plan §3: `{kind, file, locator, detail, source_scan_id, confidence}` ← canonical
- **Evidence**:
  - Stream C line 66-73: `source: str`, `file_path: str | None`, `line_number: int | None`, `snippet: str | None`
  - Stream D line 107-113: `kind: Literal[...]`, `file: str`, `locator: str`, `detail: str`
  - Dev plan line 327-335: matches Stream D's shape
- **Fix**: Stream C must adopt the canonical evidence shape from the dev plan (matching Stream D). The `merge_evidence` dedup key must also change from `(source, file_path, line_number)` to `(kind, file, locator)`.

### C4: `analyze_repo()` signature mismatch between Stream B (caller) and Stream D (definition)
- **Documents**: phase-1-scan-orchestration.md (§4.5 `process_repo`, §5.4), phase-1-stream-d-analysis-pipeline.md (§3)
- **Problem**: The call site and definition have incompatible parameter names and types:
  - Stream D defines: `analyze_repo(repo_path: Path, repo_info: RepoAnalysisContext, session: AsyncSession, scan_job_id: str) -> AnalysisResult`
  - Stream B calls: `analyze_repo(repo_path=workdir, repo_status=repo, scan_job_id=scan.id, db=db)` — passes `ScanRepoStatus` ORM object as `repo_status`, uses `db` instead of `session`
  - Stream B §5.4 defines its own expected signature: `analyze_repo(repo_path: Path, repo_status: ScanRepoStatus, scan_job_id: str, db: AsyncSession) -> None` — different parameter order, different types, different return type
- **Evidence**:
  - Stream D line 195-200: `repo_info: RepoAnalysisContext, session: AsyncSession` → returns `AnalysisResult`
  - Stream B line 1125-1131: `repo_status: ScanRepoStatus, db: AsyncSession` → returns `None`
  - Stream B line 749-754: `analyze_repo(repo_path=workdir, repo_status=repo, scan_job_id=scan.id, db=db)`
- **Fix**: Agree on one signature. Recommend Stream D's signature (uses a purpose-built context dataclass, returns structured result). Stream B's worker must construct a `RepoAnalysisContext` from the `ScanRepoStatus` ORM object before calling `analyze_repo`.

### C5: `NodeAlias.source` values disagree across streams
- **Documents**: phase-1-stream-c-graph-service.md (§1.1), phase-1-stream-d-analysis-pipeline.md (§6.5), development-plan.md (§3)
- **Problem**:
  - Stream C `AliasInput.source`: `Literal["manifest", "import", "annotation", "manual"]` (Phase 0 values)
  - Stream D uses: `"config"`, `"module"`, `"match-rule"` (canonical values)
  - Canonical DDL: `'canonical','config','repo','module','match-rule','manual'`
  - After migration, Phase 0 values will be invalid.
- **Fix**: Stream C must use canonical alias source values.

### C6: Dual competing Alembic migrations
- **Documents**: phase-1-overview.md (§3), phase-1-scan-orchestration.md (§2)
- **Problem**: The overview specifies one canonical migration `202603290100_phase1_canonical_schema_alignment.py`. Stream B specifies a separate migration `202603290002_canonical_scan_statuses.py` covering only scan-related enums. If both are created, they'll conflict (both try to drop and recreate the same constraints).
- **Fix**: Use a single migration as described in the overview. Remove the migration specification from Stream B; instead reference the overview's migration.

---

## Important Issues (🟡)

### I1: `scan_repo_status.status` values diverge from canonical DDL
- **Document**: phase-1-scan-orchestration.md (§2)
- **Problem**: Stream B uses `('queued','cloning','scanning','succeeded','failed')` — 5 values. Canonical DDL specifies `('queued','running','succeeded','failed')` — 4 values. The `cloning` and `scanning` substates are used throughout the worker code but aren't in the canonical DDL.
- **Fix**: Either update the dev plan's canonical DDL to include `cloning`/`scanning` (they're useful status substates), or change the worker to use `running` for both phases. Recommend the former — the granular states are valuable for SSE progress reporting.

### I2: Edge curation request body field name mismatch
- **Document**: phase-1-stream-c-graph-service.md (§4.1), development-plan.md (§8.7)
- **Problem**: Dev plan PATCH body uses `"note"`, Stream C uses `"curation_note"`. The API contract must match exactly.
- **Evidence**:
  - Dev plan line 1409: `"note": "False positive: points to external gateway"`
  - Stream C line 151-152: `EdgeCurationRequest` has `curation_note: str | None`
- **Fix**: Use `curation_note` (it's more explicit and matches the DB column name). Update dev plan §8.7 to use `curation_note`.

### I3: Bitbucket catalog response items missing `id` field
- **Document**: phase-1-bitbucket-settings.md (§8.6, §3.3), development-plan.md (§8.3)
- **Problem**: Dev plan shows project items with `"id": "1"` and repo items with `"id": "11"`. Stream A's DTOs and schema models have no `id` field.
- **Fix**: Add `id: str | None = None` to both `Project` DTO and `BitbucketProjectItem` / `BitbucketRepoItem` Pydantic models, or remove `id` from the dev plan contract. The Bitbucket API does return `id` values, so including them is practical.

### I4: Node response `aliases` shape differs from API contract
- **Document**: phase-1-stream-c-graph-service.md (§1.1), development-plan.md (§8.5/§8.6)
- **Problem**: Dev plan shows `"aliases": ["orders", "orders-service"]` — a flat list of strings. Stream C returns `aliases: list[NodeAliasOut]` — a list of objects with `id`, `alias`, `normalized_alias`, `source`, `created_at`. Additionally, dev plan shows `aliases` on the base node shape (including list responses), but Stream C only includes it on `NodeDetail` (detail endpoint only).
- **Fix**: Either update the dev plan to show the richer alias objects, or add a flat `aliases: list[str]` computed field to `NodeOut`. The structured format is more useful; update the dev plan.

### I5: Neighbor response `root` field type mismatch
- **Document**: phase-1-stream-c-graph-service.md (§1.1), development-plan.md (§8.6)
- **Problem**: Dev plan shows `"root": "svc:orders-service"` (string). Stream C defines `root: NodeOut` (full node object).
- **Fix**: Stream C's approach is better (includes full node data). Update the dev plan.

### I6: Stream B retains `webhook` in `trigger_type` enum
- **Document**: phase-1-scan-orchestration.md (§2 migration)
- **Problem**: Stream B's migration keeps `webhook` in the trigger_type constraint. Canonical DDL has `('manual','scheduled','retry')` — no `webhook`.
- **Fix**: Remove `webhook` from Stream B's migration. It's out of scope for MVP.

### I7: `detect-secrets` usage missing settings context manager
- **Document**: phase-1-stream-d-analysis-pipeline.md (§8.1)
- **Problem**: The code calls `secrets.scan_file(str(abs_path))` without wrapping it in `with default_settings():`. In detect-secrets 1.5.0, the `scan_file` method requires an active settings context to know which plugins to use. Without it, no plugins are loaded and no secrets will be detected.
- **Fix**: Wrap the scanning loop in `with default_settings():` or `with transient_settings({...}):`.

### I8: `scan_repo_status.retries` max of 3 not enforced in retry logic
- **Documents**: development-plan.md (§3 DDL), phase-1-scan-orchestration.md (§4.4)
- **Problem**: Canonical DDL has `CHECK (retries >= 0 AND retries <= 3)`. The retry logic in Stream B just does `retries += 1` without checking the limit. After 3 retries, the CHECK constraint will prevent the next retry from being persisted, causing an IntegrityError.
- **Fix**: Add a guard in `retry_scan()`: skip repos where `retries >= 3` and don't re-queue them. Return them in the response as "retry limit reached".

### I9: Overview migration has contradictory edge.status data mapping
- **Document**: phase-1-overview.md (§3)
- **Problem**: Two consecutive SQL statements try to map `active` to different targets:
  ```sql
  UPDATE edges SET status = 'discovered' WHERE status = 'active';
  UPDATE edges SET status = 'confirmed' WHERE status = 'active';
  ```
  The second statement is a no-op because the first already changed all `active` rows.
- **Fix**: Remove the second UPDATE. All Phase 0 `active` edges should become `discovered` (they haven't been curated yet). `confirmed` status only comes from explicit user curation.

### I10: Missing `scan_id` filter in Edge query parameters
- **Document**: phase-1-stream-c-graph-service.md (§1.1 `EdgeQueryParams`), development-plan.md (§8.7)
- **Problem**: Dev plan says `GET /edges` supports `scan_id` filter. Stream C's `EdgeQueryParams` doesn't include it.
- **Fix**: Add `scan_id: str | None = None` to `EdgeQueryParams`.

### I11: Pagination max_size inconsistency
- **Document**: phase-1-scan-orchestration.md (§4.2), development-plan.md (§8 common conventions)
- **Problem**: Dev plan says `page_size max 100`. Stream B's `list_scan_repos` uses `page_size max 500` with default 100. Stream B's `list_scans` uses max 200.
- **Fix**: Align to the dev plan's max of 100, or document the exceptions for high-cardinality endpoints.

### I12: `ScanJob.name` nullability not addressed
- **Document**: development-plan.md (§3 DDL), phase-1-overview.md (§3)
- **Problem**: Canonical DDL says `name TEXT` (nullable). ORM has `nullable=False`. Overview lists this as a gap. But Stream B's `ScanCreateRequest` has `name: str = Field(min_length=1, max_length=255)` — requires a non-empty name. The migration should make the column nullable, but then Stream B enforces non-null at the API level, which is fine. However, the `_run_scheduled_scan` creates scans with auto-generated names, which is also fine. The migration should still make the column nullable at the DB level for forward compatibility.
- **Fix**: Ensure the overview migration includes the `name` nullability change. Stream B's API-level validation is acceptable.

---

## Minor Issues (🟢)

### M1: `worker_heartbeat` app_settings shape doesn't match dev plan
- **Development plan §3**: `worker_heartbeat → worker id + observed_at + current activity summary`
- **Current code / Stream B**: `{"timestamp": "..."}` — only a timestamp
- **Fix**: Low priority. The current simple shape is sufficient for MVP.

### M2: `scan_schedule` app_settings shape doesn't match dev plan
- **Development plan §3**: `scan_schedule → cron expression + enabled flag + scope source`
- **Stream A / Stream B**: `{"cron": "0 * * * *"}` — no enabled flag or scope
- **Fix**: Low priority. Blank cron means disabled, which is adequate for MVP.

### M3: SQL LIKE wildcard characters not escaped in search
- **Document**: phase-1-stream-c-graph-service.md (§3.1, §3.2)
- **Problem**: `Node.name.ilike(f"%{params.q}%")` doesn't escape `%`, `_`, or `\` in user input. This isn't SQL injection (parameters are bound), but `%` in search terms would match any substring. Example: searching for `100%` would match everything.
- **Fix**: Escape LIKE wildcards: `q = params.q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')`.

### M4: Edge export streaming memory for large datasets
- **Document**: phase-1-stream-c-graph-service.md (§5)
- **Problem**: The CSV and JSON export generators use `session.stream()` correctly for nodes and edges, but `export_graph` reuses `query_subgraph()` which loads all results into memory. For a graph with 10,000 edges, this could be problematic.
- **Fix**: Document the limitation. For MVP scale (200-500 repos), the graph is unlikely to exceed memory. Consider streaming for Phase 4.

### M5: `CONTAINS` edge type missing from Stream C
- **Document**: phase-1-stream-c-graph-service.md (§1.1)
- **Problem**: `EdgeType` literal doesn't include `CONTAINS`. Stream D creates `CONTAINS` edges for repo→service relationships. After migration, `CONTAINS` is a valid edge type in the DB.
- **Fix**: Add `CONTAINS` to the `EdgeType` literal (this is part of the larger C2 fix).

### M6: SCM connector interface differs between dev plan and Stream A
- **Document**: development-plan.md (§4), phase-1-bitbucket-settings.md (§3)
- **Problem**: Dev plan's `SCMConnector` has `authenticate(self, credentials: dict) -> bool` and `clone_repo(self, repo: Repo, dest_path: Path, ...) -> Path`. Stream A has `authenticate(self) -> None` and `clone_repo(self, *, project_key: str, repo_slug: str, destination: Path, ...) -> None`.
- **Fix**: Stream A's version is better (no dict-based credentials, explicit keyword args). Update the dev plan's interface definition to match Stream A.

### M7: Dev plan Project DTO has extra `id` and `description` is required
- **Document**: development-plan.md (§4), phase-1-bitbucket-settings.md (§3.3)
- **Problem**: Dev plan `Project` dataclass has `id: str` field; Stream A's doesn't. Dev plan has `description: str | None`; Stream A matches.
- **Fix**: Align — see I3 above.

### M8: JSON export `first = True` bug is annotated but confusing
- **Document**: phase-1-stream-c-graph-service.md (§5.3)
- **Problem**: Line 986 sets `first = True` instead of `first = False` after yielding the first item, then comments it's a "deliberate annotation of this common pitfall." An implementer might copy the code verbatim.
- **Fix**: Fix the code to `first = False` and add a comment explaining the pattern.

---

## Data Flow Verification

### Complete scan-to-export flow trace

```
1. POST /api/v1/scans
   ├─ Route (scans.py) → scanning_svc.create_scan()
   ├─ create_scan: expands project_keys via BitbucketDCConnector.list_repos()  ← Stream A
   ├─ INSERT ScanJob(status="queued")  ← PROBLEM: should be "queued" per canonical
   ├─ INSERT N × ScanRepoStatus(status="queued")
   └─ Return 201 + ScanSummary

2. Worker claims job (separate process)
   ├─ claim_next_scan(): SELECT...FOR UPDATE SKIP LOCKED  ← ✅ safe
   ├─ Set ScanJob.status = "running"
   └─ process_scan(scan)
       ├─ For each queued repo:
       │   ├─ Set ScanRepoStatus.status = "cloning"  ← ⚠️ not in canonical DDL
       │   ├─ connector.get_clone_url() → git_clone()
       │   ├─ Set ScanRepoStatus.status = "scanning"  ← ⚠️ not in canonical DDL
       │   ├─ analyze_repo(repo_path, ???)  ← ❌ SIGNATURE MISMATCH (C4)
       │   │   ├─ _classify_repo → _detect_modules → _extract_code_dependencies
       │   │   ├─ _scrub_secrets (⚠️ missing settings context — I7)
       │   │   ├─ _parse_config_files (skips flagged files)
       │   │   ├─ _detect_cloud_resources
       │   │   ├─ _merge_evidence → _apply_confidence_rules
       │   │   └─ _persist_graph_results
       │   │       ├─ graph.upsert_node(session, NodeUpsertInput)  ← ✅ Stream C
       │   │       ├─ graph.upsert_node_aliases(session, ...)  ← ❌ source values wrong (C5)
       │   │       └─ graph.upsert_edge(session, EdgeUpsertInput)
       │   │           └─ evidence shape: ❌ MISMATCH (C3)
       │   │               Stream D produces: {kind, file, locator, detail, source_scan_id}
       │   │               Stream C expects: {source, file_path, line_number, snippet, scan_id}
       │   ├─ Set ScanRepoStatus.status = "succeeded"
       │   └─ shutil.rmtree(workdir)  ← ✅ cleanup in finally block
       └─ _finalize_scan()
           └─ Set ScanJob.status = "completed"  ← ❌ should be "succeeded" (C1)

3. SSE events (API process)
   ├─ DB poll task reads ScanJob/ScanRepoStatus changes every 2s
   ├─ Publishes to ScanEventBus → asyncio.Queue → SSE frames
   └─ Terminal events: scan.completed/scan.failed  ← ⚠️ references "completed"

4. Graph query
   ├─ GET /api/v1/graph → recursive CTE → SubgraphResponse  ← ✅ clean
   ├─ GET /api/v1/nodes → search via name + aliases  ← ✅
   └─ GET /api/v1/nodes/{id}/neighbors → CTE expansion  ← ✅

5. Edge curation
   ├─ PATCH /edges/{id} → curate_edge(status, curation_note, curated_by)
   │   ├─ curated_by from auth token  ← ✅ never from body
   │   └─ status = "active"|"removed"|"suspected"  ← ❌ should be canonical values (C2)
   └─ Rescan preserves curation  ← ✅ upsert_edge preserves status/note/curated_by

6. Export
   ├─ GET /export/nodes → streaming CSV/JSON  ← ✅ session.stream()
   ├─ GET /export/edges → streaming CSV/JSON  ← ✅
   └─ GET /export/graph → SubgraphResponse serialized  ← ⚠️ loads into memory
```

**Breaks**: Steps 2 (signature mismatch), 2→3 (evidence shape mismatch), 2 (wrong status values), 5 (wrong curation status values).

---

## Cross-Document Consistency Matrix

| Interface | Dev Plan | Overview | Stream A | Stream B | Stream C | Stream D | Verdict |
|---|---|---|---|---|---|---|---|
| `Edge.type` values | CONTAINS, CALLS, USES_DB, PUBLISHES_TO, CONSUMES_FROM, USES_CLOUD_RESOURCE | Canonical (same) | N/A | N/A | calls, publishes, subscribes, connects, depends_on | CALLS, USES_DB, PUBLISHES_TO, CONSUMES_FROM, USES_CLOUD_RESOURCE | ❌ C vs D |
| `Edge.status` values | discovered, confirmed, rejected | Canonical | N/A | N/A | active, removed, suspected | discovered, confirmed, rejected | ❌ C vs D |
| `ScanJob.status` values | queued, running, succeeded, failed, partial | Canonical | N/A | queued, running, **completed**, partial, failed, **cancelled** | N/A | N/A | ❌ B vs canonical |
| `ScanRepoStatus.status` | queued, running, succeeded, failed | Canonical | N/A | queued, **cloning**, **scanning**, succeeded, failed | N/A | N/A | ⚠️ B adds substates |
| `trigger_type` values | manual, scheduled, retry | Canonical | N/A | manual, scheduled, **webhook**, retry | N/A | N/A | ⚠️ B keeps webhook |
| `NodeAlias.source` values | canonical, config, repo, module, match-rule, manual | Canonical | N/A | N/A | manifest, import, annotation, manual | config, module, match-rule | ❌ C vs D |
| Evidence shape | kind/file/locator/detail/source_scan_id/confidence | Canonical | N/A | N/A | source/file_path/line_number/snippet/scan_id/confidence/details | kind/file/locator/detail/source_scan_id/confidence | ❌ C vs D |
| `analyze_repo()` signature | (repo_path, ...) | N/A | N/A | (repo_path, repo_status: ScanRepoStatus, scan_job_id, db) → None | N/A | (repo_path, repo_info: RepoAnalysisContext, session, scan_job_id) → AnalysisResult | ❌ B vs D |
| Pagination envelope | {items, page, page_size, total} | Same | Same | Same | Same | N/A | ✅ |
| `curated_by` from token | Always from auth token | Same | N/A | N/A | Same | N/A | ✅ |
| Curation PATCH field | `note` | N/A | N/A | N/A | `curation_note` | N/A | ⚠️ name differs |
| Confidence rules | Any high→high, 2+ medium→high, etc. | Same | N/A | N/A | Same | Same | ✅ |
| Error shape | {error: {code, message, details, request_id}} | Same | N/A | Same | Same | N/A | ✅ |

---

## Edge Case Analysis

| Scenario | Assessment |
|---|---|
| Two workers simultaneously | ✅ `FOR UPDATE SKIP LOCKED` handles this correctly. Each gets a different scan. |
| Scan retry while repos still processing | ⚠️ `retry_scan` checks `scan.status != "running"` and rejects with 409. But there's no guard against retrying while `status = "queued"` (job not yet claimed). This could create a race where a worker claims the scan, then the API resets failed repos, then the worker tries to process already-re-queued repos. Low risk in single-worker MVP. |
| Schema migration on existing Phase 0 data | ⚠️ Overview migration has the `active → discovered` / `active → confirmed` double-map bug (I9). First UPDATE would convert all rows; second is a no-op. |
| Bitbucket returns unexpected pagination | ✅ Stream A's pagination translation is defensive — uses `start + len(values)` as lower bound for total. |
| detect-secrets flags ALL config files | ⚠️ The pipeline continues with no config-based dependencies. Service names from Java code are still detected. Warnings are recorded. This is correct behavior but may surprise users. |
| Service name normalizes to same alias as another | ⚠️ The `node_aliases` table has a UNIQUE constraint on `(node_id, normalized_alias)`, which prevents duplicate aliases per node. But two different nodes could have the same normalized alias, which is by design (alias lookup finds all matching nodes). The resolution logic isn't specified for the case where multiple nodes match the same alias during dependency resolution. |
| Graph CTE hits depth limit mid-expansion | ✅ The recursive CTE has `reachable.depth < depth` which caps expansion. Partial results are returned. |
| Export 10K edges as CSV | ✅ Uses `session.stream()` which is server-side cursor. Memory impact is constant per row. |
| SSE client connects after scan completed | ✅ The poll task reads current DB state on first iteration, detects terminal status, sends `scan.completed`, then closes. |

---

## Security Deep Dive

| Question | Assessment |
|---|---|
| Can encrypted PAT be decrypted without key? | ✅ Fernet requires the exact key. Key is stored in env var, not in DB. |
| Are Fernet tokens deterministic? | ✅ No — each `encrypt()` call produces different ciphertext (uses timestamp + random IV). Good for security. |
| Can `curated_by` be spoofed? | ✅ No — it's always taken from `Depends(get_current_user)`, never from request body. All stream docs agree on this. |
| SQL injection in ILIKE searches? | ✅ Safe — SQLAlchemy uses parameterized queries. But LIKE wildcards (`%`, `_`) in user input aren't escaped, causing unexpected matching behavior (M3). |
| Is `request_id` always available in error responses? | ✅ Set by middleware before any route handler runs. `request_id_context.get()` is always populated. |
| Are cloned repos cleaned up in ALL code paths? | ✅ `process_repo` has a `finally` block with `shutil.rmtree(workdir, ignore_errors=True)`. Covers success, failure, and exception paths. Timeout-killed clones in `git_clone` also clean up. |

---

## Missing from Development Plan §5 Phase 1

| Requirement | Coverage |
|---|---|
| Worker heartbeat and readiness checks | ✅ Stream B covers heartbeat loop and health check |
| Worker cleanup of cloned repos | ✅ Stream B's `process_repo` finally block |
| Edge confidence combination rules | ✅ Covered in Stream C (§2.4) and Stream D (§4.8, §7) |
| Service name normalization and alias table | ✅ Covered in Stream D (§6) |
| `worker_healthcheck.py` | ⚠️ Listed in dev plan directory layout but not assigned to any stream |

---

## Dependency Version Concerns

| Package | Version | Question | Answer |
|---|---|---|---|
| APScheduler | 3.11.2 | Has `AsyncIOScheduler`? | ✅ Yes, confirmed via docs |
| detect-secrets | 1.5.0 | Has `SecretsCollection.scan_file()`? | ✅ Yes, but requires `default_settings()` context manager (I7) |
| pytest-asyncio | 1.3.0 | Supports `asyncio_mode = "auto"`? | ✅ Yes, confirmed via docs |

---

## Verdict

**Needs revisions** — specifically:

1. **Reconcile enum values** (C1, C2, C5): All streams must use canonical DDL values. Stream C is the biggest offender.
2. **Unify evidence object shape** (C3): Stream C must adopt the dev plan's evidence schema.
3. **Agree on `analyze_repo()` signature** (C4): Stream B must adapt to Stream D's signature.
4. **Single migration** (C6): Remove Stream B's separate migration; use the overview's single canonical migration.
5. **Fix data mapping bug** (I9): Remove the duplicate `active→confirmed` UPDATE.
6. **Add detect-secrets context manager** (I7): Required for the library to actually work.

After these 6 fixes, the plan is implementable. The architecture is sound, the module boundaries are clean, and the technical decisions are well-reasoned. The remaining important and minor issues are real but non-blocking — they can be addressed during implementation without architectural changes.
