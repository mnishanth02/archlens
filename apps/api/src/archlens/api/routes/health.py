"""
Health and auth routes.

E9 applied: /health/ready returns nested checks shape.
E8 applied: AppSetting.value is JSONB dict, heartbeat stored as {"timestamp": "..."}.
"""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.config import get_settings
from archlens.core.db import get_db
from archlens.core.security import get_current_user, verify_token
from archlens.db.models import AppSetting
from archlens.schemas.common import (
    AuthMeResponse,
    AuthTokenRequest,
    AuthTokenResponse,
    HealthChecks,
    HealthLiveResponse,
    HealthReadyResponse,
    WorkerStatus,
)

router = APIRouter()


def ready_failure_response(
    *,
    db_status: str,
    worker_status: str,
    observed_at: str | None,
    stale_after_seconds: int,
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content=HealthReadyResponse(
            status="degraded",
            checks=HealthChecks(
                database=db_status,
                worker=WorkerStatus(
                    status=worker_status,
                    observed_at=observed_at,
                    stale_after_seconds=stale_after_seconds,
                ),
            ),
        ).model_dump(),
    )


@router.get(
    "/health/live",
    response_model=HealthLiveResponse,
    tags=["health"],
    operation_id="health-live",
)
async def health_live() -> HealthLiveResponse:
    return HealthLiveResponse(status="ok")


@router.get(
    "/health/ready",
    response_model=HealthReadyResponse,
    tags=["health"],
    operation_id="health-ready",
)
async def health_ready(
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> HealthReadyResponse | JSONResponse:
    # Check DB connectivity
    await db.execute(select(1))

    settings = get_settings()

    setting = await db.get(AppSetting, "worker_heartbeat")
    if setting is None:
        return ready_failure_response(
            db_status="ok",
            worker_status="missing",
            observed_at=None,
            stale_after_seconds=settings.ready_heartbeat_ttl_sec,
        )

    heartbeat_str = setting.value.get("timestamp") if isinstance(setting.value, dict) else None
    if not heartbeat_str:
        return ready_failure_response(
            db_status="ok",
            worker_status="stale",
            observed_at=None,
            stale_after_seconds=settings.ready_heartbeat_ttl_sec,
        )

    try:
        heartbeat = datetime.fromisoformat(heartbeat_str)
    except ValueError:
        return ready_failure_response(
            db_status="ok",
            worker_status="stale",
            observed_at=heartbeat_str,
            stale_after_seconds=settings.ready_heartbeat_ttl_sec,
        )

    age_seconds = (datetime.now(UTC) - heartbeat).total_seconds()
    worker_status = "ok" if age_seconds <= settings.ready_heartbeat_ttl_sec else "stale"
    overall_status = "ok" if worker_status == "ok" else "degraded"

    worker_info = WorkerStatus(
        status=worker_status,
        observed_at=heartbeat_str,
        stale_after_seconds=settings.ready_heartbeat_ttl_sec,
    )

    if overall_status != "ok":
        return ready_failure_response(
            db_status="ok",
            worker_status=worker_info.status,
            observed_at=worker_info.observed_at,
            stale_after_seconds=worker_info.stale_after_seconds,
        )

    return HealthReadyResponse(
        status="ok",
        checks=HealthChecks(
            database="ok",
            worker=worker_info,
        ),
    )


@router.post(
    "/auth/token",
    response_model=AuthTokenResponse,
    tags=["auth"],
    operation_id="auth-token",
)
async def auth_token(payload: AuthTokenRequest) -> AuthTokenResponse:
    verify_token(payload.token)
    return AuthTokenResponse(access_token=payload.token, token_type="bearer")


@router.get(
    "/auth/me",
    response_model=AuthMeResponse,
    tags=["auth"],
    operation_id="auth-me",
)
async def auth_me(
    subject: str = Depends(get_current_user),
) -> AuthMeResponse:
    return AuthMeResponse(authenticated=True, subject=subject)
