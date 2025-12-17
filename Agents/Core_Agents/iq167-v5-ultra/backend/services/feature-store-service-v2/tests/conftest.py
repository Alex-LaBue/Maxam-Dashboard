"""
IQ-167 V5.0 ULTRA - Feature Store Service Test Configuration

Pytest fixtures for testing the Feature Store Service.
"""

import os
import sys
import asyncio
import uuid
from datetime import datetime
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from fakeredis import aioredis as fakeredis

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app
from database import get_db
from redis_client import get_redis, FeatureStoreRedisClient
from models import Base


# =============================================================================
# Test Configuration
# =============================================================================

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://iq167:iq167pass@localhost:5451/iq167_features_test"
)


# =============================================================================
# Event Loop Fixture
# =============================================================================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an instance of the event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# =============================================================================
# Database Fixtures
# =============================================================================

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        poolclass=NullPool,
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a database session for testing."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


# =============================================================================
# Redis Fixtures
# =============================================================================

@pytest_asyncio.fixture
async def fake_redis():
    """Create fake Redis client for testing."""
    redis = await fakeredis.FakeRedis()
    yield redis
    await redis.flushall()
    await redis.close()


@pytest_asyncio.fixture
async def redis_client(fake_redis) -> FeatureStoreRedisClient:
    """Create Redis client wrapper for testing."""
    client = FeatureStoreRedisClient.__new__(FeatureStoreRedisClient)
    client.redis = fake_redis
    return client


# =============================================================================
# HTTP Client Fixtures
# =============================================================================

@pytest_asyncio.fixture
async def client(db_session: AsyncSession, redis_client: FeatureStoreRedisClient) -> AsyncGenerator[AsyncClient, None]:
    """Create HTTP client for testing."""
    
    async def override_get_db():
        yield db_session
    
    async def override_get_redis():
        return redis_client
    
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# =============================================================================
# Sample Data Fixtures
# =============================================================================

@pytest.fixture
def sample_data_source():
    """Sample data source for testing."""
    return {
        "name": f"test-data-source-{uuid.uuid4().hex[:8]}",
        "description": "Test data source",
        "source_type": "database",
        "connection_config": {
            "host": "localhost",
            "port": 5432,
            "database": "test_db"
        },
        "batch_source": True,
        "stream_source": False,
        "tags": ["test", "development"]
    }


@pytest.fixture
def sample_feature_group():
    """Sample feature group for testing."""
    return {
        "name": f"test-feature-group-{uuid.uuid4().hex[:8]}",
        "description": "Test feature group",
        "group_type": "batch",
        "entity_type": "asset",
        "source_query": "SELECT * FROM features WHERE entity_id = :entity_id",
        "online_enabled": True,
        "offline_enabled": True,
        "tags": ["test"],
        "labels": {"env": "test"}
    }


@pytest.fixture
def sample_feature():
    """Sample feature for testing."""
    return {
        "name": f"test-feature-{uuid.uuid4().hex[:8]}",
        "description": "Test feature",
        "value_type": "float64",
        "source_column": "price",
        "enable_statistics": True,
        "drift_detection_enabled": False
    }


@pytest.fixture
def sample_transformation():
    """Sample transformation for testing."""
    return {
        "name": f"test-transform-{uuid.uuid4().hex[:8]}",
        "description": "Test standardization",
        "transformation_type": "standardize",
        "parameters": {},
        "tags": ["test"]
    }


@pytest.fixture
def sample_feature_view():
    """Sample feature view for testing."""
    return {
        "name": f"test-view-{uuid.uuid4().hex[:8]}",
        "description": "Test feature view",
        "view_type": "standard",
        "entity_type": "asset",
        "online": True,
        "tags": ["test"]
    }


@pytest.fixture
def sample_training_dataset():
    """Sample training dataset for testing."""
    return {
        "name": f"test-dataset-{uuid.uuid4().hex[:8]}",
        "description": "Test training dataset",
        "entity_type": "asset",
        "train_ratio": 0.7,
        "validation_ratio": 0.15,
        "test_ratio": 0.15,
        "split_method": "time",
        "output_format": "parquet"
    }


@pytest.fixture
def sample_scheduled_job():
    """Sample scheduled job for testing."""
    return {
        "name": f"test-schedule-{uuid.uuid4().hex[:8]}",
        "description": "Test scheduled job",
        "job_type": "incremental",
        "schedule_cron": "0 */15 * * *",
        "timezone": "UTC"
    }


# =============================================================================
# Utility Fixtures
# =============================================================================

@pytest.fixture
def entity_id():
    """Generate a random entity ID."""
    return f"SOL-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def feature_values():
    """Sample feature values for testing."""
    return {
        "price": 150.25,
        "volume_24h": 1000000.0,
        "tvl": 50000000.0,
        "sentiment_score": 0.75,
        "rsi_14": 55.5
    }
