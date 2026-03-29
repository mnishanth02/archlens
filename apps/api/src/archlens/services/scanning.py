"""Scan lifecycle service — all DB operations for scan CRUD."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.logging import get_logger
from archlens.db.models import ScanJob, ScanRepoStatus
from archlens.schemas.scans import (
    PaginatedRepoStatuses,
    PaginatedScans,
    ScanCreateRequest,
    ScanDetail,
    ScanRepoStatusItem,
    ScanSummary,
)

try:
    from archlens.services.bitbucket import get_bitbucket_connector
except ImportError:
    get_bitbucket_connector = None  # type: ignore

logger = get_logger(__name__)

VALID_SCAN_STATUSES = {"queued", "running", "succeeded", "partial", "failed"}
VALID_REPO_STATUSES = {"queued", "running", "succeeded", "failed"}


class ConnectorNotConfiguredError(Exception):
    """Raised when the Bitbucket connector is not available."""


class ScanNotFoundError(Exception):
    """Raised when a scan cannot be found."""


class ScanConflictError(Exception):
    """Raised on invalid state transitions (e.g., retrying a running scan)."""


async def create_scan(
    payload: ScanCreateRequest,
    db: AsyncSession,
    *,
    trigger_type: str = "manual",
) -> ScanJob:
    """
    Resolve repos, create a ScanJob + N ScanRepoStatus rows, and return the job.
    Raises ConnectorNotConfiguredError if project_keys provided but connector missing.
    Raises ValueError if no repos resolved after deduplication.
    """
    repo_map: dict[tuple[str, str], dict[str, Any]] = {}

    if payload.project_keys:
        if get_bitbucket_connector is None:
            raise ConnectorNotConfiguredError(
                "Bitbucket connector is not configured; cannot expand project_keys"
            )
        connector = await get_bitbucket_connector(db)
        for project_key in payload.project_keys:
            try:
                page = 1
                while True:
                    repo_list, total = await connector.list_repos(
                        project_key, page=page, page_size=100
                    )
                    for repo in repo_list:
                        key = (project_key, repo.slug)
                        if key not in repo_map:
                            repo_map[key] = {
                                "project_key": project_key,
                                "slug": repo.slug,
                                "name": getattr(repo, "name", repo.slug),
                            }
                    if page * 100 >= total:
                        break
                    page += 1
            except Exception as exc:
                logger.exception("bitbucket_list_repos_failed", project_key=project_key)
                raise exc

    for ref in payload.repos:
        key = (ref.project_key, ref.slug)
        if key not in repo_map:
            repo_map[key] = {
                "project_key": ref.project_key,
                "slug": ref.slug,
                "name": ref.slug,
            }

    if not repo_map:
        raise ValueError("no repos resolved after deduplication")

    scan_id = f"scan-{uuid4().hex[:12]}"
    scan_job = ScanJob(
        id=scan_id,
        name=payload.name,
        status="queued",
        trigger_type=trigger_type,
        total_repos=len(repo_map),
        parameters=payload.model_dump(),
    )
    db.add(scan_job)

    repo_statuses = [
        ScanRepoStatus(
            id=uuid4().hex,
            scan_job_id=scan_id,
            repo_id=f"{info['project_key']}/{info['slug']}",
            project_key=info["project_key"],
            repo_slug=info["slug"],
            repo_name=info["name"],
            branch=payload.branch,
            status="queued",
        )
        for info in repo_map.values()
    ]
    db.add_all(repo_statuses)

    await db.commit()
    await db.refresh(scan_job)
    return scan_job


async def list_scans(
    page: int,
    page_size: int,
    status_filter: str | None,
    db: AsyncSession,
) -> tuple[list[ScanJob], int]:
    """Return a paginated list of scans, optionally filtered by status."""
    q = select(ScanJob).order_by(ScanJob.created_at.desc())
    if status_filter:
        q = q.where(ScanJob.status == status_filter)

    count_q = select(func.count()).select_from(q.subquery())
    total: int = (await db.execute(count_q)).scalar_one()
    items = (
        (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    )
    return list(items), total


async def get_scan(scan_id: str, db: AsyncSession) -> ScanJob | None:
    return await db.get(ScanJob, scan_id)


async def list_scan_repos(
    scan_id: str,
    page: int,
    page_size: int,
    status_filter: str | None,
    db: AsyncSession,
) -> tuple[list[ScanRepoStatus], int]:
    """Return a paginated list of repo statuses for a scan."""
    q = (
        select(ScanRepoStatus)
        .where(ScanRepoStatus.scan_job_id == scan_id)
        .order_by(ScanRepoStatus.created_at.asc())
    )
    if status_filter:
        q = q.where(ScanRepoStatus.status == status_filter)

    count_q = select(func.count()).select_from(q.subquery())
    total: int = (await db.execute(count_q)).scalar_one()
    items = (
        (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    )
    return list(items), total


async def retry_scan(scan_id: str, db: AsyncSession) -> ScanJob:
    """
    Reset failed repos to queued and re-queue the scan.
    Raises ScanNotFoundError, ScanConflictError, or ValueError as appropriate.
    """
    scan = await db.get(ScanJob, scan_id)
    if scan is None:
        raise ScanNotFoundError(scan_id)

    if scan.status == "running":
        raise ScanConflictError("cannot retry a scan that is currently running")

    result = await db.execute(
        select(ScanRepoStatus).where(
            ScanRepoStatus.scan_job_id == scan_id,
            ScanRepoStatus.status == "failed",
        )
    )
    failed_repos = list(result.scalars().all())

    if not failed_repos:
        raise ValueError("no failed repos to retry")

    repos_to_retry = [r for r in failed_repos if r.retries < 3]
    if not repos_to_retry:
        raise ValueError("all failed repos have reached the retry limit of 3")

    now = datetime.utcnow()
    for repo in repos_to_retry:
        repo.status = "queued"
        repo.retries += 1
        repo.error_msg = None
        repo.started_at = None
        repo.completed_at = None
        repo.updated_at = now

    scan.status = "queued"
    scan.trigger_type = "retry"
    scan.failed = sum(1 for r in failed_repos if r.retries >= 3)
    scan.updated_at = now

    await db.commit()
    await db.refresh(scan)
    return scan


async def _update_scan_counts(session: AsyncSession, scan_job_id: str) -> None:
    """Recompute and persist scanned/failed counters for a scan job."""
    result = await session.execute(
        select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan_job_id)
    )
    repos = list(result.scalars().all())
    scan = await session.get(ScanJob, scan_job_id)
    if scan is None:
        return
    scan.scanned = sum(1 for r in repos if r.status == "succeeded")
    scan.failed = sum(1 for r in repos if r.status == "failed")
    scan.total_repos = len(repos)
    await session.commit()


def _scan_to_summary(scan: ScanJob) -> ScanSummary:
    return ScanSummary.model_validate(scan)


def _scan_to_detail(scan: ScanJob) -> ScanDetail:
    return ScanDetail.model_validate(scan)


def _repo_to_item(repo: ScanRepoStatus) -> ScanRepoStatusItem:
    return ScanRepoStatusItem.model_validate(repo)


def build_paginated_scans(
    items: list[ScanJob], page: int, page_size: int, total: int
) -> PaginatedScans:
    return PaginatedScans(
        items=[_scan_to_summary(s) for s in items],
        page=page,
        page_size=page_size,
        total=total,
    )


def build_paginated_repos(
    items: list[ScanRepoStatus], page: int, page_size: int, total: int
) -> PaginatedRepoStatuses:
    return PaginatedRepoStatuses(
        items=[_repo_to_item(r) for r in items],
        page=page,
        page_size=page_size,
        total=total,
    )
