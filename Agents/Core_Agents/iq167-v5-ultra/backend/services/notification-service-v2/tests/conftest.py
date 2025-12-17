"""
Test configuration and fixtures.
"""
import asyncio
import os
from typing import AsyncGenerator, Generator
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Set test environment
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://postgres:postgres@localhost:5432/notifications_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
os.environ["DEBUG"] = "true"

from src.core.config import settings
from src.core.database import Base, get_session


# Test database engine
test_engine = create_async_engine(
    settings.database_url.replace("postgresql://", "postgresql+asyncpg://"),
    echo=False,
)

test_session_factory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def setup_database():
    """Create test database tables."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session(setup_database) -> AsyncGenerator[AsyncSession, None]:
    """Get test database session."""
    async with test_session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Get test HTTP client."""
    from main import app
    
    # Override dependency
    async def override_get_session():
        yield db_session
    
    app.dependency_overrides[get_session] = override_get_session
    
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


@pytest.fixture
def user_id() -> str:
    """Generate test user ID."""
    return str(uuid4())


@pytest.fixture
def notification_data(user_id: str) -> dict:
    """Sample notification data."""
    return {
        "user_id": user_id,
        "title": "Test Notification",
        "message": "This is a test notification message.",
        "category": "system",
        "priority": "normal",
        "channels": ["in_app"],
    }


@pytest.fixture
def alert_data(user_id: str) -> dict:
    """Sample alert data."""
    return {
        "user_id": user_id,
        "alert_type": "price_alert",
        "title": "Price Alert Triggered",
        "message": "SOL has reached your target price of $100",
        "data": {
            "symbol": "SOL",
            "price": "100.00",
            "condition": "above",
        },
    }


@pytest.fixture
def price_alert_data(user_id: str) -> dict:
    """Sample price alert configuration."""
    return {
        "symbol": "SOL",
        "condition": "above",
        "price": "100.00",
        "recurring": False,
        "cooldown_minutes": 60,
        "channels": ["push", "email"],
    }


@pytest.fixture
def webhook_data(user_id: str) -> dict:
    """Sample webhook configuration."""
    return {
        "name": "Test Webhook",
        "url": "https://example.com/webhook",
        "categories": ["trading", "risk"],
        "auth_type": "bearer",
        "auth_value": "test-token",
    }


@pytest.fixture
def template_data() -> dict:
    """Sample template data."""
    return {
        "name": "test_template",
        "description": "Test notification template",
        "category": "system",
        "title_template": "Hello {{name}}!",
        "body_template": "This is a test message for {{name}}.",
        "variables": ["name"],
        "default_values": {"name": "User"},
        "channels": ["email", "push"],
        "priority": "normal",
    }


@pytest.fixture
def preferences_data() -> dict:
    """Sample preferences data."""
    return {
        "notifications_enabled": True,
        "timezone": "America/New_York",
        "channels": {
            "email_enabled": True,
            "push_enabled": True,
            "sms_enabled": False,
            "in_app_enabled": True,
            "webhook_enabled": False,
            "slack_enabled": False,
            "telegram_enabled": False,
            "discord_enabled": False,
        },
        "quiet_hours": {
            "enabled": True,
            "start": "22:00",
            "end": "07:00",
        },
        "contact": {
            "email_address": "test@example.com",
            "phone_number": "+15551234567",
        },
    }
