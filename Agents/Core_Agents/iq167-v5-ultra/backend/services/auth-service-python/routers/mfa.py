"""
IQ-167 V5.0 ULTRA - Multi-Factor Authentication Router
Handles MFA setup, verification, and management.
"""

import logging
from datetime import datetime
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db_session
from models import User, MFAMethod, SecurityEvent, SecurityEventType
from redis_client import redis_manager
from utils import jwt_manager, totp_manager, generate_qr_code_data

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


# ============================================================
# Request/Response Models
# ============================================================

class MFASetupResponse(BaseModel):
    """MFA setup response with secret and QR code."""
    secret: str
    provisioning_uri: str
    qr_code_data: Optional[str] = None
    backup_codes: List[str]


class MFAEnableRequest(BaseModel):
    """MFA enable verification request."""
    code: str = Field(..., min_length=6, max_length=6)


class MFADisableRequest(BaseModel):
    """MFA disable request."""
    password: str
    code: Optional[str] = None


class MFAVerifyRequest(BaseModel):
    """MFA code verification request."""
    code: str = Field(..., min_length=6, max_length=20)


class BackupCodesResponse(BaseModel):
    """Backup codes response."""
    backup_codes: List[str]
    generated_at: str


class MFAStatusResponse(BaseModel):
    """MFA status response."""
    enabled: bool
    method: Optional[str] = None
    backup_codes_remaining: int = 0
    last_verified: Optional[str] = None


class MessageResponse(BaseModel):
    """Simple message response."""
    message: str
    success: bool = True


# ============================================================
# Helper Functions
# ============================================================

def get_client_info(request: Request) -> tuple:
    """Extract client IP and user agent from request."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "unknown"
    
    user_agent = request.headers.get("User-Agent", "unknown")
    
    return ip, user_agent


async def get_current_user(
    credentials: HTTPAuthorizationCredentials,
    db: AsyncSession
) -> User:
    """Get current authenticated user."""
    payload = jwt_manager.verify_access_token(credentials.credentials)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    
    user_id = payload.get("sub")
    
    result = await db.execute(
        select(User).where(User.id == UUID(user_id))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


async def log_security_event(
    db: AsyncSession,
    user_id: UUID,
    event_type: SecurityEventType,
    ip_address: str,
    user_agent: str,
    details: dict = None
):
    """Log a security event."""
    event = SecurityEvent(
        user_id=user_id,
        event_type=event_type,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details or {}
    )
    db.add(event)


# ============================================================
# Endpoints
# ============================================================

@router.get("/status", response_model=MFAStatusResponse)
async def get_mfa_status(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get current MFA status for authenticated user.
    """
    user = await get_current_user(credentials, db)
    
    backup_codes_count = 0
    if user.mfa_backup_codes:
        backup_codes_count = len(user.mfa_backup_codes)
    
    return MFAStatusResponse(
        enabled=user.mfa_enabled,
        method=user.mfa_method.value if user.mfa_method else None,
        backup_codes_remaining=backup_codes_count
    )


@router.post("/setup", response_model=MFASetupResponse)
async def setup_mfa(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Initialize MFA setup (generate secret and QR code).
    
    Returns the TOTP secret, provisioning URI, QR code, and backup codes.
    MFA is not enabled until /enable is called with a valid code.
    """
    user = await get_current_user(credentials, db)
    
    if user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is already enabled"
        )
    
    # Generate new secret
    secret = totp_manager.generate_secret()
    
    # Generate provisioning URI
    provisioning_uri = totp_manager.get_provisioning_uri(
        secret,
        user.email,
        settings.MFA_ISSUER_NAME
    )
    
    # Generate QR code
    qr_code_data = generate_qr_code_data(provisioning_uri)
    
    # Generate backup codes
    backup_codes = totp_manager.generate_backup_codes()
    
    # Store secret temporarily (not enabled yet)
    # Hash backup codes for storage
    hashed_backup_codes = [totp_manager.hash_backup_code(code) for code in backup_codes]
    
    user.mfa_secret = secret
    user.mfa_method = MFAMethod.TOTP
    user.mfa_backup_codes = hashed_backup_codes
    
    await db.commit()
    
    return MFASetupResponse(
        secret=secret,
        provisioning_uri=provisioning_uri,
        qr_code_data=qr_code_data,
        backup_codes=backup_codes
    )


@router.post("/enable", response_model=MessageResponse)
async def enable_mfa(
    request: Request,
    enable_data: MFAEnableRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Enable MFA after verifying the setup code.
    
    Must be called after /setup with a valid TOTP code.
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    if user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is already enabled"
        )
    
    if not user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA setup not initiated. Call /setup first."
        )
    
    # Verify the code
    is_valid, _ = totp_manager.verify_totp(user.mfa_secret, enable_data.code)
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code"
        )
    
    # Enable MFA
    user.mfa_enabled = True
    
    await log_security_event(
        db, user.id, SecurityEventType.MFA_ENABLED,
        ip_address, user_agent, {"method": "totp"}
    )
    
    await db.commit()
    
    # Invalidate permission cache
    await redis_manager.invalidate_permission_cache(str(user.id))
    
    return MessageResponse(message="MFA enabled successfully")


@router.post("/disable", response_model=MessageResponse)
async def disable_mfa(
    request: Request,
    disable_data: MFADisableRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Disable MFA for the user.
    
    Requires password verification and optionally a valid TOTP code.
    """
    from utils import password_manager
    
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    if not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not enabled"
        )
    
    # Verify password
    if not password_manager.verify_password(disable_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid password"
        )
    
    # Optionally verify TOTP code if provided
    if disable_data.code:
        is_valid, _ = totp_manager.verify_totp(user.mfa_secret, disable_data.code)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification code"
            )
    
    # Disable MFA
    user.mfa_enabled = False
    user.mfa_secret = None
    user.mfa_method = None
    user.mfa_backup_codes = None
    
    await log_security_event(
        db, user.id, SecurityEventType.MFA_DISABLED,
        ip_address, user_agent, {}
    )
    
    await db.commit()
    
    return MessageResponse(message="MFA disabled successfully")


@router.post("/verify", response_model=MessageResponse)
async def verify_mfa_code(
    request: Request,
    verify_data: MFAVerifyRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Verify a TOTP code (for testing purposes).
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    if not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not enabled"
        )
    
    # Check rate limiting
    mfa_attempts = await redis_manager.get_mfa_attempts(str(user.id))
    if mfa_attempts >= settings.RATE_LIMIT_MFA_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification attempts"
        )
    
    # Try TOTP verification
    is_valid, _ = totp_manager.verify_totp(user.mfa_secret, verify_data.code)
    
    if not is_valid:
        # Try backup code
        is_valid, index = totp_manager.verify_backup_code(
            verify_data.code,
            user.mfa_backup_codes or []
        )
        
        if is_valid and user.mfa_backup_codes:
            # Remove used backup code
            user.mfa_backup_codes = [
                c for i, c in enumerate(user.mfa_backup_codes) if i != index
            ]
            await db.commit()
    
    if not is_valid:
        await redis_manager.record_mfa_attempt(str(user.id), False)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code"
        )
    
    await redis_manager.clear_mfa_attempts(str(user.id))
    
    await log_security_event(
        db, user.id, SecurityEventType.MFA_VERIFIED,
        ip_address, user_agent, {}
    )
    
    await db.commit()
    
    return MessageResponse(message="Code verified successfully")


@router.post("/backup-codes/regenerate", response_model=BackupCodesResponse)
async def regenerate_backup_codes(
    request: Request,
    verify_data: MFAVerifyRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Regenerate backup codes.
    
    Requires valid TOTP code. Old backup codes are invalidated.
    """
    ip_address, user_agent = get_client_info(request)
    user = await get_current_user(credentials, db)
    
    if not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA is not enabled"
        )
    
    # Verify current TOTP code
    is_valid, _ = totp_manager.verify_totp(user.mfa_secret, verify_data.code)
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code"
        )
    
    # Generate new backup codes
    backup_codes = totp_manager.generate_backup_codes()
    hashed_backup_codes = [totp_manager.hash_backup_code(code) for code in backup_codes]
    
    user.mfa_backup_codes = hashed_backup_codes
    
    await log_security_event(
        db, user.id, SecurityEventType.MFA_ENABLED,
        ip_address, user_agent, {"action": "backup_codes_regenerated"}
    )
    
    await db.commit()
    
    return BackupCodesResponse(
        backup_codes=backup_codes,
        generated_at=datetime.utcnow().isoformat()
    )


@router.get("/backup-codes/remaining")
async def get_backup_codes_remaining(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get the number of remaining backup codes.
    """
    user = await get_current_user(credentials, db)
    
    count = len(user.mfa_backup_codes) if user.mfa_backup_codes else 0
    
    return {
        "remaining": count,
        "total": settings.MFA_BACKUP_CODES_COUNT
    }


@router.get("/totp/remaining-time")
async def get_totp_remaining_time():
    """
    Get seconds remaining until current TOTP code expires.
    """
    remaining = totp_manager.get_remaining_time()
    
    return {
        "remaining_seconds": remaining,
        "interval": settings.MFA_TOTP_INTERVAL
    }
