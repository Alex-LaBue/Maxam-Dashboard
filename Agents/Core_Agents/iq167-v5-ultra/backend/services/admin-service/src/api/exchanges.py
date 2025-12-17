"""
IQ-167 V5.0 ULTRA - Admin Service Exchange Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field

from src.models import ExchangeType, CredentialStatus
from src.services.exchange_service import ExchangeService

router = APIRouter()


# ==================== Request/Response Models ====================

class ExchangeCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=200)
    exchange_type: ExchangeType
    base_url: Optional[str] = None
    ws_url: Optional[str] = None
    api_version: Optional[str] = None
    supported_features: List[str] = []
    supported_assets: List[str] = []
    rate_limits: Dict[str, Any] = {}
    fee_structure: Dict[str, Any] = {}


class ExchangeUpdate(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    ws_url: Optional[str] = None
    api_version: Optional[str] = None
    supported_features: Optional[List[str]] = None
    supported_assets: Optional[List[str]] = None
    rate_limits: Optional[Dict[str, Any]] = None
    fee_structure: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None


class CredentialCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    api_key: str = Field(..., min_length=1)
    api_secret: str = Field(..., min_length=1)
    passphrase: Optional[str] = None
    permissions: List[str] = []
    ip_whitelist: List[str] = []
    is_primary: bool = False
    expires_at: Optional[datetime] = None


class CredentialRotate(BaseModel):
    new_api_key: str = Field(..., min_length=1)
    new_api_secret: str = Field(..., min_length=1)
    new_passphrase: Optional[str] = None


def get_exchange_service(request: Request) -> ExchangeService:
    """Get exchange service from app state."""
    return ExchangeService(
        session_factory=request.app.state.db_session_factory,
        redis=request.app.state.redis,
        encryption_service=request.app.state.encryption_service,
        audit_service=request.app.state.audit_service
    )


# ==================== Exchange Endpoints ====================

@router.get("")
async def list_exchanges(
    request: Request,
    exchange_type: Optional[ExchangeType] = None,
    is_enabled: Optional[bool] = None
):
    """List all exchanges."""
    service = get_exchange_service(request)
    
    exchanges = await service.get_exchanges(
        exchange_type=exchange_type,
        is_enabled=is_enabled
    )
    
    return {
        "items": exchanges,
        "total": len(exchanges)
    }


@router.post("")
async def create_exchange(
    exchange: ExchangeCreate,
    request: Request
):
    """Create a new exchange."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await service.create_exchange(
            code=exchange.code,
            name=exchange.name,
            exchange_type=exchange.exchange_type,
            base_url=exchange.base_url,
            ws_url=exchange.ws_url,
            api_version=exchange.api_version,
            supported_features=exchange.supported_features,
            supported_assets=exchange.supported_assets,
            rate_limits=exchange.rate_limits,
            fee_structure=exchange.fee_structure,
            created_by=user_id
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{exchange_id}")
async def get_exchange(
    exchange_id: str,
    request: Request
):
    """Get a specific exchange."""
    service = get_exchange_service(request)
    
    exchange = await service.get_exchange(exchange_id)
    if not exchange:
        raise HTTPException(status_code=404, detail="Exchange not found")
    
    return exchange


@router.put("/{exchange_id}")
async def update_exchange(
    exchange_id: str,
    update: ExchangeUpdate,
    request: Request
):
    """Update an exchange."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await service.update_exchange(
            exchange_id=exchange_id,
            updated_by=user_id,
            **update.model_dump(exclude_none=True)
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ==================== Credential Endpoints ====================

@router.get("/{exchange_id}/credentials")
async def list_credentials(
    exchange_id: str,
    request: Request,
    status: Optional[CredentialStatus] = None
):
    """List credentials for an exchange."""
    service = get_exchange_service(request)
    
    credentials = await service.get_exchange_credentials(
        exchange_id=exchange_id,
        status=status,
        decrypt=False
    )
    
    return {
        "items": credentials,
        "total": len(credentials)
    }


@router.post("/{exchange_id}/credentials")
async def add_credential(
    exchange_id: str,
    credential: CredentialCreate,
    request: Request
):
    """Add credentials for an exchange."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await service.add_credential(
            exchange_id=exchange_id,
            name=credential.name,
            api_key=credential.api_key,
            api_secret=credential.api_secret,
            passphrase=credential.passphrase,
            permissions=credential.permissions,
            ip_whitelist=credential.ip_whitelist,
            is_primary=credential.is_primary,
            created_by=user_id,
            expires_at=credential.expires_at
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{exchange_id}/credentials/{credential_id}")
async def get_credential(
    exchange_id: str,
    credential_id: str,
    request: Request,
    decrypt: bool = False
):
    """Get a specific credential."""
    service = get_exchange_service(request)
    
    credential = await service.get_credential(credential_id, decrypt=decrypt)
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    
    return credential


@router.put("/{exchange_id}/credentials/{credential_id}")
async def update_credential(
    exchange_id: str,
    credential_id: str,
    request: Request,
    name: Optional[str] = None,
    permissions: Optional[List[str]] = None,
    ip_whitelist: Optional[List[str]] = None,
    is_primary: Optional[bool] = None,
    status: Optional[CredentialStatus] = None
):
    """Update credential metadata (not keys)."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    updates = {}
    if name is not None:
        updates["name"] = name
    if permissions is not None:
        updates["permissions"] = permissions
    if ip_whitelist is not None:
        updates["ip_whitelist"] = ip_whitelist
    if is_primary is not None:
        updates["is_primary"] = is_primary
    if status is not None:
        updates["status"] = status
    
    try:
        result = await service.update_credential(
            credential_id=credential_id,
            updated_by=user_id,
            **updates
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{exchange_id}/credentials/{credential_id}/rotate")
async def rotate_credential(
    exchange_id: str,
    credential_id: str,
    rotation: CredentialRotate,
    request: Request
):
    """Rotate credential with new API keys."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    try:
        result = await service.rotate_credential(
            credential_id=credential_id,
            new_api_key=rotation.new_api_key,
            new_api_secret=rotation.new_api_secret,
            new_passphrase=rotation.new_passphrase,
            rotated_by=user_id
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{exchange_id}/credentials/{credential_id}")
async def revoke_credential(
    exchange_id: str,
    credential_id: str,
    request: Request
):
    """Revoke a credential."""
    service = get_exchange_service(request)
    user_id = getattr(request.state, 'user_id', None)
    
    success = await service.revoke_credential(credential_id, revoked_by=user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Credential not found")
    
    return {"message": "Credential revoked successfully"}


@router.post("/{exchange_id}/credentials/{credential_id}/validate")
async def validate_credential(
    exchange_id: str,
    credential_id: str,
    request: Request
):
    """Validate credential by testing exchange connectivity."""
    service = get_exchange_service(request)
    
    try:
        result = await service.validate_credential(credential_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
