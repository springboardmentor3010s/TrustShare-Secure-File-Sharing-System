
"""Asynchronous PostgreSQL database integration."""

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


settings = get_settings()


# Asynchronous database engine and connection pool.
engine = create_async_engine(
    settings.postgres_url,
    echo=False,
    hide_parameters=True,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    pool_timeout=30,
    pool_recycle=1800,
    connect_args={"connect_timeout": 5},
)


# Factory for independent asynchronous database sessions.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


# Base class for future SQLAlchemy database models.
class Base(DeclarativeBase):
    """Base class for relational database models."""

    pass


async def get_db() -> AsyncIterator[AsyncSession]:
    """Provide a database session for a FastAPI request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_postgres_connection() -> bool:
    """Verify PostgreSQL connectivity with a lightweight query."""
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT 1"))
        return result.scalar_one() == 1


async def close_postgres_connection() -> None:
    """Release database connections during application shutdown."""
    await engine.dispose()
