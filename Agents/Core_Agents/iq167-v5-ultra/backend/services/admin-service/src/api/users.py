"""
IQ-167 V5.0 ULTRA - Admin Service Users Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field, EmailStr

from src.models import UserStatus
from src.services.user_service import UserService
from src.core.encryption import PasswordHasher, EncryptionService

router = APIRouter()


# ==================== Request/Response Models ====================

class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=12)
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    timezone: str = "UTC"
    roles: Optional[List[str]] = None


class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    timezone: Optional[str] = None
    locale: Optional[str] = None
    status: Optional[UserStatus] = None
    metadata: Optional[Dict[str, Any]] = None
    preferences: Optional[Dict[str, Any]] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=12)


class PasswordReset(BaseModel):
    new_password: str = Field(..., min_length=12)
    force_change: bool = True


class RoleAssignment(BaseModel):
    role_name: str
    expires_at: Optional[datetime] = None
    scope: Optional[Dict[str, Any]] = None


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    permissions: Optional[List[str]] = None
    scopes: Optional[List[str]] = None
    ip_whitelist: Optional[List[str]] = None
    expires_at: Optional[datetime] = None
    rate_limit: int = 1000


def get_user_service(request: Request) -> UserService:
    """Get user service from app state."""
    return UserService(
        session_factory=request.app.state.db_session_factory,
        redis=request.app.state.redis,
        password_hasher=PasswordHasher(),
        encryption_service=request.app.state.encryption_service,
        audit_service=request.app.state.audit_service
    )


# ==================== Endpoints ====================

@router.get("")
async def list_users(
    request: Request,
    status: Optional[UserStatus] = None,
    role: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100)
):
    """List users with filtering and pagination."""
    user_service = get_user_service(request)
    
    result = await user_service.get_users(
        status=status,
        role=role,
        search=search,
        page=page,
        page_size=page_size
    )
    
    return result


@router.post("")
async def create_user(
    user: UserCreate,
    request: Request
):
    """Create a new user."""
    user_service = get_user_service(request)
    created_by = getattr(request.state, 'user_id', None)
    
    try:
        result = await user_service.create_user(
            email=user.email,
            username=user.username,
            password=user.password,
            first_name=user.first_name,
            last_name=user.last_name,
            roles=user.roles,
            created_by=created_by,
            phone=user.phone,
            timezone=user.timezone
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{user_id}")
async def get_user(
    user_id: str,
    request: Request
):
    """Get a specific user by ID."""
    user_service = get_user_service(request)
    
    user = await user_service.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return user


@router.put("/{user_id}")
async def update_user(
    user_id: str,
    update: UserUpdate,
    request: Request
):
    """Update user information."""
    user_service = get_user_service(request)
    updated_by = getattr(request.state, 'user_id', None)
    
    try:
        result = await user_service.update_user(
            user_id=user_id,
            updated_by=updated_by,
            **update.model_dump(exclude_none=True)
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    request: Request,
    hard_delete: bool = False
):
    """Delete a user (soft delete by default)."""
    user_service = get_user_service(request)
    deleted_by = getattr(request.state, 'user_id', None)
    
    success = await user_service.delete_user(
        user_id=user_id,
        deleted_by=deleted_by,
        hard_delete=hard_delete
    )
    
    if not success:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {"message": "User deleted successfully"}


# ==================== Password Management ====================

@router.post("/{user_id}/password/change")
async def change_password(
    user_id: str,
    password_change: PasswordChange,
    request: Request
):
    """Change user password (requires current password)."""
    user_service = get_user_service(request)
    ip_address = getattr(request.state, 'client_ip', None)
    
    try:
        await user_service.change_password(
            user_id=user_id,
            current_password=password_change.current_password,
            new_password=password_change.new_password,
            ip_address=ip_address
        )
        return {"message": "Password changed successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{user_id}/password/reset")
async def reset_password(
    user_id: str,
    password_reset: PasswordReset,
    request: Request
):
    """Admin reset of user password."""
    user_service = get_user_service(request)
    reset_by = getattr(request.state, 'user_id', None)
    
    try:
        await user_service.reset_password(
            user_id=user_id,
            new_password=password_reset.new_password,
            reset_by=reset_by,
            force_change=password_reset.force_change
        )
        return {"message": "Password reset successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ==================== Role Management ====================

@router.post("/{user_id}/roles")
async def assign_role(
    user_id: str,
    assignment: RoleAssignment,
    request: Request
):
    """Assign a role to a user."""
    user_service = get_user_service(request)
    assigned_by = getattr(request.state, 'user_id', None)
    
    try:
        await user_service.assign_role(
            user_id=user_id,
            role_name=assignment.role_name,
            assigned_by=assigned_by,
            expires_at=assignment.expires_at,
            scope=assignment.scope
        )
        return {"message": f"Role '{assignment.role_name}' assigned successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{user_id}/roles/{role_name}")
async def remove_role(
    user_id: str,
    role_name: str,
    request: Request
):
    """Remove a role from a user."""
    user_service = get_user_service(request)
    removed_by = getattr(request.state, 'user_id', None)
    
    try:
        await user_service.remove_role(
            user_id=user_id,
            role_name=role_name,
            removed_by=removed_by
        )
        return {"message": f"Role '{role_name}' removed successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{user_id}/permissions")
async def get_user_permissions(
    user_id: str,
    request: Request
):
    """Get all permissions for a user."""
    user_service = get_user_service(request)
    
    permissions = await user_service.get_user_permissions(user_id)
    
    return {
        "user_id": user_id,
        "permissions": permissions
    }


# ==================== API Keys ====================

@router.get("/{user_id}/api-keys")
async def list_api_keys(
    user_id: str,
    request: Request
):
    """List all API keys for a user."""
    user_service = get_user_service(request)
    
    keys = await user_service.get_user_api_keys(user_id)
    
    return {
        "items": keys,
        "total": len(keys)
    }


@router.post("/{user_id}/api-keys")
async def create_api_key(
    user_id: str,
    key_create: ApiKeyCreate,
    request: Request
):
    """Create a new API key for a user."""
    user_service = get_user_service(request)
    
    try:
        full_key, key_data = await user_service.create_api_key(
            user_id=user_id,
            name=key_create.name,
            permissions=key_create.permissions,
            scopes=key_create.scopes,
            ip_whitelist=key_create.ip_whitelist,
            expires_at=key_create.expires_at,
            rate_limit=key_create.rate_limit
        )
        
        return {
            "api_key": full_key,  # Only shown once!
            "key_data": key_data,
            "warning": "Store this API key securely. It will not be shown again."
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{user_id}/api-keys/{key_id}")
async def revoke_api_key(
    user_id: str,
    key_id: str,
    request: Request
):
    """Revoke an API key."""
    user_service = get_user_service(request)
    revoked_by = getattr(request.state, 'user_id', None)
    
    success = await user_service.revoke_api_key(key_id, revoked_by)
    
    if not success:
        raise HTTPException(status_code=404, detail="API key not found")
    
    return {"message": "API key revoked successfully"}


# ==================== Sessions ====================

@router.get("/{user_id}/sessions")
async def list_user_sessions(
    user_id: str,
    request: Request
):
    """List active sessions for a user."""
    redis = request.app.state.redis
    
    sessions = await redis.get_user_sessions(user_id)
    
    return {
        "user_id": user_id,
        "sessions": sessions,
        "total": len(sessions)
    }


@router.delete("/{user_id}/sessions")
async def invalidate_user_sessions(
    user_id: str,
    request: Request
):
    """Invalidate all sessions for a user."""
    redis = request.app.state.redis
    
    count = await redis.invalidate_user_sessions(user_id)
    
    return {
        "message": f"Invalidated {count} sessions",
        "sessions_invalidated": count
    }
