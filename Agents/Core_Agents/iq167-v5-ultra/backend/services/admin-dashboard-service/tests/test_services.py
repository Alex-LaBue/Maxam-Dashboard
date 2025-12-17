"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service Layer Tests

Tests for business logic and service layer functionality.
"""

import pytest
import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from models import (
    AdminUser, AdminSession, AuditLog, SystemConfig,
    ServiceHealth, SystemAlert, ApiKey, FeatureFlag
)


class TestUserManagement:
    """Tests for user management functionality."""
    
    @pytest.mark.asyncio
    async def test_create_admin_user(self, db_session: AsyncSession):
        """Test creating an admin user."""
        user = AdminUser(
            id=str(uuid.uuid4()),
            username="testuser",
            email="test@test.com",
            password_hash="hashed_password",
            role="admin"
        )
        
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        assert user.id is not None
        assert user.username == "testuser"
        assert user.role == "admin"
        assert user.is_active is True
    
    @pytest.mark.asyncio
    async def test_user_session_creation(self, db_session: AsyncSession, admin_user: AdminUser):
        """Test creating a user session."""
        session = AdminSession(
            id=str(uuid.uuid4()),
            user_id=admin_user.id,
            token_hash="session_token_hash",
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="127.0.0.1",
            user_agent="Test Browser"
        )
        
        db_session.add(session)
        await db_session.commit()
        await db_session.refresh(session)
        
        assert session.user_id == admin_user.id
        assert session.is_active is True
    
    @pytest.mark.asyncio
    async def test_lock_user(self, db_session: AsyncSession, admin_user: AdminUser):
        """Test locking a user account."""
        admin_user.is_locked = True
        admin_user.lock_reason = "Security violation"
        
        await db_session.commit()
        await db_session.refresh(admin_user)
        
        assert admin_user.is_locked is True
        assert admin_user.lock_reason == "Security violation"


class TestAuditLogging:
    """Tests for audit logging functionality."""
    
    @pytest.mark.asyncio
    async def test_create_audit_log(self, db_session: AsyncSession):
        """Test creating an audit log entry."""
        log = AuditLog(
            id=str(uuid.uuid4()),
            event_type="user.login",
            category="auth",
            severity="info",
            actor_id=str(uuid.uuid4()),
            action="login",
            description="User logged in successfully",
            status="success"
        )
        
        db_session.add(log)
        await db_session.commit()
        await db_session.refresh(log)
        
        assert log.id is not None
        assert log.event_type == "user.login"
        assert log.created_at is not None
    
    @pytest.mark.asyncio
    async def test_audit_log_with_changes(self, db_session: AsyncSession):
        """Test audit log with old/new values."""
        log = AuditLog(
            id=str(uuid.uuid4()),
            event_type="config.updated",
            category="config",
            severity="warning",
            action="update",
            old_values={"value": "old"},
            new_values={"value": "new"},
            status="success"
        )
        
        db_session.add(log)
        await db_session.commit()
        await db_session.refresh(log)
        
        assert log.old_values == {"value": "old"}
        assert log.new_values == {"value": "new"}


class TestSystemConfiguration:
    """Tests for system configuration functionality."""
    
    @pytest.mark.asyncio
    async def test_create_config(self, db_session: AsyncSession):
        """Test creating a configuration setting."""
        config = SystemConfig(
            id=str(uuid.uuid4()),
            key="app.max_connections",
            value="100",
            value_type="int",
            category="application",
            description="Maximum database connections"
        )
        
        db_session.add(config)
        await db_session.commit()
        await db_session.refresh(config)
        
        assert config.key == "app.max_connections"
        assert config.value == "100"
        assert config.version == 1
    
    @pytest.mark.asyncio
    async def test_update_config_version(self, db_session: AsyncSession, system_config: SystemConfig):
        """Test config version increment on update."""
        original_version = system_config.version
        system_config.value = "new_value"
        system_config.version += 1
        
        await db_session.commit()
        await db_session.refresh(system_config)
        
        assert system_config.version == original_version + 1


class TestServiceHealth:
    """Tests for service health monitoring."""
    
    @pytest.mark.asyncio
    async def test_create_service_health(self, db_session: AsyncSession):
        """Test creating a service health record."""
        health = ServiceHealth(
            id=str(uuid.uuid4()),
            service_id="test-service",
            service_name="Test Service",
            status="healthy",
            response_time_ms=25.0
        )
        
        db_session.add(health)
        await db_session.commit()
        await db_session.refresh(health)
        
        assert health.status == "healthy"
        assert health.response_time_ms == 25.0
    
    @pytest.mark.asyncio
    async def test_update_service_status(self, db_session: AsyncSession, service_health: ServiceHealth):
        """Test updating service status."""
        service_health.status = "degraded"
        service_health.last_error = "High latency detected"
        
        await db_session.commit()
        await db_session.refresh(service_health)
        
        assert service_health.status == "degraded"
        assert service_health.last_error is not None


class TestSystemAlerts:
    """Tests for system alert functionality."""
    
    @pytest.mark.asyncio
    async def test_create_alert(self, db_session: AsyncSession):
        """Test creating a system alert."""
        alert = SystemAlert(
            id=str(uuid.uuid4()),
            title="High CPU Usage",
            message="CPU usage exceeded 90%",
            severity="critical",
            category="system",
            source_service="api-gateway"
        )
        
        db_session.add(alert)
        await db_session.commit()
        await db_session.refresh(alert)
        
        assert alert.status == "active"
        assert alert.severity == "critical"
    
    @pytest.mark.asyncio
    async def test_acknowledge_alert(self, db_session: AsyncSession, system_alert: SystemAlert):
        """Test acknowledging an alert."""
        system_alert.status = "acknowledged"
        system_alert.acknowledged_by = str(uuid.uuid4())
        system_alert.acknowledged_at = datetime.utcnow()
        
        await db_session.commit()
        await db_session.refresh(system_alert)
        
        assert system_alert.status == "acknowledged"
        assert system_alert.acknowledged_at is not None
    
    @pytest.mark.asyncio
    async def test_resolve_alert(self, db_session: AsyncSession, system_alert: SystemAlert):
        """Test resolving an alert."""
        system_alert.status = "resolved"
        system_alert.resolved_by = str(uuid.uuid4())
        system_alert.resolved_at = datetime.utcnow()
        system_alert.resolution_notes = "Issue was fixed"
        
        await db_session.commit()
        await db_session.refresh(system_alert)
        
        assert system_alert.status == "resolved"
        assert system_alert.resolution_notes is not None


class TestApiKeys:
    """Tests for API key management."""
    
    @pytest.mark.asyncio
    async def test_create_api_key(self, db_session: AsyncSession):
        """Test creating an API key."""
        key = ApiKey(
            id=str(uuid.uuid4()),
            name="Production Key",
            key_prefix="iq167_pro",
            key_hash="hashed_key_value",
            created_by=str(uuid.uuid4()),
            permissions=["read", "write"]
        )
        
        db_session.add(key)
        await db_session.commit()
        await db_session.refresh(key)
        
        assert key.is_active is True
        assert key.usage_count == 0
    
    @pytest.mark.asyncio
    async def test_revoke_api_key(self, db_session: AsyncSession, api_key: ApiKey):
        """Test revoking an API key."""
        api_key.is_active = False
        
        await db_session.commit()
        await db_session.refresh(api_key)
        
        assert api_key.is_active is False
    
    @pytest.mark.asyncio
    async def test_record_api_key_usage(self, db_session: AsyncSession, api_key: ApiKey):
        """Test recording API key usage."""
        api_key.usage_count += 1
        api_key.last_used_at = datetime.utcnow()
        api_key.last_used_ip = "192.168.1.1"
        
        await db_session.commit()
        await db_session.refresh(api_key)
        
        assert api_key.usage_count == 1
        assert api_key.last_used_at is not None


class TestFeatureFlags:
    """Tests for feature flag functionality."""
    
    @pytest.mark.asyncio
    async def test_create_feature_flag(self, db_session: AsyncSession):
        """Test creating a feature flag."""
        flag = FeatureFlag(
            id=str(uuid.uuid4()),
            key="new_dashboard",
            name="New Dashboard",
            description="Enable the new dashboard UI",
            is_enabled=False,
            rollout_percentage=0
        )
        
        db_session.add(flag)
        await db_session.commit()
        await db_session.refresh(flag)
        
        assert flag.key == "new_dashboard"
        assert flag.is_enabled is False
    
    @pytest.mark.asyncio
    async def test_enable_feature_flag(self, db_session: AsyncSession, feature_flag: FeatureFlag):
        """Test enabling a feature flag."""
        feature_flag.is_enabled = True
        
        await db_session.commit()
        await db_session.refresh(feature_flag)
        
        assert feature_flag.is_enabled is True
    
    @pytest.mark.asyncio
    async def test_gradual_rollout(self, db_session: AsyncSession, feature_flag: FeatureFlag):
        """Test gradual feature rollout."""
        feature_flag.is_enabled = True
        feature_flag.rollout_percentage = 25
        
        await db_session.commit()
        await db_session.refresh(feature_flag)
        
        assert feature_flag.rollout_percentage == 25
    
    @pytest.mark.asyncio
    async def test_user_targeting(self, db_session: AsyncSession, feature_flag: FeatureFlag):
        """Test user-specific feature targeting."""
        user_ids = [str(uuid.uuid4()) for _ in range(3)]
        feature_flag.enabled_for_users = user_ids
        
        await db_session.commit()
        await db_session.refresh(feature_flag)
        
        assert len(feature_flag.enabled_for_users) == 3


class TestPasswordHashing:
    """Tests for password hashing functionality."""
    
    def test_password_hash_format(self):
        """Test password hash format."""
        from routers.users import hash_password, verify_password
        
        password = "test_password_123"
        hashed = hash_password(password)
        
        assert ":" in hashed
        parts = hashed.split(":")
        assert len(parts) == 2
        assert len(parts[0]) == 32  # Salt hex
        assert len(parts[1]) == 64  # Hash hex
    
    def test_password_verification(self):
        """Test password verification."""
        from routers.users import hash_password, verify_password
        
        password = "secure_password"
        hashed = hash_password(password)
        
        assert verify_password(password, hashed) is True
        assert verify_password("wrong_password", hashed) is False
