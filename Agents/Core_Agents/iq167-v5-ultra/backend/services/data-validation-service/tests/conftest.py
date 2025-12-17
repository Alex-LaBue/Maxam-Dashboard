"""
IQ-167 V5.0 ULTRA - Data Validation Service Test Configuration

Pytest fixtures and configuration for testing.
"""

import asyncio
import uuid
from datetime import datetime
from typing import AsyncGenerator, Dict, Any

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from fakeredis import aioredis as fakeredis

from main import app
from database import Base, get_db
from config import get_settings

# Test database URL
TEST_DATABASE_URL = "postgresql+asyncpg://iq167:iq167pass@localhost:5452/iq167_validation_test"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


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
    """Create database session for each test."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def fake_redis():
    """Create fake Redis for testing."""
    redis = fakeredis.FakeRedis(decode_responses=True)
    yield redis
    await redis.flushall()


@pytest_asyncio.fixture
async def client(db_session, fake_redis) -> AsyncGenerator[AsyncClient, None]:
    """Create test client with dependency overrides."""
    
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# =============================================================================
# Sample Data Fixtures
# =============================================================================

@pytest.fixture
def sample_schema() -> Dict[str, Any]:
    """Sample validation schema."""
    return {
        "name": f"test_schema_{uuid.uuid4().hex[:8]}",
        "description": "Test validation schema",
        "version": "1.0.0",
        "fields": {
            "symbol": {"type": "string", "required": True, "max_length": 20},
            "price": {"type": "float", "required": True, "min": 0},
            "volume": {"type": "float", "required": False, "min": 0},
            "timestamp": {"type": "timestamp", "required": True}
        },
        "tags": ["test", "crypto"],
        "metadata": {"source": "test"}
    }


@pytest.fixture
def sample_rule() -> Dict[str, Any]:
    """Sample validation rule."""
    return {
        "name": f"test_rule_{uuid.uuid4().hex[:8]}",
        "description": "Test validation rule",
        "rule_type": "range",
        "field": "price",
        "condition": "value > 0",
        "severity": "error",
        "enabled": True,
        "tags": ["test"]
    }


@pytest.fixture
def sample_expectation() -> Dict[str, Any]:
    """Sample expectation."""
    return {
        "name": f"test_expectation_{uuid.uuid4().hex[:8]}",
        "description": "Test expectation",
        "expectation_type": "expect_column_values_to_not_be_null",
        "column": "price",
        "parameters": {},
        "enabled": True
    }


@pytest.fixture
def sample_detector() -> Dict[str, Any]:
    """Sample anomaly detector."""
    return {
        "name": f"test_detector_{uuid.uuid4().hex[:8]}",
        "description": "Test anomaly detector",
        "field": "price",
        "method": "zscore",
        "parameters": {"threshold": 3.0},
        "enabled": True,
        "alert_on_anomaly": True
    }


@pytest.fixture
def sample_quality_rule() -> Dict[str, Any]:
    """Sample quality rule."""
    return {
        "name": f"test_quality_rule_{uuid.uuid4().hex[:8]}",
        "description": "Test quality rule",
        "dimension": "completeness",
        "rule_type": "null_check",
        "field": "price",
        "condition": "NOT NULL",
        "threshold": 0.95,
        "severity": "warning"
    }


@pytest.fixture
def sample_alert_channel() -> Dict[str, Any]:
    """Sample alert channel."""
    return {
        "name": f"test_channel_{uuid.uuid4().hex[:8]}",
        "channel_type": "slack",
        "config": {"webhook_url": "https://hooks.slack.com/test"},
        "enabled": True
    }


@pytest.fixture
def sample_schedule() -> Dict[str, Any]:
    """Sample scheduled validation."""
    return {
        "name": f"test_schedule_{uuid.uuid4().hex[:8]}",
        "description": "Test scheduled validation",
        "cron_expression": "0 */6 * * *",
        "timezone": "UTC",
        "source_type": "database",
        "source_config": {},
        "validation_config": {},
        "enabled": True,
        "fail_threshold": 3,
        "alert_on_failure": True
    }


@pytest.fixture
def sample_data() -> list:
    """Sample data for validation."""
    return [
        {"symbol": "SOL", "price": 100.50, "volume": 1000000, "timestamp": datetime.utcnow().isoformat()},
        {"symbol": "BTC", "price": 45000.00, "volume": 500000, "timestamp": datetime.utcnow().isoformat()},
        {"symbol": "ETH", "price": 2500.00, "volume": 750000, "timestamp": datetime.utcnow().isoformat()},
        {"symbol": "XRP", "price": 0.50, "volume": 2000000, "timestamp": datetime.utcnow().isoformat()},
        {"symbol": "ADA", "price": 0.35, "volume": 1500000, "timestamp": datetime.utcnow().isoformat()},
    ]


@pytest.fixture
def sample_numeric_values() -> list:
    """Sample numeric values for anomaly detection."""
    import random
    random.seed(42)
    # Normal values with a few outliers
    values = [random.gauss(100, 10) for _ in range(95)]
    values.extend([200, 250, 10, 5, 300])  # Outliers
    return values
