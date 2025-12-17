"""
IQ-167 V5.0 ULTRA - Admin Service Secrets Endpoints
Secure management of secrets and sensitive configuration.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field

router = APIRouter()


# ==================== Request/Response Models ====================

class SecretCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    value: str = Field(..., min_length=1)
    description: Optional[str] = None
    category: Optional[str] = None
    tags: List[str] = []
    expires_at: Optional[datetime] = None


class SecretUpdate(BaseModel):
    value: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    expires_at: Optional[datetime] = None


# ==================== In-Memory Secret Store ====================
# In production, this would use HashiCorp Vault or AWS Secrets Manager

_secrets_store: Dict[str, Dict[str, Any]] = {}


# ==================== Endpoints ====================

@router.get("")
async def list_secrets(
    request: Request,
    category: Optional[str] = None
):
    """List all secrets (metadata only, not values)."""
    secrets = []
    
    for name, data in _secrets_store.items():
        if category and data.get("category") != category:
            continue
        
        secrets.append({
            "name": name,
            "description": data.get("description"),
            "category": data.get("category"),
            "tags": data.get("tags", []),
            "expires_at": data.get("expires_at"),
            "created_at": data.get("created_at"),
            "updated_at": data.get("updated_at"),
            "version": data.get("version", 1)
        })
    
    return {
        "items": secrets,
        "total": len(secrets)
    }


@router.post("")
async def create_secret(
    secret: SecretCreate,
    request: Request
):
    """Create a new secret."""
    if secret.name in _secrets_store:
        raise HTTPException(status_code=400, detail=f"Secret '{secret.name}' already exists")
    
    encryption_service = request.app.state.encryption_service
    user_id = getattr(request.state, 'user_id', None)
    
    # Encrypt the secret value
    encrypted_value = encryption_service.encrypt(secret.value)
    
    now = datetime.utcnow()
    _secrets_store[secret.name] = {
        "encrypted_value": encrypted_value,
        "description": secret.description,
        "category": secret.category,
        "tags": secret.tags,
        "expires_at": secret.expires_at.isoformat() if secret.expires_at else None,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "created_by": user_id,
        "version": 1
    }
    
    # Log audit event
    if request.app.state.audit_service:
        await request.app.state.audit_service.log(
            event_type="config_change",
            user_id=user_id,
            action="create_secret",
            resource_type="secret",
            resource_id=secret.name,
            description=f"Created secret '{secret.name}'"
        )
    
    return {
        "message": f"Secret '{secret.name}' created",
        "name": secret.name
    }


@router.get("/{name}")
async def get_secret(
    name: str,
    request: Request,
    decrypt: bool = False
):
    """Get a secret (optionally decrypted)."""
    if name not in _secrets_store:
        raise HTTPException(status_code=404, detail="Secret not found")
    
    data = _secrets_store[name]
    
    result = {
        "name": name,
        "description": data.get("description"),
        "category": data.get("category"),
        "tags": data.get("tags", []),
        "expires_at": data.get("expires_at"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "version": data.get("version", 1)
    }
    
    if decrypt:
        encryption_service = request.app.state.encryption_service
        try:
            result["value"] = encryption_service.decrypt(data["encrypted_value"])
        except Exception:
            raise HTTPException(status_code=500, detail="Failed to decrypt secret")
    
    return result


@router.put("/{name}")
async def update_secret(
    name: str,
    update: SecretUpdate,
    request: Request
):
    """Update a secret."""
    if name not in _secrets_store:
        raise HTTPException(status_code=404, detail="Secret not found")
    
    data = _secrets_store[name]
    user_id = getattr(request.state, 'user_id', None)
    
    if update.value is not None:
        encryption_service = request.app.state.encryption_service
        data["encrypted_value"] = encryption_service.encrypt(update.value)
    
    if update.description is not None:
        data["description"] = update.description
    if update.category is not None:
        data["category"] = update.category
    if update.tags is not None:
        data["tags"] = update.tags
    if update.expires_at is not None:
        data["expires_at"] = update.expires_at.isoformat()
    
    data["updated_at"] = datetime.utcnow().isoformat()
    data["version"] = data.get("version", 1) + 1
    
    # Log audit event
    if request.app.state.audit_service:
        await request.app.state.audit_service.log(
            event_type="config_change",
            user_id=user_id,
            action="update_secret",
            resource_type="secret",
            resource_id=name,
            description=f"Updated secret '{name}'"
        )
    
    return {
        "message": f"Secret '{name}' updated",
        "name": name,
        "version": data["version"]
    }


@router.delete("/{name}")
async def delete_secret(
    name: str,
    request: Request
):
    """Delete a secret."""
    if name not in _secrets_store:
        raise HTTPException(status_code=404, detail="Secret not found")
    
    user_id = getattr(request.state, 'user_id', None)
    
    del _secrets_store[name]
    
    # Log audit event
    if request.app.state.audit_service:
        await request.app.state.audit_service.log(
            event_type="config_change",
            user_id=user_id,
            action="delete_secret",
            resource_type="secret",
            resource_id=name,
            description=f"Deleted secret '{name}'"
        )
    
    return {"message": f"Secret '{name}' deleted"}


@router.post("/{name}/rotate")
async def rotate_secret(
    name: str,
    new_value: str,
    request: Request
):
    """Rotate a secret with a new value."""
    if name not in _secrets_store:
        raise HTTPException(status_code=404, detail="Secret not found")
    
    encryption_service = request.app.state.encryption_service
    user_id = getattr(request.state, 'user_id', None)
    
    data = _secrets_store[name]
    
    # Store old version info
    old_version = data.get("version", 1)
    
    # Update with new encrypted value
    data["encrypted_value"] = encryption_service.encrypt(new_value)
    data["updated_at"] = datetime.utcnow().isoformat()
    data["version"] = old_version + 1
    data["rotated_at"] = datetime.utcnow().isoformat()
    data["rotated_by"] = user_id
    
    # Log audit event
    if request.app.state.audit_service:
        await request.app.state.audit_service.log(
            event_type="config_change",
            user_id=user_id,
            action="rotate_secret",
            resource_type="secret",
            resource_id=name,
            description=f"Rotated secret '{name}' from v{old_version} to v{data['version']}"
        )
    
    return {
        "message": f"Secret '{name}' rotated",
        "name": name,
        "old_version": old_version,
        "new_version": data["version"]
    }


@router.get("/categories/all")
async def list_categories():
    """List all secret categories."""
    categories = set()
    for data in _secrets_store.values():
        if data.get("category"):
            categories.add(data["category"])
    
    return {"categories": list(categories)}


@router.get("/expiring")
async def list_expiring_secrets(
    days: int = Query(default=30, ge=1, le=365)
):
    """List secrets expiring within specified days."""
    from datetime import timedelta
    
    cutoff = datetime.utcnow() + timedelta(days=days)
    expiring = []
    
    for name, data in _secrets_store.items():
        if data.get("expires_at"):
            expires = datetime.fromisoformat(data["expires_at"])
            if expires <= cutoff:
                expiring.append({
                    "name": name,
                    "expires_at": data["expires_at"],
                    "days_until_expiry": (expires - datetime.utcnow()).days
                })
    
    expiring.sort(key=lambda x: x["days_until_expiry"])
    
    return {
        "items": expiring,
        "total": len(expiring),
        "check_days": days
    }
