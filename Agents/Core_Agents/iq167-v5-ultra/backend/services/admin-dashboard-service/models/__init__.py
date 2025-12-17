"""
IQ-167 V5.0 ULTRA - Admin Dashboard Service Database Models

Comprehensive models for admin users, audit logs, system configuration,
service health, API keys, and administrative functions.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text,
    ForeignKey, Index, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY, INET
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.sql import func

from database import Base


# =============================================================================
# Admin User Model
# =============================================================================

class AdminUser(Base):
    """
    Administrative user accounts.
    
    Separate from regular users with elevated privileges.
    """
    __tablename__ = "admin_users"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Credentials
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    
    # Profile
    first_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Role and permissions
    role: Mapped[str] = mapped_column(String(50), default="viewer", index=True)
    permissions: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Security
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_failed_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Activity tracking
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Password management
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    password_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Metadata
    metadata: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    sessions = relationship("AdminSession", back_populates="user", cascade="all, delete-orphan")
    api_keys = relationship("ApiKey", back_populates="created_by_user", cascade="all, delete-orphan")


# =============================================================================
# Admin Session Model
# =============================================================================

class AdminSession(Base):
    """Active admin sessions."""
    __tablename__ = "admin_sessions"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User reference
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("admin_users.id"), nullable=False, index=True)
    
    # Session details
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    refresh_token_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Client info
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    device_info: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Timing
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    user = relationship("AdminUser", back_populates="sessions")


# =============================================================================
# Audit Log Model
# =============================================================================

class AuditLog(Base):
    """
    Comprehensive audit trail for all administrative actions.
    """
    __tablename__ = "audit_logs"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Event identification
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="info", index=True)
    
    # Actor
    actor_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    actor_type: Mapped[str] = mapped_column(String(50), default="user")
    actor_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    
    # Target
    target_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    target_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    
    # Action details
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Change tracking
    old_values: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Context
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    
    # Result
    status: Mapped[str] = mapped_column(String(20), default="success")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Additional data
    metadata: Mapped[Dict] = mapped_column(JSONB, default=dict)
    tags: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Timestamp
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    
    # Indexes
    __table_args__ = (
        Index("ix_audit_actor_time", "actor_id", "created_at"),
        Index("ix_audit_target_time", "target_type", "target_id", "created_at"),
        Index("ix_audit_event_time", "event_type", "created_at"),
    )


# =============================================================================
# System Configuration Model
# =============================================================================

class SystemConfig(Base):
    """
    System-wide configuration settings.
    """
    __tablename__ = "system_configs"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Configuration key
    key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    
    # Value
    value: Mapped[str] = mapped_column(Text, nullable=False)
    value_type: Mapped[str] = mapped_column(String(50), default="string")  # string, int, float, bool, json
    
    # Metadata
    category: Mapped[str] = mapped_column(String(100), default="general", index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Validation
    validation_schema: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    allowed_values: Mapped[Optional[List]] = mapped_column(JSONB, nullable=True)
    
    # Access control
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    is_editable: Mapped[bool] = mapped_column(Boolean, default=True)
    required_permission: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Versioning
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Audit
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Service Health Model
# =============================================================================

class ServiceHealth(Base):
    """
    Service health status records.
    """
    __tablename__ = "service_health"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Service identification
    service_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    service_name: Mapped[str] = mapped_column(String(200), nullable=False)
    
    # Health status
    status: Mapped[str] = mapped_column(String(20), default="unknown", index=True)  # healthy, degraded, unhealthy, unknown
    
    # Health check details
    last_check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    response_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Metrics
    cpu_usage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    memory_usage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    disk_usage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    active_connections: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    request_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Version info
    version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Endpoint info
    endpoint: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    port: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Additional health data
    health_details: Mapped[Optional[Dict]] = mapped_column(JSONB, nullable=True)
    
    # Error tracking
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_count_24h: Mapped[int] = mapped_column(Integer, default=0)
    
    # Uptime tracking
    uptime_percent_24h: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    uptime_percent_7d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    uptime_percent_30d: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Unique constraint
    __table_args__ = (
        UniqueConstraint("service_id", name="uq_service_health_service"),
    )


# =============================================================================
# Service Health History Model
# =============================================================================

class ServiceHealthHistory(Base):
    """
    Historical service health records.
    """
    __tablename__ = "service_health_history"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Service reference
    service_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    
    # Health status at time of record
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    response_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Metrics snapshot
    cpu_usage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    memory_usage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Error info
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Timestamp
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    
    # Indexes
    __table_args__ = (
        Index("ix_health_history_service_time", "service_id", "recorded_at"),
    )


# =============================================================================
# API Key Model
# =============================================================================

class ApiKey(Base):
    """
    API keys for programmatic access.
    """
    __tablename__ = "api_keys"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Key identification
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Key value (hashed)
    key_prefix: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # First 8 chars for identification
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    
    # Owner
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("admin_users.id"), nullable=False)
    
    # Permissions
    permissions: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    scopes: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Restrictions
    allowed_ips: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    allowed_origins: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    
    # Rate limiting
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60)
    rate_limit_per_hour: Mapped[int] = mapped_column(Integer, default=1000)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Expiration
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Usage tracking
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    created_by_user = relationship("AdminUser", back_populates="api_keys")


# =============================================================================
# System Alert Model
# =============================================================================

class SystemAlert(Base):
    """
    System alerts and notifications.
    """
    __tablename__ = "system_alerts"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Alert details
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Classification
    severity: Mapped[str] = mapped_column(String(20), default="info", index=True)
    category: Mapped[str] = mapped_column(String(50), default="system", index=True)
    
    # Source
    source_service: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source_component: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)  # active, acknowledged, resolved
    
    # Assignment
    assigned_to: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Resolution
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Additional data
    metadata: Mapped[Dict] = mapped_column(JSONB, default=dict)
    tags: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Related
    related_alert_ids: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Scheduled Task Model
# =============================================================================

class ScheduledTask(Base):
    """
    Scheduled administrative tasks.
    """
    __tablename__ = "scheduled_tasks"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Task identification
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Task type
    task_type: Mapped[str] = mapped_column(String(50), nullable=False)  # backup, report, cleanup, sync
    
    # Schedule (cron expression)
    schedule: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    
    # Task configuration
    config: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Status
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    
    # Execution tracking
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    last_run_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_run_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Statistics
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    successful_runs: Mapped[int] = mapped_column(Integer, default=0)
    failed_runs: Mapped[int] = mapped_column(Integer, default=0)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Report Model
# =============================================================================

class Report(Base):
    """
    Generated reports.
    """
    __tablename__ = "reports"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Report identification
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    template: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Report parameters
    parameters: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Output
    format: Mapped[str] = mapped_column(String(20), default="pdf")
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending, generating, completed, failed
    
    # Generation
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Requestor
    requested_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# =============================================================================
# Feature Flag Model
# =============================================================================

class FeatureFlag(Base):
    """
    Feature flags for controlling functionality.
    """
    __tablename__ = "feature_flags"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Flag identification
    key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Status
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Targeting
    enabled_for_users: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    enabled_for_roles: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)
    rollout_percentage: Mapped[int] = mapped_column(Integer, default=100)
    
    # Configuration
    config: Mapped[Dict] = mapped_column(JSONB, default=dict)
    
    # Audit
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# =============================================================================
# Backup Record Model
# =============================================================================

class BackupRecord(Base):
    """
    System backup records.
    """
    __tablename__ = "backup_records"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # Backup identification
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    backup_type: Mapped[str] = mapped_column(String(50), nullable=False)  # full, incremental, differential
    
    # Scope
    databases: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    services: Mapped[List[str]] = mapped_column(ARRAY(String), default=list)
    
    # Storage
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    
    # Status
    status: Mapped[str] = mapped_column(String(20), default="completed", index=True)
    
    # Timing
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    
    # Retention
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Audit
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# =============================================================================
# Dashboard Layout Model
# =============================================================================

class DashboardLayout(Base):
    """
    User dashboard layouts and preferences.
    """
    __tablename__ = "dashboard_layouts"
    
    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # User reference
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("admin_users.id"), nullable=False, index=True)
    
    # Layout name
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Widget configuration
    widgets: Mapped[List[Dict]] = mapped_column(JSONB, default=list)
    
    # Layout settings
    columns: Mapped[int] = mapped_column(Integer, default=3)
    theme: Mapped[str] = mapped_column(String(50), default="light")
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Unique constraint
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_dashboard_user_name"),
    )
