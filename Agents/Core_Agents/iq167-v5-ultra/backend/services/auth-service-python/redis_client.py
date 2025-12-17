"""
IQ-167 V5.0 ULTRA - Authentication Service Redis Client
Handles token blacklisting, sessions, rate limiting, and caching.
"""

import logging
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Set
import redis.asyncio as redis
from redis.asyncio.connection import ConnectionPool

from config import settings

logger = logging.getLogger(__name__)


class RedisManager:
    """Manages Redis connections and operations for auth service."""
    
    # Key prefixes
    PREFIX_TOKEN_BLACKLIST = "auth:token:blacklist:"
    PREFIX_REFRESH_TOKEN = "auth:token:refresh:"
    PREFIX_SESSION = "auth:session:"
    PREFIX_USER_SESSIONS = "auth:user:sessions:"
    PREFIX_RATE_LIMIT = "auth:rate:"
    PREFIX_LOGIN_ATTEMPTS = "auth:login:attempts:"
    PREFIX_MFA_ATTEMPTS = "auth:mfa:attempts:"
    PREFIX_PASSWORD_RESET = "auth:reset:"
    PREFIX_EMAIL_VERIFICATION = "auth:verify:"
    PREFIX_OAUTH_CODE = "auth:oauth:code:"
    PREFIX_OAUTH_STATE = "auth:oauth:state:"
    PREFIX_API_KEY_CACHE = "auth:apikey:"
    PREFIX_USER_CACHE = "auth:user:"
    PREFIX_PERMISSION_CACHE = "auth:permissions:"
    PREFIX_LOCK = "auth:lock:"
    
    def __init__(self):
        self.pool: Optional[ConnectionPool] = None
        self.client: Optional[redis.Redis] = None
    
    async def initialize(self):
        """Initialize Redis connection pool."""
        self.pool = ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_MAX_CONNECTIONS,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
            decode_responses=True
        )
        self.client = redis.Redis(connection_pool=self.pool)
        
        # Test connection
        await self.client.ping()
        logger.info("Redis connection initialized")
    
    async def close(self):
        """Close Redis connection pool."""
        if self.client:
            await self.client.close()
        if self.pool:
            await self.pool.disconnect()
        logger.info("Redis connection closed")
    
    async def health_check(self) -> bool:
        """Check Redis connectivity."""
        try:
            await self.client.ping()
            return True
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return False
    
    # ============================================================
    # Token Blacklisting
    # ============================================================
    
    async def blacklist_token(
        self,
        jti: str,
        user_id: str,
        token_type: str,
        expires_at: datetime,
        reason: str = "logout"
    ) -> bool:
        """Add token to blacklist."""
        try:
            key = f"{self.PREFIX_TOKEN_BLACKLIST}{jti}"
            ttl = int((expires_at - datetime.utcnow()).total_seconds())
            
            if ttl <= 0:
                return True  # Token already expired
            
            data = {
                "jti": jti,
                "user_id": user_id,
                "token_type": token_type,
                "reason": reason,
                "blacklisted_at": datetime.utcnow().isoformat()
            }
            
            await self.client.setex(key, ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to blacklist token: {e}")
            return False
    
    async def is_token_blacklisted(self, jti: str) -> bool:
        """Check if token is blacklisted."""
        try:
            key = f"{self.PREFIX_TOKEN_BLACKLIST}{jti}"
            return await self.client.exists(key) > 0
        except Exception as e:
            logger.error(f"Failed to check token blacklist: {e}")
            return True  # Fail secure
    
    async def cleanup_expired_tokens(self) -> int:
        """Clean up expired tokens from blacklist (handled by TTL)."""
        # Redis TTL handles this automatically
        return 0
    
    # ============================================================
    # Refresh Token Management
    # ============================================================
    
    async def store_refresh_token(
        self,
        token_id: str,
        user_id: str,
        device_info: Dict[str, Any],
        expires_at: datetime
    ) -> bool:
        """Store refresh token metadata."""
        try:
            key = f"{self.PREFIX_REFRESH_TOKEN}{token_id}"
            ttl = int((expires_at - datetime.utcnow()).total_seconds())
            
            data = {
                "token_id": token_id,
                "user_id": user_id,
                "device_info": device_info,
                "created_at": datetime.utcnow().isoformat(),
                "last_used_at": datetime.utcnow().isoformat(),
                "usage_count": 0
            }
            
            await self.client.setex(key, ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to store refresh token: {e}")
            return False
    
    async def get_refresh_token(self, token_id: str) -> Optional[Dict[str, Any]]:
        """Get refresh token metadata."""
        try:
            key = f"{self.PREFIX_REFRESH_TOKEN}{token_id}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get refresh token: {e}")
            return None
    
    async def update_refresh_token_usage(self, token_id: str) -> bool:
        """Update refresh token last used time and count."""
        try:
            key = f"{self.PREFIX_REFRESH_TOKEN}{token_id}"
            data = await self.client.get(key)
            
            if not data:
                return False
            
            token_data = json.loads(data)
            token_data["last_used_at"] = datetime.utcnow().isoformat()
            token_data["usage_count"] = token_data.get("usage_count", 0) + 1
            
            # Get remaining TTL
            ttl = await self.client.ttl(key)
            if ttl > 0:
                await self.client.setex(key, ttl, json.dumps(token_data))
            
            return True
        except Exception as e:
            logger.error(f"Failed to update refresh token usage: {e}")
            return False
    
    async def revoke_refresh_token(self, token_id: str) -> bool:
        """Revoke a refresh token."""
        try:
            key = f"{self.PREFIX_REFRESH_TOKEN}{token_id}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to revoke refresh token: {e}")
            return False
    
    async def revoke_user_refresh_tokens(self, user_id: str) -> int:
        """Revoke all refresh tokens for a user."""
        try:
            pattern = f"{self.PREFIX_REFRESH_TOKEN}*"
            count = 0
            
            async for key in self.client.scan_iter(pattern):
                data = await self.client.get(key)
                if data:
                    token_data = json.loads(data)
                    if token_data.get("user_id") == user_id:
                        await self.client.delete(key)
                        count += 1
            
            return count
        except Exception as e:
            logger.error(f"Failed to revoke user refresh tokens: {e}")
            return 0
    
    # ============================================================
    # Session Management
    # ============================================================
    
    async def create_session(
        self,
        session_id: str,
        user_id: str,
        ip_address: str,
        user_agent: str,
        device_info: Dict[str, Any],
        expires_at: datetime
    ) -> bool:
        """Create a new user session."""
        try:
            # Check concurrent sessions limit
            current_sessions = await self.get_user_session_count(user_id)
            if current_sessions >= settings.SESSION_MAX_CONCURRENT:
                # Remove oldest session
                await self.remove_oldest_session(user_id)
            
            session_key = f"{self.PREFIX_SESSION}{session_id}"
            user_sessions_key = f"{self.PREFIX_USER_SESSIONS}{user_id}"
            
            ttl = int((expires_at - datetime.utcnow()).total_seconds())
            
            session_data = {
                "session_id": session_id,
                "user_id": user_id,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "device_info": device_info,
                "created_at": datetime.utcnow().isoformat(),
                "last_activity": datetime.utcnow().isoformat(),
                "expires_at": expires_at.isoformat()
            }
            
            # Store session
            await self.client.setex(session_key, ttl, json.dumps(session_data))
            
            # Add to user's session list
            await self.client.sadd(user_sessions_key, session_id)
            await self.client.expire(user_sessions_key, settings.SESSION_ABSOLUTE_TIMEOUT_HOURS * 3600)
            
            return True
        except Exception as e:
            logger.error(f"Failed to create session: {e}")
            return False
    
    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data."""
        try:
            key = f"{self.PREFIX_SESSION}{session_id}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get session: {e}")
            return None
    
    async def update_session_activity(self, session_id: str) -> bool:
        """Update session last activity time."""
        try:
            key = f"{self.PREFIX_SESSION}{session_id}"
            data = await self.client.get(key)
            
            if not data:
                return False
            
            session_data = json.loads(data)
            session_data["last_activity"] = datetime.utcnow().isoformat()
            
            ttl = await self.client.ttl(key)
            if ttl > 0:
                await self.client.setex(key, ttl, json.dumps(session_data))
            
            return True
        except Exception as e:
            logger.error(f"Failed to update session activity: {e}")
            return False
    
    async def extend_session(self, session_id: str, new_expires_at: datetime) -> bool:
        """Extend session expiration."""
        try:
            key = f"{self.PREFIX_SESSION}{session_id}"
            data = await self.client.get(key)
            
            if not data:
                return False
            
            session_data = json.loads(data)
            session_data["expires_at"] = new_expires_at.isoformat()
            session_data["last_activity"] = datetime.utcnow().isoformat()
            
            ttl = int((new_expires_at - datetime.utcnow()).total_seconds())
            await self.client.setex(key, ttl, json.dumps(session_data))
            
            return True
        except Exception as e:
            logger.error(f"Failed to extend session: {e}")
            return False
    
    async def invalidate_session(self, session_id: str) -> bool:
        """Invalidate a session."""
        try:
            key = f"{self.PREFIX_SESSION}{session_id}"
            data = await self.client.get(key)
            
            if data:
                session_data = json.loads(data)
                user_id = session_data.get("user_id")
                
                # Remove from user's session list
                if user_id:
                    user_sessions_key = f"{self.PREFIX_USER_SESSIONS}{user_id}"
                    await self.client.srem(user_sessions_key, session_id)
            
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate session: {e}")
            return False
    
    async def invalidate_user_sessions(self, user_id: str, except_session: Optional[str] = None) -> int:
        """Invalidate all sessions for a user."""
        try:
            user_sessions_key = f"{self.PREFIX_USER_SESSIONS}{user_id}"
            session_ids = await self.client.smembers(user_sessions_key)
            
            count = 0
            for session_id in session_ids:
                if except_session and session_id == except_session:
                    continue
                
                key = f"{self.PREFIX_SESSION}{session_id}"
                await self.client.delete(key)
                await self.client.srem(user_sessions_key, session_id)
                count += 1
            
            return count
        except Exception as e:
            logger.error(f"Failed to invalidate user sessions: {e}")
            return 0
    
    async def get_user_sessions(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all active sessions for a user."""
        try:
            user_sessions_key = f"{self.PREFIX_USER_SESSIONS}{user_id}"
            session_ids = await self.client.smembers(user_sessions_key)
            
            sessions = []
            for session_id in session_ids:
                session = await self.get_session(session_id)
                if session:
                    sessions.append(session)
                else:
                    # Clean up stale reference
                    await self.client.srem(user_sessions_key, session_id)
            
            return sessions
        except Exception as e:
            logger.error(f"Failed to get user sessions: {e}")
            return []
    
    async def get_user_session_count(self, user_id: str) -> int:
        """Get count of active sessions for a user."""
        try:
            user_sessions_key = f"{self.PREFIX_USER_SESSIONS}{user_id}"
            return await self.client.scard(user_sessions_key)
        except Exception as e:
            logger.error(f"Failed to get user session count: {e}")
            return 0
    
    async def remove_oldest_session(self, user_id: str) -> bool:
        """Remove the oldest session for a user."""
        try:
            sessions = await self.get_user_sessions(user_id)
            if not sessions:
                return True
            
            # Sort by created_at
            sessions.sort(key=lambda x: x.get("created_at", ""))
            oldest = sessions[0]
            
            return await self.invalidate_session(oldest["session_id"])
        except Exception as e:
            logger.error(f"Failed to remove oldest session: {e}")
            return False
    
    async def get_active_session_count(self) -> int:
        """Get total count of active sessions."""
        try:
            pattern = f"{self.PREFIX_SESSION}*"
            count = 0
            async for _ in self.client.scan_iter(pattern):
                count += 1
            return count
        except Exception as e:
            logger.error(f"Failed to get active session count: {e}")
            return 0
    
    # ============================================================
    # Rate Limiting
    # ============================================================
    
    async def check_rate_limit(
        self,
        key: str,
        max_requests: int,
        window_seconds: int
    ) -> tuple[bool, int]:
        """
        Check rate limit using sliding window.
        Returns (allowed, remaining_requests).
        """
        try:
            full_key = f"{self.PREFIX_RATE_LIMIT}{key}"
            now = datetime.utcnow().timestamp()
            window_start = now - window_seconds
            
            pipe = self.client.pipeline()
            
            # Remove old entries
            pipe.zremrangebyscore(full_key, "-inf", window_start)
            # Count current entries
            pipe.zcard(full_key)
            # Add current request
            pipe.zadd(full_key, {str(now): now})
            # Set expiry
            pipe.expire(full_key, window_seconds)
            
            results = await pipe.execute()
            current_count = results[1]
            
            allowed = current_count < max_requests
            remaining = max(0, max_requests - current_count - 1)
            
            if not allowed:
                # Remove the entry we just added
                await self.client.zrem(full_key, str(now))
            
            return allowed, remaining
        except Exception as e:
            logger.error(f"Rate limit check failed: {e}")
            return True, max_requests  # Fail open
    
    async def get_rate_limit_remaining(
        self,
        key: str,
        max_requests: int,
        window_seconds: int
    ) -> int:
        """Get remaining requests in rate limit window."""
        try:
            full_key = f"{self.PREFIX_RATE_LIMIT}{key}"
            now = datetime.utcnow().timestamp()
            window_start = now - window_seconds
            
            # Remove old entries
            await self.client.zremrangebyscore(full_key, "-inf", window_start)
            # Count current entries
            current_count = await self.client.zcard(full_key)
            
            return max(0, max_requests - current_count)
        except Exception as e:
            logger.error(f"Failed to get rate limit remaining: {e}")
            return max_requests
    
    # ============================================================
    # Login Attempt Tracking
    # ============================================================
    
    async def record_login_attempt(
        self,
        identifier: str,
        success: bool,
        ip_address: str
    ) -> int:
        """Record login attempt and return failed count."""
        try:
            if success:
                # Clear failed attempts on success
                await self.clear_login_attempts(identifier)
                return 0
            
            key = f"{self.PREFIX_LOGIN_ATTEMPTS}{identifier}"
            
            pipe = self.client.pipeline()
            pipe.incr(key)
            pipe.expire(key, settings.ACCOUNT_LOCKOUT_RESET_AFTER)
            results = await pipe.execute()
            
            return results[0]
        except Exception as e:
            logger.error(f"Failed to record login attempt: {e}")
            return 0
    
    async def get_failed_login_attempts(self, identifier: str) -> int:
        """Get count of failed login attempts."""
        try:
            key = f"{self.PREFIX_LOGIN_ATTEMPTS}{identifier}"
            count = await self.client.get(key)
            return int(count) if count else 0
        except Exception as e:
            logger.error(f"Failed to get login attempts: {e}")
            return 0
    
    async def clear_login_attempts(self, identifier: str) -> bool:
        """Clear failed login attempts."""
        try:
            key = f"{self.PREFIX_LOGIN_ATTEMPTS}{identifier}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to clear login attempts: {e}")
            return False
    
    async def is_account_locked(self, identifier: str) -> tuple[bool, int]:
        """
        Check if account is locked due to failed attempts.
        Returns (is_locked, remaining_lockout_seconds).
        """
        try:
            failed_attempts = await self.get_failed_login_attempts(identifier)
            
            if failed_attempts < settings.ACCOUNT_LOCKOUT_THRESHOLD:
                return False, 0
            
            key = f"{self.PREFIX_LOGIN_ATTEMPTS}{identifier}"
            ttl = await self.client.ttl(key)
            
            if ttl <= 0:
                return False, 0
            
            # Account is locked
            return True, ttl
        except Exception as e:
            logger.error(f"Failed to check account lock: {e}")
            return False, 0
    
    # ============================================================
    # MFA Attempt Tracking
    # ============================================================
    
    async def record_mfa_attempt(self, user_id: str, success: bool) -> int:
        """Record MFA verification attempt."""
        try:
            if success:
                await self.clear_mfa_attempts(user_id)
                return 0
            
            key = f"{self.PREFIX_MFA_ATTEMPTS}{user_id}"
            
            pipe = self.client.pipeline()
            pipe.incr(key)
            pipe.expire(key, settings.RATE_LIMIT_MFA_WINDOW)
            results = await pipe.execute()
            
            return results[0]
        except Exception as e:
            logger.error(f"Failed to record MFA attempt: {e}")
            return 0
    
    async def get_mfa_attempts(self, user_id: str) -> int:
        """Get count of failed MFA attempts."""
        try:
            key = f"{self.PREFIX_MFA_ATTEMPTS}{user_id}"
            count = await self.client.get(key)
            return int(count) if count else 0
        except Exception as e:
            logger.error(f"Failed to get MFA attempts: {e}")
            return 0
    
    async def clear_mfa_attempts(self, user_id: str) -> bool:
        """Clear MFA attempts."""
        try:
            key = f"{self.PREFIX_MFA_ATTEMPTS}{user_id}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to clear MFA attempts: {e}")
            return False
    
    # ============================================================
    # Password Reset Tokens
    # ============================================================
    
    async def store_password_reset_token(
        self,
        token: str,
        user_id: str,
        email: str
    ) -> bool:
        """Store password reset token."""
        try:
            key = f"{self.PREFIX_PASSWORD_RESET}{token}"
            
            data = {
                "user_id": user_id,
                "email": email,
                "created_at": datetime.utcnow().isoformat()
            }
            
            await self.client.setex(
                key,
                settings.PASSWORD_RESET_EXPIRY,
                json.dumps(data)
            )
            return True
        except Exception as e:
            logger.error(f"Failed to store password reset token: {e}")
            return False
    
    async def get_password_reset_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Get password reset token data."""
        try:
            key = f"{self.PREFIX_PASSWORD_RESET}{token}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get password reset token: {e}")
            return None
    
    async def invalidate_password_reset_token(self, token: str) -> bool:
        """Invalidate password reset token."""
        try:
            key = f"{self.PREFIX_PASSWORD_RESET}{token}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate password reset token: {e}")
            return False
    
    # ============================================================
    # Email Verification
    # ============================================================
    
    async def store_email_verification_token(
        self,
        token: str,
        user_id: str,
        email: str
    ) -> bool:
        """Store email verification token."""
        try:
            key = f"{self.PREFIX_EMAIL_VERIFICATION}{token}"
            
            data = {
                "user_id": user_id,
                "email": email,
                "created_at": datetime.utcnow().isoformat()
            }
            
            await self.client.setex(
                key,
                settings.EMAIL_VERIFICATION_EXPIRY,
                json.dumps(data)
            )
            return True
        except Exception as e:
            logger.error(f"Failed to store email verification token: {e}")
            return False
    
    async def get_email_verification_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Get email verification token data."""
        try:
            key = f"{self.PREFIX_EMAIL_VERIFICATION}{token}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get email verification token: {e}")
            return None
    
    async def invalidate_email_verification_token(self, token: str) -> bool:
        """Invalidate email verification token."""
        try:
            key = f"{self.PREFIX_EMAIL_VERIFICATION}{token}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate email verification token: {e}")
            return False
    
    # ============================================================
    # OAuth Authorization Codes
    # ============================================================
    
    async def store_oauth_code(
        self,
        code: str,
        data: Dict[str, Any]
    ) -> bool:
        """Store OAuth authorization code."""
        try:
            key = f"{self.PREFIX_OAUTH_CODE}{code}"
            await self.client.setex(
                key,
                settings.OAUTH_AUTHORIZATION_CODE_EXPIRY,
                json.dumps(data)
            )
            return True
        except Exception as e:
            logger.error(f"Failed to store OAuth code: {e}")
            return False
    
    async def get_oauth_code(self, code: str) -> Optional[Dict[str, Any]]:
        """Get and consume OAuth authorization code."""
        try:
            key = f"{self.PREFIX_OAUTH_CODE}{code}"
            data = await self.client.get(key)
            
            if data:
                await self.client.delete(key)  # One-time use
                return json.loads(data)
            
            return None
        except Exception as e:
            logger.error(f"Failed to get OAuth code: {e}")
            return None
    
    async def store_oauth_state(self, state: str, data: Dict[str, Any]) -> bool:
        """Store OAuth state for CSRF protection."""
        try:
            key = f"{self.PREFIX_OAUTH_STATE}{state}"
            await self.client.setex(key, 600, json.dumps(data))  # 10 minutes
            return True
        except Exception as e:
            logger.error(f"Failed to store OAuth state: {e}")
            return False
    
    async def get_oauth_state(self, state: str) -> Optional[Dict[str, Any]]:
        """Get and consume OAuth state."""
        try:
            key = f"{self.PREFIX_OAUTH_STATE}{state}"
            data = await self.client.get(key)
            
            if data:
                await self.client.delete(key)
                return json.loads(data)
            
            return None
        except Exception as e:
            logger.error(f"Failed to get OAuth state: {e}")
            return None
    
    # ============================================================
    # API Key Caching
    # ============================================================
    
    async def cache_api_key(
        self,
        key_hash: str,
        data: Dict[str, Any],
        ttl: int = 300
    ) -> bool:
        """Cache API key validation result."""
        try:
            key = f"{self.PREFIX_API_KEY_CACHE}{key_hash}"
            await self.client.setex(key, ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to cache API key: {e}")
            return False
    
    async def get_cached_api_key(self, key_hash: str) -> Optional[Dict[str, Any]]:
        """Get cached API key validation result."""
        try:
            key = f"{self.PREFIX_API_KEY_CACHE}{key_hash}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get cached API key: {e}")
            return None
    
    async def invalidate_api_key_cache(self, key_hash: str) -> bool:
        """Invalidate cached API key."""
        try:
            key = f"{self.PREFIX_API_KEY_CACHE}{key_hash}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate API key cache: {e}")
            return False
    
    # ============================================================
    # User Cache
    # ============================================================
    
    async def cache_user(
        self,
        user_id: str,
        data: Dict[str, Any],
        ttl: int = 300
    ) -> bool:
        """Cache user data."""
        try:
            key = f"{self.PREFIX_USER_CACHE}{user_id}"
            await self.client.setex(key, ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to cache user: {e}")
            return False
    
    async def get_cached_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get cached user data."""
        try:
            key = f"{self.PREFIX_USER_CACHE}{user_id}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get cached user: {e}")
            return None
    
    async def invalidate_user_cache(self, user_id: str) -> bool:
        """Invalidate user cache."""
        try:
            key = f"{self.PREFIX_USER_CACHE}{user_id}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate user cache: {e}")
            return False
    
    # ============================================================
    # Permission Cache
    # ============================================================
    
    async def cache_permissions(
        self,
        user_id: str,
        permissions: List[str],
        ttl: int = 300
    ) -> bool:
        """Cache user permissions."""
        try:
            key = f"{self.PREFIX_PERMISSION_CACHE}{user_id}"
            await self.client.setex(key, ttl, json.dumps(permissions))
            return True
        except Exception as e:
            logger.error(f"Failed to cache permissions: {e}")
            return False
    
    async def get_cached_permissions(self, user_id: str) -> Optional[List[str]]:
        """Get cached user permissions."""
        try:
            key = f"{self.PREFIX_PERMISSION_CACHE}{user_id}"
            data = await self.client.get(key)
            return json.loads(data) if data else None
        except Exception as e:
            logger.error(f"Failed to get cached permissions: {e}")
            return None
    
    async def invalidate_permission_cache(self, user_id: str) -> bool:
        """Invalidate permission cache."""
        try:
            key = f"{self.PREFIX_PERMISSION_CACHE}{user_id}"
            await self.client.delete(key)
            return True
        except Exception as e:
            logger.error(f"Failed to invalidate permission cache: {e}")
            return False
    
    # ============================================================
    # Distributed Locks
    # ============================================================
    
    async def acquire_lock(
        self,
        name: str,
        timeout: int = 30,
        blocking: bool = True,
        blocking_timeout: int = 10
    ) -> Optional[str]:
        """Acquire a distributed lock."""
        import uuid
        lock_id = str(uuid.uuid4())
        key = f"{self.PREFIX_LOCK}{name}"
        
        end_time = datetime.utcnow().timestamp() + blocking_timeout
        
        while True:
            # Try to acquire lock
            acquired = await self.client.set(
                key,
                lock_id,
                ex=timeout,
                nx=True
            )
            
            if acquired:
                return lock_id
            
            if not blocking:
                return None
            
            if datetime.utcnow().timestamp() > end_time:
                return None
            
            await asyncio.sleep(0.1)
    
    async def release_lock(self, name: str, lock_id: str) -> bool:
        """Release a distributed lock."""
        key = f"{self.PREFIX_LOCK}{name}"
        
        # Use Lua script for atomic check-and-delete
        script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("del", KEYS[1])
        else
            return 0
        end
        """
        
        try:
            result = await self.client.eval(script, 1, key, lock_id)
            return result == 1
        except Exception as e:
            logger.error(f"Failed to release lock: {e}")
            return False


# Global Redis manager instance
redis_manager = RedisManager()


# Async context for importing
import asyncio
