"""
IQ-167 V5.0 ULTRA - Admin Users Router

User management endpoints for admin accounts.
"""

import uuid
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from config import get_settings, ADMIN_ROLES, PERMISSIONS
from database import get_db
from models import AdminUser, AdminSession

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class AdminUserCreate(BaseModel):
    """Admin user creation schema."""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8)
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    role: str = Field(default="viewer")


class AdminUserUpdate(BaseModel):
    """Admin user update schema."""
    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    display_name: Optional[str] = Field(None, max_length=200)
    avatar_url: Optional[str] = Field(None, max_length=500)
    role: Optional[str] = None
    permissions: Optional[List[str]] = None
    is_active: Optional[bool] = None


class PasswordChange(BaseModel):
    """Password change schema."""
    current_password: str
    new_password: str = Field(..., min_length=8)


class LoginRequest(BaseModel):
    """Login request schema."""
    username: str
    password: str


# =============================================================================
# Helper Functions
# =============================================================================

def hash_password(password: str) -> str:
    """Hash a password."""
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
    return f"{salt}:{hashed.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its hash."""
    try:
        salt, hashed = password_hash.split(":")
        check_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100000)
        return check_hash.hex() == hashed
    except:
        return False


# =============================================================================
# User CRUD Endpoints
# =============================================================================

@router.get("")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    role: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all admin users with filtering."""
    query = select(AdminUser)
    
    # Apply filters
    if search:
        query = query.where(
            or_(
                AdminUser.username.ilike(f"%{search}%"),
                AdminUser.email.ilike(f"%{search}%"),
                AdminUser.first_name.ilike(f"%{search}%"),
                AdminUser.last_name.ilike(f"%{search}%")
            )
        )
    
    if role:
        query = query.where(AdminUser.role == role)
    
    if is_active is not None:
        query = query.where(AdminUser.is_active == is_active)
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(AdminUser.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    users = result.scalars().all()
    
    return {
        "users": [
            {
                "id": str(u.id),
                "username": u.username,
                "email": u.email,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "display_name": u.display_name,
                "role": u.role,
                "is_active": u.is_active,
                "is_verified": u.is_verified,
                "is_locked": u.is_locked,
                "mfa_enabled": u.mfa_enabled,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat()
            }
            for u in users
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.post("")
async def create_user(
    user_data: AdminUserCreate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new admin user."""
    # Check if username exists
    existing = await db.execute(
        select(AdminUser).where(
            or_(
                AdminUser.username == user_data.username,
                AdminUser.email == user_data.email
            )
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username or email already exists")
    
    # Validate role
    if user_data.role not in ADMIN_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Valid roles: {list(ADMIN_ROLES.keys())}")
    
    # Get default permissions for role
    role_permissions = ADMIN_ROLES[user_data.role]["permissions"]
    
    new_user = AdminUser(
        id=str(uuid.uuid4()),
        username=user_data.username,
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        role=user_data.role,
        permissions=role_permissions if role_permissions != ["*"] else []
    )
    
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    return {
        "message": "User created successfully",
        "user": {
            "id": str(new_user.id),
            "username": new_user.username,
            "email": new_user.email,
            "role": new_user.role
        }
    }


@router.get("/roles")
async def list_roles() -> Dict[str, Any]:
    """List available admin roles."""
    return {
        "roles": [
            {
                "id": role_id,
                "name": role_info["name"],
                "description": role_info["description"],
                "level": role_info["level"],
                "permissions": role_info["permissions"]
            }
            for role_id, role_info in ADMIN_ROLES.items()
        ]
    }


@router.get("/permissions")
async def list_permissions() -> Dict[str, Any]:
    """List available permissions."""
    return {
        "permissions": [
            {
                "id": perm_id,
                "name": perm_info["name"],
                "description": perm_info["description"]
            }
            for perm_id, perm_info in PERMISSIONS.items()
        ]
    }


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get a specific admin user."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {
        "user": {
            "id": str(user.id),
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "avatar_url": user.avatar_url,
            "role": user.role,
            "permissions": user.permissions,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "is_locked": user.is_locked,
            "lock_reason": user.lock_reason,
            "mfa_enabled": user.mfa_enabled,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "last_login_ip": user.last_login_ip,
            "last_activity_at": user.last_activity_at.isoformat() if user.last_activity_at else None,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat()
        }
    }


@router.put("/{user_id}")
async def update_user(
    user_id: str,
    update_data: AdminUserUpdate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update an admin user."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if update_data.first_name is not None:
        user.first_name = update_data.first_name
    if update_data.last_name is not None:
        user.last_name = update_data.last_name
    if update_data.display_name is not None:
        user.display_name = update_data.display_name
    if update_data.avatar_url is not None:
        user.avatar_url = update_data.avatar_url
    if update_data.role is not None:
        if update_data.role not in ADMIN_ROLES:
            raise HTTPException(status_code=400, detail="Invalid role")
        user.role = update_data.role
    if update_data.permissions is not None:
        user.permissions = update_data.permissions
    if update_data.is_active is not None:
        user.is_active = update_data.is_active
    
    await db.commit()
    await db.refresh(user)
    
    return {
        "message": "User updated successfully",
        "user": {
            "id": str(user.id),
            "username": user.username,
            "role": user.role,
            "is_active": user.is_active
        }
    }


@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete an admin user."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    await db.delete(user)
    await db.commit()
    
    return {"message": "User deleted successfully"}


# =============================================================================
# User Actions
# =============================================================================

@router.post("/{user_id}/lock")
async def lock_user(
    user_id: str,
    reason: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Lock a user account."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_locked = True
    user.lock_reason = reason
    
    await db.commit()
    
    return {"message": "User locked successfully"}


@router.post("/{user_id}/unlock")
async def unlock_user(
    user_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Unlock a user account."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_locked = False
    user.lock_reason = None
    user.failed_login_attempts = 0
    
    await db.commit()
    
    return {"message": "User unlocked successfully"}


@router.post("/{user_id}/reset-password")
async def reset_password(
    user_id: str,
    new_password: str = Query(..., min_length=8),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Reset user password (admin action)."""
    result = await db.execute(
        select(AdminUser).where(AdminUser.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.password_hash = hash_password(new_password)
    user.password_changed_at = datetime.utcnow()
    user.failed_login_attempts = 0
    
    await db.commit()
    
    return {"message": "Password reset successfully"}


@router.get("/{user_id}/sessions")
async def get_user_sessions(
    user_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get user's active sessions."""
    result = await db.execute(
        select(AdminSession)
        .where(
            AdminSession.user_id == user_id,
            AdminSession.is_active == True
        )
        .order_by(AdminSession.last_activity_at.desc())
    )
    sessions = result.scalars().all()
    
    return {
        "sessions": [
            {
                "id": str(s.id),
                "ip_address": s.ip_address,
                "user_agent": s.user_agent,
                "expires_at": s.expires_at.isoformat(),
                "last_activity_at": s.last_activity_at.isoformat(),
                "created_at": s.created_at.isoformat()
            }
            for s in sessions
        ],
        "total": len(sessions)
    }


@router.delete("/{user_id}/sessions")
async def revoke_user_sessions(
    user_id: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Revoke all user sessions."""
    result = await db.execute(
        select(AdminSession)
        .where(
            AdminSession.user_id == user_id,
            AdminSession.is_active == True
        )
    )
    sessions = result.scalars().all()
    
    for session in sessions:
        session.is_active = False
    
    await db.commit()
    
    return {"message": f"Revoked {len(sessions)} sessions"}


# =============================================================================
# User Statistics
# =============================================================================

@router.get("/stats/overview")
async def get_user_stats(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get user statistics."""
    # Total users
    total_result = await db.execute(select(func.count(AdminUser.id)))
    total = total_result.scalar()
    
    # By role
    role_result = await db.execute(
        select(AdminUser.role, func.count(AdminUser.id))
        .group_by(AdminUser.role)
    )
    by_role = dict(role_result.all())
    
    # Active/inactive
    active_result = await db.execute(
        select(func.count(AdminUser.id)).where(AdminUser.is_active == True)
    )
    active = active_result.scalar()
    
    # Locked
    locked_result = await db.execute(
        select(func.count(AdminUser.id)).where(AdminUser.is_locked == True)
    )
    locked = locked_result.scalar()
    
    # MFA enabled
    mfa_result = await db.execute(
        select(func.count(AdminUser.id)).where(AdminUser.mfa_enabled == True)
    )
    mfa_enabled = mfa_result.scalar()
    
    return {
        "stats": {
            "total_users": total,
            "active_users": active,
            "inactive_users": total - active,
            "locked_users": locked,
            "mfa_enabled": mfa_enabled,
            "by_role": by_role
        }
    }
