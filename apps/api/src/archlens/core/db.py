"""
Runtime application code uses ARCHLENS_DB_URL (asyncpg).
Alembic migrations use ARCHLENS_MIGRATION_DB_URL with a sync driver (psycopg2).
Do not use the async runtime engine inside Alembic env.py.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from archlens.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.db_url,
    echo=False,
    pool_pre_ping=True,
)

SessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


async def dispose_engine() -> None:
    await engine.dispose()
