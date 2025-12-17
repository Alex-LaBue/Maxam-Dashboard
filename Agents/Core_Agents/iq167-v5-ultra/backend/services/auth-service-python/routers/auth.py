"""
IQ-167 V5.0 ULTRA - Authentication Router
Handles login, logout, registration, and password operations.
"""

import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db_session
from services.auth_service import AuthService
from utils import jwt_manager, password_manager
from models import UserStatus

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer(auto_error=False)


# ============================================================
# Request/Response Models
# ============================================================

class LoginRequest(BaseModel):
    """Login request model."""
    email: EmailStr
    password: str = Field(..., min_length=1)
    remember_me: bool = False
    device_info: Optional[Dict[str, Any]] = None


class LoginResponse(BaseModel):
    """Login response model."""
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    refresh_expires_in: int
    session_id: str
    user: Dict[str, Any]
    mfa_required: bool = False
    mfa_token: Optional[str] = None
    mfa_method: Optional[str] = None


class MFAVerifyRequest(BaseModel):
    """MFA verification request."""
    mfa_token: str
    code: str = Field(..., min_length=6, max_length=20)
    trust_device: bool = False


class RegisterRequest(BaseModel):
    """User registration request."""
    email: EmailStr
    password: str = Field(..., min_length=12)
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)


class PasswordChangeRequest(BaseModel):
    """Password change request."""
    current_password: str
    new_password: str = Field(..., min_length=12)


class PasswordResetRequest(BaseModel):
    """Password reset request."""
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Password reset confirmation."""
    token: str
    new_password: str = Field(..., min_length=12)


class PasswordValidateRequest(BaseModel):
    """Password validation request."""
    password: str


class MessageResponse(BaseModel):
    """Simple message response."""
    message: str
    success: bool = True


# ============================================================
# Helper Functions
# ============================================================

def get_client_info(request: Request) -> tuple:
    """Extract client IP and user agent from request."""
    # Get real IP (considering proxies)
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "unknown"
    
    user_agent = request.headers.get("User-Agent", "unknown")
    
    return ip, user_agent


# ============================================================
# Endpoints
# ============================================================

@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    login_data: LoginRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Authenticate user and return tokens.
    
    Returns access token, refresh token, and user info.
    If MFA is enabled, returns mfa_required=True with mfa_token.
    """
    ip_address, user_agent = get_client_info(request)
    
    auth_service = AuthService(db)
    
    user, auth_status, details = await auth_service.authenticate_user(
        login_data.email,
        login_data.password,
        ip_address,
        user_agent
    )
    
    # Handle various authentication statuses
    if auth_status == "invalid_credentials":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    if auth_status == "account_locked":
        wait_seconds = details.get("wait_seconds", 0)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Account is locked. Try again in {wait_seconds} seconds"
        )
    
    if auth_status == "account_inactive":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive"
        )
    
    if auth_status == "account_suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended"
        )
    
    if auth_status == "email_not_verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify your email first."
        )
    
    if auth_status == "rate_limited":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later."
        )
    
    if auth_status == "mfa_required":
        return LoginResponse(
            access_token="",
            refresh_token="",
            expires_in=0,
            refresh_expires_in=0,
            session_id="",
            user={},
            mfa_required=True,
            mfa_token=details.get("mfa_token"),
            mfa_method=details.get("mfa_method")
        )
    
    if auth_status == "password_expired":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password has expired. Please reset your password."
        )
    
    # Create tokens
    device_info = login_data.device_info or {}
    tokens = await auth_service.create_tokens(user, device_info, ip_address, user_agent)
    
    return LoginResponse(**tokens)


@router.post("/mfa/verify", response_model=LoginResponse)
async def verify_mfa(
    request: Request,
    mfa_data: MFAVerifyRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Verify MFA code and complete authentication.
    """
    ip_address, user_agent = get_client_info(request)
    
    auth_service = AuthService(db)
    
    user, verify_status, details = await auth_service.verify_mfa(
        mfa_data.mfa_token,
        mfa_data.code,
        ip_address,
        user_agent,
        mfa_data.trust_device
    )
    
    if verify_status == "invalid_token":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired MFA token"
        )
    
    if verify_status == "invalid_code":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid verification code"
        )
    
    if verify_status == "too_many_attempts":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification attempts"
        )
    
    if verify_status == "user_not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Create tokens
    tokens = await auth_service.create_tokens(user, {}, ip_address, user_agent)
    
    return LoginResponse(**tokens)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Logout and invalidate current session.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    ip_address, user_agent = get_client_info(request)
    
    # Get tokens from request
    access_token = credentials.credentials
    refresh_token = request.headers.get("X-Refresh-Token", "")
    session_id = request.headers.get("X-Session-ID", "")
    
    auth_service = AuthService(db)
    
    await auth_service.logout(
        access_token,
        refresh_token,
        session_id,
        ip_address,
        user_agent
    )
    
    return MessageResponse(message="Logged out successfully")


@router.post("/logout/all", response_model=MessageResponse)
async def logout_all_sessions(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Logout from all sessions.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    # Verify token
    payload = jwt_manager.verify_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    ip_address, user_agent = get_client_info(request)
    user_id = payload.get("sub")
    
    auth_service = AuthService(db)
    
    count = await auth_service.logout_all_sessions(
        user_id,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    return MessageResponse(message=f"Logged out from {count} sessions")


@router.post("/password/change", response_model=MessageResponse)
async def change_password(
    request: Request,
    password_data: PasswordChangeRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Change password for authenticated user.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    payload = jwt_manager.verify_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    ip_address, user_agent = get_client_info(request)
    user_id = payload.get("sub")
    
    auth_service = AuthService(db)
    
    success, message = await auth_service.change_password(
        user_id,
        password_data.current_password,
        password_data.new_password,
        ip_address,
        user_agent
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return MessageResponse(message=message)


@router.post("/password/reset/request", response_model=MessageResponse)
async def request_password_reset(
    request: Request,
    reset_data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Request password reset email.
    
    Always returns success to prevent user enumeration.
    """
    ip_address, user_agent = get_client_info(request)
    
    auth_service = AuthService(db)
    
    success, token = await auth_service.request_password_reset(
        reset_data.email,
        ip_address,
        user_agent
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many reset requests. Please try again later."
        )
    
    # TODO: Send email with reset token via notification service
    # For now, log the token (remove in production)
    if token:
        logger.info(f"Password reset token for {reset_data.email}: {token}")
    
    return MessageResponse(
        message="If an account exists with this email, a reset link will be sent."
    )


@router.post("/password/reset/confirm", response_model=MessageResponse)
async def confirm_password_reset(
    request: Request,
    confirm_data: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db_session)
):
    """
    Reset password with token.
    """
    ip_address, user_agent = get_client_info(request)
    
    auth_service = AuthService(db)
    
    success, message = await auth_service.reset_password(
        confirm_data.token,
        confirm_data.new_password,
        ip_address,
        user_agent
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return MessageResponse(message=message)


@router.post("/password/validate")
async def validate_password(password_data: PasswordValidateRequest):
    """
    Validate password strength without changing it.
    
    Returns validation result and strength score.
    """
    is_valid, errors = password_manager.validate_password(password_data.password)
    score, rating = password_manager.calculate_password_strength(password_data.password)
    
    return {
        "valid": is_valid,
        "errors": errors,
        "strength": {
            "score": score,
            "rating": rating
        }
    }


@router.get("/me")
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get current authenticated user info.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    payload = jwt_manager.verify_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    return {
        "id": payload.get("sub"),
        "email": payload.get("email"),
        "roles": payload.get("roles", []),
        "permissions": payload.get("permissions", []),
        "scopes": payload.get("scopes", [])
    }
