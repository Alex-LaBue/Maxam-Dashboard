"""
=============================================================================
IQ-167 V5.0 ULTRA - Database Connection
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Async PostgreSQL database connection using SQLAlchemy 2.0
=============================================================================
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import MetaData, event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import AsyncAdaptedQueuePool

from app.core.config import settings

# =============================================================================
# METADATA CONFIGURATION
# =============================================================================

# Naming convention for constraints
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)


# =============================================================================
# BASE MODEL
# =============================================================================


class Base(DeclarativeBase):
    """SQLAlchemy declarative base with metadata."""

    metadata = metadata

    def to_dict(self) -> dict[str, Any]:
        """Convert model to dictionary."""
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}


# =============================================================================
# ENGINE CONFIGURATION
# =============================================================================


def create_engine() -> AsyncEngine:
    """
    Create async SQLAlchemy engine.
    
    Returns:
        Configured AsyncEngine
    """
    engine = create_async_engine(
        settings.DATABASE_URL,
        poolclass=AsyncAdaptedQueuePool,
        pool_size=settings.POSTGRES_POOL_SIZE,
        max_overflow=settings.POSTGRES_MAX_OVERFLOW,
        pool_timeout=settings.POSTGRES_POOL_TIMEOUT,
        pool_pre_ping=True,
        pool_recycle=3600,  # Recycle connections after 1 hour
        echo=settings.DEBUG,
        future=True,
    )

    # Set search_path on connect
    @event.listens_for(engine.sync_engine, "connect")
    def set_search_path(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("SET search_path TO users, auth, trading, portfolio, market_data, risk, analytics, agents, audit, public")
        cursor.close()

    return engine


# Global engine instance
engine = create_engine()


# =============================================================================
# SESSION CONFIGURATION
# =============================================================================

# Session factory
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for getting database session.
    
    Usage:
        @router.get("/users")
        async def get_users(db: AsyncSession = Depends(get_db)):
            ...
    
    Yields:
        AsyncSession for database operations
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for database session.
    
    Usage:
        async with get_db_context() as db:
            result = await db.execute(query)
    
    Yields:
        AsyncSession for database operations
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# =============================================================================
# DATABASE UTILITIES
# =============================================================================


async def check_database_connection() -> bool:
    """
    Check if database connection is healthy.
    
    Returns:
        True if connection is healthy, False otherwise
    """
    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
            return True
    except Exception:
        return False


async def close_database() -> None:
    """Close database engine and all connections."""
    await engine.dispose()


async def init_database() -> None:
    """
    Initialize database (create tables if needed).
    
    Note: In production, use Alembic migrations instead.
    """
    async with engine.begin() as conn:
        # Import all models to register them with metadata
        from app.models import user  # noqa: F401
        
        # Create tables (only for development)
        if settings.ENVIRONMENT == "development":
            await conn.run_sync(Base.metadata.create_all)


# =============================================================================
# TRANSACTION HELPERS
# =============================================================================


@asynccontextmanager
async def transaction() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for explicit transaction handling.
    
    Usage:
        async with transaction() as session:
            # All operations in this block are in a transaction
            await session.execute(...)
            await session.execute(...)
            # Commits on successful exit, rolls back on exception
    
    Yields:
        AsyncSession in a transaction
    """
    async with async_session_factory() as session:
        async with session.begin():
            yield session


class UnitOfWork:
    """
    Unit of Work pattern implementation.
    
    Provides a clean way to manage transactions and repositories.
    
    Usage:
        async with UnitOfWork() as uow:
            user = await uow.users.get(user_id)
            user.name = "New Name"
            await uow.commit()
    """

    def __init__(self):
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> "UnitOfWork":
        self._session = async_session_factory()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            await self.rollback()
        await self._session.close()

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("UnitOfWork not initialized")
        return self._session

    async def commit(self):
        """Commit transaction."""
        await self._session.commit()

    async def rollback(self):
        """Rollback transaction."""
        await self._session.rollback()

    async def flush(self):
        """Flush pending changes."""
        await self._session.flush()

    async def refresh(self, instance):
        """Refresh instance from database."""
        await self._session.refresh(instance)
