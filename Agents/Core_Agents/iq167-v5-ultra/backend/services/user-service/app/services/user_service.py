"""
=============================================================================
IQ-167 V5.0 ULTRA - User Service
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Business logic for user management
=============================================================================
"""

import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.redis import CacheManager, cache
from app.models.user import User, UserActivity
from app.schemas.user import (
    FundMembershipResponse,
    UserActivityCreate,
    UserActivityFilter,
    UserActivityListResponse,
    UserActivityResponse,
    UserAdminUpdate,
    UserCreate,
    UserDetailResponse,
    UserFilter,
    UserListResponse,
    UserResponse,
    UserUpdate,
)
from app.services.repository import (
    FundMembershipRepository,
    UserActivityRepository,
    UserRepository,
)

logger = structlog.get_logger()


class UserServiceError(Exception):
    """Base exception for user service errors."""

    def __init__(self, message: str, code: str = "user_error"):
        self.message = message
        self.code = code
        super().__init__(message)


class UserNotFoundError(UserServiceError):
    """User not found error."""

    def __init__(self, user_id: UUID | str):
        super().__init__(f"User not found: {user_id}", "user_not_found")


class EmailExistsError(UserServiceError):
    """Email already exists error."""

    def __init__(self, email: str):
        super().__init__(f"Email already exists: {email}", "email_exists")


class InvalidOperationError(UserServiceError):
    """Invalid operation error."""

    def __init__(self, message: str):
        super().__init__(message, "invalid_operation")


class UserService:
    """Service for user management operations."""

    CACHE_PREFIX = "user"
    CACHE_TTL = 300  # 5 minutes

    def __init__(
        self,
        session: AsyncSession,
        cache_manager: CacheManager | None = None,
    ):
        self.session = session
        self.repo = UserRepository(session)
        self.activity_repo = UserActivityRepository(session)
        self.membership_repo = FundMembershipRepository(session)
        self.cache = cache_manager or cache

    # ==========================================================================
    # CACHE HELPERS
    # ==========================================================================

    def _cache_key(self, user_id: UUID | str) -> str:
        """Generate cache key for user."""
        return f"{self.CACHE_PREFIX}:{user_id}"

    async def _get_cached_user(self, user_id: UUID) -> dict | None:
        """Get user from cache."""
        return await self.cache.get(str(user_id), prefix=self.CACHE_PREFIX)

    async def _cache_user(self, user: User) -> None:
        """Cache user data."""
        data = {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "avatar_url": user.avatar_url,
            "bio": user.bio,
            "timezone": user.timezone,
            "locale": user.locale,
            "role": user.role,
            "status": user.status,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat(),
        }
        await self.cache.set(str(user.id), data, prefix=self.CACHE_PREFIX, ttl=self.CACHE_TTL)

    async def _invalidate_cache(self, user_id: UUID) -> None:
        """Invalidate user cache."""
        await self.cache.delete(str(user_id), prefix=self.CACHE_PREFIX)

    # ==========================================================================
    # USER CRUD OPERATIONS
    # ==========================================================================

    async def create_user(
        self,
        data: UserCreate,
        created_by: UUID | None = None,
    ) -> UserResponse:
        """
        Create a new user.
        
        Args:
            data: User creation data
            created_by: ID of user creating this user (admin)
            
        Returns:
            Created user response
            
        Raises:
            EmailExistsError: If email already exists
        """
        # Check if email exists
        if await self.repo.email_exists(data.email):
            raise EmailExistsError(data.email)

        # Create user model
        user = User(
            email=data.email.lower(),
            password_hash=data.password,  # Should already be hashed by auth service
            first_name=data.first_name,
            last_name=data.last_name,
            phone=data.phone,
            role=data.role.value,
            status=data.status.value,
        )

        # Save user
        user = await self.repo.create(user)
        await self._cache_user(user)

        logger.info(
            "User created",
            user_id=str(user.id),
            email=user.email,
            role=user.role,
            created_by=str(created_by) if created_by else None,
        )

        return UserResponse.model_validate(user)

    async def get_user(
        self,
        user_id: UUID,
        include_details: bool = False,
    ) -> UserResponse | UserDetailResponse:
        """
        Get user by ID.
        
        Args:
            user_id: User UUID
            include_details: Include detailed fields
            
        Returns:
            User response
            
        Raises:
            UserNotFoundError: If user not found
        """
        # Try cache first (for basic response only)
        if not include_details:
            cached = await self._get_cached_user(user_id)
            if cached:
                return UserResponse(**cached)

        # Get from database
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        # Cache for future requests
        await self._cache_user(user)

        if include_details:
            return UserDetailResponse.model_validate(user)
        return UserResponse.model_validate(user)

    async def get_user_by_email(self, email: str) -> UserResponse:
        """
        Get user by email.
        
        Args:
            email: User email
            
        Returns:
            User response
            
        Raises:
            UserNotFoundError: If user not found
        """
        user = await self.repo.get_by_email(email)
        if not user:
            raise UserNotFoundError(email)
        return UserResponse.model_validate(user)

    async def list_users(
        self,
        filters: UserFilter,
    ) -> UserListResponse:
        """
        List users with filtering and pagination.
        
        Args:
            filters: Filter and pagination parameters
            
        Returns:
            Paginated user list
        """
        users, total = await self.repo.list(filters)

        return UserListResponse(
            users=[UserResponse.model_validate(u) for u in users],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )

    async def update_user(
        self,
        user_id: UUID,
        data: UserUpdate,
        updated_by: UUID | None = None,
    ) -> UserResponse:
        """
        Update user profile.
        
        Args:
            user_id: User ID
            data: Update data
            updated_by: ID of user making the update
            
        Returns:
            Updated user response
            
        Raises:
            UserNotFoundError: If user not found
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        # Update fields
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(user, field, value)

        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User updated",
            user_id=str(user_id),
            fields=list(update_data.keys()),
            updated_by=str(updated_by) if updated_by else None,
        )

        return UserResponse.model_validate(user)

    async def admin_update_user(
        self,
        user_id: UUID,
        data: UserAdminUpdate,
        admin_id: UUID,
    ) -> UserResponse:
        """
        Admin update user (can change role, status, etc.).
        
        Args:
            user_id: User ID
            data: Admin update data
            admin_id: Admin user ID
            
        Returns:
            Updated user response
            
        Raises:
            UserNotFoundError: If user not found
            EmailExistsError: If new email already exists
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        # Check email uniqueness if changing email
        if data.email and data.email.lower() != user.email:
            if await self.repo.email_exists(data.email, exclude_id=user_id):
                raise EmailExistsError(data.email)

        # Update fields
        update_data = data.model_dump(exclude_unset=True)
        if "email" in update_data:
            update_data["email"] = update_data["email"].lower()
        if "role" in update_data:
            update_data["role"] = update_data["role"].value
        if "status" in update_data:
            update_data["status"] = update_data["status"].value

        for field, value in update_data.items():
            setattr(user, field, value)

        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User admin updated",
            user_id=str(user_id),
            fields=list(update_data.keys()),
            admin_id=str(admin_id),
        )

        return UserResponse.model_validate(user)

    async def delete_user(
        self,
        user_id: UUID,
        deleted_by: UUID,
        hard_delete: bool = False,
    ) -> bool:
        """
        Delete user (soft delete by default).
        
        Args:
            user_id: User ID
            deleted_by: ID of user performing deletion
            hard_delete: If True, permanently delete
            
        Returns:
            True if deleted
            
        Raises:
            UserNotFoundError: If user not found
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        if hard_delete:
            result = await self.repo.hard_delete(user_id)
        else:
            result = await self.repo.soft_delete(user_id)

        await self._invalidate_cache(user_id)

        logger.info(
            "User deleted",
            user_id=str(user_id),
            hard_delete=hard_delete,
            deleted_by=str(deleted_by),
        )

        return result

    # ==========================================================================
    # STATUS OPERATIONS
    # ==========================================================================

    async def activate_user(
        self,
        user_id: UUID,
        admin_id: UUID,
    ) -> UserResponse:
        """
        Activate user account.
        
        Args:
            user_id: User ID
            admin_id: Admin user ID
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        user.status = "active"
        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User activated",
            user_id=str(user_id),
            admin_id=str(admin_id),
        )

        return UserResponse.model_validate(user)

    async def suspend_user(
        self,
        user_id: UUID,
        admin_id: UUID,
        reason: str | None = None,
    ) -> UserResponse:
        """
        Suspend user account.
        
        Args:
            user_id: User ID
            admin_id: Admin user ID
            reason: Suspension reason
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        user.status = "suspended"
        if reason:
            user.metadata = user.metadata or {}
            user.metadata["suspension_reason"] = reason
            user.metadata["suspended_at"] = datetime.now(timezone.utc).isoformat()
            user.metadata["suspended_by"] = str(admin_id)

        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User suspended",
            user_id=str(user_id),
            admin_id=str(admin_id),
            reason=reason,
        )

        return UserResponse.model_validate(user)

    async def deactivate_user(
        self,
        user_id: UUID,
        admin_id: UUID,
    ) -> UserResponse:
        """
        Deactivate user account.
        
        Args:
            user_id: User ID
            admin_id: Admin user ID
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        user.status = "deactivated"
        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User deactivated",
            user_id=str(user_id),
            admin_id=str(admin_id),
        )

        return UserResponse.model_validate(user)

    # ==========================================================================
    # ROLE OPERATIONS
    # ==========================================================================

    async def change_role(
        self,
        user_id: UUID,
        new_role: str,
        admin_id: UUID,
        reason: str | None = None,
    ) -> UserResponse:
        """
        Change user role.
        
        Args:
            user_id: User ID
            new_role: New role
            admin_id: Admin user ID
            reason: Role change reason
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        old_role = user.role
        user.role = new_role

        # Track role change in metadata
        user.metadata = user.metadata or {}
        role_history = user.metadata.get("role_history", [])
        role_history.append({
            "from": old_role,
            "to": new_role,
            "changed_by": str(admin_id),
            "changed_at": datetime.now(timezone.utc).isoformat(),
            "reason": reason,
        })
        user.metadata["role_history"] = role_history

        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        logger.info(
            "User role changed",
            user_id=str(user_id),
            old_role=old_role,
            new_role=new_role,
            admin_id=str(admin_id),
        )

        return UserResponse.model_validate(user)

    # ==========================================================================
    # PREFERENCES OPERATIONS
    # ==========================================================================

    async def update_preferences(
        self,
        user_id: UUID,
        preferences: dict[str, Any],
    ) -> UserResponse:
        """
        Update user preferences.
        
        Args:
            user_id: User ID
            preferences: New preferences (merged with existing)
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        # Merge preferences
        user.preferences = {**(user.preferences or {}), **preferences}
        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        return UserResponse.model_validate(user)

    async def update_notification_settings(
        self,
        user_id: UUID,
        settings: dict[str, Any],
    ) -> UserResponse:
        """
        Update notification settings.
        
        Args:
            user_id: User ID
            settings: New notification settings
            
        Returns:
            Updated user response
        """
        user = await self.repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(user_id)

        # Merge notification settings
        user.notification_settings = {**(user.notification_settings or {}), **settings}
        user = await self.repo.update(user)
        await self._invalidate_cache(user_id)

        return UserResponse.model_validate(user)

    # ==========================================================================
    # ACTIVITY TRACKING
    # ==========================================================================

    async def log_activity(
        self,
        user_id: UUID,
        event_type: str,
        event_category: str | None = None,
        resource_type: str | None = None,
        resource_id: UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """
        Log user activity.
        
        Args:
            user_id: User ID
            event_type: Type of event
            event_category: Event category
            resource_type: Type of resource
            resource_id: Resource ID
            ip_address: Client IP
            user_agent: User agent string
            metadata: Additional metadata
        """
        activity = UserActivity(
            user_id=user_id,
            event_type=event_type,
            event_category=event_category,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=metadata,
        )
        await self.activity_repo.create(activity)

    async def get_user_activity(
        self,
        user_id: UUID,
        filters: UserActivityFilter,
    ) -> UserActivityListResponse:
        """
        Get user activity log.
        
        Args:
            user_id: User ID
            filters: Filter parameters
            
        Returns:
            Paginated activity list
        """
        activities, total = await self.activity_repo.list_by_user(
            user_id=user_id,
            limit=filters.page_size,
            offset=filters.offset,
            event_type=filters.event_type,
            from_date=filters.from_date,
            to_date=filters.to_date,
        )

        return UserActivityListResponse(
            activities=[UserActivityResponse.model_validate(a) for a in activities],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )

    # ==========================================================================
    # FUND MEMBERSHIP
    # ==========================================================================

    async def get_user_funds(self, user_id: UUID) -> list[FundMembershipResponse]:
        """
        Get funds user belongs to.
        
        Args:
            user_id: User ID
            
        Returns:
            List of fund memberships
        """
        memberships = await self.membership_repo.list_by_user(user_id)
        return [FundMembershipResponse.model_validate(m) for m in memberships]

    # ==========================================================================
    # STATISTICS
    # ==========================================================================

    async def get_user_stats(self) -> dict[str, Any]:
        """
        Get user statistics.
        
        Returns:
            Dictionary with user statistics
        """
        total_active = await self.repo.count_by_status("active")
        total_pending = await self.repo.count_by_status("pending")
        total_suspended = await self.repo.count_by_status("suspended")

        # Count by role
        role_counts = {}
        for role in ["owner", "admin", "portfolio_manager", "trader", "analyst", "investor", "readonly"]:
            role_counts[role] = await self.repo.count_by_role(role)

        return {
            "total_active": total_active,
            "total_pending": total_pending,
            "total_suspended": total_suspended,
            "by_role": role_counts,
        }
