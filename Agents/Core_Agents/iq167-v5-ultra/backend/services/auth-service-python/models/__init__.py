"""
IQ-167 V5.0 ULTRA - Authentication Service Database Models
"""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional, List

from sqlalchemy import (
    Column, String, Text, Boolean, Integer, Float,
    DateTime, ForeignKey, Enum, Index, JSON,
    UniqueConstraint, Table
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import relationship, backref

from database import Base


# ============================================================
# Enums
# ============================================================

class UserStatus(str, PyEnum):
    """User account status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING = "pending"
    LOCKED = "locked"
    DELETED = "deleted"


class TokenType(str, PyEnum):
    """Token types."""
    ACCESS = "access"
    REFRESH = "refresh"
    API_KEY = "api_key"
    PASSWORD_RESET = "password_reset"
    EMAIL_VERIFICATION = "email_verification"
    MFA_TEMP = "mfa_temp"


class MFAMethod(str, PyEnum):
    """MFA authentication methods."""
    TOTP = "totp"
    SMS = "sms"
    EMAIL = "email"
    BACKUP_CODE = "backup_code"
    HARDWARE_KEY = "hardware_key"


class OAuthGrantType(str, PyEnum):
    """OAuth2 grant types."""
    AUTHORIZATION_CODE = "authorization_code"
    REFRESH_TOKEN = "refresh_token"
    CLIENT_CREDENTIALS = "client_credentials"
    PASSWORD = "password"  # Deprecated but supported


class SecurityEventType(str, PyEnum):
    """Security event types for audit logging."""
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    PASSWORD_RESET_COMPLETE = "password_reset_complete"
    MFA_ENABLED = "mfa_enabled"
    MFA_DISABLED = "mfa_disabled"
    MFA_VERIFIED = "mfa_verified"
    MFA_FAILED = "mfa_failed"
    TOKEN_REFRESH = "token_refresh"
    TOKEN_REVOKED = "token_revoked"
    SESSION_CREATED = "session_created"
    SESSION_TERMINATED = "session_terminated"
    API_KEY_CREATED = "api_key_created"
    API_KEY_REVOKED = "api_key_revoked"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_UNLOCKED = "account_unlocked"
    PERMISSION_DENIED = "permission_denied"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    OAUTH_AUTHORIZE = "oauth_authorize"
    OAUTH_TOKEN_GRANT = "oauth_token_grant"


class PermissionAction(str, PyEnum):
    """Permission actions."""
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    EXECUTE = "execute"
    MANAGE = "manage"
    ALL = "*"


# ============================================================
# Association Tables
# ============================================================

user_roles = Table(
    "auth_user_roles",
    Base.metadata,
    Column("user_id", UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", UUID(as_uuid=True), ForeignKey("auth_roles.id", ondelete="CASCADE"), primary_key=True),
    Column("assigned_at", DateTime, default=datetime.utcnow),
    Column("assigned_by", UUID(as_uuid=True), nullable=True),
    Column("expires_at", DateTime, nullable=True),
)

role_permissions = Table(
    "auth_role_permissions",
    Base.metadata,
    Column("role_id", UUID(as_uuid=True), ForeignKey("auth_roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", UUID(as_uuid=True), ForeignKey("auth_permissions.id", ondelete="CASCADE"), primary_key=True),
)


# ============================================================
# Main Models
# ============================================================

class User(Base):
    """User account model."""
    __tablename__ = "auth_users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Core fields
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=True, index=True)
    password_hash = Column(String(255), nullable=False)
    
    # Profile
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    phone_number = Column(String(50), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    timezone = Column(String(50), default="UTC")
    locale = Column(String(10), default="en")
    
    # Status
    status = Column(Enum(UserStatus), default=UserStatus.PENDING, nullable=False, index=True)
    email_verified = Column(Boolean, default=False)
    phone_verified = Column(Boolean, default=False)
    
    # MFA
    mfa_enabled = Column(Boolean, default=False)
    mfa_method = Column(Enum(MFAMethod), nullable=True)
    mfa_secret = Column(String(255), nullable=True)  # Encrypted
    mfa_backup_codes = Column(ARRAY(String), nullable=True)  # Encrypted backup codes
    
    # Password management
    password_changed_at = Column(DateTime, nullable=True)
    password_expires_at = Column(DateTime, nullable=True)
    must_change_password = Column(Boolean, default=False)
    password_history = Column(ARRAY(String), default=[])  # Hashed previous passwords
    
    # Login tracking
    last_login_at = Column(DateTime, nullable=True)
    last_login_ip = Column(String(45), nullable=True)
    last_login_user_agent = Column(Text, nullable=True)
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    
    # Metadata
    metadata = Column(JSONB, default={})
    preferences = Column(JSONB, default={})
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    deleted_at = Column(DateTime, nullable=True)
    
    # Relationships
    roles = relationship("Role", secondary=user_roles, back_populates="users")
    api_keys = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    security_events = relationship("SecurityEvent", back_populates="user", cascade="all, delete-orphan")
    oauth_consents = relationship("OAuthConsent", back_populates="user", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index("ix_auth_users_email_status", "email", "status"),
        Index("ix_auth_users_created_at", "created_at"),
    )
    
    @property
    def full_name(self) -> str:
        """Get user's full name."""
        parts = [self.first_name, self.last_name]
        return " ".join(p for p in parts if p) or self.email
    
    @property
    def is_active(self) -> bool:
        """Check if user is active."""
        return self.status == UserStatus.ACTIVE and not self.deleted_at
    
    @property
    def is_locked(self) -> bool:
        """Check if user is locked."""
        if self.status == UserStatus.LOCKED:
            return True
        if self.locked_until and self.locked_until > datetime.utcnow():
            return True
        return False


class Role(Base):
    """Role model for RBAC."""
    __tablename__ = "auth_roles"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    
    # Hierarchy
    parent_role_id = Column(UUID(as_uuid=True), ForeignKey("auth_roles.id"), nullable=True)
    level = Column(Integer, default=0)  # Lower = more privileged
    
    # Flags
    is_system_role = Column(Boolean, default=False)
    is_default = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = relationship("User", secondary=user_roles, back_populates="roles")
    permissions = relationship("Permission", secondary=role_permissions, back_populates="roles")
    parent_role = relationship("Role", remote_side=[id], backref="child_roles")


class Permission(Base):
    """Permission model."""
    __tablename__ = "auth_permissions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(200), unique=True, nullable=False, index=True)
    display_name = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    
    # Permission structure: resource:action
    resource = Column(String(100), nullable=False, index=True)
    action = Column(Enum(PermissionAction), nullable=False)
    
    # Categorization
    category = Column(String(100), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    roles = relationship("Role", secondary=role_permissions, back_populates="permissions")
    
    __table_args__ = (
        UniqueConstraint("resource", "action", name="uq_permission_resource_action"),
        Index("ix_auth_permissions_resource_action", "resource", "action"),
    )


class ApiKey(Base):
    """API Key model."""
    __tablename__ = "auth_api_keys"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Key info
    name = Column(String(200), nullable=False)
    key_hash = Column(String(255), unique=True, nullable=False, index=True)
    key_prefix = Column(String(20), nullable=False)  # For identification
    
    # Permissions
    scopes = Column(ARRAY(String), default=[])
    permissions = Column(ARRAY(String), default=[])
    
    # Restrictions
    ip_whitelist = Column(ARRAY(String), nullable=True)
    rate_limit = Column(Integer, default=1000)  # Requests per period
    rate_limit_period = Column(Integer, default=3600)  # Period in seconds
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Usage tracking
    last_used_at = Column(DateTime, nullable=True)
    last_used_ip = Column(String(45), nullable=True)
    usage_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    revoked_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="api_keys")
    
    __table_args__ = (
        Index("ix_auth_api_keys_user_active", "user_id", "is_active"),
    )


class RefreshToken(Base):
    """Refresh token model for tracking issued tokens."""
    __tablename__ = "auth_refresh_tokens"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Token info
    token_hash = Column(String(255), unique=True, nullable=False, index=True)
    token_family = Column(String(100), nullable=True)  # For refresh token rotation detection
    
    # Device info
    device_id = Column(String(255), nullable=True)
    device_info = Column(JSONB, default={})
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    
    # Status
    is_active = Column(Boolean, default=True)
    is_revoked = Column(Boolean, default=False)
    
    # Usage
    usage_count = Column(Integer, default=0)
    last_used_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="refresh_tokens")
    
    __table_args__ = (
        Index("ix_auth_refresh_tokens_user_active", "user_id", "is_active"),
        Index("ix_auth_refresh_tokens_family", "token_family"),
    )


class UserSession(Base):
    """User session model."""
    __tablename__ = "auth_sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Session info
    session_token_hash = Column(String(255), unique=True, nullable=False, index=True)
    
    # Client info
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    device_info = Column(JSONB, default={})
    location = Column(JSONB, default={})  # Geo location if available
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Activity tracking
    last_activity_at = Column(DateTime, default=datetime.utcnow)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    terminated_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="sessions")
    
    __table_args__ = (
        Index("ix_auth_sessions_user_active", "user_id", "is_active"),
        Index("ix_auth_sessions_expires", "expires_at"),
    )


class SecurityEvent(Base):
    """Security event audit log."""
    __tablename__ = "auth_security_events"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, index=True)
    
    # Event info
    event_type = Column(Enum(SecurityEventType), nullable=False, index=True)
    description = Column(Text, nullable=True)
    
    # Context
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    session_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Details
    details = Column(JSONB, default={})
    
    # Risk assessment
    risk_score = Column(Float, default=0.0)
    is_suspicious = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", back_populates="security_events")
    
    __table_args__ = (
        Index("ix_auth_security_events_user_type", "user_id", "event_type"),
        Index("ix_auth_security_events_created", "created_at"),
    )


# ============================================================
# OAuth2 Models
# ============================================================

class OAuthClient(Base):
    """OAuth2 client application."""
    __tablename__ = "auth_oauth_clients"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Client credentials
    client_id = Column(String(100), unique=True, nullable=False, index=True)
    client_secret_hash = Column(String(255), nullable=True)  # Null for public clients
    
    # Client info
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    logo_url = Column(String(500), nullable=True)
    website_url = Column(String(500), nullable=True)
    
    # Client type
    is_confidential = Column(Boolean, default=True)
    is_trusted = Column(Boolean, default=False)  # Skip consent for trusted apps
    
    # OAuth configuration
    redirect_uris = Column(ARRAY(String), nullable=False)
    allowed_grant_types = Column(ARRAY(String), default=["authorization_code", "refresh_token"])
    allowed_response_types = Column(ARRAY(String), default=["code"])
    allowed_scopes = Column(ARRAY(String), default=["openid", "profile", "email"])
    default_scopes = Column(ARRAY(String), default=["openid"])
    
    # PKCE
    require_pkce = Column(Boolean, default=True)
    
    # Token configuration
    access_token_lifetime = Column(Integer, default=1800)  # 30 minutes
    refresh_token_lifetime = Column(Integer, default=604800)  # 7 days
    
    # Status
    is_active = Column(Boolean, default=True)
    
    # Ownership
    owner_id = Column(UUID(as_uuid=True), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    consents = relationship("OAuthConsent", back_populates="client", cascade="all, delete-orphan")
    authorization_codes = relationship("OAuthAuthorizationCode", back_populates="client", cascade="all, delete-orphan")


class OAuthConsent(Base):
    """User consent for OAuth client."""
    __tablename__ = "auth_oauth_consents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("auth_oauth_clients.id", ondelete="CASCADE"), nullable=False)
    
    # Consent details
    scopes = Column(ARRAY(String), nullable=False)
    
    # Timestamps
    granted_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="oauth_consents")
    client = relationship("OAuthClient", back_populates="consents")
    
    __table_args__ = (
        UniqueConstraint("user_id", "client_id", name="uq_oauth_consent_user_client"),
    )


class OAuthAuthorizationCode(Base):
    """OAuth2 authorization code (stored briefly)."""
    __tablename__ = "auth_oauth_codes"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code_hash = Column(String(255), unique=True, nullable=False, index=True)
    
    # References
    client_id = Column(UUID(as_uuid=True), ForeignKey("auth_oauth_clients.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False)
    
    # Code details
    redirect_uri = Column(String(500), nullable=False)
    scopes = Column(ARRAY(String), nullable=False)
    
    # PKCE
    code_challenge = Column(String(255), nullable=True)
    code_challenge_method = Column(String(10), nullable=True)  # plain or S256
    
    # State
    state = Column(String(255), nullable=True)
    nonce = Column(String(255), nullable=True)
    
    # Status
    is_used = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    
    # Relationships
    client = relationship("OAuthClient", back_populates="authorization_codes")


# ============================================================
# Password History
# ============================================================

class PasswordHistory(Base):
    """Password history for preventing reuse."""
    __tablename__ = "auth_password_history"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index("ix_auth_password_history_user_created", "user_id", "created_at"),
    )


# ============================================================
# Trusted Devices
# ============================================================

class TrustedDevice(Base):
    """Trusted device for MFA bypass."""
    __tablename__ = "auth_trusted_devices"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Device identification
    device_fingerprint = Column(String(255), nullable=False)
    device_name = Column(String(200), nullable=True)
    device_info = Column(JSONB, default={})
    
    # Trust details
    trust_token_hash = Column(String(255), unique=True, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    
    __table_args__ = (
        UniqueConstraint("user_id", "device_fingerprint", name="uq_trusted_device_user_device"),
        Index("ix_auth_trusted_devices_user_expires", "user_id", "expires_at"),
    )
