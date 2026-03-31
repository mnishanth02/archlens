"""
FastAPI application entry point.

Uses the modern lifespan API and app factory pattern for testability.
"""
from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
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

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")
    app.include_router(bitbucket_router, prefix="/api/v1")
    app.include_router(scans_router, prefix="/api/v1")
    app.include_router(graph_router, prefix="/api/v1")

    return app


app = create_app()
