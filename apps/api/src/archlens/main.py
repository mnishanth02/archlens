"""
FastAPI application entry point.

Uses the modern lifespan API and app factory pattern for testability.
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from archlens.api.routes.bitbucket import router as bitbucket_router
from archlens.api.routes.graph import router as graph_router
from archlens.api.routes.health import router as health_router
from archlens.api.routes.scans import router as scans_router
from archlens.api.routes.settings import router as settings_router
from archlens.core.config import get_settings
from archlens.core.db import SessionLocal, dispose_engine
from archlens.core.logging import configure_logging, get_logger, request_id_context
from archlens.openapi_config import OPENAPI_TAGS, generate_operation_id
from archlens.services.bitbucket import bootstrap_bitbucket_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)

    logger.info("app_starting")
    _ = settings  # forces validation
    async with SessionLocal() as session:
        await bootstrap_bitbucket_settings(session)
    yield
    logger.info("app_stopping")
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    logger = get_logger(__name__)

    app = FastAPI(
        title="ArchLens API",
        version="0.1.0",
        lifespan=lifespan,
        openapi_tags=OPENAPI_TAGS,
        generate_unique_id_function=generate_operation_id,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def add_request_id(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_context.reset(token)

    def _error_envelope(
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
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
            headers=dict(headers) if headers else None,
        )

    def _normalize_http_exception(
        exc: HTTPException | StarletteHTTPException,
    ) -> tuple[str, str, dict[str, Any]]:
        detail = exc.detail
        default_code = (
            "INTERNAL_SERVER_ERROR"
            if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR
            else "HTTP_ERROR"
        )

        if isinstance(detail, dict):
            nested_error = detail.get("error")
            if isinstance(nested_error, dict):
                code = nested_error.get("code")
                message = nested_error.get("message")
                raw_details = nested_error.get("details")
                details = raw_details if isinstance(raw_details, dict) else {}
                if isinstance(code, str) and isinstance(message, str):
                    return code, message, details

            code = detail.get("code")
            message = detail.get("message")
            raw_details = detail.get("details")
            details = raw_details if isinstance(raw_details, dict) else {}
            if isinstance(code, str) and isinstance(message, str):
                return code, message, details

            return default_code, "Request failed", {"detail": detail}

        if isinstance(detail, str):
            return default_code, detail, {}

        return default_code, "Request failed", {"detail": detail} if detail is not None else {}

    @app.exception_handler(HTTPException)
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _: Request,
        exc: HTTPException | StarletteHTTPException,
    ) -> JSONResponse:
        code, message, details = _normalize_http_exception(exc)
        return _error_envelope(exc.status_code, code, message, details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return _error_envelope(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Request validation failed",
            {"errors": exc.errors()},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            method=request.method,
            path=request.url.path,
        )
        return _error_envelope(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_SERVER_ERROR",
            "Internal server error",
        )

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")
    app.include_router(bitbucket_router, prefix="/api/v1")
    app.include_router(scans_router, prefix="/api/v1")
    app.include_router(graph_router, prefix="/api/v1")

    return app


app = create_app()
