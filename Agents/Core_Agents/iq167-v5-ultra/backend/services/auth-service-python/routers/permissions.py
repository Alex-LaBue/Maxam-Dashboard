"""
IQ-167 V5.0 ULTRA - Permissions Router
Handles permission checking and authorization.
"""

import logging
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database import get_db_session
from models import User, Role, Permission, PermissionAction
from redis_client import redis_manager
from utils import jwt_manager

logger = logging.getLogger(__name__)
router = APIRouter()
security = HTTPBearer()


# ============================================================
# Response Models
# ============================================================

class PermissionInfo(BaseModel):
    """Permission information."""
    id: str
    name: str
    display_name: Optional[str]
    description: Optional[str]
    resource: str
    action: str
    category: Optional[str]


class RoleInfo(BaseModel):
    """Role information."""
    id: str
    name: str
    display_name: Optional[str]
    description: Optional[str]
    level: int
    permissions: List[str]


class UserPermissionsResponse(BaseModel):
    """User permissions response."""
    user_id: str
    roles: List[str]
    permissions: List[str]
    effective_permissions: List[PermissionInfo]


class CheckPermissionRequest(BaseModel):
    """Permission check request."""
    resource: str
    action: str


class CheckPermissionResponse(BaseModel):
    """Permission check response."""
    allowed: bool
    resource: str
    action: str
    reason: Optional[str] = None


# ============================================================
# Helper Functions
# ============================================================

async def get_current_user_payload(
    credentials: HTTPAuthorizationCredentials
) -> dict:
    """Get current user from token."""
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
    
    return payload


# ============================================================
# Endpoints
# ============================================================

@router.get("/me", response_model=UserPermissionsResponse)
async def get_my_permissions(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get permissions for the authenticated user.
    """
    payload = await get_current_user_payload(credentials)
    user_id = payload.get("sub")
    
    # Get from cache first
    cached_permissions = await redis_manager.get_cached_permissions(user_id)
    
    if cached_permissions:
        return UserPermissionsResponse(
            user_id=user_id,
            roles=payload.get("roles", []),
            permissions=cached_permissions,
            effective_permissions=[]
        )
    
    # Get user with roles
    result = await db.execute(
        select(User)
        .options(
            selectinload(User.roles).selectinload(Role.permissions)
        )
        .where(User.id == UUID(user_id))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Aggregate permissions from all roles
    permissions_set = set()
    effective_permissions = []
    
    for role in user.roles:
        for perm in role.permissions:
            if perm.name not in permissions_set:
                permissions_set.add(perm.name)
                effective_permissions.append(
                    PermissionInfo(
                        id=str(perm.id),
                        name=perm.name,
                        display_name=perm.display_name,
                        description=perm.description,
                        resource=perm.resource,
                        action=perm.action.value,
                        category=perm.category
                    )
                )
    
    permissions_list = list(permissions_set)
    
    # Cache permissions
    await redis_manager.cache_permissions(user_id, permissions_list)
    
    return UserPermissionsResponse(
        user_id=user_id,
        roles=[role.name for role in user.roles],
        permissions=permissions_list,
        effective_permissions=effective_permissions
    )


@router.post("/check", response_model=CheckPermissionResponse)
async def check_permission(
    check_data: CheckPermissionRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Check if the authenticated user has a specific permission.
    """
    payload = await get_current_user_payload(credentials)
    user_id = payload.get("sub")
    
    # Get permissions
    permissions = await redis_manager.get_cached_permissions(user_id)
    
    if not permissions:
        # Load from database
        result = await db.execute(
            select(Permission.name)
            .join(Role.permissions)
            .join(User.roles)
            .where(User.id == UUID(user_id))
        )
        permissions = [row[0] for row in result.fetchall()]
        await redis_manager.cache_permissions(user_id, permissions)
    
    # Check specific permission
    required_permission = f"{check_data.resource}:{check_data.action}"
    
    # Check for exact match
    if required_permission in permissions:
        return CheckPermissionResponse(
            allowed=True,
            resource=check_data.resource,
            action=check_data.action
        )
    
    # Check for wildcard permissions
    wildcard_permission = f"{check_data.resource}:*"
    if wildcard_permission in permissions:
        return CheckPermissionResponse(
            allowed=True,
            resource=check_data.resource,
            action=check_data.action
        )
    
    # Check for super admin wildcard
    if "*:*" in permissions:
        return CheckPermissionResponse(
            allowed=True,
            resource=check_data.resource,
            action=check_data.action
        )
    
    return CheckPermissionResponse(
        allowed=False,
        resource=check_data.resource,
        action=check_data.action,
        reason="Permission not granted"
    )


@router.get("/roles", response_model=List[RoleInfo])
async def list_roles(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    List all available roles.
    """
    await get_current_user_payload(credentials)
    
    result = await db.execute(
        select(Role)
        .options(selectinload(Role.permissions))
        .order_by(Role.level)
    )
    roles = result.scalars().all()
    
    return [
        RoleInfo(
            id=str(role.id),
            name=role.name,
            display_name=role.display_name,
            description=role.description,
            level=role.level,
            permissions=[perm.name for perm in role.permissions]
        )
        for role in roles
    ]


@router.get("/roles/{role_name}", response_model=RoleInfo)
async def get_role(
    role_name: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    Get role details by name.
    """
    await get_current_user_payload(credentials)
    
    result = await db.execute(
        select(Role)
        .options(selectinload(Role.permissions))
        .where(Role.name == role_name)
    )
    role = result.scalar_one_or_none()
    
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Role not found"
        )
    
    return RoleInfo(
        id=str(role.id),
        name=role.name,
        display_name=role.display_name,
        description=role.description,
        level=role.level,
        permissions=[perm.name for perm in role.permissions]
    )


@router.get("/all", response_model=List[PermissionInfo])
async def list_all_permissions(
    category: Optional[str] = None,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    List all available permissions.
    """
    await get_current_user_payload(credentials)
    
    query = select(Permission)
    
    if category:
        query = query.where(Permission.category == category)
    
    query = query.order_by(Permission.resource, Permission.action)
    
    result = await db.execute(query)
    permissions = result.scalars().all()
    
    return [
        PermissionInfo(
            id=str(perm.id),
            name=perm.name,
            display_name=perm.display_name,
            description=perm.description,
            resource=perm.resource,
            action=perm.action.value,
            category=perm.category
        )
        for perm in permissions
    ]


@router.get("/categories")
async def list_permission_categories(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """
    List all permission categories.
    """
    await get_current_user_payload(credentials)
    
    result = await db.execute(
        select(Permission.category)
        .distinct()
        .where(Permission.category.isnot(None))
        .order_by(Permission.category)
    )
    
    categories = [row[0] for row in result.fetchall()]
    
    return {"categories": categories}


@router.get("/actions")
async def list_permission_actions():
    """
    List all permission action types.
    """
    return {
        "actions": [action.value for action in PermissionAction]
    }
