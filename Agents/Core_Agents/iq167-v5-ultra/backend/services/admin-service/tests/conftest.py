"""
IQ-167 V5.0 ULTRA - Admin Service Test Configuration
"""

import asyncio
import os
from datetime import datetime
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

# Set test environment
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/iq167_admin_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
os.environ["ENCRYPTION_KEY"] = "test-encryption-key-32-bytes!!"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key"

from main import app
from src.core.database import Base


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def setup_database():
    """Setup test database."""
    test_engine = create_async_engine(
        os.environ["DATABASE_URL"],
        echo=False
    )
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield test_engine
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await test_engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(setup_database) -> AsyncGenerator[AsyncSession, None]:
    """Get database session for tests."""
    session_factory = async_sessionmaker(
        setup_database,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with session_factory() as session:
        yield session


@pytest.fixture
def client() -> Generator:
    """Get test client."""
    with TestClient(app) as c:
        yield c


@pytest_asyncio.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Get async test client."""
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def user_id() -> str:
    """Generate test user ID."""
    return str(uuid4())


@pytest.fixture
def admin_headers(user_id: str) -> dict:
    """Get admin headers for requests."""
    return {
        "X-User-ID": user_id,
        "X-User-Role": "admin"
    }


@pytest.fixture
def sample_config_data() -> dict:
    """Sample configuration data."""
    return {
        "key": "test.config.key",
        "value": "test_value",
        "category": "system",
        "value_type": "string",
        "display_name": "Test Config",
        "description": "A test configuration"
    }


@pytest.fixture
def sample_user_data() -> dict:
    """Sample user data."""
    return {
        "email": f"test_{uuid4().hex[:8]}@example.com",
        "username": f"testuser_{uuid4().hex[:8]}",
        "password": "SecureP@ssw0rd123!",
        "first_name": "Test",
        "last_name": "User"
    }


@pytest.fixture
def sample_role_data() -> dict:
    """Sample role data."""
    return {
        "name": f"test_role_{uuid4().hex[:8]}",
        "display_name": "Test Role",
        "description": "A test role",
        "permissions": ["read:config", "write:config"],
        "level": 10
    }


@pytest.fixture
def sample_agent_config() -> dict:
    """Sample agent configuration."""
    return {
        "agent_type": "sentiment",
        "agent_name": f"test_agent_{uuid4().hex[:8]}",
        "is_enabled": True,
        "parameters": {"threshold": 0.5},
        "weights": {"social": 0.3, "news": 0.7},
        "thresholds": {"buy": 0.6, "sell": 0.4}
    }


@pytest.fixture
def sample_exchange_data() -> dict:
    """Sample exchange data."""
    return {
        "code": f"test_{uuid4().hex[:8]}",
        "name": "Test Exchange",
        "exchange_type": "cex",
        "base_url": "https://api.test-exchange.com",
        "supported_features": ["spot", "futures"]
    }


@pytest.fixture
def sample_feature_flag() -> dict:
    """Sample feature flag data."""
    return {
        "name": f"test_feature_{uuid4().hex[:8]}",
        "display_name": "Test Feature",
        "description": "A test feature flag",
        "is_enabled": False,
        "category": "testing"
    }


@pytest.fixture
def sample_maintenance_window() -> dict:
    """Sample maintenance window data."""
    from datetime import timedelta
    
    now = datetime.utcnow()
    return {
        "title": "Test Maintenance",
        "description": "Test maintenance window",
        "maintenance_type": "scheduled",
        "scheduled_start": (now + timedelta(hours=1)).isoformat(),
        "scheduled_end": (now + timedelta(hours=2)).isoformat(),
        "affected_services": ["trading-service"]
    }
