"""
=============================================================================
IQ-167 V5.0 ULTRA - Test Configuration
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Pytest fixtures and configuration
=============================================================================
"""

import asyncio
from collections.abc import AsyncGenerator, Generator
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.database import Base, get_db
from app.main import app


# =============================================================================
# TEST SETTINGS
# =============================================================================


def get_test_settings() -> Settings:
    """Get test settings."""
    return Settings(
        ENVIRONMENT="test",
        DEBUG=True,
        POSTGRES_HOST="localhost",
        POSTGRES_PORT=5432,
        POSTGRES_DB="iq167_test",
        POSTGRES_USER="iq167",
        POSTGRES_PASSWORD="test_password",
        REDIS_HOST="localhost",
        REDIS_PORT=6379,
        REDIS_DB=15,
        JWT_SECRET="test-secret-key-for-testing-only-32chars",
    )


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Get test settings."""
    return get_test_settings()


@pytest_asyncio.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Create async HTTP client for API testing."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Get mock authentication headers."""
    # In real tests, generate actual JWT token
    return {"Authorization": "Bearer test_token"}


@pytest.fixture
def admin_headers() -> dict[str, str]:
    """Get mock admin authentication headers."""
    return {"Authorization": "Bearer admin_test_token"}


# =============================================================================
# DATABASE FIXTURES (for integration tests)
# =============================================================================


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


# =============================================================================
# MOCK DATA FACTORIES
# =============================================================================


class UserFactory:
    """Factory for creating test users."""

    @staticmethod
    def create(**kwargs: Any) -> dict[str, Any]:
        """Create user data."""
        defaults = {
            "id": uuid4(),
            "email": f"test_{uuid4().hex[:8]}@example.com",
            "first_name": "Test",
            "last_name": "User",
            "phone": "+1234567890",
            "role": "readonly",
            "status": "active",
            "email_verified": False,
            "mfa_enabled": False,
        }
        defaults.update(kwargs)
        return defaults


@pytest.fixture
def user_factory() -> type[UserFactory]:
    """Get user factory."""
    return UserFactory
