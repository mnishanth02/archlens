"""
Runtime application code uses ARCHLENS_DB_URL (asyncpg).
Alembic migrations use ARCHLENS_MIGRATION_DB_URL with a sync driver (psycopg2).
Do not use the async runtime engine inside Alembic env.py.

Engine and session factory are created lazily on first use so that importing
this module does not require ARCHLENS_* environment variables to be present
(important for tests and tooling that imports the module before settings exist).
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from archlens.core.config import get_settings


@lru_cache(maxsize=1)
def _get_engine():  # type: ignore[return]
    settings = get_settings()
    return create_async_engine(
        settings.db_url,
        echo=False,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def _get_session_factory():  # type: ignore[return]
    return async_sessionmaker(
        _get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )


def SessionLocal() -> AsyncSession:  # type: ignore[return]  # noqa: N802
    """Lazily-initialised session factory.  Usage: ``async with SessionLocal() as s:``.

    This is a module-level compatibility shim so that scripts and workers can
    use the same ``async with SessionLocal() as session:`` pattern they would
    have used before the engine was made lazy.
    """
    return _get_session_factory()()  # type: ignore[return-value]


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with _get_session_factory()() as session:
        yield session


async def dispose_engine() -> None:
    await _get_engine().dispose()
