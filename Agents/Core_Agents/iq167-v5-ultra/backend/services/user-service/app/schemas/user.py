"""
=============================================================================
IQ-167 V5.0 ULTRA - User Schemas
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Pydantic schemas for request/response validation
=============================================================================
"""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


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


class SortOrder(str, Enum):
    """Sort order for listings."""

    ASC = "asc"
    DESC = "desc"


# =============================================================================
# BASE SCHEMAS
# =============================================================================


class BaseSchema(BaseModel):
    """Base schema with common configuration."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
    )


class TimestampMixin(BaseModel):
    """Mixin for timestamp fields."""

    created_at: datetime
    updated_at: datetime


# =============================================================================
# PAGINATION
# =============================================================================


class PaginationParams(BaseModel):
    """Pagination parameters."""

    page: int = Field(default=1, ge=1, description="Page number")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    sort_by: str = Field(default="created_at", description="Field to sort by")
    sort_order: SortOrder = Field(default=SortOrder.DESC, description="Sort order")

    @property
    def offset(self) -> int:
        """Calculate offset for database query."""
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel):
    """Base paginated response."""

    total: int = Field(description="Total number of items")
    page: int = Field(description="Current page number")
    page_size: int = Field(description="Items per page")
    total_pages: int = Field(description="Total number of pages")

    @classmethod
    def create(cls, total: int, page: int, page_size: int, **kwargs) -> "PaginatedResponse":
        """Create paginated response with calculated total pages."""
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        return cls(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            **kwargs,
        )


# =============================================================================
# USER SCHEMAS - REQUEST
# =============================================================================


class UserCreate(BaseSchema):
    """Schema for creating a new user (admin only)."""

    email: EmailStr = Field(description="User email address")
    password: str = Field(min_length=12, max_length=128, description="User password")
    first_name: str | None = Field(default=None, max_length=100, description="First name")
    last_name: str | None = Field(default=None, max_length=100, description="Last name")
    phone: str | None = Field(default=None, max_length=20, description="Phone number")
    role: UserRole = Field(default=UserRole.READONLY, description="User role")
    status: UserStatus = Field(default=UserStatus.PENDING, description="User status")

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password complexity."""
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in v):
            raise ValueError("Password must contain at least one special character")
        return v


class UserUpdate(BaseSchema):
    """Schema for updating user profile."""

    first_name: str | None = Field(default=None, max_length=100, description="First name")
    last_name: str | None = Field(default=None, max_length=100, description="Last name")
    phone: str | None = Field(default=None, max_length=20, description="Phone number")
    avatar_url: str | None = Field(default=None, max_length=500, description="Avatar URL")
    bio: str | None = Field(default=None, max_length=1000, description="Bio/About")
    timezone: str | None = Field(default=None, max_length=50, description="Timezone")
    locale: str | None = Field(default=None, max_length=10, description="Locale")


class UserAdminUpdate(UserUpdate):
    """Schema for admin updating user."""

    email: EmailStr | None = Field(default=None, description="User email")
    role: UserRole | None = Field(default=None, description="User role")
    status: UserStatus | None = Field(default=None, description="User status")
    email_verified: bool | None = Field(default=None, description="Email verified status")
    mfa_enabled: bool | None = Field(default=None, description="MFA enabled status")


class UserStatusUpdate(BaseSchema):
    """Schema for updating user status."""

    status: UserStatus = Field(description="New user status")
    reason: str | None = Field(default=None, max_length=500, description="Reason for status change")


class UserRoleUpdate(BaseSchema):
    """Schema for updating user role."""

    role: UserRole = Field(description="New user role")
    reason: str | None = Field(default=None, max_length=500, description="Reason for role change")


class UserPreferencesUpdate(BaseSchema):
    """Schema for updating user preferences."""

    preferences: dict[str, Any] = Field(description="User preferences")


class NotificationSettingsUpdate(BaseSchema):
    """Schema for updating notification settings."""

    email_notifications: bool | None = Field(default=None, description="Email notifications enabled")
    push_notifications: bool | None = Field(default=None, description="Push notifications enabled")
    trade_alerts: bool | None = Field(default=None, description="Trade alerts enabled")
    portfolio_updates: bool | None = Field(default=None, description="Portfolio updates enabled")
    risk_alerts: bool | None = Field(default=None, description="Risk alerts enabled")
    system_announcements: bool | None = Field(default=None, description="System announcements enabled")
    marketing_emails: bool | None = Field(default=None, description="Marketing emails enabled")


# =============================================================================
# USER SCHEMAS - RESPONSE
# =============================================================================


class UserResponse(BaseSchema, TimestampMixin):
    """User response schema."""

    id: UUID = Field(description="User ID")
    email: str = Field(description="User email")
    first_name: str | None = Field(description="First name")
    last_name: str | None = Field(description="Last name")
    phone: str | None = Field(description="Phone number")
    avatar_url: str | None = Field(description="Avatar URL")
    bio: str | None = Field(description="Bio/About")
    timezone: str | None = Field(description="Timezone")
    locale: str | None = Field(description="Locale")
    role: str = Field(description="User role")
    status: str = Field(description="User status")
    email_verified: bool = Field(description="Email verified status")
    mfa_enabled: bool = Field(description="MFA enabled status")
    last_login_at: datetime | None = Field(description="Last login timestamp")

    @property
    def full_name(self) -> str:
        """Get user's full name."""
        parts = [self.first_name, self.last_name]
        return " ".join(p for p in parts if p) or self.email


class UserDetailResponse(UserResponse):
    """Detailed user response with additional fields."""

    preferences: dict[str, Any] | None = Field(description="User preferences")
    notification_settings: dict[str, Any] | None = Field(description="Notification settings")
    metadata: dict[str, Any] | None = Field(description="User metadata")
    failed_login_attempts: int = Field(description="Failed login attempts")
    locked_until: datetime | None = Field(description="Account locked until")
    password_changed_at: datetime | None = Field(description="Password last changed")
    email_verified_at: datetime | None = Field(description="Email verified at")


class UserListResponse(PaginatedResponse):
    """Paginated list of users."""

    users: list[UserResponse] = Field(description="List of users")


class UserSummary(BaseSchema):
    """Minimal user summary for references."""

    id: UUID
    email: str
    first_name: str | None
    last_name: str | None
    avatar_url: str | None
    role: str

    @property
    def display_name(self) -> str:
        """Get display name."""
        if self.first_name:
            return f"{self.first_name} {self.last_name or ''}".strip()
        return self.email.split("@")[0]


# =============================================================================
# FILTER SCHEMAS
# =============================================================================


class UserFilter(PaginationParams):
    """Filter parameters for user listing."""

    search: str | None = Field(default=None, description="Search query (email, name)")
    role: UserRole | None = Field(default=None, description="Filter by role")
    status: UserStatus | None = Field(default=None, description="Filter by status")
    email_verified: bool | None = Field(default=None, description="Filter by email verified")
    mfa_enabled: bool | None = Field(default=None, description="Filter by MFA enabled")
    from_date: datetime | None = Field(default=None, description="Created after date")
    to_date: datetime | None = Field(default=None, description="Created before date")


# =============================================================================
# FUND MEMBERSHIP SCHEMAS
# =============================================================================


class FundMembershipCreate(BaseSchema):
    """Schema for creating fund membership."""

    fund_id: UUID = Field(description="Fund ID")
    role: str = Field(default="member", description="Role in fund")
    permissions: dict[str, Any] | None = Field(default=None, description="Fund permissions")


class FundMembershipUpdate(BaseSchema):
    """Schema for updating fund membership."""

    role: str | None = Field(default=None, description="Role in fund")
    permissions: dict[str, Any] | None = Field(default=None, description="Fund permissions")
    is_active: bool | None = Field(default=None, description="Active status")


class FundMembershipResponse(BaseSchema):
    """Fund membership response."""

    id: UUID
    user_id: UUID
    fund_id: UUID
    role: str
    permissions: dict[str, Any] | None
    is_active: bool
    joined_at: datetime
    left_at: datetime | None


# =============================================================================
# USER ACTIVITY SCHEMAS
# =============================================================================


class UserActivityCreate(BaseSchema):
    """Schema for logging user activity."""

    event_type: str = Field(description="Event type")
    event_category: str | None = Field(default=None, description="Event category")
    resource_type: str | None = Field(default=None, description="Resource type")
    resource_id: UUID | None = Field(default=None, description="Resource ID")
    metadata: dict[str, Any] | None = Field(default=None, description="Additional metadata")


class UserActivityResponse(BaseSchema):
    """User activity response."""

    id: UUID
    user_id: UUID
    event_type: str
    event_category: str | None
    resource_type: str | None
    resource_id: UUID | None
    ip_address: str | None
    device_type: str | None
    country: str | None
    timestamp: datetime


class UserActivityListResponse(PaginatedResponse):
    """Paginated list of user activities."""

    activities: list[UserActivityResponse]


class UserActivityFilter(PaginationParams):
    """Filter parameters for user activity listing."""

    event_type: str | None = Field(default=None, description="Filter by event type")
    event_category: str | None = Field(default=None, description="Filter by category")
    from_date: datetime | None = Field(default=None, description="After date")
    to_date: datetime | None = Field(default=None, description="Before date")


# =============================================================================
# HEALTH & STATUS SCHEMAS
# =============================================================================


class HealthResponse(BaseSchema):
    """Health check response."""

    status: str = Field(description="Service status")
    service: str = Field(description="Service name")
    version: str = Field(description="Service version")
    timestamp: datetime = Field(description="Current timestamp")


class ReadyResponse(BaseSchema):
    """Readiness check response."""

    status: str = Field(description="Ready status")
    checks: dict[str, dict[str, Any]] = Field(description="Health check results")


class ErrorResponse(BaseSchema):
    """Error response schema."""

    error: str = Field(description="Error message")
    code: str = Field(description="Error code")
    details: dict[str, Any] | None = Field(default=None, description="Error details")


class ValidationErrorResponse(BaseSchema):
    """Validation error response schema."""

    error: str = Field(description="Error message")
    code: str = Field(default="validation_error", description="Error code")
    errors: list[dict[str, Any]] = Field(description="Validation errors")
