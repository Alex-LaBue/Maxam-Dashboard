"""
IQ-167 V5.0 ULTRA - Feature Store Service
Test configuration and fixtures.
"""

import asyncio
import os
from datetime import datetime
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

# Set test environment
os.environ["TESTING"] = "true"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_features_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"

from database import Base, get_db
from main import app


# Test database engine
test_engine = create_async_engine(
    os.environ["DATABASE_URL"],
    echo=False,
    poolclass=NullPool
)

# Test session factory
TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client."""
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# ============================================================
# Sample Data Fixtures
# ============================================================

@pytest.fixture
def sample_feature_data():
    """Sample feature data for testing."""
    return {
        "name": f"test_feature_{uuid4().hex[:8]}",
        "description": "Test feature description",
        "dtype": "float64",
        "entity_type": "asset",
        "agent_type": "technical",
        "owner": "test_user",
        "tags": ["test", "technical"],
        "labels": {"env": "test"}
    }


@pytest.fixture
def sample_feature_set_data():
    """Sample feature set data for testing."""
    return {
        "name": f"test_feature_set_{uuid4().hex[:8]}",
        "description": "Test feature set description",
        "entity_type": "asset",
        "agent_type": "technical",
        "online_enabled": True,
        "offline_enabled": True,
        "ttl_seconds": 3600,
        "owner": "test_user",
        "tags": ["test"]
    }


@pytest.fixture
def sample_feature_view_data():
    """Sample feature view data for testing."""
    return {
        "name": f"test_feature_view_{uuid4().hex[:8]}",
        "description": "Test feature view description",
        "entity_columns": ["asset_id"],
        "timestamp_column": "event_time",
        "online_enabled": True,
        "offline_enabled": True,
        "materialize_online": True,
        "materialization_interval_seconds": 3600,
        "tags": ["test"]
    }


@pytest.fixture
def sample_transformation_data():
    """Sample transformation data for testing."""
    return {
        "name": f"test_transform_{uuid4().hex[:8]}",
        "description": "Test transformation",
        "transform_type": "builtin",
        "input_features": ["price"],
        "output_features": ["price_normalized"],
        "config": {
            "builtin_name": "normalize_zscore",
            "mean": 0,
            "std": 1
        },
        "tags": ["test"]
    }


@pytest.fixture
def sample_online_feature_request():
    """Sample online feature request."""
    return {
        "feature_view_name": "test_view",
        "entity_keys": ["SOL", "BTC", "ETH"],
        "feature_names": ["price", "volume"]
    }


@pytest.fixture
def sample_numeric_values():
    """Sample numeric values for statistics testing."""
    return [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]


@pytest.fixture
def sample_entity_data():
    """Sample entity data for testing."""
    return {
        "name": "asset",
        "description": "Trading asset entity",
        "join_keys": ["asset_id"],
        "value_type": "string"
    }


@pytest.fixture
def sample_data_source():
    """Sample data source configuration."""
    return {
        "name": f"test_source_{uuid4().hex[:8]}",
        "description": "Test data source",
        "source_type": "kafka",
        "connection_config": {
            "bootstrap_servers": "localhost:9092",
            "topic": "test-features"
        },
        "timestamp_column": "event_time",
        "entity_columns": ["asset_id"]
    }
