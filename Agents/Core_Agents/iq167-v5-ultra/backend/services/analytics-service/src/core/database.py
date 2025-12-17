"""
Database configuration and session management.
"""
import logging
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.orm import declarative_base

from src.core.config import settings

logger = logging.getLogger(__name__)

# Create async engine for main database
engine = create_async_engine(
    settings.database_url.replace("postgresql://", "postgresql+asyncpg://"),
    echo=settings.debug,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_pre_ping=True,
)

# Create async engine for timeseries database
timeseries_engine = create_async_engine(
    settings.timeseries_url.replace("postgresql://", "postgresql+asyncpg://"),
    echo=settings.debug,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,
)

# Session factories
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

timeseries_session_factory = async_sessionmaker(
    timeseries_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# Base class for models
Base = declarative_base()
TimeseriesBase = declarative_base()


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency to get database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_timeseries_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency to get timeseries database session."""
    async with timeseries_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with timeseries_engine.begin() as conn:
        await conn.run_sync(TimeseriesBase.metadata.create_all)
    logger.info("Databases initialized")


async def close_db():
    """Close database connections."""
    await engine.dispose()
    await timeseries_engine.dispose()
    logger.info("Database connections closed")
