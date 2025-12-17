"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service Test Fixtures

Pytest fixtures for testing the admin dashboard service.
"""

import uuid
import pytest
import asyncio
from datetime import datetime, timedelta
from typing import AsyncGenerator, Generator
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from main import app
from database import get_db, Base
from models import (
    AdminUser, AdminSession, AuditLog, SystemConfig,
    ServiceHealth, SystemAlert, ApiKey, FeatureFlag,
    Report, BackupRecord, DashboardLayout
)


# =============================================================================
# Database Fixtures
# =============================================================================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a test database session."""
    # Use in-memory SQLite for testing
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
    
    await engine.dispose()


@pytest.fixture
def client(db_session: AsyncSession) -> TestClient:
    """Create test client with database override."""
    
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    with TestClient(app) as test_client:
        yield test_client
    
    app.dependency_overrides.clear()


# =============================================================================
# Sample Data Fixtures
# =============================================================================

@pytest.fixture
def sample_admin_user() -> dict:
    """Sample admin user data."""
    return {
        "id": str(uuid.uuid4()),
        "username": "testadmin",
        "email": "testadmin@test.com",
        "password_hash": "hashed_password",
        "first_name": "Test",
        "last_name": "Admin",
        "role": "admin",
        "permissions": ["users.read", "users.write", "config.read"],
        "is_active": True,
        "is_verified": True,
        "is_locked": False,
        "mfa_enabled": False
    }


@pytest.fixture
async def admin_user(db_session: AsyncSession, sample_admin_user: dict) -> AdminUser:
    """Create admin user in database."""
    user = AdminUser(**sample_admin_user)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def sample_audit_log() -> dict:
    """Sample audit log data."""
    return {
        "id": str(uuid.uuid4()),
        "event_type": "user.created",
        "category": "user",
        "severity": "info",
        "actor_id": str(uuid.uuid4()),
        "actor_type": "user",
        "actor_name": "Admin User",
        "target_type": "user",
        "target_id": str(uuid.uuid4()),
        "action": "create",
        "description": "User created successfully",
        "status": "success"
    }


@pytest.fixture
async def audit_log(db_session: AsyncSession, sample_audit_log: dict) -> AuditLog:
    """Create audit log in database."""
    log = AuditLog(**sample_audit_log)
    db_session.add(log)
    await db_session.commit()
    await db_session.refresh(log)
    return log


@pytest.fixture
def sample_system_config() -> dict:
    """Sample system config data."""
    return {
        "id": str(uuid.uuid4()),
        "key": "test.setting",
        "value": "test_value",
        "value_type": "string",
        "category": "test",
        "description": "Test configuration",
        "is_sensitive": False,
        "is_editable": True
    }


@pytest.fixture
async def system_config(db_session: AsyncSession, sample_system_config: dict) -> SystemConfig:
    """Create system config in database."""
    config = SystemConfig(**sample_system_config)
    db_session.add(config)
    await db_session.commit()
    await db_session.refresh(config)
    return config


@pytest.fixture
def sample_service_health() -> dict:
    """Sample service health data."""
    return {
        "id": str(uuid.uuid4()),
        "service_id": "api-gateway",
        "service_name": "API Gateway",
        "status": "healthy",
        "response_time_ms": 25.5,
        "cpu_usage": 35.0,
        "memory_usage": 45.0,
        "uptime_percent_24h": 99.9
    }


@pytest.fixture
async def service_health(db_session: AsyncSession, sample_service_health: dict) -> ServiceHealth:
    """Create service health in database."""
    health = ServiceHealth(**sample_service_health)
    db_session.add(health)
    await db_session.commit()
    await db_session.refresh(health)
    return health


@pytest.fixture
def sample_alert() -> dict:
    """Sample system alert data."""
    return {
        "id": str(uuid.uuid4()),
        "title": "Test Alert",
        "message": "This is a test alert message",
        "severity": "warning",
        "category": "system",
        "status": "active",
        "source_service": "api-gateway"
    }


@pytest.fixture
async def system_alert(db_session: AsyncSession, sample_alert: dict) -> SystemAlert:
    """Create system alert in database."""
    alert = SystemAlert(**sample_alert)
    db_session.add(alert)
    await db_session.commit()
    await db_session.refresh(alert)
    return alert


@pytest.fixture
def sample_api_key() -> dict:
    """Sample API key data."""
    return {
        "id": str(uuid.uuid4()),
        "name": "Test API Key",
        "description": "API key for testing",
        "key_prefix": "iq167_test",
        "key_hash": "hashed_key_value",
        "created_by": str(uuid.uuid4()),
        "permissions": ["services.read"],
        "is_active": True,
        "rate_limit_per_minute": 60
    }


@pytest.fixture
async def api_key(db_session: AsyncSession, sample_api_key: dict) -> ApiKey:
    """Create API key in database."""
    key = ApiKey(**sample_api_key)
    db_session.add(key)
    await db_session.commit()
    await db_session.refresh(key)
    return key


@pytest.fixture
def sample_feature_flag() -> dict:
    """Sample feature flag data."""
    return {
        "id": str(uuid.uuid4()),
        "key": "test_feature",
        "name": "Test Feature",
        "description": "A test feature flag",
        "is_enabled": True,
        "rollout_percentage": 100
    }


@pytest.fixture
async def feature_flag(db_session: AsyncSession, sample_feature_flag: dict) -> FeatureFlag:
    """Create feature flag in database."""
    flag = FeatureFlag(**sample_feature_flag)
    db_session.add(flag)
    await db_session.commit()
    await db_session.refresh(flag)
    return flag


@pytest.fixture
def sample_report() -> dict:
    """Sample report data."""
    return {
        "id": str(uuid.uuid4()),
        "name": "Test Report",
        "template": "daily_summary",
        "format": "pdf",
        "parameters": {},
        "status": "completed",
        "requested_by": str(uuid.uuid4())
    }


@pytest.fixture
async def report(db_session: AsyncSession, sample_report: dict) -> Report:
    """Create report in database."""
    report_obj = Report(**sample_report)
    db_session.add(report_obj)
    await db_session.commit()
    await db_session.refresh(report_obj)
    return report_obj


@pytest.fixture
def sample_backup() -> dict:
    """Sample backup data."""
    now = datetime.utcnow()
    return {
        "id": str(uuid.uuid4()),
        "name": "test_backup",
        "backup_type": "full",
        "databases": ["all"],
        "services": ["all"],
        "file_path": "/var/backups/test.tar.gz",
        "file_size": 1024000,
        "checksum": "abc123",
        "status": "completed",
        "started_at": now,
        "completed_at": now,
        "duration_seconds": 60
    }


@pytest.fixture
async def backup(db_session: AsyncSession, sample_backup: dict) -> BackupRecord:
    """Create backup in database."""
    backup_obj = BackupRecord(**sample_backup)
    db_session.add(backup_obj)
    await db_session.commit()
    await db_session.refresh(backup_obj)
    return backup_obj


# =============================================================================
# Mock Fixtures
# =============================================================================

@pytest.fixture
def mock_redis():
    """Mock Redis client."""
    mock = MagicMock()
    mock.get = AsyncMock(return_value=None)
    mock.set = AsyncMock(return_value=True)
    mock.delete = AsyncMock(return_value=1)
    return mock


@pytest.fixture
def mock_http_client():
    """Mock HTTP client for service health checks."""
    mock = AsyncMock()
    mock.get = AsyncMock(return_value=MagicMock(status_code=200))
    return mock
