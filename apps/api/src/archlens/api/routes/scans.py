"""Scan lifecycle API routes."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi import status as http_status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import SessionLocal, get_db
from archlens.core.logging import get_logger, request_id_context
from archlens.core.security import get_current_user
from archlens.db.models import ScanJob, ScanRepoStatus
from archlens.schemas.scans import (
    PaginatedRepoStatuses,
    PaginatedScans,
    RetryRequest,
    ScanCreateRequest,
    ScanDetail,
    ScanSummary,
)
from archlens.services import scanning as scanning_svc
from archlens.services.scanning import (
    ConnectorNotConfiguredError,
    ScanConflictError,
    ScanNotFoundError,
    build_paginated_repos,
    build_paginated_scans,
)
from archlens.services.sse import (
    format_sse_heartbeat,
    format_sse_message,
    scan_event_bus,
)

router = APIRouter(prefix="/scans")
logger = get_logger(__name__)

VALID_SCAN_STATUSES = {"queued", "running", "succeeded", "partial", "failed"}
VALID_REPO_STATUSES = {"queued", "running", "succeeded", "failed"}


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
                "request_id": request_id_context.get(),
            }
        },
    )


# ---------------------------------------------------------------------------
# SSE helpers
# ---------------------------------------------------------------------------


def _scan_event_type(scan_status: str) -> str:
    if scan_status == "running":
        return "scan.updated"
    if scan_status in ("succeeded", "partial"):
        return "scan.completed"
    if scan_status == "failed":
        return "scan.failed"
    return "scan.updated"


def _build_scan_event_data(scan: ScanJob) -> dict[str, Any]:
    return {
        "scan_id": scan.id,
        "status": scan.status,
        "total_repos": scan.total_repos,
        "scanned": scan.scanned,
        "failed": scan.failed,
        "updated_at": scan.updated_at.isoformat() if scan.updated_at else None,
    }


def _build_repo_event_data(scan: ScanJob, repo: ScanRepoStatus) -> dict[str, Any]:
    return {
        "scan_id": scan.id,
        "repo_id": repo.repo_id,
        "repo_slug": repo.repo_slug,
        "status": repo.status,
        "scanned": scan.scanned,
        "failed": scan.failed,
        "total_repos": scan.total_repos,
        "updated_at": repo.updated_at.isoformat() if repo.updated_at else None,
    }


async def _fetch_repos(scan_id: str, db: AsyncSession) -> list[ScanRepoStatus]:
    from sqlalchemy import select

    result = await db.execute(
        select(ScanRepoStatus).where(ScanRepoStatus.scan_job_id == scan_id)
    )
    return list(result.scalars().all())


async def _poll_and_publish(
    scan_id: str,
    stop: asyncio.Event,
    db_factory: Any,
) -> None:
    """
    Runs as asyncio background task for each SSE connection.
    Polls DB every 2s; publishes diffs to scan_event_bus.
    """
    last_scan_updated_at: datetime | None = None
    last_repo_states: dict[str, str] = {}

    while not stop.is_set():
        try:
            async with db_factory() as db:
                scan = await db.get(ScanJob, scan_id)
                if scan is None:
                    stop.set()
                    break

                if scan.updated_at != last_scan_updated_at:
                    last_scan_updated_at = scan.updated_at
                    event_type = _scan_event_type(scan.status)
                    scan_event_bus.publish(scan_id, event_type, _build_scan_event_data(scan))
                    if scan.status in ("succeeded", "partial", "failed"):
                        await asyncio.sleep(1)
                        stop.set()
                        break

                repos = await _fetch_repos(scan_id, db)
                for repo in repos:
                    prev = last_repo_states.get(repo.id)
                    if prev != repo.status:
                        last_repo_states[repo.id] = repo.status
                        scan_event_bus.publish(
                            scan_id, "repo.updated", _build_repo_event_data(scan, repo)
                        )
        except Exception:
            logger.exception("sse_poll_error", scan_id=scan_id)

        await asyncio.sleep(2)


async def event_generator(
    scan_id: str,
    request: Request,
) -> AsyncGenerator[str, None]:
    queue = scan_event_bus.subscribe(scan_id)
    stop = asyncio.Event()

    poll_task = asyncio.create_task(_poll_and_publish(scan_id, stop, SessionLocal))

    try:
        while True:
            if await request.is_disconnected():
                break

            try:
                msg = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield format_sse_message(msg["event"], msg["data"])

                if msg["event"] in ("scan.completed", "scan.failed"):
                    await asyncio.sleep(0.5)
                    while not queue.empty():
                        m = queue.get_nowait()
                        yield format_sse_message(m["event"], m["data"])
                    break

            except TimeoutError:
                yield format_sse_heartbeat()

    except GeneratorExit:
        pass
    finally:
        stop.set()
        poll_task.cancel()
        scan_event_bus.unsubscribe(scan_id, queue)


# ---------------------------------------------------------------------------
# Route handlers
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=ScanDetail,
    status_code=http_status.HTTP_201_CREATED,
    tags=["scans"],
    operation_id="scans-create",
)
async def create_scan(
    payload: ScanCreateRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> ScanDetail | JSONResponse:
    try:
        scan_job = await scanning_svc.create_scan(payload, db)
    except ConnectorNotConfiguredError as exc:
        return _error_response(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            code="CONNECTOR_NOT_CONFIGURED",
            message=str(exc),
        )
    except Exception as exc:
        return _error_response(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="SCAN_CREATE_FAILED",
            message=str(exc),
        )
    return ScanDetail.model_validate(scan_job)


@router.get(
    "",
    response_model=PaginatedScans,
    tags=["scans"],
    operation_id="scans-list",
)
async def list_scans(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> PaginatedScans | JSONResponse:
    if status is not None and status not in VALID_SCAN_STATUSES:
        return _error_response(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            code="INVALID_FILTER",
            message="Invalid status value",
            details={"field": "status"},
        )
    items, total = await scanning_svc.list_scans(page, page_size, status, db)
    return build_paginated_scans(items, page, page_size, total)


@router.get(
    "/{scan_id}",
    response_model=ScanDetail,
    tags=["scans"],
    operation_id="scans-get",
)
async def get_scan(
    scan_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> ScanDetail | JSONResponse:
    scan = await scanning_svc.get_scan(scan_id, db)
    if scan is None:
        return _error_response(
            status_code=http_status.HTTP_404_NOT_FOUND,
            code="SCAN_NOT_FOUND",
            message=f"Scan '{scan_id}' not found",
        )
    return ScanDetail.model_validate(scan)


@router.get(
    "/{scan_id}/repos",
    response_model=PaginatedRepoStatuses,
    tags=["scans"],
    operation_id="scans-list-repos",
)
async def list_scan_repos(
    scan_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> PaginatedRepoStatuses | JSONResponse:
    scan = await scanning_svc.get_scan(scan_id, db)
    if scan is None:
        return _error_response(
            status_code=http_status.HTTP_404_NOT_FOUND,
            code="SCAN_NOT_FOUND",
            message=f"Scan '{scan_id}' not found",
        )
    if status is not None and status not in VALID_REPO_STATUSES:
        return _error_response(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            code="INVALID_FILTER",
            message="Invalid status value",
            details={"field": "status"},
        )
    items, total = await scanning_svc.list_scan_repos(scan_id, page, page_size, status, db)
    return build_paginated_repos(items, page, page_size, total)


@router.post(
    "/{scan_id}/retry",
    response_model=ScanSummary,
    tags=["scans"],
    operation_id="scans-retry",
)
async def retry_scan(
    scan_id: str,
    payload: RetryRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> ScanSummary | JSONResponse:
    try:
        scan_job = await scanning_svc.retry_scan(scan_id, db)
    except ScanNotFoundError:
        return _error_response(
            status_code=http_status.HTTP_404_NOT_FOUND,
            code="SCAN_NOT_FOUND",
            message=f"Scan '{scan_id}' not found",
        )
    except ScanConflictError as exc:
        return _error_response(
            status_code=http_status.HTTP_409_CONFLICT,
            code="SCAN_CONFLICT",
            message=str(exc),
        )
    except ValueError as exc:
        return _error_response(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="NO_FAILED_REPOS",
            message=str(exc),
        )
    return ScanSummary.model_validate(scan_job)


@router.get("/{scan_id}/events", include_in_schema=False)
async def scan_events(
    scan_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    _user: str = Depends(get_current_user),  # noqa: B008
) -> Response:
    scan = await scanning_svc.get_scan(scan_id, db)
    if scan is None:
        return _error_response(
            status_code=http_status.HTTP_404_NOT_FOUND,
            code="SCAN_NOT_FOUND",
            message=f"Scan '{scan_id}' not found",
        )
    return StreamingResponse(
        event_generator(scan_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
