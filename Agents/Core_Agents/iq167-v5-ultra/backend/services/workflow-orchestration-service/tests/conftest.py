"""
IQ-167 V5.0 ULTRA - Workflow Orchestration Service Tests

Test configuration and fixtures.
"""

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from fakeredis import aioredis as fakeredis

from database import Base, get_db
from main import app


# =============================================================================
# Test Database Configuration
# =============================================================================

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test_workflow.db"


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an instance of the default event loop for each test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        poolclass=NullPool
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a new database session for each test."""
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
    """Create a fake Redis instance for testing."""
    redis = fakeredis.FakeRedis()
    yield redis
    await redis.flushall()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client with database session override."""
    
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# =============================================================================
# Sample Data Fixtures
# =============================================================================

@pytest.fixture
def sample_workflow():
    """Sample workflow definition data."""
    return {
        "name": f"test-workflow-{uuid.uuid4().hex[:8]}",
        "description": "Test workflow for unit tests",
        "version": "1.0.0",
        "workflow_type": "trading_pipeline",
        "category": "trading",
        "dag_definition": {
            "nodes": [
                {"id": "task1", "type": "data_fetch"},
                {"id": "task2", "type": "signal_generation", "depends_on": ["task1"]},
                {"id": "task3", "type": "execution", "depends_on": ["task2"]}
            ]
        },
        "default_params": {"symbol": "SOL/USD"},
        "default_timeout_seconds": 300,
        "default_priority": "high",
        "concurrency_policy": "allow",
        "max_concurrent_runs": 5,
        "retry_strategy": "exponential",
        "max_retries": 3,
        "owner": "test-user",
        "tags": ["test", "trading"]
    }


@pytest.fixture
def sample_task():
    """Sample task definition data."""
    return {
        "name": f"test-task-{uuid.uuid4().hex[:8]}",
        "description": "Test task",
        "task_type": "data_fetch",
        "executor_type": "http",
        "config": {"url": "https://api.example.com/data"},
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
        "dependencies": [],
        "timeout_seconds": 60,
        "retry_count": 3,
        "retry_delay_seconds": 10
    }


@pytest.fixture
def sample_schedule():
    """Sample schedule data."""
    return {
        "name": f"test-schedule-{uuid.uuid4().hex[:8]}",
        "description": "Test schedule",
        "cron_expression": "0 * * * *",  # Every hour
        "timezone": "UTC",
        "params": {"test": True},
        "priority": "medium",
        "is_enabled": True,
        "max_consecutive_failures": 5,
        "auto_disable_on_failure": True,
        "catchup_enabled": False,
        "max_catchup_runs": 10
    }


@pytest.fixture
def sample_trigger():
    """Sample trigger data."""
    return {
        "name": f"test-trigger-{uuid.uuid4().hex[:8]}",
        "description": "Test trigger",
        "trigger_type": "webhook",
        "config": {},
        "webhook_path": f"/webhooks/test-{uuid.uuid4().hex[:8]}",
        "params": {},
        "priority": "medium",
        "is_enabled": True
    }


@pytest.fixture
def sample_run_params():
    """Sample workflow run parameters."""
    return {
        "params": {"symbol": "BTC/USD", "amount": 1000},
        "priority": "high",
        "trigger_type": "api",
        "triggered_by": "test-user",
        "context": {"test": True},
        "tags": ["test"]
    }


# =============================================================================
# Helper Functions
# =============================================================================

def generate_uuid() -> str:
    """Generate a UUID string."""
    return str(uuid.uuid4())


def generate_timestamp(offset_hours: int = 0) -> datetime:
    """Generate a timestamp with optional offset."""
    return datetime.utcnow() + timedelta(hours=offset_hours)
