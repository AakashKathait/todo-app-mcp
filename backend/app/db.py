"""Database engine / session wiring."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for the ORM models."""


def _build_engine() -> AsyncEngine:
    settings = get_settings()

    connect_args: dict[str, object] = {}
    if settings.uses_pgbouncer:
        # Supabase's transaction pooler multiplexes connections, so server-side
        # prepared statements (psycopg's default after 5 executions) break.
        connect_args["prepare_threshold"] = None

    if settings.serverless:
        # Let the platform's Postgres pooler do the pooling; an in-process pool
        # per instance would multiply connections by the instance count.
        return create_async_engine(
            settings.database_url,
            echo=settings.db_echo,
            poolclass=NullPool,
            connect_args=connect_args,
        )

    return create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args=connect_args,
    )


engine: AsyncEngine = _build_engine()

SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request."""
    async with SessionLocal() as session:
        yield session


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Standalone session for callers outside the request cycle (MCP tools)."""
    async with SessionLocal() as session:
        yield session


async def ping() -> None:
    """Fail fast at startup if the database is unreachable."""
    from sqlalchemy import text

    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
