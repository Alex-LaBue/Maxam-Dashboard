"""
IQ-167 V5.0 ULTRA - User Service
Comprehensive user management with RBAC support.
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from sqlalchemy import select, and_, or_, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.core.config import settings
from src.core.redis import RedisClient
from src.core.encryption import (
    PasswordHasher, EncryptionService,
    validate_password_strength
)
from src.models import (
    User, Role, UserRoleAssignment, ApiKey, UserSession,
    UserStatus, AuditEventType
)

logger = logging.getLogger(__name__)


class UserService:
    """
    Service for user management.
    
    Features:
    - User CRUD operations
    - Password management with security policies
    - Role and permission management
    - API key management
    - Session management
    - Account lockout handling
    """
    
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis: RedisClient,
        password_hasher: PasswordHasher,
        encryption_service: EncryptionService,
        audit_service: Optional[Any] = None
    ):
        self.session_factory = session_factory
        self.redis = redis
        self.password_hasher = password_hasher
        self.encryption_service = encryption_service
        self.audit_service = audit_service
    
    # ==================== User CRUD ====================
    
    async def create_user(
        self,
        email: str,
        username: str,
        password: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        roles: Optional[List[str]] = None,
        created_by: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Create a new user."""
        # Validate password strength
        is_valid, errors = validate_password_strength(
            password,
            min_length=settings.PASSWORD_MIN_LENGTH,
            require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
            require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
            require_numbers=settings.PASSWORD_REQUIRE_NUMBERS,
            require_special=settings.PASSWORD_REQUIRE_SPECIAL
        )
        
        if not is_valid:
            raise ValueError(f"Password does not meet requirements: {', '.join(errors)}")
        
        async with self.session_factory() as session:
            # Check for existing user
            existing = await session.execute(
                select(User).where(
                    or_(User.email == email, User.username == username)
                )
            )
            if existing.scalar_one_or_none():
                raise ValueError("User with this email or username already exists")
            
            # Hash password
            password_hash = self.password_hasher.hash_password(password)
            
            # Calculate password expiry
            password_expires_at = None
            if settings.USER_PASSWORD_EXPIRY_DAYS > 0:
                password_expires_at = datetime.utcnow() + timedelta(
                    days=settings.USER_PASSWORD_EXPIRY_DAYS
                )
            
            # Create user
            user = User(
                email=email,
                username=username,
                password_hash=password_hash,
                first_name=first_name,
                last_name=last_name,
                status=UserStatus.PENDING,
                password_changed_at=datetime.utcnow(),
                password_expires_at=password_expires_at,
                **kwargs
            )
            session.add(user)
            await session.flush()
            
            # Assign roles
            if roles:
                for role_name in roles:
                    role_result = await session.execute(
                        select(Role).where(Role.name == role_name)
                    )
                    role = role_result.scalar_one_or_none()
                    
                    if role:
                        assignment = UserRoleAssignment(
                            user_id=user.id,
                            role_id=role.id,
                            assigned_by=created_by
                        )
                        session.add(assignment)
            else:
                # Assign default role
                default_role_result = await session.execute(
                    select(Role).where(Role.is_default == True)
                )
                default_role = default_role_result.scalar_one_or_none()
                
                if default_role:
                    assignment = UserRoleAssignment(
                        user_id=user.id,
                        role_id=default_role.id,
                        assigned_by=created_by
                    )
                    session.add(assignment)
            
            await session.commit()
            await session.refresh(user)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.USER_CREATE,
                    actor_id=created_by,
                    target_user_id=str(user.id),
                    target_email=email,
                    action="create_user"
                )
            
            return await self._serialize_user(user, session)
    
    async def get_user(
        self,
        user_id: str,
        include_roles: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Get user by ID."""
        async with self.session_factory() as session:
            query = select(User).where(User.id == user_id)
            
            if include_roles:
                query = query.options(
                    selectinload(User.roles).selectinload(UserRoleAssignment.role)
                )
            
            result = await session.execute(query)
            user = result.scalar_one_or_none()
            
            if not user:
                return None
            
            return await self._serialize_user(user, session)
    
    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Get user by email."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User)
                .where(User.email == email)
                .options(selectinload(User.roles).selectinload(UserRoleAssignment.role))
            )
            user = result.scalar_one_or_none()
            
            if not user:
                return None
            
            return await self._serialize_user(user, session)
    
    async def get_users(
        self,
        status: Optional[UserStatus] = None,
        role: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Dict[str, Any]:
        """Get users with filtering and pagination."""
        async with self.session_factory() as session:
            query = select(User).options(
                selectinload(User.roles).selectinload(UserRoleAssignment.role)
            )
            
            conditions = [User.deleted_at.is_(None)]
            
            if status:
                conditions.append(User.status == status)
            
            if search:
                search_pattern = f"%{search}%"
                conditions.append(
                    or_(
                        User.email.ilike(search_pattern),
                        User.username.ilike(search_pattern),
                        User.first_name.ilike(search_pattern),
                        User.last_name.ilike(search_pattern)
                    )
                )
            
            query = query.where(and_(*conditions))
            
            # Role filter requires join
            if role:
                query = query.join(UserRoleAssignment).join(Role).where(
                    Role.name == role
                )
            
            # Get total count
            count_query = select(func.count(User.id)).where(and_(*conditions))
            if role:
                count_query = count_query.join(UserRoleAssignment).join(Role).where(
                    Role.name == role
                )
            total_result = await session.execute(count_query)
            total = total_result.scalar()
            
            # Apply pagination
            query = query.order_by(User.created_at.desc())
            query = query.offset((page - 1) * page_size).limit(page_size)
            
            result = await session.execute(query)
            users = result.scalars().unique().all()
            
            return {
                "items": [await self._serialize_user(u, session) for u in users],
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size
            }
    
    async def update_user(
        self,
        user_id: str,
        updated_by: str,
        **updates
    ) -> Dict[str, Any]:
        """Update user fields."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                raise ValueError("User not found")
            
            # Store old values for audit
            old_data = await self._serialize_user(user, session)
            
            # Update allowed fields
            allowed_fields = [
                "first_name", "last_name", "phone", "timezone",
                "locale", "avatar_url", "status", "metadata", "preferences"
            ]
            
            for field, value in updates.items():
                if field in allowed_fields and hasattr(user, field):
                    setattr(user, field, value)
            
            user.updated_at = datetime.utcnow()
            
            await session.commit()
            await session.refresh(user)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.USER_UPDATE,
                    actor_id=updated_by,
                    target_user_id=user_id,
                    target_email=user.email,
                    action="update_user",
                    old_data=old_data,
                    new_data=await self._serialize_user(user, session)
                )
            
            return await self._serialize_user(user, session)
    
    async def delete_user(
        self,
        user_id: str,
        deleted_by: str,
        hard_delete: bool = False
    ) -> bool:
        """Delete a user (soft or hard delete)."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                return False
            
            email = user.email
            
            if hard_delete:
                # Hard delete - remove from database
                await session.delete(user)
            else:
                # Soft delete
                user.deleted_at = datetime.utcnow()
                user.status = UserStatus.INACTIVE
            
            await session.commit()
            
            # Invalidate all sessions
            await self.redis.invalidate_user_sessions(user_id)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.USER_DELETE,
                    actor_id=deleted_by,
                    target_user_id=user_id,
                    target_email=email,
                    action="delete_user"
                )
            
            return True
    
    # ==================== Password Management ====================
    
    async def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        ip_address: Optional[str] = None
    ) -> bool:
        """Change user password."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                raise ValueError("User not found")
            
            # Verify current password
            if not self.password_hasher.verify_password(current_password, user.password_hash):
                # Record failed attempt
                if self.audit_service:
                    await self.audit_service.log_security_event(
                        user_id=user_id,
                        event_description="Failed password change attempt - incorrect current password",
                        ip_address=ip_address
                    )
                raise ValueError("Current password is incorrect")
            
            # Validate new password
            is_valid, errors = validate_password_strength(
                new_password,
                min_length=settings.PASSWORD_MIN_LENGTH,
                require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
                require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
                require_numbers=settings.PASSWORD_REQUIRE_NUMBERS,
                require_special=settings.PASSWORD_REQUIRE_SPECIAL
            )
            
            if not is_valid:
                raise ValueError(f"New password does not meet requirements: {', '.join(errors)}")
            
            # Hash new password
            user.password_hash = self.password_hasher.hash_password(new_password)
            user.password_changed_at = datetime.utcnow()
            user.must_change_password = False
            
            # Update expiry
            if settings.USER_PASSWORD_EXPIRY_DAYS > 0:
                user.password_expires_at = datetime.utcnow() + timedelta(
                    days=settings.USER_PASSWORD_EXPIRY_DAYS
                )
            
            await session.commit()
            
            # Invalidate all other sessions
            await self.redis.invalidate_user_sessions(user_id)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_security_event(
                    user_id=user_id,
                    event_description="Password changed successfully",
                    ip_address=ip_address
                )
            
            return True
    
    async def reset_password(
        self,
        user_id: str,
        new_password: str,
        reset_by: str,
        force_change: bool = True
    ) -> bool:
        """Admin reset of user password."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                raise ValueError("User not found")
            
            # Validate new password
            is_valid, errors = validate_password_strength(
                new_password,
                min_length=settings.PASSWORD_MIN_LENGTH,
                require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
                require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
                require_numbers=settings.PASSWORD_REQUIRE_NUMBERS,
                require_special=settings.PASSWORD_REQUIRE_SPECIAL
            )
            
            if not is_valid:
                raise ValueError(f"Password does not meet requirements: {', '.join(errors)}")
            
            # Hash new password
            user.password_hash = self.password_hasher.hash_password(new_password)
            user.password_changed_at = datetime.utcnow()
            user.must_change_password = force_change
            user.failed_login_attempts = 0
            user.locked_until = None
            
            await session.commit()
            
            # Clear failed logins
            await self.redis.clear_failed_logins(user_id)
            
            # Invalidate all sessions
            await self.redis.invalidate_user_sessions(user_id)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.USER_UPDATE,
                    actor_id=reset_by,
                    target_user_id=user_id,
                    target_email=user.email,
                    action="password_reset"
                )
            
            return True
    
    # ==================== Role Management ====================
    
    async def assign_role(
        self,
        user_id: str,
        role_name: str,
        assigned_by: str,
        expires_at: Optional[datetime] = None,
        scope: Optional[Dict] = None
    ) -> bool:
        """Assign a role to a user."""
        async with self.session_factory() as session:
            # Get role
            role_result = await session.execute(
                select(Role).where(Role.name == role_name)
            )
            role = role_result.scalar_one_or_none()
            
            if not role:
                raise ValueError(f"Role '{role_name}' not found")
            
            # Check if already assigned
            existing = await session.execute(
                select(UserRoleAssignment).where(
                    and_(
                        UserRoleAssignment.user_id == user_id,
                        UserRoleAssignment.role_id == role.id
                    )
                )
            )
            if existing.scalar_one_or_none():
                raise ValueError("Role already assigned to user")
            
            # Create assignment
            assignment = UserRoleAssignment(
                user_id=user_id,
                role_id=role.id,
                assigned_by=assigned_by,
                expires_at=expires_at,
                scope=scope
            )
            session.add(assignment)
            await session.commit()
            
            # Log audit event
            if self.audit_service:
                user_result = await session.execute(
                    select(User.email).where(User.id == user_id)
                )
                user_email = user_result.scalar_one_or_none()
                
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.ROLE_CHANGE,
                    actor_id=assigned_by,
                    target_user_id=user_id,
                    target_email=user_email,
                    action="assign_role",
                    new_data={"role": role_name}
                )
            
            return True
    
    async def remove_role(
        self,
        user_id: str,
        role_name: str,
        removed_by: str
    ) -> bool:
        """Remove a role from a user."""
        async with self.session_factory() as session:
            # Get role
            role_result = await session.execute(
                select(Role).where(Role.name == role_name)
            )
            role = role_result.scalar_one_or_none()
            
            if not role:
                raise ValueError(f"Role '{role_name}' not found")
            
            # Delete assignment
            result = await session.execute(
                delete(UserRoleAssignment).where(
                    and_(
                        UserRoleAssignment.user_id == user_id,
                        UserRoleAssignment.role_id == role.id
                    )
                )
            )
            
            if result.rowcount == 0:
                raise ValueError("Role not assigned to user")
            
            await session.commit()
            
            # Log audit event
            if self.audit_service:
                user_result = await session.execute(
                    select(User.email).where(User.id == user_id)
                )
                user_email = user_result.scalar_one_or_none()
                
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.ROLE_CHANGE,
                    actor_id=removed_by,
                    target_user_id=user_id,
                    target_email=user_email,
                    action="remove_role",
                    old_data={"role": role_name}
                )
            
            return True
    
    async def get_user_permissions(self, user_id: str) -> List[str]:
        """Get all permissions for a user based on their roles."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.roles).selectinload(UserRoleAssignment.role))
            )
            user = result.scalar_one_or_none()
            
            if not user:
                return []
            
            permissions = set()
            for role_assignment in user.roles:
                if role_assignment.role.permissions:
                    permissions.update(role_assignment.role.permissions)
            
            return list(permissions)
    
    # ==================== API Key Management ====================
    
    async def create_api_key(
        self,
        user_id: str,
        name: str,
        permissions: Optional[List[str]] = None,
        scopes: Optional[List[str]] = None,
        ip_whitelist: Optional[List[str]] = None,
        expires_at: Optional[datetime] = None,
        rate_limit: int = 1000
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Create a new API key for a user.
        
        Returns:
            Tuple of (full_api_key, key_metadata)
            
        Note: The full API key is only returned once and cannot be retrieved later.
        """
        async with self.session_factory() as session:
            # Check key limit
            count_result = await session.execute(
                select(func.count(ApiKey.id)).where(
                    and_(
                        ApiKey.user_id == user_id,
                        ApiKey.is_active == True
                    )
                )
            )
            count = count_result.scalar()
            
            if count >= settings.API_KEY_MAX_PER_USER:
                raise ValueError(f"Maximum API keys ({settings.API_KEY_MAX_PER_USER}) reached")
            
            # Generate key
            full_key, key_hash = self.encryption_service.generate_api_key(
                prefix=settings.API_KEY_PREFIX
            )
            
            # Extract prefix for identification
            key_prefix = full_key[:len(settings.API_KEY_PREFIX) + 8]
            
            # Create key record
            api_key = ApiKey(
                user_id=user_id,
                name=name,
                key_hash=key_hash,
                key_prefix=key_prefix,
                permissions=permissions or [],
                scopes=scopes or [],
                ip_whitelist=ip_whitelist or [],
                rate_limit=rate_limit,
                expires_at=expires_at
            )
            session.add(api_key)
            await session.commit()
            await session.refresh(api_key)
            
            # Log audit event
            if self.audit_service:
                user_result = await session.execute(
                    select(User.email).where(User.id == user_id)
                )
                user_email = user_result.scalar_one_or_none()
                
                await self.audit_service.log_user_action(
                    event_type=AuditEventType.API_KEY_CREATE,
                    actor_id=user_id,
                    target_user_id=user_id,
                    target_email=user_email,
                    action="create_api_key",
                    new_data={"key_name": name, "key_prefix": key_prefix}
                )
            
            key_data = {
                "id": str(api_key.id),
                "name": api_key.name,
                "key_prefix": api_key.key_prefix,
                "permissions": api_key.permissions,
                "scopes": api_key.scopes,
                "rate_limit": api_key.rate_limit,
                "expires_at": api_key.expires_at.isoformat() if api_key.expires_at else None,
                "created_at": api_key.created_at.isoformat()
            }
            
            return full_key, key_data
    
    async def validate_api_key(self, api_key: str) -> Optional[Dict[str, Any]]:
        """
        Validate an API key and return associated data.
        
        Returns:
            Key data if valid, None if invalid
        """
        # Hash the provided key
        key_hash = self.encryption_service.hash_api_key(api_key)
        
        # Check cache first
        cached = await self.redis.get_cached_api_key(key_hash)
        if cached:
            if cached.get("is_valid"):
                return cached
            return None
        
        async with self.session_factory() as session:
            result = await session.execute(
                select(ApiKey)
                .where(ApiKey.key_hash == key_hash)
                .options(selectinload(ApiKey.user))
            )
            api_key_record = result.scalar_one_or_none()
            
            if not api_key_record:
                # Cache negative result briefly
                await self.redis.cache_api_key(key_hash, {"is_valid": False}, ttl=60)
                return None
            
            # Check if active
            if not api_key_record.is_active:
                return None
            
            # Check expiration
            if api_key_record.expires_at and api_key_record.expires_at < datetime.utcnow():
                return None
            
            # Check user status
            if api_key_record.user.status != UserStatus.ACTIVE:
                return None
            
            # Update usage
            api_key_record.last_used_at = datetime.utcnow()
            api_key_record.usage_count += 1
            await session.commit()
            
            key_data = {
                "is_valid": True,
                "key_id": str(api_key_record.id),
                "user_id": str(api_key_record.user_id),
                "user_email": api_key_record.user.email,
                "permissions": api_key_record.permissions,
                "scopes": api_key_record.scopes,
                "ip_whitelist": [str(ip) for ip in api_key_record.ip_whitelist] if api_key_record.ip_whitelist else [],
                "rate_limit": api_key_record.rate_limit
            }
            
            # Cache positive result
            await self.redis.cache_api_key(key_hash, key_data, ttl=300)
            
            return key_data
    
    async def revoke_api_key(
        self,
        key_id: str,
        revoked_by: str
    ) -> bool:
        """Revoke an API key."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ApiKey).where(ApiKey.id == key_id)
            )
            api_key = result.scalar_one_or_none()
            
            if not api_key:
                return False
            
            api_key.is_active = False
            api_key.revoked_at = datetime.utcnow()
            api_key.revoked_by = revoked_by
            
            await session.commit()
            
            # Invalidate cache
            await self.redis.invalidate_api_key(api_key.key_hash)
            
            # Log audit event
            if self.audit_service:
                await self.audit_service.log(
                    event_type=AuditEventType.API_KEY_REVOKE,
                    user_id=revoked_by,
                    action="revoke_api_key",
                    resource_type="api_key",
                    resource_id=key_id,
                    resource_name=api_key.name
                )
            
            return True
    
    async def get_user_api_keys(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all API keys for a user."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(ApiKey)
                .where(ApiKey.user_id == user_id)
                .order_by(ApiKey.created_at.desc())
            )
            keys = result.scalars().all()
            
            return [
                {
                    "id": str(k.id),
                    "name": k.name,
                    "key_prefix": k.key_prefix,
                    "permissions": k.permissions,
                    "scopes": k.scopes,
                    "is_active": k.is_active,
                    "rate_limit": k.rate_limit,
                    "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                    "usage_count": k.usage_count,
                    "expires_at": k.expires_at.isoformat() if k.expires_at else None,
                    "created_at": k.created_at.isoformat()
                }
                for k in keys
            ]
    
    # ==================== Helper Methods ====================
    
    async def _serialize_user(
        self,
        user: User,
        session: AsyncSession
    ) -> Dict[str, Any]:
        """Serialize user for API response."""
        roles = []
        if hasattr(user, 'roles') and user.roles:
            for assignment in user.roles:
                if assignment.role:
                    roles.append({
                        "name": assignment.role.name,
                        "display_name": assignment.role.display_name,
                        "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else None,
                        "expires_at": assignment.expires_at.isoformat() if assignment.expires_at else None
                    })
        
        return {
            "id": str(user.id),
            "email": user.email,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
            "timezone": user.timezone,
            "locale": user.locale,
            "avatar_url": user.avatar_url,
            "status": user.status.value,
            "email_verified": user.email_verified,
            "phone_verified": user.phone_verified,
            "mfa_enabled": user.mfa_enabled,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "password_expires_at": user.password_expires_at.isoformat() if user.password_expires_at else None,
            "must_change_password": user.must_change_password,
            "roles": roles,
            "metadata": user.metadata,
            "preferences": user.preferences,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat() if user.updated_at else None
        }
