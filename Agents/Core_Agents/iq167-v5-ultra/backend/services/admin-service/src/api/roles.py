"""
IQ-167 V5.0 ULTRA - Admin Service Roles Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Role, Permission, UserRoleAssignment

router = APIRouter()


# ==================== Request/Response Models ====================

class RoleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    display_name: Optional[str] = None
    description: Optional[str] = None
    permissions: List[str] = []
    parent_role_id: Optional[str] = None
    level: int = 0


class RoleUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    permissions: Optional[List[str]] = None
    level: Optional[int] = None


class PermissionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    display_name: Optional[str] = None
    description: Optional[str] = None
    category: str
    action: str
    resource: str


# ==================== Role Endpoints ====================

@router.get("")
async def list_roles(request: Request):
    """List all roles."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(Role).order_by(Role.level.desc(), Role.name)
        )
        roles = result.scalars().all()
        
        return {
            "items": [_serialize_role(r) for r in roles],
            "total": len(roles)
        }


@router.post("")
async def create_role(
    role: RoleCreate,
    request: Request
):
    """Create a new role."""
    async with request.app.state.db_session_factory() as session:
        # Check for existing
        existing = await session.execute(
            select(Role).where(Role.name == role.name)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"Role '{role.name}' already exists")
        
        new_role = Role(
            name=role.name,
            display_name=role.display_name or role.name.replace("_", " ").title(),
            description=role.description,
            permissions=role.permissions,
            parent_role_id=role.parent_role_id,
            level=role.level
        )
        session.add(new_role)
        await session.commit()
        await session.refresh(new_role)
        
        return _serialize_role(new_role)


@router.get("/{role_id}")
async def get_role(
    role_id: str,
    request: Request
):
    """Get a specific role."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(Role).where(Role.id == role_id)
        )
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(status_code=404, detail="Role not found")
        
        return _serialize_role(role)


@router.put("/{role_id}")
async def update_role(
    role_id: str,
    update: RoleUpdate,
    request: Request
):
    """Update a role."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(Role).where(Role.id == role_id)
        )
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(status_code=404, detail="Role not found")
        
        if role.is_system_role:
            raise HTTPException(status_code=400, detail="Cannot modify system role")
        
        if update.display_name is not None:
            role.display_name = update.display_name
        if update.description is not None:
            role.description = update.description
        if update.permissions is not None:
            role.permissions = update.permissions
        if update.level is not None:
            role.level = update.level
        
        role.updated_at = datetime.utcnow()
        
        await session.commit()
        await session.refresh(role)
        
        return _serialize_role(role)


@router.delete("/{role_id}")
async def delete_role(
    role_id: str,
    request: Request
):
    """Delete a role."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(Role).where(Role.id == role_id)
        )
        role = result.scalar_one_or_none()
        
        if not role:
            raise HTTPException(status_code=404, detail="Role not found")
        
        if role.is_system_role:
            raise HTTPException(status_code=400, detail="Cannot delete system role")
        
        # Check if role is in use
        usage_result = await session.execute(
            select(func.count(UserRoleAssignment.id)).where(
                UserRoleAssignment.role_id == role_id
            )
        )
        usage_count = usage_result.scalar()
        
        if usage_count > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot delete role: assigned to {usage_count} users"
            )
        
        await session.delete(role)
        await session.commit()
        
        return {"message": f"Role '{role.name}' deleted"}


@router.get("/{role_id}/users")
async def get_role_users(
    role_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100)
):
    """Get users assigned to a role."""
    async with request.app.state.db_session_factory() as session:
        from src.models import User
        
        # Get total count
        count_result = await session.execute(
            select(func.count(UserRoleAssignment.id)).where(
                UserRoleAssignment.role_id == role_id
            )
        )
        total = count_result.scalar()
        
        # Get users
        result = await session.execute(
            select(User)
            .join(UserRoleAssignment)
            .where(UserRoleAssignment.role_id == role_id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        users = result.scalars().all()
        
        return {
            "items": [
                {
                    "id": str(u.id),
                    "email": u.email,
                    "username": u.username,
                    "first_name": u.first_name,
                    "last_name": u.last_name,
                    "status": u.status.value
                }
                for u in users
            ],
            "total": total,
            "page": page,
            "page_size": page_size
        }


# ==================== Permission Endpoints ====================

@router.get("/permissions/all")
async def list_permissions(request: Request):
    """List all available permissions."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(Permission).order_by(Permission.category, Permission.name)
        )
        permissions = result.scalars().all()
        
        # Group by category
        by_category = {}
        for p in permissions:
            if p.category not in by_category:
                by_category[p.category] = []
            by_category[p.category].append({
                "name": p.name,
                "display_name": p.display_name,
                "description": p.description,
                "action": p.action,
                "resource": p.resource
            })
        
        return {
            "permissions": by_category,
            "total": len(permissions)
        }


@router.post("/permissions")
async def create_permission(
    permission: PermissionCreate,
    request: Request
):
    """Create a new permission."""
    async with request.app.state.db_session_factory() as session:
        existing = await session.execute(
            select(Permission).where(Permission.name == permission.name)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"Permission '{permission.name}' already exists")
        
        new_permission = Permission(
            name=permission.name,
            display_name=permission.display_name or permission.name.replace("_", " ").title(),
            description=permission.description,
            category=permission.category,
            action=permission.action,
            resource=permission.resource
        )
        session.add(new_permission)
        await session.commit()
        await session.refresh(new_permission)
        
        return {
            "id": str(new_permission.id),
            "name": new_permission.name,
            "display_name": new_permission.display_name,
            "description": new_permission.description,
            "category": new_permission.category,
            "action": new_permission.action,
            "resource": new_permission.resource
        }


def _serialize_role(role: Role) -> Dict[str, Any]:
    """Serialize role for API response."""
    return {
        "id": str(role.id),
        "name": role.name,
        "display_name": role.display_name,
        "description": role.description,
        "permissions": role.permissions,
        "level": role.level,
        "is_system_role": role.is_system_role,
        "is_default": role.is_default,
        "parent_role_id": str(role.parent_role_id) if role.parent_role_id else None,
        "created_at": role.created_at.isoformat(),
        "updated_at": role.updated_at.isoformat() if role.updated_at else None
    }
