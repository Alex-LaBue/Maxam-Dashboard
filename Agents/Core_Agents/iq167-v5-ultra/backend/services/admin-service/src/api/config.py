"""
IQ-167 V5.0 ULTRA - Admin Service Configuration Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field

from src.models import ConfigCategory, ConfigValueType

router = APIRouter()


# ==================== Request/Response Models ====================

class ConfigCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=200)
    value: Any
    category: ConfigCategory = ConfigCategory.SYSTEM
    value_type: ConfigValueType = ConfigValueType.STRING
    display_name: Optional[str] = None
    description: Optional[str] = None
    is_sensitive: bool = False
    is_read_only: bool = False
    requires_restart: bool = False
    default_value: Optional[str] = None


class ConfigUpdate(BaseModel):
    value: Any
    reason: Optional[str] = None


class ConfigResponse(BaseModel):
    id: str
    key: str
    value: Any
    value_type: str
    category: str
    display_name: Optional[str]
    description: Optional[str]
    is_sensitive: bool
    is_read_only: bool
    requires_restart: bool
    version: int
    created_at: str
    updated_at: Optional[str]


class BulkConfigRequest(BaseModel):
    configs: List[ConfigCreate]


# ==================== Endpoints ====================

@router.get("")
async def list_configs(
    request: Request,
    category: Optional[ConfigCategory] = None
):
    """List all configurations, optionally filtered by category."""
    config_service = request.app.state.config_service
    
    if category:
        configs = await config_service.get_by_category(category)
    else:
        configs = await config_service.get_all()
    
    return {
        "items": configs,
        "total": len(configs)
    }


@router.get("/categories")
async def list_categories():
    """List all configuration categories."""
    return {
        "categories": [
            {"name": cat.value, "display_name": cat.value.replace("_", " ").title()}
            for cat in ConfigCategory
        ]
    }


@router.get("/{key}")
async def get_config(
    key: str,
    request: Request
):
    """Get a specific configuration by key."""
    config_service = request.app.state.config_service
    
    config = await config_service.get(key)
    if not config:
        raise HTTPException(status_code=404, detail=f"Configuration '{key}' not found")
    
    return config


@router.get("/{key}/value")
async def get_config_value(
    key: str,
    request: Request,
    default: Optional[str] = None
):
    """Get just the value of a configuration."""
    config_service = request.app.state.config_service
    
    value = await config_service.get_value(key, default=default)
    
    return {"key": key, "value": value}


@router.post("")
async def create_config(
    config: ConfigCreate,
    request: Request
):
    """Create a new configuration."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await config_service.set(
            key=config.key,
            value=config.value,
            category=config.category,
            value_type=config.value_type,
            user_id=user_id,
            display_name=config.display_name,
            description=config.description,
            is_sensitive=config.is_sensitive,
            is_read_only=config.is_read_only,
            requires_restart=config.requires_restart,
            default_value=config.default_value
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{key}")
async def update_config(
    key: str,
    update: ConfigUpdate,
    request: Request
):
    """Update a configuration value."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await config_service.set(
            key=key,
            value=update.value,
            user_id=user_id,
            reason=update.reason
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{key}")
async def delete_config(
    key: str,
    request: Request,
    reason: Optional[str] = None
):
    """Delete a configuration."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        success = await config_service.delete(key, user_id=user_id, reason=reason)
        if not success:
            raise HTTPException(status_code=404, detail=f"Configuration '{key}' not found")
        return {"message": f"Configuration '{key}' deleted"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{key}/history")
async def get_config_history(
    key: str,
    request: Request,
    limit: int = Query(default=50, le=100)
):
    """Get version history for a configuration."""
    config_service = request.app.state.config_service
    
    history = await config_service.get_version_history(key, limit=limit)
    
    return {
        "key": key,
        "versions": history,
        "total": len(history)
    }


@router.post("/{key}/rollback")
async def rollback_config(
    key: str,
    version: int,
    request: Request,
    reason: Optional[str] = None
):
    """Rollback a configuration to a previous version."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await config_service.rollback(
            key=key,
            version=version,
            user_id=user_id,
            reason=reason
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/bulk")
async def bulk_set_configs(
    bulk: BulkConfigRequest,
    request: Request
):
    """Set multiple configurations at once."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    configs = [c.model_dump() for c in bulk.configs]
    results = await config_service.bulk_set(configs, user_id=user_id)
    
    return {
        "items": results,
        "total": len(results)
    }


@router.get("/export/all")
async def export_configs(
    request: Request,
    category: Optional[ConfigCategory] = None,
    include_sensitive: bool = False
):
    """Export configurations for backup."""
    config_service = request.app.state.config_service
    
    export_data = await config_service.export_configs(
        category=category,
        include_sensitive=include_sensitive
    )
    
    return export_data


@router.post("/import")
async def import_configs(
    request: Request,
    overwrite: bool = False
):
    """Import configurations from export."""
    config_service = request.app.state.config_service
    user_id = getattr(request.state, 'user_id', None)
    
    body = await request.json()
    
    result = await config_service.import_configs(
        export_data=body,
        user_id=user_id,
        overwrite=overwrite
    )
    
    return result


@router.post("/cache/refresh")
async def refresh_cache(request: Request):
    """Refresh the configuration cache."""
    config_service = request.app.state.config_service
    
    count = await config_service.load_all_configs_to_cache()
    
    return {
        "message": "Cache refreshed",
        "configs_loaded": count
    }
