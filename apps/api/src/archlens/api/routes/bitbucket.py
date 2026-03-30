from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from archlens.core.db import get_db
from archlens.core.logging import get_logger, request_id_context
from archlens.core.security import get_current_user
from archlens.schemas.settings import PaginatedProjects, PaginatedRepos, ProjectOut, RepoOut
from archlens.services.bitbucket import get_bitbucket_connector
from archlens.services.scm import (
    SCMAuthenticationError,
    SCMConfigurationError,
    SCMError,
    SCMNetworkError,
    SCMNotFoundError,
    SCMSslError,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/bitbucket")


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


def _map_scm_error(exc: SCMError) -> JSONResponse:
    if isinstance(exc, SCMConfigurationError):
        return _error_response(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Bitbucket settings are not configured",
        )
    if isinstance(exc, SCMAuthenticationError):
        return _error_response(
            status_code=502,
            code="BITBUCKET_AUTH_FAILED",
            message="Bitbucket authentication failed",
        )
    if isinstance(exc, (SCMNetworkError, SCMSslError)):
        return _error_response(
            status_code=502,
            code="BITBUCKET_CONNECTION_FAILED",
            message="Unable to connect to Bitbucket",
        )
    if isinstance(exc, SCMNotFoundError):
        return _error_response(
            status_code=404,
            code="BITBUCKET_NOT_FOUND",
            message="Bitbucket resource not found",
        )
    return _error_response(
        status_code=500,
        code="BITBUCKET_ERROR",
        message="Unexpected Bitbucket error",
    )


@router.get(
    "/projects",
    response_model=PaginatedProjects,
    tags=["bitbucket"],
    operation_id="bitbucket-list-projects",
)
async def list_bitbucket_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _current_user: str = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_db),  # noqa: B008
) -> PaginatedProjects | JSONResponse:
    del _current_user

    try:
        connector = await get_bitbucket_connector(session)
        projects, total = await connector.list_projects(page=page, page_size=page_size)
        return PaginatedProjects(
            items=[ProjectOut.model_validate(project) for project in projects],
            page=page,
            page_size=page_size,
            total=total,
        )
    except SCMError as exc:
        logger.warning("bitbucket_projects_list_failed", error=str(exc))
        return _map_scm_error(exc)


@router.get(
    "/projects/{project_key}/repos",
    response_model=PaginatedRepos,
    tags=["bitbucket"],
    operation_id="bitbucket-list-repos",
)
async def list_bitbucket_repos(
    project_key: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _current_user: str = Depends(get_current_user),  # noqa: B008
    session: AsyncSession = Depends(get_db),  # noqa: B008
) -> PaginatedRepos | JSONResponse:
    del _current_user

    try:
        connector = await get_bitbucket_connector(session)
        repos, total = await connector.list_repos(
            project_key=project_key,
            page=page,
            page_size=page_size,
        )
        return PaginatedRepos(
            items=[RepoOut.model_validate(repo) for repo in repos],
            page=page,
            page_size=page_size,
            total=total,
        )
    except SCMError as exc:
        logger.warning("bitbucket_repos_list_failed", error=str(exc), project_key=project_key)
        return _map_scm_error(exc)
