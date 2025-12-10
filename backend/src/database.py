"""
Database connection and session management.

This module provides SQLAlchemy 2.0 async engine and session factory
for PostgreSQL database access. Follows async/await patterns for
FastAPI compatibility.

Configuration:
- Reads DATABASE_URL from environment via Pydantic BaseSettings
- Uses asyncpg driver for async PostgreSQL support
- Implements connection pooling with configurable pool size
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base
from .config import settings

# Create async engine with production-ready connection pool settings
engine = create_async_engine(
    settings.database_url,
    echo=False,  # Set to True for SQL query logging during development
    pool_size=10,  # Base connection pool size
    max_overflow=20,  # Additional connections when pool is exhausted
    pool_pre_ping=True,  # Verify connections before use (prevents stale connections)
    pool_recycle=3600,  # Recycle connections after 1 hour (prevents long-lived connection issues)
)

# Create async session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Allow accessing attributes after commit
    autocommit=False,  # Explicit commit required for changes
    autoflush=False,  # Explicit flush required for changes
)

# Base class for declarative ORM models
Base = declarative_base()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency injection for FastAPI routes.

    Provides async database session with automatic cleanup and transaction management.
    Sessions are automatically committed on success, rolled back on error.

    Usage:
        from fastapi import Depends
        from sqlalchemy.ext.asyncio import AsyncSession

        @router.get("/opportunities")
        async def list_opportunities(
            db: AsyncSession = Depends(get_db)
        ):
            result = await db.execute(select(Opportunity))
            return result.scalars().all()

    Yields:
        AsyncSession: Database session for the request
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Initialize database schema (development only).

    Creates all tables defined by SQLAlchemy models.
    In production, use schema.sql via init_db.sh script instead.

    Note:
        This is typically called during app startup in development mode.
        For production deployments, schema should be managed via init_db.sh.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """
    Graceful database shutdown.

    Disposes of the engine connection pool, closing all active connections.
    Typically called during app shutdown (FastAPI lifespan event).

    Note:
        After calling this function, the database will no longer be accessible
        until a new engine is created.
    """
    await engine.dispose()
