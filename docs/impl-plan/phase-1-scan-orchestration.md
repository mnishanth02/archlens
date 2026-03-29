# Phase 1 — Stream B: Scan Orchestration, Worker, Scheduler & SSE

**Status**: Plan  
**Depends on**: Phase 0 complete, Stream A (Bitbucket connector) provides `BitbucketDCConnector`  
**Files created**: `schemas/scans.py`, `api/routes/scans.py`, `services/sse.py`, `services/scanning.py`, `services/worker.py`  
**Files modified**: `worker_main.py`, `main.py`  
**Migration required**: yes — assumes the canonical migration from `phase-1-overview.md §3` (`202603290100_phase1_canonical_schema_alignment.py`) has already run

---

## 1. Overview

Stream B delivers the full scan lifecycle: API endpoints to create, list, detail, retry, and stream scans; a background worker that claims queued scan jobs and processes repos sequentially; APScheduler wiring for persisted cron-based scheduling; and an SSE endpoint that streams live progress to browsers.

The worker is a **separate Docker process** (`worker_main.py`). It communicates with the API process only through the shared PostgreSQL database. The SSE endpoint bridges this separation via lightweight DB polling within the FastAPI process — the `ScanEventBus` in `services/sse.py` is the in-process fan-out layer; a background asyncio task drives it by polling DB changes every two seconds.

### Process architecture

```
┌──────────────────────────────────────────┐  ┌────────────────────────────────────────┐
│  API process (FastAPI/uvicorn)           │  │  Worker process (worker_main.py)       │
│                                          │  │                                        │
│  routes/scans.py ──► scanning.py         │  │  services/worker.py                    │
│         │                                │  │    ├── claim_next_scan() SKIP LOCKED   │
│  SSE endpoint                            │  │    ├── process_scan() / process_repo() │
│    └── DB poll task ──► ScanEventBus     │  │    ├── git_clone() subprocess          │
│              └──► asyncio.Queue ──► HTTP │  │    ├── analyze_repo() pipeline         │
│                                          │  │    ├── heartbeat every 60s             │
│                                   ▲      │  │    └── APScheduler (cron jobs)         │
└───────────────────────────────────┼──────┘  └────────────────┬───────────────────────┘
                                    │                           │
                              PostgreSQL ◄─────────────────────┘
```

---

## 2. Schema Migration Requirements

This stream assumes the canonical Alembic migration `202603290100_phase1_canonical_schema_alignment.py` from `phase-1-overview.md §3` has already run before any Phase 1 Stream B code is deployed.

### Schema requirements (for reference — enforced by the canonical migration)

| Table | Column | Canonical (Phase 1) values |
|---|---|---|
| `scan_jobs` | `status` | `queued \| running \| succeeded \| partial \| failed` |
| `scan_jobs` | `trigger_type` | `manual \| scheduled \| retry` |
| `scan_repo_status` | `status` | `queued \| running \| succeeded \| failed` |
| `scan_repo_status` | `retries` | integer, CHECK `retries <= 3` |

> **Note on `cloning`/`scanning` substates**: the DB uses `running` for both the cloning and scanning phases of repo processing. The finer-grained phase is communicated to SSE clients via a `phase` field in event payloads:
> ```json
> {"status": "running", "phase": "cloning"}
> {"status": "running", "phase": "scanning"}
> ```
> This keeps the DB schema canonical (`queued|running|succeeded|failed`) while giving clients the detail they need without additional DB columns.

The ORM models in `db/models.py` must reflect these constraints. Do not create a separate migration for this stream.

---

## 3. File Inventory

```
apps/api/src/archlens/
├── schemas/
│   └── scans.py                 ← NEW
├── api/routes/
│   └── scans.py                 ← NEW
├── services/
│   ├── sse.py                   ← NEW
│   ├── scanning.py              ← NEW
│   └── worker.py                ← NEW
├── worker_main.py               ← MODIFIED (replaces heartbeat-only loop)
└── main.py                      ← MODIFIED (include scans router)
```

---

## 4. File Specifications

### 4.1 `schemas/scans.py`

All models use Pydantic v2 with `model_config = ConfigDict(from_attributes=True)` for ORM serialisation.

```python
from __future__ import annotations
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class RepoRef(BaseModel):
    """Explicit single-repo reference in scan create request."""
    project_key: str
    slug: str


class ScanOptions(BaseModel):
    include_ai_summary: bool = False
    max_parallel_repos: int = Field(default=1, ge=1, le=16)


class ScanCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    project_keys: list[str] = Field(default_factory=list)
    repos: list[RepoRef] = Field(default_factory=list)
    branch: str | None = None          # None → each repo's default branch
    options: ScanOptions = Field(default_factory=ScanOptions)


class ScanSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    status: str
    trigger_type: str
    total_repos: int
    scanned: int
    failed: int
    created_at: datetime
    updated_at: datetime


class ScanDetail(ScanSummary):
    parameters: dict[str, Any]
    error_log: list[dict[str, Any]]


class ScanRepoStatusItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repo_id: str
    project_key: str
    repo_slug: str
    repo_name: str
    branch: str | None
    status: str
    warnings: list[str]
    retries: int
    started_at: datetime | None
    completed_at: datetime | None
    error_msg: str | None


class PaginatedScans(BaseModel):
    items: list[ScanSummary]
    page: int
    page_size: int
    total: int


class PaginatedRepoStatuses(BaseModel):
    items: list[ScanRepoStatusItem]
    page: int
    page_size: int
    total: int


class RetryRequest(BaseModel):
    mode: Literal["failed_only"] = "failed_only"
```

**Validation rules**:
- `ScanCreateRequest` must have at least one of `project_keys` or `repos` non-empty; enforce with `@model_validator(mode="after")`.
- `max_parallel_repos` capped at 16; silently clamp or raise `ValidationError`.

---

### 4.2 `api/routes/scans.py`

Router prefix `/api/v1/scans` is added in `main.py`. All endpoints require bearer auth via `Depends(get_current_user)`.

#### Imports
```python
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import get_db
from archlens.core.security import get_current_user
from archlens.services import scanning as scanning_svc
from archlens.services.sse import scan_event_bus
from archlens.schemas.scans import (
    PaginatedRepoStatuses, PaginatedScans, RetryRequest,
    ScanCreateRequest, ScanDetail, ScanSummary,
)
```

#### `POST /scans` — `create_scan`
```python
@router.post("", response_model=ScanSummary, status_code=status.HTTP_201_CREATED)
async def create_scan(
    payload: ScanCreateRequest,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> ScanSummary:
```
- Calls `scanning_svc.create_scan(payload, db)`.
- Returns 201 with `ScanSummary`.
- Raises 422 if payload validation fails (handled automatically by FastAPI).
- Raises 503 if Bitbucket connector unavailable when `project_keys` is non-empty.

#### `GET /scans` — `list_scans`
```python
@router.get("", response_model=PaginatedScans)
async def list_scans(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> PaginatedScans:
```
- Calls `scanning_svc.list_scans(page, page_size, status, db)`.
- `status` filter is exact-match against `scan_jobs.status`; if an unrecognised value is supplied, raise `HTTPException(400, detail={"code": "INVALID_FILTER", "message": "Invalid status value"})`.

Valid `scan_jobs.status` values: `queued`, `running`, `succeeded`, `partial`, `failed`.

#### `GET /scans/{scan_id}` — `get_scan`
```python
@router.get("/{scan_id}", response_model=ScanDetail)
async def get_scan(
    scan_id: str,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> ScanDetail:
```
- Calls `scanning_svc.get_scan(scan_id, db)`.
- Returns 404 if not found.

#### `GET /scans/{scan_id}/repos` — `list_scan_repos`
```python
@router.get("/{scan_id}/repos", response_model=PaginatedRepoStatuses)
async def list_scan_repos(
    scan_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> PaginatedRepoStatuses:
```
- Raises 404 if scan not found.
- Calls `scanning_svc.list_scan_repos(scan_id, page, page_size, status, db)`.
- `status` filter is exact-match against `scan_repo_status.status`; if an unrecognised value is supplied, raise `HTTPException(400, detail={"code": "INVALID_FILTER", "message": "Invalid status value"})`.

Valid `scan_repo_status.status` values: `queued`, `running`, `succeeded`, `failed`.

#### `POST /scans/{scan_id}/retry` — `retry_scan`
```python
@router.post("/{scan_id}/retry", response_model=ScanSummary)
async def retry_scan(
    scan_id: str,
    payload: RetryRequest,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> ScanSummary:
```
- Raises 404 if scan not found.
- Raises 409 if scan is `running` (cannot retry in-progress scan).
- Raises 422 if no failed repos exist to retry.
- Calls `scanning_svc.retry_scan(scan_id, db)`.

#### `GET /scans/{scan_id}/events` — `scan_events`
```python
@router.get("/{scan_id}/events")
async def scan_events(
    scan_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _user: str = Depends(get_current_user),
) -> StreamingResponse:
```
- Returns 404 if scan not found.
- Returns `StreamingResponse` with `media_type="text/event-stream"`.
- Headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no`, `Connection: keep-alive`.
- Passes `request.is_disconnected` callable to the generator for disconnect detection.

See Section 6 for the generator implementation.

---

### 4.3 `services/sse.py`

Provides the in-process pub/sub bus and SSE message formatting. The singleton `scan_event_bus` is imported by both the route layer (for subscription) and the DB polling task (for publishing).

```python
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any


class ScanEventBus:
    """
    In-process fan-out: each scan_id maps to a list of asyncio.Queue subscribers.
    The SSE route subscribes a queue; a background DB polling task publishes changes.
    If the worker ever runs in-process, it can publish directly without the polling step.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, scan_id: str) -> asyncio.Queue[dict[str, Any]]:
        """Create and register a new subscriber queue. maxsize=200 protects memory."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers.setdefault(scan_id, []).append(queue)
        return queue

    def unsubscribe(self, scan_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        buckets = self._subscribers.get(scan_id, [])
        try:
            buckets.remove(queue)
        except ValueError:
            pass
        if not buckets:
            self._subscribers.pop(scan_id, None)

    def publish(self, scan_id: str, event_type: str, data: dict[str, Any]) -> None:
        """Fire-and-forget fan-out. Drops message to slow/full queues silently."""
        for queue in list(self._subscribers.get(scan_id, [])):
            msg = {"event": event_type, "data": data}
            try:
                queue.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # slow consumer — message dropped; client will catch up on next poll

    def has_subscribers(self, scan_id: str) -> bool:
        return bool(self._subscribers.get(scan_id))


scan_event_bus = ScanEventBus()


def format_sse_message(event_type: str, data: dict[str, Any]) -> str:
    """Format a single SSE message frame."""
    payload = json.dumps(data)
    return f"event: {event_type}\ndata: {payload}\n\n"


def format_sse_heartbeat() -> str:
    return ": heartbeat\n\n"


def format_sse_error(message: str) -> str:
    return f"event: error\ndata: {json.dumps({'message': message})}\n\n"
```

**DB polling task** (lives in `api/routes/scans.py`, started per SSE connection):

```python
async def _poll_and_publish(
    scan_id: str,
    stop: asyncio.Event,
    db_factory: Callable[[], AsyncContextManager[AsyncSession]],
) -> None:
    """
    Runs as asyncio background task for each SSE connection.
    Polls DB every 2 s; publishes diffs to scan_event_bus.
    Terminates when stop is set (client disconnect or scan terminal state).
    """
    last_scan_updated_at: datetime | None = None
    last_repo_states: dict[str, str] = {}  # repo_id → status

    while not stop.is_set():
        try:
            async with db_factory() as db:
                scan = await db.get(ScanJob, scan_id)
                if scan is None:
                    stop.set()
                    break

                # Scan-level change detection
                if scan.updated_at != last_scan_updated_at:
                    last_scan_updated_at = scan.updated_at
                    event_type = _scan_event_type(scan.status)
                    scan_event_bus.publish(
                        scan_id,
                        event_type,
                        _build_scan_event_data(scan),
                    )
                    if scan.status in ("succeeded", "partial", "failed"):
                        await asyncio.sleep(1)  # flush one more cycle
                        stop.set()
                        break

                # Repo-level change detection
                repos = await _fetch_repos(scan_id, db)
                for repo in repos:
                    prev = last_repo_states.get(repo.id)
                    if prev != repo.status:
                        last_repo_states[repo.id] = repo.status
                        scan_event_bus.publish(
                            scan_id,
                            "repo.updated",
                            _build_repo_event_data(scan, repo),
                        )

        except Exception:
            logger.exception("sse_poll_error", scan_id=scan_id)

        await asyncio.sleep(2)
```

Helper `_scan_event_type(status)` maps:
- `running` → `"scan.updated"`
- `succeeded` → `"scan.completed"`
- `partial` → `"scan.completed"` (completed with failures)
- `failed` → `"scan.failed"`
- other → `"scan.updated"`

---

### 4.4 `services/scanning.py`

Pure async service layer — no FastAPI concerns. Handles all DB operations for scan CRUD.

#### `create_scan`
```python
async def create_scan(
    payload: ScanCreateRequest,
    db: AsyncSession,
    *,
    trigger_type: str = "manual",
) -> ScanJob:
```

Steps:
1. **Resolve repos**: Expand `project_keys` via Bitbucket connector (imported lazily from `services/bitbucket.py`), union with explicit `repos`, deduplicate by `(project_key, repo_slug)`.
2. **Build `ScanJob`**: `id=str(uuid4())`, `name=payload.name`, `status="queued"`, `trigger_type=trigger_type`, `total_repos=len(repos)`, `parameters=payload.model_dump()`.
3. **Build `ScanRepoStatus` rows**: one row per resolved repo, all `status="queued"`. `id=str(uuid4())`. `repo_id=f"repo:{project_key}/{slug}"`. `branch=payload.branch` (None = use default).
4. `session.add(scan_job)` then `session.add_all(repo_statuses)`.
5. `await db.commit()`, `await db.refresh(scan_job)`.
6. Return `scan_job`.

**Error handling**:
- If Bitbucket connector raises `ConnectorNotConfigured` → raise `HTTPException(503)` from the route.
- If Bitbucket connector raises `BitbucketAPIError` → raise `HTTPException(502)`.
- If `len(repos) == 0` after dedup → raise `ValueError("no repos resolved")` → route maps to 422.

#### `list_scans`
```python
async def list_scans(
    page: int,
    page_size: int,
    status_filter: str | None,
    db: AsyncSession,
) -> tuple[list[ScanJob], int]:
```

```python
q = select(ScanJob).order_by(ScanJob.created_at.desc())
if status_filter:
    q = q.where(ScanJob.status == status_filter)
count_q = select(func.count()).select_from(q.subquery())
total = (await db.execute(count_q)).scalar_one()
items = (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()
return list(items), total
```

#### `get_scan`
```python
async def get_scan(scan_id: str, db: AsyncSession) -> ScanJob | None:
    return await db.get(ScanJob, scan_id)
```

#### `list_scan_repos`
```python
async def list_scan_repos(
    scan_id: str,
    page: int,
    page_size: int,
    status_filter: str | None,
    db: AsyncSession,
) -> tuple[list[ScanRepoStatus], int]:
```
Same pattern as `list_scans`, filtered by `scan_job_id == scan_id`.

#### `retry_scan`
```python
async def retry_scan(scan_id: str, db: AsyncSession) -> ScanJob:
```

Steps:
1. Load `ScanJob` — raise `NotFoundError` if missing.
2. Check `status not in ("running",)` — raise `ConflictError` if running.
3. Query all `ScanRepoStatus` rows where `scan_job_id=scan_id` AND `status="failed"`.
4. If none found → raise `ValueError("no failed repos to retry")`.
5. Split the failed repos by retry limit:
   ```python
   # Skip repos that have reached the retry limit (CHECK constraint: retries <= 3)
   repos_to_retry = [r for r in failed_repos if r.retries < 3]
   repos_at_limit = [r for r in failed_repos if r.retries >= 3]
   ```
   If `repos_to_retry` is empty (all at limit) → raise `ValueError("all failed repos have reached the retry limit")`.
6. For each repo in `repos_to_retry`:
   - `status = "queued"`, `retries += 1`, `error_msg = None`, `started_at = None`, `completed_at = None`, `updated_at = now()`.
7. Update `ScanJob`: `status = "queued"`, `trigger_type = "retry"`, `failed = 0`, `updated_at = now()`.
8. `await db.commit()`, `await db.refresh(scan_job)`.
9. Return `scan_job` along with `repos_at_limit` in the response payload as `"retry_limit_reached"` entries.

---

### 4.5 `services/worker.py`

All public functions are `async`. This module is the central worker implementation imported by `worker_main.py`.

#### Module-level imports
```python
import asyncio
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal
from archlens.core.logging import get_logger
from archlens.db.models import AppSetting, ScanJob, ScanRepoStatus
from archlens.services.sse import ScanEventBus, scan_event_bus
from archlens.services import scanning as scanning_svc
from archlens.services.analysis.pipeline import analyze_repo, RepoAnalysisContext, AnalysisResult   # Phase 1 Stream C

logger = get_logger(__name__)
STALE_THRESHOLD_MINUTES = 10
POLL_INTERVAL_SEC = 5
SCHEDULER_SYNC_INTERVAL_SEC = 60
```

#### `recover_stale_jobs`
```python
async def recover_stale_jobs(db: AsyncSession) -> None:
    """
    Called once on worker startup.
    Resets in-flight repo/scan rows that were abandoned by a prior worker crash.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=STALE_THRESHOLD_MINUTES)

    await db.execute(
        update(ScanRepoStatus)
        .where(
            ScanRepoStatus.status == "running",
            ScanRepoStatus.updated_at < cutoff,
        )
        .values(status="queued", updated_at=datetime.now(UTC))
    )

    await db.execute(
        update(ScanJob)
        .where(
            ScanJob.status == "running",
            ScanJob.updated_at < cutoff,
        )
        .values(status="queued", updated_at=datetime.now(UTC))
    )

    await db.commit()
    logger.info("stale_job_recovery_complete")
```

After recovery, also recompute counters for any scan_jobs that were reset:
```python
    # Recompute scanned/failed counters for reset scans
    reset_scans = (await db.execute(
        select(ScanJob).where(ScanJob.status == "queued")
    )).scalars().all()
    for scan in reset_scans:
        repos = (await db.execute(
            select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan.id)
        )).scalars().all()
        scan.scanned = sum(1 for r in repos if r.status == "succeeded")
        scan.failed = sum(1 for r in repos if r.status == "failed")
    await db.commit()
```

#### `write_heartbeat`
```python
async def write_heartbeat(db: AsyncSession) -> None:
    value_dict = {"timestamp": datetime.now(UTC).isoformat()}
    existing = await db.get(AppSetting, "worker_heartbeat")
    if existing is None:
        db.add(AppSetting(key="worker_heartbeat", value=value_dict, is_encrypted=False))
    else:
        existing.value = value_dict
    await db.commit()
```

#### `run_heartbeat_loop`
```python
async def run_heartbeat_loop(stop_event: asyncio.Event) -> None:
    """Runs concurrently with the main job loop via asyncio.create_task."""
    settings = get_settings()
    while not stop_event.is_set():
        try:
            async with SessionLocal() as db:
                await write_heartbeat(db)
            logger.info("worker_heartbeat_written")
        except Exception:
            logger.exception("heartbeat_write_failed")
        await asyncio.sleep(settings.worker_heartbeat_interval_sec)
```

#### `claim_next_scan`
```python
async def claim_next_scan(db: AsyncSession) -> ScanJob | None:
    """
    Atomically claims the oldest queued scan.
    FOR UPDATE SKIP LOCKED ensures only one worker instance claims each scan.
    The entire claim (select + status update) happens in one transaction.
    """
    async with db.begin():
        result = await db.execute(
            select(ScanJob)
            .where(ScanJob.status == "queued")
            .order_by(ScanJob.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        scan = result.scalar_one_or_none()
        if scan is None:
            return None
        scan.status = "running"
        scan.updated_at = datetime.now(UTC)
        await db.flush()
    # Transaction committed on exit from db.begin() context
    await db.refresh(scan)
    return scan
```

> **Note**: `db.begin()` is used as a context manager here. `SessionLocal()` creates sessions with `autobegin=True` in SQLAlchemy 2.x; calling `async with db.begin()` starts an explicit transaction. On exit (or exception), it commits or rolls back. After commit the SKIP LOCKED is released and another worker cannot accidentally claim the same row.

#### `git_clone`
```python
async def git_clone(
    repo_url: str,
    target_dir: Path,
    branch: str | None = None,
    timeout_sec: int = 300,
) -> None:
    """
    Shallow clone. Uses asyncio.create_subprocess_exec to avoid blocking the
    event loop. Cleans up partially cloned directory on failure.
    """
    cmd = ["git", "clone", "--depth", "1"]
    if branch:
        cmd += ["--branch", branch]
    cmd += [repo_url, str(target_dir)]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=_git_env(),   # strips credential helper; injects token via URL
    )

    try:
        _stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        shutil.rmtree(target_dir, ignore_errors=True)
        raise RuntimeError(f"git clone timed out after {timeout_sec}s")

    if proc.returncode != 0:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise RuntimeError(f"git clone failed (rc={proc.returncode}): {stderr.decode()[:500]}")
```

`_git_env()` returns a copy of `os.environ` with `GIT_TERMINAL_PROMPT=0` and `GIT_ASKPASS=echo` to prevent git from blocking on interactive prompts.

The Bitbucket PAT is embedded in the clone URL via `services/bitbucket.py`:
```python
# In services/bitbucket.py (Stream A)
def get_clone_url(project_key: str, repo_slug: str, settings: BitbucketSettings) -> str:
    """Returns https://user:pat@host/scm/PROJECT/repo.git"""
```

The worker calls `connector.get_clone_url(project_key, repo_slug)` which returns a URL with credentials embedded. The credentials must NOT be logged; log only the sanitised URL (strip auth portion).

#### `process_repo`
```python
async def process_repo(
    repo: ScanRepoStatus,
    scan: ScanJob,
    event_bus: ScanEventBus,
) -> None:
    """
    Full lifecycle for one repo within a scan:
    queued → running (cloning phase) → running (scanning phase) → succeeded | failed
    DB status is always 'running' during both phases; SSE payloads carry a 'phase' field.
    """
    settings = get_settings()
    workdir = settings.workdir / scan.id / f"{repo.project_key}_{repo.repo_slug}"

    async def _update_repo_status(
        new_status: str,
        error_msg: str | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        async with SessionLocal() as db:
            r = await db.get(ScanRepoStatus, repo.id)
            if r is None:
                return
            r.status = new_status
            r.updated_at = datetime.now(UTC)
            if error_msg is not None:
                r.error_msg = error_msg
            if started_at is not None:
                r.started_at = started_at
            if completed_at is not None:
                r.completed_at = completed_at
            await db.commit()

    async def _update_scan_counters(succeeded: bool) -> None:
        async with SessionLocal() as db:
            s = await db.get(ScanJob, scan.id)
            if s is None:
                return
            if succeeded:
                s.scanned += 1
            else:
                s.failed += 1
            s.updated_at = datetime.now(UTC)
            await db.commit()

    try:
        # ── cloning ────────────────────────────────────────────────────────
        now = datetime.now(UTC)
        await _update_repo_status("running", started_at=now)
        event_bus.publish(scan.id, "repo.updated", _build_repo_payload(repo, "running", scan, phase="cloning"))

        connector = _get_connector()   # raises ConnectorNotConfigured if not set up
        clone_url = connector.get_clone_url(repo.project_key, repo.repo_slug)
        workdir.mkdir(parents=True, exist_ok=True)
        await git_clone(clone_url, workdir, branch=repo.branch)
        logger.info("repo_cloned", scan_id=scan.id, repo_slug=repo.repo_slug)

        # ── scanning ───────────────────────────────────────────────────────
        await _update_repo_status("running")
        event_bus.publish(scan.id, "repo.updated", _build_repo_payload(repo, "running", scan, phase="scanning"))

        async with SessionLocal() as db:
            repo_info = RepoAnalysisContext(
                repo_id=repo.repo_id,
                project_key=repo.project_key,
                repo_slug=repo.repo_slug,
                repo_name=repo.repo_name,
                branch=repo.branch,
            )
            result: AnalysisResult = await analyze_repo(
                repo_path=workdir,
                repo_info=repo_info,
                session=db,
                scan_job_id=scan.id,
            )
            if result.warnings:
                async with SessionLocal() as db2:
                    r = await db2.get(ScanRepoStatus, repo.id)
                    if r is not None:
                        r.warnings = list(r.warnings or []) + result.warnings
                        await db2.commit()
            if result.errors:
                raise RuntimeError(f"analysis errors: {result.errors}")

        # ── succeeded ──────────────────────────────────────────────────────
        await _update_repo_status("succeeded", completed_at=datetime.now(UTC))
        await _update_scan_counters(succeeded=True)
        event_bus.publish(scan.id, "repo.updated", _build_repo_payload(repo, "succeeded", scan))
        logger.info("repo_scanned", scan_id=scan.id, repo_slug=repo.repo_slug)

    except Exception as exc:
        error_str = str(exc)[:2000]
        logger.exception("repo_processing_failed", scan_id=scan.id, repo_slug=repo.repo_slug)
        await _update_repo_status("failed", error_msg=error_str, completed_at=datetime.now(UTC))
        await _update_scan_counters(succeeded=False)
        event_bus.publish(scan.id, "repo.updated", _build_repo_payload(repo, "failed", scan))

        # Append to scan error_log
        async with SessionLocal() as db:
            s = await db.get(ScanJob, scan.id)
            if s:
                s.error_log = [
                    *(s.error_log or []),
                    {"repo_slug": repo.repo_slug, "project_key": repo.project_key,
                     "message": error_str},
                ]
                s.updated_at = datetime.now(UTC)
                await db.commit()

    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        logger.debug("workdir_cleaned", path=str(workdir))
```

#### `process_scan`
```python
async def process_scan(scan: ScanJob, event_bus: ScanEventBus) -> None:
    """
    Processes all queued repos for a scan, respecting max_parallel_repos.
    Determines final scan status and publishes terminal SSE event.
    """
    options = (scan.parameters or {}).get("options", {})
    max_parallel = min(int(options.get("max_parallel_repos", 1)), 16)

    # Load all queued repos for this scan
    async with SessionLocal() as db:
        result = await db.execute(
            select(ScanRepoStatus)
            .where(
                ScanRepoStatus.scan_job_id == scan.id,
                ScanRepoStatus.status == "queued",
            )
            .order_by(ScanRepoStatus.created_at.asc())
        )
        repos = list(result.scalars().all())

    if not repos:
        logger.warning("scan_no_queued_repos", scan_id=scan.id)
        await _finalize_scan(scan, event_bus)
        return

    if max_parallel <= 1:
        for repo in repos:
            await process_repo(repo, scan, event_bus)
    else:
        semaphore = asyncio.Semaphore(max_parallel)

        async def bounded(repo: ScanRepoStatus) -> None:
            async with semaphore:
                await process_repo(repo, scan, event_bus)

        await asyncio.gather(*[bounded(r) for r in repos])

    await _finalize_scan(scan, event_bus)
```

#### `_finalize_scan`
```python
async def _finalize_scan(scan: ScanJob, event_bus: ScanEventBus) -> None:
    """
    After all repos are processed, determines and persists final scan status.
    Emits terminal SSE event.
    """
    async with SessionLocal() as db:
        result = await db.execute(
            select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan.id)
        )
        repos = list(result.scalars().all())
        total = len(repos)
        succeeded = sum(1 for r in repos if r.status == "succeeded")
        failed = sum(1 for r in repos if r.status == "failed")

        if failed == 0:
            final_status = "succeeded"
        elif succeeded == 0:
            final_status = "failed"
        else:
            final_status = "partial"

        s = await db.get(ScanJob, scan.id)
        if s:
            s.status = final_status
            s.scanned = succeeded
            s.failed = failed
            s.updated_at = datetime.now(UTC)
            await db.commit()

    sse_event = "scan.completed" if final_status in ("succeeded", "partial") else "scan.failed"
    event_bus.publish(scan.id, sse_event, {
        "scan_id": scan.id,
        "status": final_status,
        "total_repos": total,
        "scanned": succeeded,
        "failed": failed,
    })
    logger.info("scan_finalized", scan_id=scan.id, status=final_status)
```

#### `sync_scheduler`
```python
async def sync_scheduler(
    scheduler: AsyncIOScheduler,
    last_cron: str | None,
    db: AsyncSession,
) -> str | None:
    """
    Reads scan_schedule from app_settings and updates APScheduler if it changed.
    Returns the current cron string (or None if disabled).
    Called every SCHEDULER_SYNC_INTERVAL_SEC in the main loop.
    """
    setting = await db.get(AppSetting, "scan_schedule")
    cron = (setting.value.get("cron") if setting and isinstance(setting.value, dict) else None) or ""
    cron = cron.strip()

    if cron == (last_cron or ""):
        return last_cron  # no change

    JOB_ID = "scheduled_scan"

    if not cron:
        # Disable scheduling
        try:
            scheduler.remove_job(JOB_ID)
            logger.info("scheduler_disabled")
        except Exception:
            pass  # job may not have existed
        return None

    # Add or replace scheduled scan job
    try:
        trigger = CronTrigger.from_crontab(cron)
        scheduler.add_job(
            _run_scheduled_scan,
            trigger=trigger,
            id=JOB_ID,
            replace_existing=True,
            coalesce=True,       # skip missed runs
            max_instances=1,     # only one scheduled scan at a time
            misfire_grace_time=300,
        )
        logger.info("scheduler_updated", cron=cron)
        return cron
    except Exception:
        logger.exception("scheduler_sync_failed", cron=cron)
        return last_cron
```

#### `_run_scheduled_scan`
```python
async def _run_scheduled_scan() -> None:
    """
    APScheduler job. Creates a scan using the current Bitbucket allowlist.
    Skips if Bitbucket is not configured or no repos are in scope.
    """
    logger.info("scheduled_scan_triggered")
    try:
        async with SessionLocal() as db:
            connector = _get_connector()
            all_repos = await connector.list_all_repos()   # returns list[RepoInfo]
            if not all_repos:
                logger.warning("scheduled_scan_skipped_no_repos")
                return
            from archlens.schemas.scans import RepoRef, ScanCreateRequest, ScanOptions
            payload = ScanCreateRequest(
                name=f"Scheduled {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M')}",
                project_keys=[],
                repos=[RepoRef(project_key=r.project_key, slug=r.slug) for r in all_repos],
                branch=None,
                options=ScanOptions(),
            )
            await scanning_svc.create_scan(payload, db, trigger_type="scheduled")
            logger.info("scheduled_scan_created")
    except Exception:
        logger.exception("scheduled_scan_create_failed")
```

#### `run_worker_loop`
```python
async def run_worker_loop(stop_event: asyncio.Event, event_bus: ScanEventBus) -> None:
    """
    Main worker coroutine. Runs until stop_event is set.
    Concurrent tasks: heartbeat_loop (asyncio.create_task).
    """
    logger.info("worker_loop_starting")

    # 1. Stale job recovery
    async with SessionLocal() as db:
        await recover_stale_jobs(db)

    # 2. Start heartbeat concurrently
    heartbeat_task = asyncio.create_task(run_heartbeat_loop(stop_event))

    # 3. Start APScheduler
    scheduler = AsyncIOScheduler()
    scheduler.start()
    current_cron: str | None = None
    scheduler_sync_counter = 0

    try:
        while not stop_event.is_set():
            # Sync scheduler periodically (every ~60s equivalent of poll cycles)
            scheduler_sync_counter += 1
            if scheduler_sync_counter >= (SCHEDULER_SYNC_INTERVAL_SEC // POLL_INTERVAL_SEC):
                scheduler_sync_counter = 0
                try:
                    async with SessionLocal() as db:
                        current_cron = await sync_scheduler(scheduler, current_cron, db)
                except Exception:
                    logger.exception("scheduler_sync_error")

            # Claim and process one scan
            try:
                async with SessionLocal() as db:
                    scan = await claim_next_scan(db)
            except Exception:
                logger.exception("claim_scan_error")
                await asyncio.sleep(POLL_INTERVAL_SEC)
                continue

            if scan is None:
                await asyncio.sleep(POLL_INTERVAL_SEC)
                continue

            logger.info("scan_claimed", scan_id=scan.id)
            try:
                await process_scan(scan, event_bus)
            except Exception:
                logger.exception("process_scan_error", scan_id=scan.id)
                # Mark scan as failed so it doesn't get re-processed
                try:
                    async with SessionLocal() as db:
                        s = await db.get(ScanJob, scan.id)
                        if s and s.status == "running":
                            s.status = "failed"
                            s.updated_at = datetime.now(UTC)
                            await db.commit()
                except Exception:
                    logger.exception("scan_failure_persist_error", scan_id=scan.id)

    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        scheduler.shutdown(wait=False)
        logger.info("worker_loop_stopped")
```

---

### 4.6 Modifications to `worker_main.py`

Replace the current `run_worker()` coroutine body entirely:

```python
from archlens.services.worker import run_worker_loop
from archlens.services.sse import ScanEventBus


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    stop_event = asyncio.Event()

    def handle_shutdown() -> None:
        logger.info("worker_shutdown_requested")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_shutdown)
        except NotImplementedError:
            signal.signal(sig, lambda *_args: handle_shutdown())

    event_bus = ScanEventBus()
    logger.info("worker_starting")

    try:
        await run_worker_loop(stop_event, event_bus)
    finally:
        await dispose_engine()
```

The `ScanEventBus` instance in the worker process is local to the worker and is not the same object as `scan_event_bus` in the API process. The worker's bus is used only if scanning is ever moved in-process; in the current architecture, the API's polling task drives the API-side bus independently.

---

### 4.7 Modifications to `main.py`

In `create_app()`, after the health router:

```python
from archlens.api.routes.scans import router as scans_router

# Inside create_app():
app.include_router(scans_router, prefix="/api/v1/scans", tags=["scans"])
```

No lifespan changes are needed for the SSE bus (it is stateless at startup).

---

## 5. Worker Architecture

### 5.1 Main loop structure

```
startup
  └─ recover_stale_jobs()
  └─ create_task(run_heartbeat_loop)
  └─ scheduler.start()

loop (every ~5s):
  ├─ sync_scheduler (every ~60s)
  ├─ claim_next_scan()         ← FOR UPDATE SKIP LOCKED
  │   ├─ None → sleep(5), continue
  │   └─ ScanJob(status=running) returned
  └─ process_scan(scan)
      ├─ load queued repos
      ├─ for each repo (sequential or semaphore-bounded parallel):
      │   ├─ UPDATE repo.status = 'running' (phase=cloning in SSE)
      │   ├─ git_clone()            ← asyncio.create_subprocess_exec
      │   ├─ UPDATE repo.status = 'running' (phase=scanning in SSE)
      │   ├─ analyze_repo()         ← pipeline (Stream C)
      │   └─ UPDATE repo.status = 'succeeded' | 'failed'
      └─ _finalize_scan()
          └─ UPDATE scan.status = 'succeeded' | 'partial' | 'failed'

shutdown (SIGTERM/SIGINT):
  └─ stop_event.set()
  └─ heartbeat_task.cancel()
  └─ scheduler.shutdown(wait=False)
  └─ dispose_engine()
```

### 5.2 Heartbeat concurrency

The heartbeat runs as an `asyncio.create_task` coroutine concurrently with the scan processing loop. Both share the same asyncio event loop. Since `git_clone` and `analyze_repo` are themselves async (using `create_subprocess_exec` for clone, and async DB ops for analysis), the heartbeat task naturally gets CPU time during all await points.

The heartbeat writes to its own DB session (`SessionLocal()`) — it does not share sessions with the job processing loop.

### 5.3 Signal handling

`SIGTERM` (Docker stop) and `SIGINT` (Ctrl-C) both call `stop_event.set()`. The main loop checks `stop_event.is_set()` at the top of each iteration. A scan that is already in-flight at shutdown time will complete before the loop exits (no mid-scan interruption). If the scan takes longer than Docker's stop timeout (default 10s), the process is killed hard — stale recovery on next startup handles the partially-completed scan.

### 5.4 Worker ↔ pipeline interface

```python
# services/analysis/pipeline.py (Phase 1 Stream C)
# Import in worker.py:
# from archlens.services.analysis.pipeline import analyze_repo, RepoAnalysisContext, AnalysisResult

async def analyze_repo(
    repo_path: Path,
    repo_info: RepoAnalysisContext,
    session: AsyncSession,
    scan_job_id: str,
) -> AnalysisResult:
    """
    Runs the full analysis pipeline. Writes nodes/edges to DB.
    Returns AnalysisResult with .warnings (non-fatal) and .errors (fatal).
    Raises on unrecoverable error; partial warnings do NOT raise.
    """
```

The worker constructs a `RepoAnalysisContext` from the `ScanRepoStatus` ORM object before calling `analyze_repo`. It does NOT pass the ORM object directly. The pipeline is responsible for all graph persistence. The worker is responsible for clone/cleanup lifecycle only.

---

## 6. SSE Architecture

### 6.1 In-process pub/sub (API side)

```
SSE client connects to GET /scans/{id}/events
  │
  ▼
scan_events() route handler
  ├─ create asyncio.Queue via scan_event_bus.subscribe(scan_id)
  ├─ start asyncio.create_task(_poll_and_publish(...))
  └─ return StreamingResponse(event_generator())

event_generator() loop:
  ├─ queue.get() with 30s timeout
  │   ├─ message received → yield SSE frame
  │   └─ timeout → yield ": heartbeat\n\n"
  └─ on stop_event or terminal scan event → close generator

_poll_and_publish() runs concurrently:
  └─ every 2s: query DB for scan+repo status changes
      └─ scan_event_bus.publish(scan_id, event_type, data)
          └─ queue.put_nowait(msg) for each subscriber queue
```

### 6.2 SSE generator implementation

```python
async def event_generator(
    scan_id: str,
    request: Request,
) -> AsyncGenerator[str, None]:
    queue = scan_event_bus.subscribe(scan_id)
    stop = asyncio.Event()

    poll_task = asyncio.create_task(
        _poll_and_publish(scan_id, stop, _db_factory)
    )

    try:
        while True:
            # Detect client disconnect
            if await request.is_disconnected():
                break

            try:
                msg = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield format_sse_message(msg["event"], msg["data"])

                # If terminal event, drain queue then close
                if msg["event"] in ("scan.completed", "scan.failed"):
                    await asyncio.sleep(0.5)  # let any final events land
                    while not queue.empty():
                        m = queue.get_nowait()
                        yield format_sse_message(m["event"], m["data"])
                    break

            except asyncio.TimeoutError:
                yield format_sse_heartbeat()

    except GeneratorExit:
        pass
    finally:
        stop.set()
        poll_task.cancel()
        scan_event_bus.unsubscribe(scan_id, queue)
```

### 6.3 SSE event payload shapes

All events include `scan_id` and `updated_at` (ISO 8601 UTC).

```
event: scan.updated
data: {"scan_id":"...", "status":"running", "total_repos":20,
       "scanned":8, "failed":1, "updated_at":"..."}

event: repo.updated
data: {"scan_id":"...", "repo_id":"repo:ARCH/svc", "repo_slug":"svc",
       "status":"running", "phase":"scanning", "scanned":8, "failed":1,
       "total_repos":20, "updated_at":"..."}

event: scan.completed
data: {"scan_id":"...", "status":"succeeded", "total_repos":20,
       "scanned":20, "failed":0}

event: scan.failed
data: {"scan_id":"...", "status":"failed", "total_repos":20,
       "scanned":0, "failed":20}

: heartbeat          ← comment line, no event, every 30s
```

### 6.4 Client disconnect handling

`await request.is_disconnected()` is called at the top of each generator iteration (before the 30s queue wait). This polls FastAPI's ASGI send channel. On disconnect the `finally` block cancels the poll task and unsubscribes the queue, preventing memory leaks.

For proxies that buffer responses (nginx), the `X-Accel-Buffering: no` header disables proxy buffering.

---

## 7. Scheduler Integration

### 7.1 Initialization

`AsyncIOScheduler` is created and `.start()`-ed inside `run_worker_loop`, after `recover_stale_jobs`. It runs on the worker's asyncio event loop.

```python
scheduler = AsyncIOScheduler(
    executors={"default": AsyncIOExecutor()},
    job_defaults={"coalesce": True, "max_instances": 1},
)
scheduler.start()
```

No persistent job store is used. The job is re-added on every worker startup from the current `scan_schedule` setting in `app_settings`. This is intentional — the cron truth lives in the DB, not in APScheduler's store.

### 7.2 Schedule synchronisation

`sync_scheduler` is called every `SCHEDULER_SYNC_INTERVAL_SEC` (60 seconds) in the main loop. It compares the current cron string from `app_settings['scan_schedule'].value.cron` with the last known cron:

```
cron changed?
  ├─ new cron is blank/None → scheduler.remove_job("scheduled_scan") → disabled
  └─ new cron is non-blank  → CronTrigger.from_crontab(cron)
                               scheduler.add_job(..., replace_existing=True)
```

`CronTrigger.from_crontab("")` raises `ValueError`, so the blank check must happen before constructing the trigger.

### 7.3 Scheduled scan creation

The scheduled scan job (`_run_scheduled_scan`) creates a `ScanJob` with `trigger_type="scheduled"` using the same `scanning_svc.create_scan()` code path as manual scans. The repo list is derived from calling the Bitbucket connector's `list_all_repos()` — this uses whatever project/repo allowlist is currently configured in `app_settings`.

If the Bitbucket connector is not configured (missing credentials), the scheduled scan is silently skipped with a warning log. This prevents cron misfires from poisoning the error log.

### 7.4 Schedule storage contract

The `app_settings` row used for schedule configuration:

```
key:   "scan_schedule"
value: {"cron": "0 2 * * *"}   ← standard 5-field crontab format
       {"cron": ""}             ← disabled
```

The Settings endpoint (Stream A) writes this row. The worker reads it. This is the only coupling between Streams A and B for scheduling.

---

## 8. Scan Lifecycle State Machine

### ScanJob states

```
                    ┌─────────────────────────────────┐
                    ▼                                 │ retry_scan()
              ┌──────────┐                            │
   POST /scans │  queued  │──────────────────────────►│
              └────┬─────┘                            │
                   │ claim_next_scan()                │
                   ▼                                  │
              ┌──────────┐                            │
              │ running  │                            │
              └────┬─────┘                            │
                   │ _finalize_scan()                 │
          ┌────────┼────────────────┐                 │
          ▼        ▼                ▼                 │
     ┌──────────┐ ┌─────────┐ ┌─────────┐            │
     │succeeded │ │ partial │ │ failed  │────────────►┘
     └──────────┘ └────┬────┘ └─────────┘
                      │ retry_scan()
                      └──────────────► queued (trigger_type=retry)
```

`partial`: all repos processed but at least one failed and at least one succeeded.  
`failed`: scan itself crashed OR all repos failed.  


### ScanRepoStatus states

```
queued ──► running (phase=cloning) ──► running (phase=scanning) ──► succeeded
  ▲                                                                   (terminal)
  │
  └── failed ────────────────────────── (terminal)
       ▲
       └── from cloning phase (clone error)
       └── from scanning phase (pipeline error)
```

> DB stores `running` for both cloning and scanning phases; the `phase` field appears only in SSE payloads.

On retry: `failed` → `queued` (retries counter incremented, up to limit of 3).

### Scan creation flow

1. `POST /api/v1/scans` received
2. `scanning_svc.create_scan()` called
3. Bitbucket connector expands `project_keys` → repo list (API call)
4. Merge explicit `repos`, deduplicate
5. `ScanJob(status="queued")` inserted
6. N × `ScanRepoStatus(status="queued")` inserted atomically
7. 201 returned with `ScanSummary`
8. Worker (separate process) polls DB, claims the job within seconds
9. Worker processes repos, updating statuses and counters
10. SSE clients receive events via the polling loop in the API process

---

## 9. Error Handling

| Failure point | Behaviour |
|---|---|
| Bitbucket API unavailable at scan creation | `scanning_svc.create_scan()` raises `ConnectorError`; route returns 502/503 |
| No repos resolved after expansion+dedup | `scanning_svc.create_scan()` raises `ValueError`; route returns 422 |
| Duplicate `(scan_job_id, project_key, repo_slug)` | DB unique constraint violation; route returns 500 (should not happen if dedup works) |
| Worker crashes mid-scan | Next worker startup: `recover_stale_jobs()` resets stale `running` rows (both cloning and scanning phases) to `queued` |
| `git clone` timeout (default 300s) | `process_repo` catches `RuntimeError`; repo marked `failed`; error_msg set; scan continues to next repo |
| `git clone` non-zero exit | Same as above |
| `analyze_repo()` raises | Same as above; error appended to `scan_jobs.error_log` |
| `analyze_repo()` detects secrets in file | Pipeline logs warning, skips file, appends to `scan_repo_status.warnings`; repo continues — does NOT mark as failed |
| Worker killed with SIGKILL (Docker hard stop) | Stale recovery on restart handles it; git workdir may be orphaned — cleaned on next successful run of same repo |
| Orphaned workdirs | `process_repo` `finally` block calls `shutil.rmtree(workdir)`. On startup recovery, consider a `settings.workdir` sweep for directories older than N hours |
| SSE client disconnects | `is_disconnected()` detected in generator loop; poll task cancelled; queue unsubscribed |
| SSE queue full (slow client) | `put_nowait` drops message; client will catch up on next DB poll cycle (eventual consistency) |
| APScheduler job raises | APScheduler logs the error via `EVENT_JOB_ERROR` listener; job is rescheduled for next cron fire |
| Retry on non-failed scan | `retry_scan()` raises `ConflictError` (409) or `ValidationError` (422) |
| `FOR UPDATE SKIP LOCKED` contention | No error — second worker simply gets `None` from `claim_next_scan` and sleeps |
| DB connection lost during scan | `process_scan` will get SQLAlchemy connection errors; outer `try/except` marks scan as `failed` |

---

## 10. Concurrency Model

### FOR UPDATE SKIP LOCKED

Every worker instance runs the same `claim_next_scan()`. In a single-worker deployment (Phase 1 target), the lock is uncontested. If a second worker is ever added:

1. Both workers execute `SELECT ... WHERE status='queued' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED`.
2. Worker A gets the oldest row and locks it.
3. Worker B's query skips the locked row and gets the next oldest row (or `None`).
4. Neither worker can claim the same scan — PostgreSQL guarantees atomicity.

The claim and status update (`status = 'running'`) happen **within the same transaction** (via `async with db.begin()`). The lock is released only on commit.

```sql
-- Equivalent SQL for claim_next_scan
BEGIN;
SELECT * FROM scan_jobs
WHERE status = 'queued'
ORDER BY created_at ASC
LIMIT 1
FOR UPDATE SKIP LOCKED;

UPDATE scan_jobs SET status = 'running', updated_at = NOW() WHERE id = <claimed_id>;
COMMIT;  -- lock released here
```

### Repo-level concurrency (within a single scan)

`process_scan` respects `options.max_parallel_repos`:
- `1` (default): repos processed sequentially — simplest, no concurrent DB writes to same scan counters.
- `> 1`: `asyncio.Semaphore(max_parallel_repos)` with `asyncio.gather()`. Each `process_repo` uses its own `SessionLocal()` session so there is no shared session. Counter updates (`scanned += 1`, `failed += 1`) are NOT atomic across parallel repos in Phase 1 — they are best-effort. For Phase 1's default of `max_parallel_repos=1`, this is not an issue.

> **Phase 2 hardening**: if high `max_parallel_repos` is needed, use `UPDATE scan_jobs SET scanned = scanned + 1 WHERE id = $1` (atomic SQL increment) instead of ORM read-modify-write.

### Heartbeat vs scan processing

The heartbeat task (`run_heartbeat_loop`) and the scan processing loop run as concurrent asyncio tasks in the worker event loop. Both `git_clone` (via `create_subprocess_exec`) and `analyze_repo` (async I/O) naturally yield control to the event loop, allowing the heartbeat task to fire on schedule without being starved.

---

## 11. Testing Strategy

### 11.1 Unit tests (`tests/unit/`)

#### `tests/unit/services/test_scanning.py`
- `test_create_scan_deduplicates_repos`: duplicate `(project_key, slug)` pairs appear only once in repo rows.
- `test_create_scan_empty_result_raises`: raises `ValueError` when connector returns empty list.
- `test_retry_scan_resets_failed_repos`: failed repos transition to `queued`, `retries` incremented.
- `test_retry_scan_409_if_running`: raises `ConflictError` when scan is `running`.
- `test_retry_scan_422_if_no_failed`: raises when no failed repos exist.
- `test_list_scans_pagination`: offset/limit math is correct.
- `test_list_scans_status_filter`: only matching scans returned.

**Mocking strategy**: use `AsyncMock` + `MagicMock` for `AsyncSession`. Patch `SessionLocal`. No real DB required for unit tests.

#### `tests/unit/services/test_worker.py`
- `test_claim_next_scan_returns_none_when_empty`: empty DB → returns `None`.
- `test_claim_next_scan_sets_running`: scan transitioned to `running`.
- `test_recover_stale_jobs_resets_running`: `running` repo rows older than 10min reset to `queued`.
- `test_recover_stale_jobs_ignores_recent`: rows updated < 10min ago are NOT reset.
- `test_git_clone_timeout_raises`: patch `asyncio.create_subprocess_exec`; simulate timeout.
- `test_git_clone_nonzero_exit_raises`: simulate non-zero returncode.
- `test_git_clone_cleans_workdir_on_failure`: workdir removed on error.
- `test_process_repo_succeeds`: happy path — status transitions, counters updated.
- `test_process_repo_clone_fails`: repo marked `failed`; error_log appended; workdir cleaned.
- `test_finalize_scan_succeeded`: all succeeded → `succeeded`.
- `test_finalize_scan_partial`: some failed → `partial`.
- `test_finalize_scan_failed`: all failed → `failed`.
- `test_sync_scheduler_adds_job`: non-empty cron → APScheduler job added.
- `test_sync_scheduler_removes_job_on_blank`: empty cron → job removed.
- `test_sync_scheduler_noop_on_same_cron`: same cron → scheduler not touched.

**Mocking strategy**: `AsyncMock` for `SessionLocal`; `MagicMock` for `AsyncIOScheduler`; patch `asyncio.create_subprocess_exec` with `AsyncMock` returning a fake process object.

#### `tests/unit/services/test_sse.py`
- `test_subscribe_creates_queue`: `subscribe()` returns a `Queue`.
- `test_publish_delivers_to_subscribers`: message received on queue after `publish()`.
- `test_publish_drops_when_queue_full`: `QueueFull` does not raise; message silently dropped.
- `test_unsubscribe_removes_queue`: subsequent `publish()` does not deliver.
- `test_format_sse_message`: output matches `"event: X\ndata: {...}\n\n"`.
- `test_format_heartbeat`: output is `": heartbeat\n\n"`.

#### `tests/unit/schemas/test_scans.py`
- `test_scan_create_requires_repos_or_keys`: both empty → `ValidationError`.
- `test_scan_options_max_parallel_capped`: value > 16 → `ValidationError`.
- `test_retry_request_defaults`: `mode` defaults to `"failed_only"`.

### 11.2 Integration tests (`tests/integration/`)

These tests require a real PostgreSQL instance (use `pytest-asyncio` + test DB).

#### `tests/integration/test_scan_api.py`
- `test_create_scan_201`: POST returns 201 with correct shape.
- `test_create_scan_bitbucket_unavailable_503`: connector raises → 503.
- `test_get_scan_404`: unknown scan_id → 404.
- `test_list_scans_pagination`: creates 5 scans, fetches page 2 of page_size=3.
- `test_list_scans_status_filter`: only `running` scans returned.
- `test_retry_running_scan_409`: 409 returned.
- `test_retry_no_failed_repos_422`: 422 returned.

#### `tests/integration/test_worker_claim.py`
- `test_skip_locked_prevents_double_claim`: two concurrent coroutines both call `claim_next_scan`; each gets a distinct scan (or one gets `None`); no scan claimed twice.
  - Implementation: insert 2 scans, `asyncio.gather(claim_next_scan(db1), claim_next_scan(db2))`, assert both IDs are distinct.

#### `tests/integration/test_sse_stream.py`
- `test_sse_delivers_scan_updated_event`: use `httpx.AsyncClient` with streaming; publish a `scan.updated` event; verify the SSE frame is received.
- `test_sse_heartbeat_on_idle`: no events for 30s → heartbeat comment received.
- `test_sse_closes_on_terminal_event`: `scan.completed` event → stream closes.

**Mocking strategy for integration tests**: use `respx` to mock Bitbucket HTTP calls. Use a real test PostgreSQL DB (from `docker-compose.yml` or `pytest` fixtures with `asyncpg`). Override `get_settings()` in conftest using `monkeypatch`.

### 11.3 Test fixtures (`tests/conftest.py`)

```python
@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provides a test DB session that rolls back after each test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()

@pytest.fixture
def scan_factory(db_session):
    """Creates ScanJob rows in test DB."""
    async def _make(status="queued", trigger_type="manual", **kwargs):
        ...
    return _make
```

### 11.4 What NOT to test in unit tests
- `AsyncIOScheduler` internals — mock the scheduler object entirely.
- `asyncio.create_subprocess_exec` subprocess behaviour — mock it.
- Actual Bitbucket API — always mock with `respx`.
- `analyze_repo` in worker tests — mock with `AsyncMock(return_value=None)`.

---

## 12. Open Implementation Notes

1. **`_get_connector()` in worker**: needs lazy resolution — import `BitbucketDCConnector` from `services/bitbucket.py` (Stream A). On first call, read credentials from `app_settings` table. Raise `ConnectorNotConfigured` if unconfigured. Cache the connector in a module-level variable for the worker's lifetime, refreshing if credentials change.

2. **Workdir collision**: `settings.workdir / scan_id / f"{project_key}_{repo_slug}"` is unique per scan+repo. No collision risk. On retry (same `scan_id`, different `ScanRepoStatus.id`), the same workdir path may be reused — `mkdir(exist_ok=True)` handles this; git clone will fail if directory is non-empty, so prior cleanup in `finally` is essential.

3. **Branch resolution**: `repo.branch is None` means use the repo's default branch. `git clone` without `--branch` uses the remote default. No Bitbucket API call needed. If the default branch is needed in the `ScanRepoStatus` record, update after clone by reading `git symbolic-ref refs/remotes/origin/HEAD`.

4. **Scan name uniqueness**: no uniqueness constraint on `scan_jobs.name` — duplicate names are allowed. The ID is the canonical identifier.

5. **`scan_repo_status.repo_id` format**: `f"repo:{project_key}/{repo_slug}"`. This matches the node ID format used in the graph layer for service nodes derived from repos.

6. **`analyze_repo` signature**: the canonical signature is `analyze_repo(repo_path, repo_info, session, scan_job_id) -> AnalysisResult` as defined in Stream C (`services/analysis/pipeline.py`). The worker constructs a `RepoAnalysisContext` from the `ScanRepoStatus` ORM object and passes it as `repo_info`. If Stream C is not ready, use a stub: `async def analyze_repo(repo_path, repo_info, session, scan_job_id): await asyncio.sleep(0); return AnalysisResult(warnings=[], errors=[])`.

7. **Logging**: every scan processing log must include `scan_id=scan.id` in structlog context. Every repo log must include `repo_id`, `project_key`, `repo_slug`, `stage`. Use `logger.bind(scan_id=...).info(...)`.

8. **Error log truncation**: `scan_jobs.error_log` is a JSONB array. Cap at 100 entries to prevent unbounded growth. When appending, check `len(s.error_log) < 100` before appending.
