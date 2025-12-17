"""
=============================================================================
IQ-167 V5.0 ULTRA - User Repository
=============================================================================
© 2024-2025 Maxam Capital Management LLC
Database operations for user management
=============================================================================
"""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import FundMembership, User, UserActivity, UserPreference
from app.schemas.user import UserFilter


class UserRepository:
    """Repository for user database operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ==========================================================================
    # CREATE OPERATIONS
    # ==========================================================================

    async def create(self, user: User) -> User:
        """
        Create a new user.
        
        Args:
            user: User model instance
            
        Returns:
            Created user with ID
        """
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return user

    # ==========================================================================
    # READ OPERATIONS
    # ==========================================================================

    async def get_by_id(self, user_id: UUID) -> User | None:
        """
        Get user by ID.
        
        Args:
            user_id: User UUID
            
        Returns:
            User if found, None otherwise
        """
        result = await self.session.execute(
            select(User).where(
                and_(
                    User.id == user_id,
                    User.deleted_at.is_(None),
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """
        Get user by email.
        
        Args:
            email: User email address
            
        Returns:
            User if found, None otherwise
        """
        result = await self.session.execute(
            select(User).where(
                and_(
                    func.lower(User.email) == email.lower(),
                    User.deleted_at.is_(None),
                )
            )
        )
        return result.scalar_one_or_none()

    async def email_exists(self, email: str, exclude_id: UUID | None = None) -> bool:
        """
        Check if email already exists.
        
        Args:
            email: Email to check
            exclude_id: User ID to exclude from check
            
        Returns:
            True if email exists
        """
        conditions = [
            func.lower(User.email) == email.lower(),
            User.deleted_at.is_(None),
        ]
        if exclude_id:
            conditions.append(User.id != exclude_id)

        result = await self.session.execute(
            select(func.count()).select_from(User).where(and_(*conditions))
        )
        return result.scalar_one() > 0

    async def list(
        self,
        filters: UserFilter,
    ) -> tuple[list[User], int]:
        """
        List users with filtering and pagination.
        
        Args:
            filters: Filter parameters
            
        Returns:
            Tuple of (users, total_count)
        """
        # Base query
        query = select(User).where(User.deleted_at.is_(None))

        # Apply filters
        conditions = []

        if filters.search:
            search_term = f"%{filters.search}%"
            conditions.append(
                or_(
                    User.email.ilike(search_term),
                    User.first_name.ilike(search_term),
                    User.last_name.ilike(search_term),
                )
            )

        if filters.role:
            conditions.append(User.role == filters.role.value)

        if filters.status:
            conditions.append(User.status == filters.status.value)

        if filters.email_verified is not None:
            conditions.append(User.email_verified == filters.email_verified)

        if filters.mfa_enabled is not None:
            conditions.append(User.mfa_enabled == filters.mfa_enabled)

        if filters.from_date:
            conditions.append(User.created_at >= filters.from_date)

        if filters.to_date:
            conditions.append(User.created_at <= filters.to_date)

        if conditions:
            query = query.where(and_(*conditions))

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.session.execute(count_query)).scalar_one()

        # Apply sorting
        sort_column = getattr(User, filters.sort_by, User.created_at)
        if filters.sort_order.value == "desc":
            query = query.order_by(sort_column.desc())
        else:
            query = query.order_by(sort_column.asc())

        # Apply pagination
        query = query.offset(filters.offset).limit(filters.page_size)

        # Execute
        result = await self.session.execute(query)
        users = list(result.scalars().all())

        return users, total

    async def count_by_role(self, role: str) -> int:
        """
        Count users by role.
        
        Args:
            role: Role to count
            
        Returns:
            Number of users with role
        """
        result = await self.session.execute(
            select(func.count()).select_from(User).where(
                and_(
                    User.role == role,
                    User.deleted_at.is_(None),
                )
            )
        )
        return result.scalar_one()

    async def count_by_status(self, status: str) -> int:
        """
        Count users by status.
        
        Args:
            status: Status to count
            
        Returns:
            Number of users with status
        """
        result = await self.session.execute(
            select(func.count()).select_from(User).where(
                and_(
                    User.status == status,
                    User.deleted_at.is_(None),
                )
            )
        )
        return result.scalar_one()

    # ==========================================================================
    # UPDATE OPERATIONS
    # ==========================================================================

    async def update(self, user: User) -> User:
        """
        Update user.
        
        Args:
            user: User model with updated fields
            
        Returns:
            Updated user
        """
        await self.session.flush()
        await self.session.refresh(user)
        return user

    async def update_fields(
        self,
        user_id: UUID,
        **fields: Any,
    ) -> bool:
        """
        Update specific user fields.
        
        Args:
            user_id: User ID
            **fields: Fields to update
            
        Returns:
            True if updated
        """
        if not fields:
            return False

        result = await self.session.execute(
            update(User)
            .where(and_(User.id == user_id, User.deleted_at.is_(None)))
            .values(**fields, updated_at=datetime.now(timezone.utc))
        )
        return result.rowcount > 0

    async def update_status(
        self,
        user_id: UUID,
        status: str,
    ) -> bool:
        """
        Update user status.
        
        Args:
            user_id: User ID
            status: New status
            
        Returns:
            True if updated
        """
        return await self.update_fields(user_id, status=status)

    async def update_role(
        self,
        user_id: UUID,
        role: str,
    ) -> bool:
        """
        Update user role.
        
        Args:
            user_id: User ID
            role: New role
            
        Returns:
            True if updated
        """
        return await self.update_fields(user_id, role=role)

    async def update_last_login(
        self,
        user_id: UUID,
        ip_address: str,
    ) -> bool:
        """
        Update last login timestamp and IP.
        
        Args:
            user_id: User ID
            ip_address: Client IP address
            
        Returns:
            True if updated
        """
        return await self.update_fields(
            user_id,
            last_login_at=datetime.now(timezone.utc),
            last_login_ip=ip_address,
            failed_login_attempts=0,
        )

    async def increment_failed_attempts(self, user_id: UUID) -> int:
        """
        Increment failed login attempts.
        
        Args:
            user_id: User ID
            
        Returns:
            New attempt count
        """
        result = await self.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(failed_login_attempts=User.failed_login_attempts + 1)
            .returning(User.failed_login_attempts)
        )
        return result.scalar_one()

    async def lock_account(
        self,
        user_id: UUID,
        until: datetime,
    ) -> bool:
        """
        Lock user account.
        
        Args:
            user_id: User ID
            until: Lock until timestamp
            
        Returns:
            True if locked
        """
        return await self.update_fields(user_id, locked_until=until)

    async def unlock_account(self, user_id: UUID) -> bool:
        """
        Unlock user account.
        
        Args:
            user_id: User ID
            
        Returns:
            True if unlocked
        """
        return await self.update_fields(
            user_id,
            locked_until=None,
            failed_login_attempts=0,
        )

    # ==========================================================================
    # DELETE OPERATIONS
    # ==========================================================================

    async def soft_delete(self, user_id: UUID) -> bool:
        """
        Soft delete user (set deleted_at).
        
        Args:
            user_id: User ID
            
        Returns:
            True if deleted
        """
        result = await self.session.execute(
            update(User)
            .where(and_(User.id == user_id, User.deleted_at.is_(None)))
            .values(
                deleted_at=datetime.now(timezone.utc),
                status="deactivated",
            )
        )
        return result.rowcount > 0

    async def hard_delete(self, user_id: UUID) -> bool:
        """
        Permanently delete user.
        
        Args:
            user_id: User ID
            
        Returns:
            True if deleted
        """
        result = await self.session.execute(
            delete(User).where(User.id == user_id)
        )
        return result.rowcount > 0


class FundMembershipRepository:
    """Repository for fund membership operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, membership: FundMembership) -> FundMembership:
        """Create fund membership."""
        self.session.add(membership)
        await self.session.flush()
        await self.session.refresh(membership)
        return membership

    async def get_by_id(self, membership_id: UUID) -> FundMembership | None:
        """Get membership by ID."""
        result = await self.session.execute(
            select(FundMembership).where(FundMembership.id == membership_id)
        )
        return result.scalar_one_or_none()

    async def get_by_user_and_fund(
        self,
        user_id: UUID,
        fund_id: UUID,
    ) -> FundMembership | None:
        """Get membership by user and fund."""
        result = await self.session.execute(
            select(FundMembership).where(
                and_(
                    FundMembership.user_id == user_id,
                    FundMembership.fund_id == fund_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def list_by_user(self, user_id: UUID) -> list[FundMembership]:
        """List memberships for user."""
        result = await self.session.execute(
            select(FundMembership)
            .where(FundMembership.user_id == user_id)
            .order_by(FundMembership.joined_at.desc())
        )
        return list(result.scalars().all())

    async def list_by_fund(self, fund_id: UUID) -> list[FundMembership]:
        """List memberships for fund."""
        result = await self.session.execute(
            select(FundMembership)
            .where(FundMembership.fund_id == fund_id)
            .order_by(FundMembership.joined_at.desc())
        )
        return list(result.scalars().all())

    async def update(self, membership: FundMembership) -> FundMembership:
        """Update membership."""
        await self.session.flush()
        await self.session.refresh(membership)
        return membership

    async def delete(self, membership_id: UUID) -> bool:
        """Delete membership."""
        result = await self.session.execute(
            delete(FundMembership).where(FundMembership.id == membership_id)
        )
        return result.rowcount > 0


class UserActivityRepository:
    """Repository for user activity tracking."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, activity: UserActivity) -> UserActivity:
        """Create activity log entry."""
        self.session.add(activity)
        await self.session.flush()
        return activity

    async def list_by_user(
        self,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
        event_type: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> tuple[list[UserActivity], int]:
        """List activities for user with filtering."""
        conditions = [UserActivity.user_id == user_id]

        if event_type:
            conditions.append(UserActivity.event_type == event_type)
        if from_date:
            conditions.append(UserActivity.timestamp >= from_date)
        if to_date:
            conditions.append(UserActivity.timestamp <= to_date)

        # Count query
        count_result = await self.session.execute(
            select(func.count())
            .select_from(UserActivity)
            .where(and_(*conditions))
        )
        total = count_result.scalar_one()

        # Data query
        result = await self.session.execute(
            select(UserActivity)
            .where(and_(*conditions))
            .order_by(UserActivity.timestamp.desc())
            .offset(offset)
            .limit(limit)
        )
        activities = list(result.scalars().all())

        return activities, total


class UserPreferenceRepository:
    """Repository for user preferences."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(
        self,
        user_id: UUID,
        category: str,
        key: str,
    ) -> UserPreference | None:
        """Get specific preference."""
        result = await self.session.execute(
            select(UserPreference).where(
                and_(
                    UserPreference.user_id == user_id,
                    UserPreference.category == category,
                    UserPreference.key == key,
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_by_category(
        self,
        user_id: UUID,
        category: str,
    ) -> list[UserPreference]:
        """Get all preferences in category."""
        result = await self.session.execute(
            select(UserPreference).where(
                and_(
                    UserPreference.user_id == user_id,
                    UserPreference.category == category,
                )
            )
        )
        return list(result.scalars().all())

    async def set(
        self,
        user_id: UUID,
        category: str,
        key: str,
        value: Any,
    ) -> UserPreference:
        """Set preference (create or update)."""
        existing = await self.get(user_id, category, key)
        
        if existing:
            existing.value = value
            await self.session.flush()
            return existing
        
        pref = UserPreference(
            user_id=user_id,
            category=category,
            key=key,
            value=value,
        )
        self.session.add(pref)
        await self.session.flush()
        return pref

    async def delete(
        self,
        user_id: UUID,
        category: str,
        key: str,
    ) -> bool:
        """Delete specific preference."""
        result = await self.session.execute(
            delete(UserPreference).where(
                and_(
                    UserPreference.user_id == user_id,
                    UserPreference.category == category,
                    UserPreference.key == key,
                )
            )
        )
        return result.rowcount > 0
