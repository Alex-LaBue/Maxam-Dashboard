"""
IQ-167 V5.0 ULTRA - Authentication Service
Core authentication logic.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple, List
from uuid import UUID

from sqlalchemy import select, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from models import (
    User, UserStatus, Role, Permission,
    RefreshToken, UserSession, SecurityEvent, SecurityEventType,
    PasswordHistory, TrustedDevice
)
from redis_client import redis_manager
from utils import (
    jwt_manager, password_manager, totp_manager,
    hash_token, generate_secure_token
)

logger = logging.getLogger(__name__)


class AuthService:
    """Authentication service for user login, logout, and token management."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # ============================================================
    # User Authentication
    # ============================================================
    
    async def authenticate_user(
        self,
        email: str,
        password: str,
        ip_address: str,
        user_agent: str
    ) -> Tuple[Optional[User], str, Dict[str, Any]]:
        """
        Authenticate user with email and password.
        Returns (user, status, details).
        
        Status can be: "success", "mfa_required", "invalid_credentials",
        "account_locked", "account_inactive", "account_suspended"
        """
        # Check rate limiting
        allowed, remaining = await redis_manager.check_rate_limit(
            f"login:{email}",
            settings.RATE_LIMIT_LOGIN_ATTEMPTS,
            settings.RATE_LIMIT_LOGIN_WINDOW
        )
        
        if not allowed:
            await self._log_security_event(
                None, email, SecurityEventType.LOGIN_FAILED,
                ip_address, user_agent,
                {"reason": "rate_limited"}
            )
            return None, "rate_limited", {"wait_seconds": settings.RATE_LIMIT_LOGIN_WINDOW}
        
        # Get user
        user = await self._get_user_by_email(email)
        
        if not user:
            # Don't reveal that user doesn't exist
            await self._log_security_event(
                None, email, SecurityEventType.LOGIN_FAILED,
                ip_address, user_agent,
                {"reason": "user_not_found"}
            )
            return None, "invalid_credentials", {}
        
        # Check account status
        if user.status == UserStatus.LOCKED or user.is_locked:
            is_locked, lockout_remaining = await redis_manager.is_account_locked(email)
            if is_locked:
                return None, "account_locked", {"wait_seconds": lockout_remaining}
        
        if user.status == UserStatus.INACTIVE:
            return None, "account_inactive", {}
        
        if user.status == UserStatus.SUSPENDED:
            return None, "account_suspended", {}
        
        if user.status == UserStatus.PENDING:
            return None, "email_not_verified", {}
        
        # Verify password
        if not password_manager.verify_password(password, user.password_hash):
            # Record failed attempt
            failed_count = await redis_manager.record_login_attempt(email, False, ip_address)
            
            # Update database
            user.failed_login_attempts += 1
            
            # Check for lockout
            if failed_count >= settings.ACCOUNT_LOCKOUT_THRESHOLD:
                user.locked_until = datetime.utcnow() + timedelta(
                    seconds=settings.ACCOUNT_LOCKOUT_DURATION
                )
                user.status = UserStatus.LOCKED
                
                await self._log_security_event(
                    user.id, email, SecurityEventType.ACCOUNT_LOCKED,
                    ip_address, user_agent,
                    {"failed_attempts": failed_count}
                )
            
            await self.db.commit()
            
            await self._log_security_event(
                user.id, email, SecurityEventType.LOGIN_FAILED,
                ip_address, user_agent,
                {"reason": "invalid_password", "failed_attempts": failed_count}
            )
            
            return None, "invalid_credentials", {}
        
        # Password verified - check if rehash needed
        if password_manager.needs_rehash(user.password_hash):
            user.password_hash = password_manager.hash_password(password)
        
        # Clear failed attempts
        await redis_manager.clear_login_attempts(email)
        user.failed_login_attempts = 0
        
        # Check MFA requirement
        if user.mfa_enabled:
            # Check for trusted device
            is_trusted = await self._check_trusted_device(user.id, ip_address, user_agent)
            
            if not is_trusted:
                # Create MFA temp token
                mfa_token, _, _ = jwt_manager.create_mfa_temp_token(
                    str(user.id), email, user.mfa_method.value if user.mfa_method else "totp"
                )
                
                return user, "mfa_required", {
                    "mfa_token": mfa_token,
                    "mfa_method": user.mfa_method.value if user.mfa_method else "totp"
                }
        
        # Check password expiry
        if user.password_expires_at and user.password_expires_at < datetime.utcnow():
            return user, "password_expired", {}
        
        # Update login info
        user.last_login_at = datetime.utcnow()
        user.last_login_ip = ip_address
        user.last_login_user_agent = user_agent
        
        if user.locked_until:
            user.locked_until = None
        if user.status == UserStatus.LOCKED:
            user.status = UserStatus.ACTIVE
        
        await self.db.commit()
        
        await self._log_security_event(
            user.id, email, SecurityEventType.LOGIN_SUCCESS,
            ip_address, user_agent, {}
        )
        
        return user, "success", {}
    
    async def verify_mfa(
        self,
        mfa_token: str,
        code: str,
        ip_address: str,
        user_agent: str,
        trust_device: bool = False
    ) -> Tuple[Optional[User], str, Dict[str, Any]]:
        """
        Verify MFA code after initial authentication.
        Returns (user, status, details).
        """
        # Verify MFA temp token
        payload = jwt_manager.verify_mfa_temp_token(mfa_token)
        
        if not payload:
            return None, "invalid_token", {}
        
        user_id = payload.get("sub")
        email = payload.get("email")
        mfa_method = payload.get("mfa_method")
        
        # Check rate limiting
        mfa_attempts = await redis_manager.get_mfa_attempts(user_id)
        if mfa_attempts >= settings.RATE_LIMIT_MFA_ATTEMPTS:
            return None, "too_many_attempts", {}
        
        # Get user
        user = await self._get_user_by_id(user_id)
        if not user:
            return None, "user_not_found", {}
        
        # Verify based on method
        is_valid = False
        
        if mfa_method == "totp":
            is_valid, _ = totp_manager.verify_totp(user.mfa_secret, code)
        elif mfa_method == "backup_code":
            is_valid, index = totp_manager.verify_backup_code(
                code, user.mfa_backup_codes or []
            )
            if is_valid and user.mfa_backup_codes:
                # Remove used backup code
                user.mfa_backup_codes = [
                    c for i, c in enumerate(user.mfa_backup_codes) if i != index
                ]
        # TODO: Implement SMS and email verification
        
        if not is_valid:
            await redis_manager.record_mfa_attempt(user_id, False)
            
            await self._log_security_event(
                user.id, email, SecurityEventType.MFA_FAILED,
                ip_address, user_agent,
                {"method": mfa_method}
            )
            
            return None, "invalid_code", {}
        
        # MFA verified
        await redis_manager.clear_mfa_attempts(user_id)
        
        # Trust device if requested
        if trust_device:
            await self._add_trusted_device(user.id, ip_address, user_agent)
        
        # Update login info
        user.last_login_at = datetime.utcnow()
        user.last_login_ip = ip_address
        user.last_login_user_agent = user_agent
        
        await self.db.commit()
        
        await self._log_security_event(
            user.id, email, SecurityEventType.MFA_VERIFIED,
            ip_address, user_agent,
            {"method": mfa_method}
        )
        
        return user, "success", {}
    
    async def create_tokens(
        self,
        user: User,
        device_info: Dict[str, Any],
        ip_address: str,
        user_agent: str
    ) -> Dict[str, Any]:
        """
        Create access and refresh tokens for authenticated user.
        """
        # Get user roles and permissions
        roles = [role.name for role in user.roles]
        permissions = await self._get_user_permissions(user.id)
        
        # Create access token
        access_token, access_jti, access_expires = jwt_manager.create_access_token(
            str(user.id),
            user.email,
            roles=roles,
            permissions=permissions
        )
        
        # Create refresh token
        refresh_token, refresh_jti, token_family, refresh_expires = jwt_manager.create_refresh_token(
            str(user.id),
            device_id=device_info.get("device_id")
        )
        
        # Store refresh token in Redis
        await redis_manager.store_refresh_token(
            refresh_jti,
            str(user.id),
            device_info,
            refresh_expires
        )
        
        # Store refresh token in database
        refresh_token_record = RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            token_family=token_family,
            device_id=device_info.get("device_id"),
            device_info=device_info,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=refresh_expires
        )
        self.db.add(refresh_token_record)
        
        # Create session
        session_id = generate_secure_token()
        session_expires = datetime.utcnow() + timedelta(seconds=settings.SESSION_TIMEOUT_SECONDS)
        
        await redis_manager.create_session(
            session_id,
            str(user.id),
            ip_address,
            user_agent,
            device_info,
            session_expires
        )
        
        # Store session in database
        session_record = UserSession(
            user_id=user.id,
            session_token_hash=hash_token(session_id),
            ip_address=ip_address,
            user_agent=user_agent,
            device_info=device_info,
            expires_at=session_expires
        )
        self.db.add(session_record)
        
        await self.db.commit()
        
        await self._log_security_event(
            user.id, user.email, SecurityEventType.SESSION_CREATED,
            ip_address, user_agent, {}
        )
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "expires_in": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "refresh_expires_in": settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400,
            "session_id": session_id,
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": roles,
                "mfa_enabled": user.mfa_enabled
            }
        }
    
    async def refresh_tokens(
        self,
        refresh_token: str,
        ip_address: str,
        user_agent: str
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """
        Refresh access token using refresh token.
        Returns (tokens, status).
        """
        # Verify refresh token
        payload = jwt_manager.verify_refresh_token(refresh_token)
        
        if not payload:
            return None, "invalid_token"
        
        user_id = payload.get("sub")
        jti = payload.get("jti")
        token_family = payload.get("family")
        
        # Check if token is blacklisted
        if await redis_manager.is_token_blacklisted(jti):
            # Potential token reuse attack - invalidate all tokens in family
            await self._invalidate_token_family(token_family)
            return None, "token_reused"
        
        # Check token in Redis
        token_data = await redis_manager.get_refresh_token(jti)
        if not token_data:
            return None, "token_not_found"
        
        # Get user
        user = await self._get_user_by_id(user_id)
        if not user or not user.is_active:
            return None, "user_not_found"
        
        # Update token usage
        await redis_manager.update_refresh_token_usage(jti)
        
        # Blacklist old refresh token
        expires_at = datetime.utcfromtimestamp(payload["exp"])
        await redis_manager.blacklist_token(
            jti, user_id, "refresh", expires_at, "rotated"
        )
        
        # Get user roles and permissions
        roles = [role.name for role in user.roles]
        permissions = await self._get_user_permissions(user.id)
        
        # Create new access token
        access_token, access_jti, access_expires = jwt_manager.create_access_token(
            str(user.id),
            user.email,
            roles=roles,
            permissions=permissions
        )
        
        # Rotate refresh token if enabled
        if settings.REFRESH_TOKEN_ROTATION:
            new_refresh_token, new_jti, _, refresh_expires = jwt_manager.create_refresh_token(
                str(user.id),
                device_id=token_data.get("device_info", {}).get("device_id"),
                token_family=token_family
            )
            
            # Store new refresh token
            await redis_manager.store_refresh_token(
                new_jti,
                str(user.id),
                token_data.get("device_info", {}),
                refresh_expires
            )
            
            await self._log_security_event(
                UUID(user_id), user.email, SecurityEventType.TOKEN_REFRESH,
                ip_address, user_agent, {}
            )
            
            return {
                "access_token": access_token,
                "refresh_token": new_refresh_token,
                "token_type": "Bearer",
                "expires_in": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                "refresh_expires_in": settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
            }, "success"
        
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        }, "success"
    
    async def logout(
        self,
        access_token: str,
        refresh_token: str,
        session_id: str,
        ip_address: str,
        user_agent: str
    ) -> bool:
        """Logout user and invalidate tokens."""
        # Decode access token to get user info
        payload = jwt_manager.decode_token(access_token, verify_exp=False)
        
        if payload:
            user_id = payload.get("sub")
            jti = payload.get("jti")
            
            # Blacklist access token
            expires_at = datetime.utcfromtimestamp(payload["exp"])
            await redis_manager.blacklist_token(
                jti, user_id, "access", expires_at, "logout"
            )
            
            # Invalidate session
            if session_id:
                await redis_manager.invalidate_session(session_id)
            
            # Blacklist refresh token if provided
            if refresh_token:
                refresh_payload = jwt_manager.decode_token(refresh_token, verify_exp=False)
                if refresh_payload:
                    refresh_jti = refresh_payload.get("jti")
                    refresh_expires = datetime.utcfromtimestamp(refresh_payload["exp"])
                    await redis_manager.blacklist_token(
                        refresh_jti, user_id, "refresh", refresh_expires, "logout"
                    )
                    await redis_manager.revoke_refresh_token(refresh_jti)
            
            await self._log_security_event(
                UUID(user_id), payload.get("email", ""), SecurityEventType.LOGOUT,
                ip_address, user_agent, {}
            )
            
            return True
        
        return False
    
    async def logout_all_sessions(
        self,
        user_id: str,
        except_current: str = None,
        ip_address: str = None,
        user_agent: str = None
    ) -> int:
        """Logout user from all sessions."""
        # Revoke all refresh tokens
        await redis_manager.revoke_user_refresh_tokens(user_id)
        
        # Invalidate all sessions
        count = await redis_manager.invalidate_user_sessions(user_id, except_current)
        
        # Update database
        await self.db.execute(
            update(UserSession)
            .where(UserSession.user_id == UUID(user_id))
            .where(UserSession.is_active == True)
            .values(is_active=False, terminated_at=datetime.utcnow())
        )
        
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == UUID(user_id))
            .where(RefreshToken.is_active == True)
            .values(is_active=False, is_revoked=True, revoked_at=datetime.utcnow())
        )
        
        await self.db.commit()
        
        await self._log_security_event(
            UUID(user_id), "", SecurityEventType.SESSION_TERMINATED,
            ip_address, user_agent,
            {"sessions_terminated": count, "reason": "logout_all"}
        )
        
        return count
    
    # ============================================================
    # Password Management
    # ============================================================
    
    async def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        ip_address: str,
        user_agent: str
    ) -> Tuple[bool, str]:
        """
        Change user password.
        Returns (success, message).
        """
        user = await self._get_user_by_id(user_id)
        if not user:
            return False, "User not found"
        
        # Verify current password
        if not password_manager.verify_password(current_password, user.password_hash):
            return False, "Current password is incorrect"
        
        # Validate new password
        is_valid, errors = password_manager.validate_password(new_password)
        if not is_valid:
            return False, "; ".join(errors)
        
        # Check password history
        password_history = await self._get_password_history(user_id)
        if not password_manager.check_password_history(new_password, password_history):
            return False, "Password was used recently"
        
        # Hash new password
        new_hash = password_manager.hash_password(new_password)
        
        # Update user
        user.password_hash = new_hash
        user.password_changed_at = datetime.utcnow()
        user.password_expires_at = datetime.utcnow() + timedelta(days=settings.PASSWORD_EXPIRY_DAYS)
        user.must_change_password = False
        
        # Add to password history
        history_record = PasswordHistory(
            user_id=user.id,
            password_hash=new_hash
        )
        self.db.add(history_record)
        
        await self.db.commit()
        
        # Invalidate all other sessions
        await self.logout_all_sessions(user_id, ip_address=ip_address, user_agent=user_agent)
        
        await self._log_security_event(
            user.id, user.email, SecurityEventType.PASSWORD_CHANGE,
            ip_address, user_agent, {}
        )
        
        return True, "Password changed successfully"
    
    async def request_password_reset(
        self,
        email: str,
        ip_address: str,
        user_agent: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Request password reset.
        Returns (success, reset_token).
        """
        # Check rate limiting
        allowed, _ = await redis_manager.check_rate_limit(
            f"reset:{email}",
            settings.RATE_LIMIT_PASSWORD_RESET,
            settings.RATE_LIMIT_PASSWORD_RESET_WINDOW
        )
        
        if not allowed:
            return False, None
        
        user = await self._get_user_by_email(email)
        
        # Always return success to prevent user enumeration
        if not user:
            return True, None
        
        # Generate reset token
        token, jti, expires_at = jwt_manager.create_password_reset_token(
            str(user.id), email
        )
        
        # Store in Redis
        await redis_manager.store_password_reset_token(
            jti, str(user.id), email
        )
        
        await self._log_security_event(
            user.id, email, SecurityEventType.PASSWORD_RESET_REQUEST,
            ip_address, user_agent, {}
        )
        
        return True, token
    
    async def reset_password(
        self,
        token: str,
        new_password: str,
        ip_address: str,
        user_agent: str
    ) -> Tuple[bool, str]:
        """
        Reset password with token.
        Returns (success, message).
        """
        # Verify token
        payload = jwt_manager.verify_password_reset_token(token)
        
        if not payload:
            return False, "Invalid or expired reset token"
        
        user_id = payload.get("sub")
        jti = payload.get("jti")
        
        # Check if token was used
        token_data = await redis_manager.get_password_reset_token(jti)
        if not token_data:
            return False, "Reset token already used or expired"
        
        user = await self._get_user_by_id(user_id)
        if not user:
            return False, "User not found"
        
        # Validate new password
        is_valid, errors = password_manager.validate_password(new_password)
        if not is_valid:
            return False, "; ".join(errors)
        
        # Hash new password
        new_hash = password_manager.hash_password(new_password)
        
        # Update user
        user.password_hash = new_hash
        user.password_changed_at = datetime.utcnow()
        user.password_expires_at = datetime.utcnow() + timedelta(days=settings.PASSWORD_EXPIRY_DAYS)
        user.must_change_password = False
        user.failed_login_attempts = 0
        user.locked_until = None
        
        if user.status == UserStatus.LOCKED:
            user.status = UserStatus.ACTIVE
        
        # Add to password history
        history_record = PasswordHistory(
            user_id=user.id,
            password_hash=new_hash
        )
        self.db.add(history_record)
        
        # Invalidate reset token
        await redis_manager.invalidate_password_reset_token(jti)
        
        # Clear login attempts
        await redis_manager.clear_login_attempts(user.email)
        
        await self.db.commit()
        
        # Invalidate all sessions
        await self.logout_all_sessions(user_id, ip_address=ip_address, user_agent=user_agent)
        
        await self._log_security_event(
            user.id, user.email, SecurityEventType.PASSWORD_RESET_COMPLETE,
            ip_address, user_agent, {}
        )
        
        return True, "Password reset successfully"
    
    # ============================================================
    # Helper Methods
    # ============================================================
    
    async def _get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email with roles loaded."""
        result = await self.db.execute(
            select(User)
            .options(selectinload(User.roles))
            .where(User.email == email)
            .where(User.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()
    
    async def _get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID with roles loaded."""
        result = await self.db.execute(
            select(User)
            .options(selectinload(User.roles))
            .where(User.id == UUID(user_id))
            .where(User.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()
    
    async def _get_user_permissions(self, user_id: UUID) -> List[str]:
        """Get all permissions for a user."""
        # Check cache first
        cached = await redis_manager.get_cached_permissions(str(user_id))
        if cached:
            return cached
        
        # Get from database
        result = await self.db.execute(
            select(Permission.name)
            .join(Role.permissions)
            .join(User.roles)
            .where(User.id == user_id)
        )
        
        permissions = [row[0] for row in result.fetchall()]
        
        # Cache permissions
        await redis_manager.cache_permissions(str(user_id), permissions)
        
        return permissions
    
    async def _get_password_history(self, user_id: str) -> List[str]:
        """Get password history for user."""
        result = await self.db.execute(
            select(PasswordHistory.password_hash)
            .where(PasswordHistory.user_id == UUID(user_id))
            .order_by(PasswordHistory.created_at.desc())
            .limit(settings.PASSWORD_HISTORY_COUNT)
        )
        return [row[0] for row in result.fetchall()]
    
    async def _check_trusted_device(
        self,
        user_id: UUID,
        ip_address: str,
        user_agent: str
    ) -> bool:
        """Check if device is trusted for MFA bypass."""
        # Simple fingerprint based on IP and user agent
        fingerprint = hash_token(f"{ip_address}:{user_agent}")
        
        result = await self.db.execute(
            select(TrustedDevice)
            .where(TrustedDevice.user_id == user_id)
            .where(TrustedDevice.device_fingerprint == fingerprint)
            .where(TrustedDevice.expires_at > datetime.utcnow())
        )
        
        device = result.scalar_one_or_none()
        
        if device:
            device.last_used_at = datetime.utcnow()
            await self.db.commit()
            return True
        
        return False
    
    async def _add_trusted_device(
        self,
        user_id: UUID,
        ip_address: str,
        user_agent: str
    ) -> None:
        """Add a trusted device."""
        fingerprint = hash_token(f"{ip_address}:{user_agent}")
        trust_token = generate_secure_token()
        
        # Remove existing device with same fingerprint
        await self.db.execute(
            select(TrustedDevice)
            .where(TrustedDevice.user_id == user_id)
            .where(TrustedDevice.device_fingerprint == fingerprint)
        )
        
        # Create new trusted device
        device = TrustedDevice(
            user_id=user_id,
            device_fingerprint=fingerprint,
            device_name=user_agent[:200] if user_agent else "Unknown",
            trust_token_hash=hash_token(trust_token),
            expires_at=datetime.utcnow() + timedelta(days=30)
        )
        
        self.db.add(device)
        await self.db.commit()
    
    async def _invalidate_token_family(self, token_family: str) -> None:
        """Invalidate all tokens in a family (for reuse detection)."""
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_family == token_family)
            .values(is_active=False, is_revoked=True, revoked_at=datetime.utcnow())
        )
        await self.db.commit()
    
    async def _log_security_event(
        self,
        user_id: Optional[UUID],
        email: str,
        event_type: SecurityEventType,
        ip_address: str,
        user_agent: str,
        details: Dict[str, Any]
    ) -> None:
        """Log a security event."""
        event = SecurityEvent(
            user_id=user_id,
            event_type=event_type,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details
        )
        self.db.add(event)
        # Don't commit here - let the caller handle the transaction
