"""
IQ-167 V5.0 ULTRA - Configuration Router

System configuration management endpoints.
"""

import uuid
import json
from datetime import datetime
from typing import Dict, Any, List, Optional, Union

from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from config import get_settings
from database import get_db
from models import SystemConfig, AuditLog

router = APIRouter()
settings = get_settings()


# =============================================================================
# Schemas
# =============================================================================

class ConfigCreate(BaseModel):
    """Configuration creation schema."""
    key: str = Field(..., min_length=1, max_length=200)
    value: str
    value_type: str = Field(default="string", pattern="^(string|int|float|bool|json)$")
    category: str = Field(default="general", max_length=100)
    description: Optional[str] = None
    is_sensitive: bool = False
    is_editable: bool = True
    required_permission: Optional[str] = None


class ConfigUpdate(BaseModel):
    """Configuration update schema."""
    value: Optional[str] = None
    description: Optional[str] = None
    is_editable: Optional[bool] = None


class ConfigBulkUpdate(BaseModel):
    """Bulk configuration update schema."""
    configs: Dict[str, str]


# =============================================================================
# Helper Functions
# =============================================================================

def parse_config_value(value: str, value_type: str) -> Any:
    """Parse configuration value based on type."""
    if value_type == "int":
        return int(value)
    elif value_type == "float":
        return float(value)
    elif value_type == "bool":
        return value.lower() in ("true", "1", "yes")
    elif value_type == "json":
        return json.loads(value)
    else:
        return value


def mask_sensitive_value(value: str) -> str:
    """Mask sensitive configuration values."""
    if len(value) <= 4:
        return "****"
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


# =============================================================================
# Configuration CRUD Endpoints
# =============================================================================

@router.get("")
async def list_configs(
    category: Optional[str] = None,
    include_sensitive: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List all configuration settings."""
    query = select(SystemConfig)
    
    if category:
        query = query.where(SystemConfig.category == category)
    
    # Get total count
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(SystemConfig.category, SystemConfig.key).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    configs = result.scalars().all()
    
    return {
        "configs": [
            {
                "id": str(c.id),
                "key": c.key,
                "value": mask_sensitive_value(c.value) if c.is_sensitive and not include_sensitive else c.value,
                "value_type": c.value_type,
                "category": c.category,
                "description": c.description,
                "is_sensitive": c.is_sensitive,
                "is_editable": c.is_editable,
                "version": c.version,
                "updated_at": c.updated_at.isoformat()
            }
            for c in configs
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size
        }
    }


@router.get("/categories")
async def list_config_categories(
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """List configuration categories."""
    result = await db.execute(
        select(
            SystemConfig.category,
            func.count(SystemConfig.id)
        ).group_by(SystemConfig.category)
    )
    categories = result.all()
    
    return {
        "categories": [
            {"name": cat, "count": count}
            for cat, count in categories
        ]
    }


@router.post("")
async def create_config(
    config: ConfigCreate,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Create a new configuration setting."""
    # Check if key exists
    existing = await db.execute(
        select(SystemConfig).where(SystemConfig.key == config.key)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Configuration key already exists")
    
    # Validate value type
    try:
        parse_config_value(config.value, config.value_type)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid value for type {config.value_type}: {e}")
    
    new_config = SystemConfig(
        id=str(uuid.uuid4()),
        key=config.key,
        value=config.value,
        value_type=config.value_type,
        category=config.category,
        description=config.description,
        is_sensitive=config.is_sensitive,
        is_editable=config.is_editable,
        required_permission=config.required_permission
    )
    
    db.add(new_config)
    await db.commit()
    await db.refresh(new_config)
    
    return {
        "message": "Configuration created successfully",
        "config": {
            "id": str(new_config.id),
            "key": new_config.key,
            "category": new_config.category
        }
    }


@router.get("/{config_key}")
async def get_config(
    config_key: str,
    include_sensitive: bool = False,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get a specific configuration setting."""
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key == config_key)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    return {
        "config": {
            "id": str(config.id),
            "key": config.key,
            "value": mask_sensitive_value(config.value) if config.is_sensitive and not include_sensitive else config.value,
            "parsed_value": parse_config_value(config.value, config.value_type) if not config.is_sensitive or include_sensitive else None,
            "value_type": config.value_type,
            "category": config.category,
            "description": config.description,
            "is_sensitive": config.is_sensitive,
            "is_editable": config.is_editable,
            "required_permission": config.required_permission,
            "version": config.version,
            "updated_by": config.updated_by,
            "created_at": config.created_at.isoformat(),
            "updated_at": config.updated_at.isoformat()
        }
    }


@router.put("/{config_key}")
async def update_config(
    config_key: str,
    update: ConfigUpdate,
    updated_by: str = Query(None, description="User ID making the update"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update a configuration setting."""
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key == config_key)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    if not config.is_editable:
        raise HTTPException(status_code=400, detail="Configuration is not editable")
    
    old_value = config.value
    
    if update.value is not None:
        # Validate value type
        try:
            parse_config_value(update.value, config.value_type)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid value for type {config.value_type}: {e}")
        config.value = update.value
    
    if update.description is not None:
        config.description = update.description
    
    if update.is_editable is not None:
        config.is_editable = update.is_editable
    
    config.version += 1
    config.updated_by = updated_by
    
    # Create audit log
    audit = AuditLog(
        id=str(uuid.uuid4()),
        event_type="config.updated",
        category="config",
        severity="warning",
        actor_id=updated_by,
        actor_type="user",
        target_type="system_config",
        target_id=str(config.id),
        target_name=config.key,
        action="update",
        description=f"Configuration '{config.key}' updated",
        old_values={"value": old_value if not config.is_sensitive else "[REDACTED]"},
        new_values={"value": config.value if not config.is_sensitive else "[REDACTED]"},
        status="success"
    )
    db.add(audit)
    
    await db.commit()
    await db.refresh(config)
    
    return {
        "message": "Configuration updated successfully",
        "config": {
            "key": config.key,
            "version": config.version,
            "updated_at": config.updated_at.isoformat()
        }
    }


@router.delete("/{config_key}")
async def delete_config(
    config_key: str,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, str]:
    """Delete a configuration setting."""
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key == config_key)
    )
    config = result.scalar_one_or_none()
    
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    await db.delete(config)
    await db.commit()
    
    return {"message": "Configuration deleted successfully"}


# =============================================================================
# Bulk Operations
# =============================================================================

@router.post("/bulk-update")
async def bulk_update_configs(
    updates: ConfigBulkUpdate,
    updated_by: str = Query(None),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Update multiple configurations at once."""
    updated = []
    errors = []
    
    for key, value in updates.configs.items():
        result = await db.execute(
            select(SystemConfig).where(SystemConfig.key == key)
        )
        config = result.scalar_one_or_none()
        
        if not config:
            errors.append({"key": key, "error": "Not found"})
            continue
        
        if not config.is_editable:
            errors.append({"key": key, "error": "Not editable"})
            continue
        
        try:
            parse_config_value(value, config.value_type)
            config.value = value
            config.version += 1
            config.updated_by = updated_by
            updated.append(key)
        except Exception as e:
            errors.append({"key": key, "error": str(e)})
    
    await db.commit()
    
    return {
        "updated": updated,
        "errors": errors,
        "total_updated": len(updated),
        "total_errors": len(errors)
    }


@router.get("/category/{category}")
async def get_configs_by_category(
    category: str,
    include_sensitive: bool = False,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Get all configurations in a category."""
    result = await db.execute(
        select(SystemConfig)
        .where(SystemConfig.category == category)
        .order_by(SystemConfig.key)
    )
    configs = result.scalars().all()
    
    return {
        "category": category,
        "configs": [
            {
                "key": c.key,
                "value": mask_sensitive_value(c.value) if c.is_sensitive and not include_sensitive else c.value,
                "value_type": c.value_type,
                "description": c.description,
                "is_editable": c.is_editable
            }
            for c in configs
        ],
        "total": len(configs)
    }


# =============================================================================
# Export/Import
# =============================================================================

@router.get("/export")
async def export_configs(
    category: Optional[str] = None,
    exclude_sensitive: bool = True,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Export configurations."""
    query = select(SystemConfig)
    
    if category:
        query = query.where(SystemConfig.category == category)
    
    if exclude_sensitive:
        query = query.where(SystemConfig.is_sensitive == False)
    
    result = await db.execute(query)
    configs = result.scalars().all()
    
    export_data = {
        "exported_at": datetime.utcnow().isoformat(),
        "configs": {
            c.key: {
                "value": c.value,
                "value_type": c.value_type,
                "category": c.category,
                "description": c.description
            }
            for c in configs
        }
    }
    
    return export_data


@router.post("/import")
async def import_configs(
    data: Dict[str, Any],
    overwrite: bool = False,
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Import configurations."""
    if "configs" not in data:
        raise HTTPException(status_code=400, detail="Invalid import format")
    
    imported = []
    skipped = []
    errors = []
    
    for key, config_data in data["configs"].items():
        result = await db.execute(
            select(SystemConfig).where(SystemConfig.key == key)
        )
        existing = result.scalar_one_or_none()
        
        if existing and not overwrite:
            skipped.append(key)
            continue
        
        try:
            if existing:
                existing.value = config_data["value"]
                existing.version += 1
            else:
                new_config = SystemConfig(
                    id=str(uuid.uuid4()),
                    key=key,
                    value=config_data["value"],
                    value_type=config_data.get("value_type", "string"),
                    category=config_data.get("category", "imported"),
                    description=config_data.get("description")
                )
                db.add(new_config)
            
            imported.append(key)
        except Exception as e:
            errors.append({"key": key, "error": str(e)})
    
    await db.commit()
    
    return {
        "imported": imported,
        "skipped": skipped,
        "errors": errors,
        "summary": {
            "total_imported": len(imported),
            "total_skipped": len(skipped),
            "total_errors": len(errors)
        }
    }
