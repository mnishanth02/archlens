from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import get_db
from archlens.core.logging import get_logger, request_id_context
from archlens.core.security import get_current_user
from archlens.schemas.settings import (
    BitbucketConfigRead,
    BitbucketConfigUpdate,
    BitbucketTestRequest,
    BitbucketTestResponse,
)
from archlens.services.bitbucket import (
    BitbucketDCConnector,
    _decrypt_pat,
    load_bitbucket_config,
    mask_pat,
    save_bitbucket_config,
)
from archlens.services.scm import (
    SCMAuthenticationError,
    SCMConfigurationError,
    SCMNetworkError,
    SCMSslError,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/settings")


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


def _config_to_response(config: dict[str, Any], *, masked_pat: str) -> BitbucketConfigRead:
    return BitbucketConfigRead(
        base_url=str(config.get("base_url", "")),
        username=str(config.get("username", "")),
        verify_ssl=bool(config.get("verify_ssl", True)),
        pat_masked=masked_pat,
    )


def _mask_stored_pat(config: dict[str, Any]) -> str:
    encrypted_pat = config.get("pat")
    if not isinstance(encrypted_pat, str) or not encrypted_pat.strip():
        return ""
    return mask_pat(_decrypt_pat(encrypted_pat))


@router.get(
    "/bitbucket",
    response_model=BitbucketConfigRead,
    tags=["settings"],
    operation_id="settings-get-bitbucket",
)
async def get_bitbucket_config(
    _current_user: str = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_db),  # noqa: B008
) -> BitbucketConfigRead | JSONResponse:
    del _current_user

    try:
        config = await load_bitbucket_config(session)
        if config is None:
            return _error_response(
                status_code=404,
                code="BITBUCKET_SETTINGS_NOT_FOUND",
                message="Bitbucket settings are not configured",
            )

        return _config_to_response(config, masked_pat=_mask_stored_pat(config))
    except SCMConfigurationError as exc:
        logger.warning("bitbucket_settings_load_failed", error=str(exc))
        return _error_response(
            status_code=400,
            code="VALIDATION_ERROR",
            message=str(exc),
        )


@router.put(
    "/bitbucket",
    response_model=BitbucketConfigRead,
    tags=["settings"],
    operation_id="settings-update-bitbucket",
)
async def update_bitbucket_config(
    payload: BitbucketConfigUpdate,
    _current_user: str = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_db),  # noqa: B008
) -> BitbucketConfigRead | JSONResponse:
    del _current_user

    try:
        config = await save_bitbucket_config(
            session,
            base_url=str(payload.base_url),
            username=payload.username,
            pat=payload.pat,
            verify_ssl=payload.verify_ssl,
        )
        effective_pat = payload.pat.strip() if payload.pat and payload.pat.strip() else None
        if effective_pat is None:
            effective_pat = _decrypt_pat(config["pat"]) if "pat" in config else None

        return _config_to_response(config, masked_pat=mask_pat(effective_pat))
    except SCMConfigurationError as exc:
        logger.warning("bitbucket_settings_save_failed", error=str(exc))
        return _error_response(
            status_code=400,
            code="VALIDATION_ERROR",
            message=str(exc),
        )


@router.post(
    "/bitbucket/test",
    response_model=BitbucketTestResponse,
    tags=["settings"],
    operation_id="settings-test-bitbucket",
)
async def test_bitbucket_config(
    payload: BitbucketTestRequest,
    _current_user: str = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_db),  # noqa: B008
) -> BitbucketTestResponse:
    del _current_user
    del session

    try:
        connector = BitbucketDCConnector(
            base_url=str(payload.base_url),
            username=payload.username,
            pat=payload.pat,
            verify_ssl=payload.verify_ssl,
        )
        await connector.authenticate()
        return BitbucketTestResponse(success=True, server_version=connector.server_version)
    except SCMAuthenticationError as exc:
        logger.warning("bitbucket_test_auth_failed", error=str(exc))
        return BitbucketTestResponse(success=False, error="Bitbucket authentication failed")
    except (SCMNetworkError, SCMSslError) as exc:
        logger.warning("bitbucket_test_connection_failed", error=str(exc))
        return BitbucketTestResponse(success=False, error="Unable to connect to Bitbucket")
    except SCMConfigurationError as exc:
        logger.warning("bitbucket_test_invalid_config", error=str(exc))
        return BitbucketTestResponse(success=False, error=str(exc))
