"""
IQ-167 V5.0 ULTRA - Authentication Service Test Configuration
"""

import os
import asyncio
from datetime import datetime, timedelta
from typing import AsyncGenerator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Set test environment
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@localhost:5432/iq167_auth_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
os.environ["JWT_SECRET_KEY"] = "test_jwt_secret_key_for_testing_only_32_bytes!"
os.environ["ENVIRONMENT"] = "testing"
os.environ["DEBUG"] = "true"

from main import app
from database import Base, engine, get_db_session
from models import User, Role, Permission, PermissionAction, UserStatus
from utils import password_manager, jwt_manager


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def setup_database():
    """Setup test database."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session(setup_database) -> AsyncGenerator[AsyncSession, None]:
    """Get database session for tests."""
    async_session = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(setup_database) -> AsyncGenerator[AsyncClient, None]:
    """Get async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ============================================================
# Test Data Fixtures
# ============================================================

@pytest.fixture
def user_data():
    """Sample user data."""
    return {
        "email": "test@example.com",
        "password": "TestPassword123!",
        "username": "testuser",
        "first_name": "Test",
        "last_name": "User"
    }


@pytest.fixture
def admin_user_data():
    """Sample admin user data."""
    return {
        "email": "admin@example.com",
        "password": "AdminPassword123!",
        "username": "adminuser",
        "first_name": "Admin",
        "last_name": "User"
    }


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession, user_data: dict) -> User:
    """Create a test user."""
    user = User(
        id=uuid4(),
        email=user_data["email"],
        username=user_data["username"],
        password_hash=password_manager.hash_password(user_data["password"]),
        first_name=user_data["first_name"],
        last_name=user_data["last_name"],
        status=UserStatus.ACTIVE,
        email_verified=True,
        password_changed_at=datetime.utcnow(),
        password_expires_at=datetime.utcnow() + timedelta(days=90)
    )
    
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    return user


@pytest_asyncio.fixture
async def test_role(db_session: AsyncSession) -> Role:
    """Create a test role."""
    role = Role(
        id=uuid4(),
        name="test_role",
        display_name="Test Role",
        description="A test role",
        level=10
    )
    
    db_session.add(role)
    await db_session.commit()
    await db_session.refresh(role)
    
    return role


@pytest_asyncio.fixture
async def test_permission(db_session: AsyncSession) -> Permission:
    """Create a test permission."""
    permission = Permission(
        id=uuid4(),
        name="test:read",
        display_name="Test Read",
        description="Test read permission",
        resource="test",
        action=PermissionAction.READ,
        category="testing"
    )
    
    db_session.add(permission)
    await db_session.commit()
    await db_session.refresh(permission)
    
    return permission


@pytest_asyncio.fixture
async def auth_headers(test_user: User) -> dict:
    """Get authentication headers for test user."""
    access_token, _, _ = jwt_manager.create_access_token(
        str(test_user.id),
        test_user.email,
        roles=["user"],
        permissions=["test:read"]
    )
    
    return {"Authorization": f"Bearer {access_token}"}


@pytest_asyncio.fixture
async def admin_headers(db_session: AsyncSession, admin_user_data: dict) -> dict:
    """Get authentication headers for admin user."""
    admin_user = User(
        id=uuid4(),
        email=admin_user_data["email"],
        username=admin_user_data["username"],
        password_hash=password_manager.hash_password(admin_user_data["password"]),
        first_name=admin_user_data["first_name"],
        last_name=admin_user_data["last_name"],
        status=UserStatus.ACTIVE,
        email_verified=True
    )
    
    db_session.add(admin_user)
    await db_session.commit()
    
    access_token, _, _ = jwt_manager.create_access_token(
        str(admin_user.id),
        admin_user.email,
        roles=["admin", "user"],
        permissions=["*:*"]
    )
    
    return {"Authorization": f"Bearer {access_token}"}
