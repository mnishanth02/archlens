"""
Background worker: job claiming, repo processing, heartbeat, and APScheduler wiring.

Designed to run as a separate Docker process (worker_main.py entry point).
Communicates with the API process only through the shared PostgreSQL database.
"""
from __future__ import annotations

import asyncio
import re
import shutil
from datetime import UTC, datetime, timedelta
from typing import Any

from apscheduler.executors.asyncio import AsyncIOExecutor
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.db import SessionLocal
from archlens.core.logging import get_logger
from archlens.db.models import AppSetting, Edge, ScanJob, ScanRepoStatus
from archlens.services import scanning as scanning_svc
from archlens.services.sse import ScanEventBus

try:
    from archlens.services.bitbucket import get_bitbucket_connector
except ImportError:
    get_bitbucket_connector = None  # type: ignore

try:
    from archlens.services.analysis.pipeline import (
        AnalysisResult,
        RepoAnalysisContext,
        analyze_repo,
    )
except ImportError as exc:
    analyze_repo = None  # type: ignore
    RepoAnalysisContext = None  # type: ignore
    AnalysisResult = None  # type: ignore
    analysis_pipeline_import_error: ImportError | None = exc
else:
    analysis_pipeline_import_error = None

logger = get_logger(__name__)

STALE_THRESHOLD_MINUTES = 10
POLL_INTERVAL_SEC = 5
SCHEDULER_SYNC_INTERVAL_SEC = 60


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_connector(session: AsyncSession):  # type: ignore[return]
    """Return a configured Bitbucket connector or raise RuntimeError."""
    if get_bitbucket_connector is None:
        raise RuntimeError("connector_not_configured")
    return await get_bitbucket_connector(session)


def _sanitize_credentials(text: str) -> str:
    """Remove embedded credentials from error messages."""
    return re.sub(r"://[^@]+@", "://***@", text)


def _duration_ms(started_at: datetime | None, ended_at: datetime | None = None) -> int | None:
    if started_at is None:
        return None
    finished_at = ended_at or datetime.now(UTC)
    return max(0, int((finished_at - started_at).total_seconds() * 1000))


def _repo_log_context(
    *,
    scan_id: str,
    repo: ScanRepoStatus,
    stage: str,
    repo_started_at: datetime | None,
    ended_at: datetime | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    context: dict[str, Any] = {
        "scan_id": scan_id,
        "project_key": repo.project_key,
        "repo_id": repo.repo_id,
        "repo_slug": repo.repo_slug,
        "stage": stage,
    }
    duration_ms = _duration_ms(repo_started_at, ended_at)
    if duration_ms is not None:
        context["duration_ms"] = duration_ms
    if extra:
        context.update(extra)
    return context


# ---------------------------------------------------------------------------
# Stale job recovery
# ---------------------------------------------------------------------------


async def recover_stale_jobs(db: AsyncSession) -> None:
    """
    Called once on worker startup.
    Resets in-flight repo/scan rows abandoned by a prior worker crash.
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

    # Recompute scanned/failed counters for reset scans
    reset_scans = (
        (await db.execute(select(ScanJob).where(ScanJob.status == "queued"))).scalars().all()
    )
    for scan in reset_scans:
        repos = (
            (
                await db.execute(
                    select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan.id)
                )
            )
            .scalars()
            .all()
        )
        scan.scanned = sum(1 for r in repos if r.status == "succeeded")
        scan.failed = sum(1 for r in repos if r.status == "failed")
    await db.commit()

    logger.info("stale_job_recovery_complete")


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------


async def write_heartbeat(db: AsyncSession) -> None:
    value_dict = {"timestamp": datetime.now(UTC).isoformat()}
    existing = await db.get(AppSetting, "worker_heartbeat")
    if existing is None:
        db.add(AppSetting(key="worker_heartbeat", value=value_dict, is_encrypted=False))
    else:
        existing.value = value_dict
    await db.commit()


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


# ---------------------------------------------------------------------------
# Scan claiming
# ---------------------------------------------------------------------------


async def claim_next_scan(db: AsyncSession) -> ScanJob | None:
    """
    Atomically claims the oldest queued scan.
    FOR UPDATE SKIP LOCKED ensures only one worker instance claims each scan.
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
    await db.refresh(scan)
    return scan


# ---------------------------------------------------------------------------
# SSE payload builders (worker-side)
# ---------------------------------------------------------------------------


def _build_repo_payload(
    repo: ScanRepoStatus,
    status: str,
    scan: ScanJob,
    phase: str | None = None,
) -> dict:
    data: dict = {
        "scan_id": scan.id,
        "repo_id": repo.repo_id,
        "repo_slug": repo.repo_slug,
        "status": status,
        "scanned": scan.scanned,
        "failed": scan.failed,
        "total_repos": scan.total_repos,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    if phase is not None:
        data["phase"] = phase
    return data


# ---------------------------------------------------------------------------
# Repo processing
# ---------------------------------------------------------------------------


async def process_repo(
    repo: ScanRepoStatus,
    scan: ScanJob,
    event_bus: ScanEventBus,
) -> None:
    """
    Full lifecycle for one repo within a scan:
    queued → running (cloning) → running (scanning) → succeeded | failed
    DB status is always 'running' during both phases; SSE payloads carry a 'phase' field.
    """
    settings = get_settings()
    workdir = settings.workdir / scan.id / f"{repo.project_key}_{repo.repo_slug}"
    repo_started_at = datetime.now(UTC)
    stage = "cloning"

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
            if succeeded:
                stmt = (
                    update(ScanJob)
                    .where(ScanJob.id == scan.id)
                    .values(updated_at=datetime.now(UTC), scanned=ScanJob.scanned + 1)
                )
            else:
                stmt = (
                    update(ScanJob)
                    .where(ScanJob.id == scan.id)
                    .values(updated_at=datetime.now(UTC), failed=ScanJob.failed + 1)
                )

            await db.execute(stmt)
            await db.commit()

        if succeeded:
            scan.scanned += 1
            return
        scan.failed += 1

    try:
        # ── cloning ──────────────────────────────────────────────────────────
        now = repo_started_at
        await _update_repo_status("running", started_at=now)
        event_bus.publish(
            scan.id, "repo.updated", _build_repo_payload(repo, "running", scan, phase="cloning")
        )

        async with SessionLocal() as db:
            connector = await _get_connector(db)
        workdir.mkdir(parents=True, exist_ok=True)
        await connector.clone_repo(
            project_key=repo.project_key,
            repo_slug=repo.repo_slug,
            destination=workdir,
            branch=repo.branch,
        )
        logger.info(
            "repo_cloned",
            **_repo_log_context(
                scan_id=scan.id,
                repo=repo,
                stage=stage,
                repo_started_at=repo_started_at,
            ),
        )

        # ── scanning ─────────────────────────────────────────────────────────
        stage = "scanning"
        await _update_repo_status("running")
        event_bus.publish(
            scan.id, "repo.updated", _build_repo_payload(repo, "running", scan, phase="scanning")
        )

        if analyze_repo is not None and RepoAnalysisContext is not None:
            async with SessionLocal() as db:
                repo_info = RepoAnalysisContext(
                    project_key=repo.project_key,
                    repo_slug=repo.repo_slug,
                    repo_name=repo.repo_name,
                    branch=repo.branch,
                )
                result = await analyze_repo(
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
                    logger.warning(
                        "analysis_warnings",
                        **_repo_log_context(
                            scan_id=scan.id,
                            repo=repo,
                            stage=stage,
                            repo_started_at=repo_started_at,
                            extra={"warnings": result.warnings},
                        ),
                    )
        else:
            logger.error(
                "analysis_pipeline_unavailable",
                **_repo_log_context(
                    scan_id=scan.id,
                    repo=repo,
                    stage=stage,
                    repo_started_at=repo_started_at,
                    extra={
                        "error": str(analysis_pipeline_import_error)
                        if analysis_pipeline_import_error is not None
                        else None
                    },
                ),
            )
            raise RuntimeError("analysis_pipeline_unavailable")

        # ── succeeded ────────────────────────────────────────────────────────
        completed_at = datetime.now(UTC)
        await _update_repo_status("succeeded", completed_at=completed_at)
        await _update_scan_counters(succeeded=True)
        event_bus.publish(
            scan.id, "repo.updated", _build_repo_payload(repo, "succeeded", scan)
        )
        logger.info(
            "repo_scanned",
            **_repo_log_context(
                scan_id=scan.id,
                repo=repo,
                stage=stage,
                repo_started_at=repo_started_at,
                ended_at=completed_at,
            ),
        )

    except Exception as exc:
        error_str = _sanitize_credentials(str(exc)[:2000])
        completed_at = datetime.now(UTC)
        logger.exception(
            "repo_processing_failed",
            **_repo_log_context(
                scan_id=scan.id,
                repo=repo,
                stage=stage,
                repo_started_at=repo_started_at,
                ended_at=completed_at,
                extra={"error": error_str},
            ),
        )
        await _update_repo_status("failed", error_msg=error_str, completed_at=completed_at)
        await _update_scan_counters(succeeded=False)
        event_bus.publish(
            scan.id, "repo.updated", _build_repo_payload(repo, "failed", scan)
        )

        async with SessionLocal() as db:
            s = await db.get(ScanJob, scan.id)
            if s:
                s.error_log = [
                    *(s.error_log or []),
                    {
                        "repo_slug": repo.repo_slug,
                        "project_key": repo.project_key,
                        "message": error_str,
                    },
                ]
                s.updated_at = datetime.now(UTC)
                await db.commit()

    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        logger.debug("workdir_cleaned", path=str(workdir))


# ---------------------------------------------------------------------------
# Scan finalization
# ---------------------------------------------------------------------------


async def _finalize_scan(scan: ScanJob, event_bus: ScanEventBus) -> None:
    """Determines and persists final scan status, then emits terminal SSE event."""
    async with SessionLocal() as db:
        result = await db.execute(
            select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan.id)
        )
        repos = list(result.scalars().all())
        total = len(repos)
        succeeded = sum(1 for r in repos if r.status == "succeeded")
        failed = sum(1 for r in repos if r.status == "failed")
        warning_count = sum(len(r.warnings or []) for r in repos)
        repo_durations_ms = [
            int((r.completed_at - r.started_at).total_seconds() * 1000)
            for r in repos
            if r.started_at is not None and r.completed_at is not None
        ]
        avg_repo_duration_ms = (
            int(sum(repo_durations_ms) / len(repo_durations_ms))
            if repo_durations_ms
            else None
        )
        edge_rows = (
            await db.execute(
                select(Edge.confidence, Edge.status, func.count())
                .where(Edge.last_seen_scan_id == scan.id)
                .group_by(Edge.confidence, Edge.status)
            )
        ).all()
        edge_counts_by_confidence: dict[str, int] = {}
        edge_counts_by_status: dict[str, int] = {}
        edge_counts_by_confidence_status: dict[str, dict[str, int]] = {}

        for confidence, edge_status, count in edge_rows:
            if confidence is None or edge_status is None:
                continue
            count_value = int(count)
            edge_counts_by_confidence[confidence] = (
                edge_counts_by_confidence.get(confidence, 0) + count_value
            )
            edge_counts_by_status[edge_status] = (
                edge_counts_by_status.get(edge_status, 0) + count_value
            )
            edge_counts_by_confidence_status.setdefault(confidence, {})[edge_status] = count_value

        if failed == 0:
            final_status = "succeeded"
        elif succeeded == 0:
            final_status = "failed"
        else:
            final_status = "partial"

        s = await db.get(ScanJob, scan.id)
        finalized_at = datetime.now(UTC)
        if s:
            s.status = final_status
            s.scanned = succeeded
            s.failed = failed
            s.updated_at = finalized_at
            await db.commit()
            scan_duration_ms = _duration_ms(s.created_at, finalized_at)
        else:
            scan_duration_ms = _duration_ms(scan.created_at, finalized_at)

    sse_event = "scan.completed" if final_status in ("succeeded", "partial") else "scan.failed"
    event_bus.publish(
        scan.id,
        sse_event,
        {
            "scan_id": scan.id,
            "status": final_status,
            "total_repos": total,
            "scanned": succeeded,
            "failed": failed,
        },
    )
    logger.info(
        "scan_finalized",
        scan_id=scan.id,
        status=final_status,
        total_repos=total,
        scanned=succeeded,
        failed=failed,
        duration_ms=scan_duration_ms,
        avg_repo_duration_ms=avg_repo_duration_ms,
        warning_count=warning_count,
        edge_counts_by_confidence=edge_counts_by_confidence,
        edge_counts_by_status=edge_counts_by_status,
        edge_counts_by_confidence_status=edge_counts_by_confidence_status,
    )


# ---------------------------------------------------------------------------
# Scan processing
# ---------------------------------------------------------------------------


async def process_scan(scan: ScanJob, event_bus: ScanEventBus) -> None:
    """Processes all queued repos for a scan, respecting max_parallel_repos."""
    options = (scan.parameters or {}).get("options", {})
    max_parallel = min(int(options.get("max_parallel_repos", 1)), 16)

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


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------


async def _run_scheduled_scan() -> None:
    """APScheduler job: creates a scan using the current Bitbucket allowlist."""
    logger.info("scheduled_scan_triggered")
    try:
        from archlens.schemas.scans import RepoRef, ScanCreateRequest, ScanOptions

        async with SessionLocal() as session:
            connector = await _get_connector(session)
            all_repos: list[RepoRef] = []
            page = 1
            while True:
                projects, total = await connector.list_projects(page=page, page_size=100)
                for project in projects:
                    repo_page = 1
                    while True:
                        repos, repo_total = await connector.list_repos(
                            project.key, page=repo_page, page_size=100
                        )
                        for r in repos:
                            all_repos.append(RepoRef(project_key=project.key, slug=r.slug))
                        if repo_page * 100 >= repo_total:
                            break
                        repo_page += 1
                if page * 100 >= total:
                    break
                page += 1

            if not all_repos:
                logger.warning("scheduled_scan_skipped_no_repos")
                return

            payload = ScanCreateRequest(
                name=f"Scheduled {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M')}",
                project_keys=[],
                repos=all_repos,
                branch=None,
                options=ScanOptions(),
            )
            await scanning_svc.create_scan(payload, session, trigger_type="scheduled")
            logger.info("scheduled_scan_created")
    except Exception:
        logger.exception("scheduled_scan_create_failed")


async def sync_scheduler(
    scheduler: AsyncIOScheduler,
    last_cron: str | None,
    db: AsyncSession,
) -> str | None:
    """
    Reads scan_schedule from app_settings and updates APScheduler if it changed.
    Returns the current cron string (or None if disabled).
    """
    setting = await db.get(AppSetting, "scan_schedule")
    cron = (
        setting.value.get("cron") if setting and isinstance(setting.value, dict) else None
    ) or ""
    cron = cron.strip()

    if cron == (last_cron or ""):
        return last_cron

    job_id = "scheduled_scan"

    if not cron:
        try:
            scheduler.remove_job(job_id)
            logger.info("scheduler_disabled")
        except Exception:
            pass
        return None

    try:
        trigger = CronTrigger.from_crontab(cron)
        scheduler.add_job(
            _run_scheduled_scan,
            trigger=trigger,
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=300,
        )
        logger.info("scheduler_updated", cron=cron)
        return cron
    except Exception:
        logger.exception("scheduler_sync_failed", cron=cron)
        return last_cron


# ---------------------------------------------------------------------------
# Main worker loop
# ---------------------------------------------------------------------------


async def run_worker_loop(stop_event: asyncio.Event, event_bus: ScanEventBus) -> None:
    """Main worker coroutine. Runs until stop_event is set."""
    logger.info("worker_loop_starting")

    async with SessionLocal() as db:
        await recover_stale_jobs(db)

    heartbeat_task = asyncio.create_task(run_heartbeat_loop(stop_event))

    scheduler = AsyncIOScheduler(
        executors={"default": AsyncIOExecutor()},
        job_defaults={"coalesce": True, "max_instances": 1},
    )
    scheduler.start()
    current_cron: str | None = None
    scheduler_sync_counter = 0

    try:
        while not stop_event.is_set():
            scheduler_sync_counter += 1
            if scheduler_sync_counter >= (SCHEDULER_SYNC_INTERVAL_SEC // POLL_INTERVAL_SEC):
                scheduler_sync_counter = 0
                try:
                    async with SessionLocal() as db:
                        current_cron = await sync_scheduler(scheduler, current_cron, db)
                except Exception:
                    logger.exception("scheduler_sync_error")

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
