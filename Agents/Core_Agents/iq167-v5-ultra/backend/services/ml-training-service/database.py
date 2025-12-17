"""
IQ-167 V5.0 ULTRA - ML Training Service Database Configuration
Async SQLAlchemy setup for ML models, experiments, and artifacts.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from config import settings

# Create async engine
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    pool_timeout=settings.DATABASE_POOL_TIMEOUT,
    echo=settings.DEBUG
)

# Create async session factory
async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Base class for models
Base = declarative_base()


async def get_db_session() -> AsyncSession:
    """Dependency for getting database sessions."""
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_connection() -> bool:
    """Check if database is accessible."""
    try:
        async with engine.connect() as conn:
            await conn.execute("SELECT 1")
        return True
    except Exception:
        return False


async def init_database():
    """Initialize database tables."""
    async with engine.begin() as conn:
        # Import all models to register them
        from models import (
            Experiment, ExperimentRun, TrainingJob, Model,
            ModelVersion, Feature, FeatureSet, Deployment, ABTest
        )
        await conn.run_sync(Base.metadata.create_all)
