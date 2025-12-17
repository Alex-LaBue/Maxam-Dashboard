"""
=============================================================================
IQ-167 V5.0 ULTRA - User Models
=============================================================================
© 2024-2025 Maxam Capital Management LLC
SQLAlchemy models for user management
=============================================================================
"""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


# =============================================================================
# ENUMS
# =============================================================================


class UserRole(str, Enum):
    """User roles in the system."""

    OWNER = "owner"
    ADMIN = "admin"
    PORTFOLIO_MANAGER = "portfolio_manager"
    TRADER = "trader"
    ANALYST = "analyst"
    RISK_OFFICER = "risk_officer"
    SECURITY_ADMIN = "security_admin"
    SYSTEM_ADMIN = "system_admin"
    INVESTOR = "investor"
    READONLY = "readonly"


class UserStatus(str, Enum):
    """User account status."""

    PENDING = "pending"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


# =============================================================================
# USER MODEL
# =============================================================================


class User(Base):
    """
    User model representing platform users.
    
    Maps to users.users table in PostgreSQL.
    """

    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_email_active", "email", postgresql_where="deleted_at IS NULL"),
        Index("ix_users_role", "role"),
        Index("ix_users_status", "status"),
        Index("ix_users_created_at", "created_at"),
        {"schema": "users"},
    )

    # Primary key
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # Core fields
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # Profile fields
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    bio: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str | None] = mapped_column(String(50), default="UTC")
    locale: Mapped[str | None] = mapped_column(String(10), default="en-US")

    # Role and status
    role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default=UserRole.READONLY.value,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=UserStatus.PENDING.value,
    )

    # Email verification
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # MFA
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Security
    failed_login_attempts: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_ip: Mapped[str | None] = mapped_column(String(45))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Preferences and metadata
    preferences: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=dict)
    metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=dict)
    notification_settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=dict)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    fund_memberships: Mapped[list["FundMembership"]] = relationship(
        "FundMembership",
        back_populates="user",
        lazy="selectin",
    )

    # ==========================================================================
    # PROPERTIES
    # ==========================================================================

    @property
    def full_name(self) -> str:
        """Get user's full name."""
        parts = [self.first_name, self.last_name]
        name = " ".join(p for p in parts if p)
        return name or self.email

    @property
    def display_name(self) -> str:
        """Get display name (first name or email)."""
        return self.first_name or self.email.split("@")[0]

    @property
    def is_active(self) -> bool:
        """Check if user is active."""
        return self.status == UserStatus.ACTIVE.value and self.deleted_at is None

    @property
    def is_locked(self) -> bool:
        """Check if user account is locked."""
        if self.locked_until is None:
            return False
        return datetime.now(self.locked_until.tzinfo) < self.locked_until

    @property
    def can_login(self) -> bool:
        """Check if user can log in."""
        return self.is_active and not self.is_locked

    @property
    def is_admin(self) -> bool:
        """Check if user has admin privileges."""
        return self.role in (
            UserRole.OWNER.value,
            UserRole.ADMIN.value,
            UserRole.SYSTEM_ADMIN.value,
        )

    def has_role(self, *roles: str) -> bool:
        """Check if user has one of the specified roles."""
        return self.role in roles

    # ==========================================================================
    # METHODS
    # ==========================================================================

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


# =============================================================================
# FUND MEMBERSHIP MODEL
# =============================================================================


class FundMembership(Base):
    """
    Fund membership model linking users to funds with roles.
    
    Maps to users.fund_memberships table in PostgreSQL.
    """

    __tablename__ = "fund_memberships"
    __table_args__ = (
        Index("ix_fund_memberships_user_id", "user_id"),
        Index("ix_fund_memberships_fund_id", "fund_id"),
        {"schema": "users"},
    )

    # Primary key
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # Foreign keys
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    fund_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=False,
    )

    # Role within the fund
    role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="member",
    )

    # Permissions
    permissions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=dict)

    # Active status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Timestamps
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="fund_memberships")

    def __repr__(self) -> str:
        return f"<FundMembership user={self.user_id} fund={self.fund_id} role={self.role}>"


# =============================================================================
# USER PREFERENCE MODEL
# =============================================================================


class UserPreference(Base):
    """
    User preferences for various features.
    
    Maps to users.user_preferences table in PostgreSQL.
    """

    __tablename__ = "user_preferences"
    __table_args__ = (
        Index("ix_user_preferences_user_category", "user_id", "category"),
        {"schema": "users"},
    )

    # Primary key
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # Foreign key
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.users.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Preference category and key
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Value
    value: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    def __repr__(self) -> str:
        return f"<UserPreference {self.user_id} {self.category}.{self.key}>"


# =============================================================================
# USER ACTIVITY MODEL
# =============================================================================


class UserActivity(Base):
    """
    User activity tracking for analytics.
    
    Maps to audit.user_activity table in PostgreSQL (for analytics queries).
    """

    __tablename__ = "user_activity"
    __table_args__ = (
        Index("ix_user_activity_user_timestamp", "user_id", "timestamp"),
        Index("ix_user_activity_event_type", "event_type"),
        {"schema": "audit"},
    )

    # Primary key
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    # User
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    # Event details
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_category: Mapped[str | None] = mapped_column(String(50))
    resource_type: Mapped[str | None] = mapped_column(String(50))
    resource_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))

    # Request metadata
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(String(2))
    device_type: Mapped[str | None] = mapped_column(String(20))

    # Additional data
    metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    # Timestamp
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<UserActivity {self.user_id} {self.event_type}>"
