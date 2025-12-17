"""
IQ-167 V5.0 ULTRA - JWT Token Management Utilities
"""

import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
from uuid import uuid4

import jwt
from jwt.exceptions import InvalidTokenError, ExpiredSignatureError

from config import settings

logger = logging.getLogger(__name__)


class JWTManager:
    """JWT token management for authentication."""
    
    def __init__(self):
        self.secret_key = settings.JWT_SECRET_KEY
        self.algorithm = settings.JWT_ALGORITHM
        self.issuer = settings.JWT_ISSUER
        self.audience = settings.JWT_AUDIENCE
        self.access_token_expire_minutes = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
        self.refresh_token_expire_days = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS
    
    def create_access_token(
        self,
        user_id: str,
        email: str,
        roles: list[str] = None,
        permissions: list[str] = None,
        scopes: list[str] = None,
        additional_claims: Dict[str, Any] = None
    ) -> Tuple[str, str, datetime]:
        """
        Create a new access token.
        Returns (token, jti, expires_at).
        """
        jti = str(uuid4())
        now = datetime.utcnow()
        expires_at = now + timedelta(minutes=self.access_token_expire_minutes)
        
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": user_id,
            "email": email,
            "jti": jti,
            "type": "access",
            "iat": now,
            "exp": expires_at,
            "roles": roles or [],
            "permissions": permissions or [],
            "scopes": scopes or [],
        }
        
        if additional_claims:
            payload.update(additional_claims)
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, jti, expires_at
    
    def create_refresh_token(
        self,
        user_id: str,
        device_id: str = None,
        token_family: str = None
    ) -> Tuple[str, str, str, datetime]:
        """
        Create a new refresh token.
        Returns (token, jti, token_family, expires_at).
        """
        jti = str(uuid4())
        token_family = token_family or str(uuid4())
        now = datetime.utcnow()
        expires_at = now + timedelta(days=self.refresh_token_expire_days)
        
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": user_id,
            "jti": jti,
            "type": "refresh",
            "family": token_family,
            "device_id": device_id,
            "iat": now,
            "exp": expires_at,
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, jti, token_family, expires_at
    
    def create_mfa_temp_token(
        self,
        user_id: str,
        email: str,
        mfa_method: str
    ) -> Tuple[str, str, datetime]:
        """
        Create a temporary token for MFA verification.
        Returns (token, jti, expires_at).
        """
        jti = str(uuid4())
        now = datetime.utcnow()
        expires_at = now + timedelta(minutes=5)  # 5 minute validity
        
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": user_id,
            "email": email,
            "jti": jti,
            "type": "mfa_temp",
            "mfa_method": mfa_method,
            "iat": now,
            "exp": expires_at,
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, jti, expires_at
    
    def create_password_reset_token(
        self,
        user_id: str,
        email: str
    ) -> Tuple[str, str, datetime]:
        """
        Create a password reset token.
        Returns (token, jti, expires_at).
        """
        jti = str(uuid4())
        now = datetime.utcnow()
        expires_at = now + timedelta(seconds=settings.PASSWORD_RESET_EXPIRY)
        
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": user_id,
            "email": email,
            "jti": jti,
            "type": "password_reset",
            "iat": now,
            "exp": expires_at,
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, jti, expires_at
    
    def create_email_verification_token(
        self,
        user_id: str,
        email: str
    ) -> Tuple[str, str, datetime]:
        """
        Create an email verification token.
        Returns (token, jti, expires_at).
        """
        jti = str(uuid4())
        now = datetime.utcnow()
        expires_at = now + timedelta(seconds=settings.EMAIL_VERIFICATION_EXPIRY)
        
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": user_id,
            "email": email,
            "jti": jti,
            "type": "email_verification",
            "iat": now,
            "exp": expires_at,
        }
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, jti, expires_at
    
    def decode_token(
        self,
        token: str,
        expected_type: str = None,
        verify_exp: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Decode and validate a JWT token.
        Returns payload if valid, None if invalid.
        """
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                issuer=self.issuer,
                audience=self.audience,
                options={"verify_exp": verify_exp}
            )
            
            # Verify token type if specified
            if expected_type and payload.get("type") != expected_type:
                logger.warning(f"Token type mismatch: expected {expected_type}, got {payload.get('type')}")
                return None
            
            return payload
            
        except ExpiredSignatureError:
            logger.debug("Token has expired")
            return None
        except InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None
        except Exception as e:
            logger.error(f"Token decode error: {e}")
            return None
    
    def verify_access_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode an access token."""
        return self.decode_token(token, expected_type="access")
    
    def verify_refresh_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode a refresh token."""
        return self.decode_token(token, expected_type="refresh")
    
    def verify_mfa_temp_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode an MFA temporary token."""
        return self.decode_token(token, expected_type="mfa_temp")
    
    def verify_password_reset_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode a password reset token."""
        return self.decode_token(token, expected_type="password_reset")
    
    def verify_email_verification_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode an email verification token."""
        return self.decode_token(token, expected_type="email_verification")
    
    def get_token_jti(self, token: str) -> Optional[str]:
        """Extract JTI from token without full verification."""
        try:
            # Decode without verification to get JTI
            payload = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False}
            )
            return payload.get("jti")
        except Exception:
            return None
    
    def get_token_expiry(self, token: str) -> Optional[datetime]:
        """Extract expiry from token without full verification."""
        try:
            payload = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False}
            )
            exp = payload.get("exp")
            if exp:
                return datetime.utcfromtimestamp(exp)
            return None
        except Exception:
            return None
    
    def create_oauth_id_token(
        self,
        user_id: str,
        email: str,
        client_id: str,
        nonce: str = None,
        auth_time: datetime = None,
        additional_claims: Dict[str, Any] = None
    ) -> Tuple[str, datetime]:
        """
        Create an OpenID Connect ID token.
        Returns (token, expires_at).
        """
        now = datetime.utcnow()
        expires_at = now + timedelta(minutes=self.access_token_expire_minutes)
        
        payload = {
            "iss": self.issuer,
            "sub": user_id,
            "aud": client_id,
            "email": email,
            "iat": now,
            "exp": expires_at,
            "auth_time": int((auth_time or now).timestamp()),
        }
        
        if nonce:
            payload["nonce"] = nonce
        
        if additional_claims:
            payload.update(additional_claims)
        
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token, expires_at


# Global JWT manager instance
jwt_manager = JWTManager()


def generate_secure_token(length: int = 32) -> str:
    """Generate a cryptographically secure random token."""
    return secrets.token_urlsafe(length)


def generate_api_key_token() -> str:
    """Generate an API key token with prefix."""
    key = secrets.token_bytes(settings.API_KEY_LENGTH)
    return f"{settings.API_KEY_PREFIX}{key.hex()}"
