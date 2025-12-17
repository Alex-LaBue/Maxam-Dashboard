"""
IQ-167 V5.0 ULTRA - Admin Service Database Models
Comprehensive models for users, roles, configuration, audit, and more.
"""

import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey,
    Index, Integer, JSON, String, Text, UniqueConstraint,
    BigInteger, LargeBinary
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY, INET
from sqlalchemy.orm import relationship

from src.core.database import Base


# ==================== Enums ====================

class UserStatus(str, enum.Enum):
    """User account status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING = "pending"
    LOCKED = "locked"


class UserRole(str, enum.Enum):
    """Default user roles."""
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    OPERATOR = "operator"
    ANALYST = "analyst"
    VIEWER = "viewer"
    API_USER = "api_user"


class ConfigCategory(str, enum.Enum):
    """Configuration categories."""
    SYSTEM = "system"
    TRADING = "trading"
    RISK = "risk"
    AGENT = "agent"
    EXCHANGE = "exchange"
    NOTIFICATION = "notification"
    SECURITY = "security"
    FEATURE = "feature"


class ConfigValueType(str, enum.Enum):
    """Configuration value types."""
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    JSON = "json"
    ENCRYPTED = "encrypted"


class AuditEventType(str, enum.Enum):
    """Types of audit events."""
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    CONFIG_CHANGE = "config_change"
    USER_CREATE = "user_create"
    USER_UPDATE = "user_update"
    USER_DELETE = "user_delete"
    ROLE_CHANGE = "role_change"
    PERMISSION_CHANGE = "permission_change"
    API_KEY_CREATE = "api_key_create"
    API_KEY_REVOKE = "api_key_revoke"
    EXCHANGE_CREDENTIAL = "exchange_credential"
    FEATURE_FLAG = "feature_flag"
    MAINTENANCE = "maintenance"
    SECURITY_ALERT = "security_alert"
    ERROR = "error"
    API_REQUEST = "api_request"


class AuditSeverity(str, enum.Enum):
    """Audit event severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ExchangeType(str, enum.Enum):
    """Types of exchanges."""
    CEX = "cex"
    DEX = "dex"
    BROKER = "broker"
    OTC = "otc"
    PRIME_BROKER = "prime_broker"


class CredentialStatus(str, enum.Enum):
    """Exchange credential status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    EXPIRED = "expired"
    REVOKED = "revoked"
    ROTATING = "rotating"


class MaintenanceType(str, enum.Enum):
    """Types of maintenance."""
    SCHEDULED = "scheduled"
    EMERGENCY = "emergency"
    UPGRADE = "upgrade"
    MIGRATION = "migration"


# ==================== User Models ====================

class User(Base):
    """User account model."""
    
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    
    # Profile
    first_name = Column(String(100))
    last_name = Column(String(100))
    phone = Column(String(50))
    timezone = Column(String(50), default="UTC")
    locale = Column(String(10), default="en")
    avatar_url = Column(String(500))
    
    # Status and security
    status = Column(Enum(UserStatus), default=UserStatus.PENDING, nullable=False)
    email_verified = Column(Boolean, default=False)
    phone_verified = Column(Boolean, default=False)
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String(255))  # Encrypted
    
    # Password management
    password_changed_at = Column(DateTime)
    password_expires_at = Column(DateTime)
    must_change_password = Column(Boolean, default=False)
    
    # Login tracking
    last_login_at = Column(DateTime)
    last_login_ip = Column(INET)
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime)
    
    # Metadata
    metadata = Column(JSONB, default=dict)
    preferences = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    deleted_at = Column(DateTime)  # Soft delete
    
    # Relationships
    roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan")
    api_keys = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index("idx_users_status", "status"),
        Index("idx_users_created_at", "created_at"),
    )


class Role(Base):
    """Role definition model."""
    
    __tablename__ = "roles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(200))
    description = Column(Text)
    
    # Role hierarchy
    parent_role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id"))
    level = Column(Integer, default=0)  # Higher = more privileges
    
    # Permissions
    permissions = Column(JSONB, default=list)  # List of permission strings
    
    # Flags
    is_system_role = Column(Boolean, default=False)  # Cannot be deleted
    is_default = Column(Boolean, default=False)  # Assigned to new users
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = relationship("UserRole", back_populates="role")
    parent_role = relationship("Role", remote_side=[id])


class UserRoleAssignment(Base):
    """User-Role assignment (many-to-many)."""
    
    __tablename__ = "user_roles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    
    # Assignment metadata
    assigned_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))
    assigned_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)  # Optional expiration
    
    # Scope (optional - limit role to specific resources)
    scope = Column(JSONB)  # e.g., {"exchanges": ["binance"], "agents": ["sentiment"]}
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id], back_populates="roles")
    role = relationship("Role", back_populates="users")
    
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_role"),
        Index("idx_user_roles_user", "user_id"),
        Index("idx_user_roles_role", "role_id"),
    )


class Permission(Base):
    """Permission definition model."""
    
    __tablename__ = "permissions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(200))
    description = Column(Text)
    
    # Categorization
    category = Column(String(100), index=True)  # e.g., "users", "config", "trading"
    action = Column(String(50))  # e.g., "read", "write", "delete", "execute"
    resource = Column(String(100))  # e.g., "user", "config", "order"
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ApiKey(Base):
    """API key model for programmatic access."""
    
    __tablename__ = "api_keys"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Key identification
    name = Column(String(200), nullable=False)
    key_hash = Column(String(255), unique=True, nullable=False, index=True)
    key_prefix = Column(String(20), nullable=False)  # First few chars for identification
    
    # Permissions and scope
    permissions = Column(JSONB, default=list)
    scopes = Column(JSONB, default=list)  # API scopes
    ip_whitelist = Column(ARRAY(INET), default=list)
    
    # Rate limiting
    rate_limit = Column(Integer, default=1000)  # Requests per minute
    rate_limit_period = Column(Integer, default=60)  # Seconds
    
    # Status
    is_active = Column(Boolean, default=True)
    last_used_at = Column(DateTime)
    last_used_ip = Column(INET)
    usage_count = Column(BigInteger, default=0)
    
    # Expiration
    expires_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    revoked_at = Column(DateTime)
    revoked_by = Column(UUID(as_uuid=True))
    
    # Relationships
    user = relationship("User", back_populates="api_keys")
    
    __table_args__ = (
        Index("idx_api_keys_user", "user_id"),
        Index("idx_api_keys_active", "is_active"),
    )


class UserSession(Base):
    """User session tracking."""
    
    __tablename__ = "user_sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_token_hash = Column(String(255), unique=True, nullable=False, index=True)
    
    # Session info
    ip_address = Column(INET)
    user_agent = Column(Text)
    device_info = Column(JSONB)
    
    # Status
    is_active = Column(Boolean, default=True)
    last_activity_at = Column(DateTime, default=datetime.utcnow)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    terminated_at = Column(DateTime)
    
    # Relationships
    user = relationship("User", back_populates="sessions")
    
    __table_args__ = (
        Index("idx_sessions_user", "user_id"),
        Index("idx_sessions_expires", "expires_at"),
    )


# ==================== Configuration Models ====================

class SystemConfig(Base):
    """System configuration model."""
    
    __tablename__ = "system_configs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Identification
    key = Column(String(200), unique=True, nullable=False, index=True)
    category = Column(Enum(ConfigCategory), nullable=False, index=True)
    
    # Value
    value = Column(Text, nullable=False)
    value_type = Column(Enum(ConfigValueType), default=ConfigValueType.STRING)
    is_encrypted = Column(Boolean, default=False)
    
    # Metadata
    display_name = Column(String(200))
    description = Column(Text)
    default_value = Column(Text)
    
    # Validation
    validation_schema = Column(JSONB)  # JSON Schema for validation
    allowed_values = Column(JSONB)  # For enum-like configs
    min_value = Column(Float)
    max_value = Column(Float)
    
    # Environment specificity
    environment = Column(String(50), default="all")  # "all", "production", "staging", etc.
    
    # Flags
    is_sensitive = Column(Boolean, default=False)
    is_read_only = Column(Boolean, default=False)
    requires_restart = Column(Boolean, default=False)
    
    # Versioning
    version = Column(Integer, default=1)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(UUID(as_uuid=True))
    
    __table_args__ = (
        Index("idx_config_category", "category"),
        Index("idx_config_env", "environment"),
    )


class ConfigVersion(Base):
    """Configuration version history."""
    
    __tablename__ = "config_versions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    config_id = Column(UUID(as_uuid=True), ForeignKey("system_configs.id", ondelete="CASCADE"), nullable=False)
    
    # Version info
    version = Column(Integer, nullable=False)
    value = Column(Text, nullable=False)
    
    # Change tracking
    changed_by = Column(UUID(as_uuid=True), nullable=False)
    change_reason = Column(Text)
    previous_value = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    __table_args__ = (
        UniqueConstraint("config_id", "version", name="uq_config_version"),
        Index("idx_config_versions_config", "config_id"),
    )


class FeatureFlag(Base):
    """Feature flag model."""
    
    __tablename__ = "feature_flags"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Identification
    name = Column(String(200), unique=True, nullable=False, index=True)
    display_name = Column(String(200))
    description = Column(Text)
    
    # State
    is_enabled = Column(Boolean, default=False)
    
    # Targeting
    enabled_for_users = Column(ARRAY(UUID(as_uuid=True)), default=list)  # Specific users
    enabled_for_roles = Column(ARRAY(String), default=list)  # Specific roles
    enabled_percentage = Column(Integer, default=0)  # Gradual rollout (0-100)
    
    # Conditions
    conditions = Column(JSONB, default=dict)  # Custom conditions
    
    # Metadata
    category = Column(String(100), index=True)
    tags = Column(ARRAY(String), default=list)
    
    # Scheduling
    starts_at = Column(DateTime)
    ends_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(UUID(as_uuid=True))
    
    __table_args__ = (
        Index("idx_feature_flags_enabled", "is_enabled"),
        Index("idx_feature_flags_category", "category"),
    )


# ==================== Agent Configuration Models ====================

class AgentConfig(Base):
    """AI Agent configuration model."""
    
    __tablename__ = "agent_configs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Agent identification
    agent_type = Column(String(100), nullable=False, index=True)
    agent_name = Column(String(200), nullable=False)
    
    # Status
    is_enabled = Column(Boolean, default=True)
    is_active = Column(Boolean, default=False)  # Currently running
    
    # Configuration
    parameters = Column(JSONB, default=dict)  # Agent-specific parameters
    weights = Column(JSONB, default=dict)  # Signal weights
    thresholds = Column(JSONB, default=dict)  # Decision thresholds
    
    # Model configuration
    model_config = Column(JSONB, default=dict)  # ML model settings
    model_version = Column(String(100))
    
    # Trading parameters
    max_position_size = Column(Float)
    max_daily_trades = Column(Integer)
    allowed_assets = Column(ARRAY(String), default=list)
    blocked_assets = Column(ARRAY(String), default=list)
    
    # Risk parameters
    max_drawdown = Column(Float)
    stop_loss_pct = Column(Float)
    take_profit_pct = Column(Float)
    
    # Scheduling
    trading_hours = Column(JSONB)  # When agent can trade
    cooldown_period = Column(Integer, default=0)  # Seconds between trades
    
    # Version
    version = Column(Integer, default=1)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(UUID(as_uuid=True))
    
    __table_args__ = (
        UniqueConstraint("agent_type", "agent_name", name="uq_agent_type_name"),
        Index("idx_agent_configs_type", "agent_type"),
        Index("idx_agent_configs_enabled", "is_enabled"),
    )


# ==================== Exchange Models ====================

class Exchange(Base):
    """Exchange definition model."""
    
    __tablename__ = "exchanges"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Identification
    code = Column(String(50), unique=True, nullable=False, index=True)  # e.g., "binance", "coinbase"
    name = Column(String(200), nullable=False)
    exchange_type = Column(Enum(ExchangeType), nullable=False)
    
    # Configuration
    base_url = Column(String(500))
    ws_url = Column(String(500))
    api_version = Column(String(20))
    
    # Features
    supported_features = Column(JSONB, default=list)  # ["spot", "futures", "margin"]
    supported_assets = Column(ARRAY(String), default=list)
    
    # Rate limits
    rate_limits = Column(JSONB, default=dict)  # {"requests_per_second": 10, "orders_per_day": 100000}
    
    # Fees
    fee_structure = Column(JSONB, default=dict)  # {"maker": 0.001, "taker": 0.002}
    
    # Status
    is_enabled = Column(Boolean, default=True)
    is_available = Column(Boolean, default=True)  # Real-time availability
    last_health_check = Column(DateTime)
    
    # Metadata
    metadata = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    credentials = relationship("ExchangeCredential", back_populates="exchange", cascade="all, delete-orphan")


class ExchangeCredential(Base):
    """Exchange API credentials (encrypted)."""
    
    __tablename__ = "exchange_credentials"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    exchange_id = Column(UUID(as_uuid=True), ForeignKey("exchanges.id", ondelete="CASCADE"), nullable=False)
    
    # Identification
    name = Column(String(200), nullable=False)
    description = Column(Text)
    
    # Credentials (all encrypted)
    api_key_encrypted = Column(Text, nullable=False)
    api_secret_encrypted = Column(Text, nullable=False)
    passphrase_encrypted = Column(Text)  # For exchanges that require it
    additional_encrypted = Column(JSONB)  # Any other encrypted fields
    
    # Permissions
    permissions = Column(JSONB, default=list)  # ["read", "trade", "withdraw"]
    ip_whitelist = Column(ARRAY(INET), default=list)
    
    # Status
    status = Column(Enum(CredentialStatus), default=CredentialStatus.ACTIVE)
    is_primary = Column(Boolean, default=False)
    
    # Validation
    last_validated_at = Column(DateTime)
    validation_error = Column(Text)
    
    # Usage tracking
    last_used_at = Column(DateTime)
    usage_count = Column(BigInteger, default=0)
    
    # Rotation
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime)
    rotated_from_id = Column(UUID(as_uuid=True))
    
    # Ownership
    created_by = Column(UUID(as_uuid=True), nullable=False)
    
    # Relationships
    exchange = relationship("Exchange", back_populates="credentials")
    
    __table_args__ = (
        Index("idx_exchange_creds_exchange", "exchange_id"),
        Index("idx_exchange_creds_status", "status"),
    )


# ==================== Audit Models ====================

class AuditLog(Base):
    """Audit log for all administrative actions."""
    
    __tablename__ = "audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Event identification
    event_type = Column(Enum(AuditEventType), nullable=False, index=True)
    severity = Column(Enum(AuditSeverity), default=AuditSeverity.INFO)
    
    # Actor
    user_id = Column(UUID(as_uuid=True), index=True)
    user_email = Column(String(255))
    user_role = Column(String(100))
    
    # Context
    ip_address = Column(INET)
    user_agent = Column(Text)
    session_id = Column(UUID(as_uuid=True))
    
    # Target
    resource_type = Column(String(100), index=True)  # e.g., "user", "config", "exchange"
    resource_id = Column(String(255), index=True)
    resource_name = Column(String(255))
    
    # Action details
    action = Column(String(100), nullable=False)
    description = Column(Text)
    
    # Data changes
    old_value = Column(JSONB)
    new_value = Column(JSONB)
    changes = Column(JSONB)  # Diff between old and new
    
    # Request details
    request_method = Column(String(10))
    request_path = Column(String(500))
    request_params = Column(JSONB)
    response_status = Column(Integer)
    
    # Error tracking
    error_message = Column(Text)
    error_stack = Column(Text)
    
    # Metadata
    metadata = Column(JSONB, default=dict)
    tags = Column(ARRAY(String), default=list)
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    __table_args__ = (
        Index("idx_audit_user_time", "user_id", "created_at"),
        Index("idx_audit_resource", "resource_type", "resource_id"),
        Index("idx_audit_event_time", "event_type", "created_at"),
    )


# ==================== Maintenance Models ====================

class MaintenanceWindow(Base):
    """Scheduled maintenance window."""
    
    __tablename__ = "maintenance_windows"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Details
    title = Column(String(200), nullable=False)
    description = Column(Text)
    maintenance_type = Column(Enum(MaintenanceType), nullable=False)
    
    # Timing
    scheduled_start = Column(DateTime, nullable=False)
    scheduled_end = Column(DateTime, nullable=False)
    actual_start = Column(DateTime)
    actual_end = Column(DateTime)
    
    # Status
    is_active = Column(Boolean, default=False)
    is_completed = Column(Boolean, default=False)
    is_cancelled = Column(Boolean, default=False)
    
    # Scope
    affected_services = Column(ARRAY(String), default=list)
    allowed_ips = Column(ARRAY(INET), default=list)
    
    # Notifications
    notification_sent = Column(Boolean, default=False)
    notification_channels = Column(ARRAY(String), default=list)
    
    # Metadata
    created_by = Column(UUID(as_uuid=True), nullable=False)
    notes = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ServiceHealth(Base):
    """Service health status tracking."""
    
    __tablename__ = "service_health"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    
    # Service identification
    service_name = Column(String(100), unique=True, nullable=False, index=True)
    service_version = Column(String(50))
    service_url = Column(String(500))
    
    # Health status
    is_healthy = Column(Boolean, default=True)
    status_message = Column(String(500))
    
    # Metrics
    response_time_ms = Column(Integer)
    error_rate = Column(Float, default=0.0)
    request_count = Column(BigInteger, default=0)
    
    # Dependencies
    dependencies = Column(JSONB, default=list)  # Other services this depends on
    
    # Last check
    last_check_at = Column(DateTime)
    last_healthy_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Re-export UserRole assignment as UserRole for clarity
UserRole = UserRoleAssignment
