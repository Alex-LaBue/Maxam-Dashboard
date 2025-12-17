"""
IQ-167 V5.0 ULTRA - Signing Router
Multi-signature transaction signing API endpoints.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import SigningStatus
from services import SigningService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CreateSigningRequestModel(BaseModel):
    """Request model for creating signing request."""
    transaction_id: UUID
    signing_payload: str = Field(..., min_length=1)
    expires_in_minutes: int = Field(60, ge=5, le=1440)


class AddSignatureRequest(BaseModel):
    """Request model for adding signature."""
    signer_id: UUID
    signature: str = Field(..., min_length=1)
    public_key: str = Field(..., min_length=1)


class SigningRequestResponse(BaseModel):
    """Response model for signing request."""
    id: UUID
    transaction_id: UUID
    status: SigningStatus
    required_signatures: int
    current_signatures: int
    signing_hash: str
    expires_at: datetime
    created_at: datetime
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class SignatureResponse(BaseModel):
    """Response model for signature."""
    id: UUID
    signer_id: UUID
    public_key: str
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================
# Signing Endpoints
# ============================================================

@router.post("", response_model=SigningRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_signing_request(
    request: CreateSigningRequestModel,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new signing request for a transaction."""
    service = SigningService(db)
    
    try:
        signing_request = await service.create_signing_request(
            transaction_id=request.transaction_id,
            signing_payload=request.signing_payload,
            expires_in_minutes=request.expires_in_minutes
        )
        return signing_request
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/pending", response_model=Dict[str, Any])
async def list_pending_signing_requests(
    wallet_id: Optional[UUID] = None,
    signer_id: Optional[UUID] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List pending signing requests."""
    service = SigningService(db)
    requests, total = await service.list_pending_signing_requests(
        wallet_id=wallet_id,
        signer_id=signer_id,
        limit=limit,
        offset=offset
    )
    
    return {
        "signing_requests": [SigningRequestResponse.model_validate(r) for r in requests],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{request_id}", response_model=SigningRequestResponse)
async def get_signing_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get signing request by ID."""
    service = SigningService(db)
    signing_request = await service.get_signing_request(request_id)
    
    if not signing_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signing request not found"
        )
    
    return signing_request


@router.get("/transaction/{transaction_id}", response_model=SigningRequestResponse)
async def get_signing_request_by_transaction(
    transaction_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get active signing request for a transaction."""
    service = SigningService(db)
    signing_request = await service.get_signing_request_by_transaction(transaction_id)
    
    if not signing_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active signing request for transaction"
        )
    
    return signing_request


@router.post("/{request_id}/sign", response_model=SigningRequestResponse)
async def add_signature(
    request_id: UUID,
    request: AddSignatureRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Add a signature to a signing request."""
    service = SigningService(db)
    
    try:
        signing_request = await service.add_signature(
            request_id=request_id,
            signer_id=request.signer_id,
            signature=request.signature,
            public_key=request.public_key
        )
        return signing_request
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/{request_id}/signatures", response_model=List[SignatureResponse])
async def get_signatures(
    request_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get all signatures for a signing request."""
    service = SigningService(db)
    signing_request = await service.get_signing_request(request_id)
    
    if not signing_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signing request not found"
        )
    
    return [SignatureResponse.model_validate(s) for s in signing_request.signatures]


@router.post("/{request_id}/cancel", response_model=SigningRequestResponse)
async def cancel_signing_request(
    request_id: UUID,
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Cancel a signing request."""
    service = SigningService(db)
    
    try:
        signing_request = await service.cancel_signing_request(
            request_id=request_id,
            reason=reason
        )
        return signing_request
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/{request_id}/combined-signature")
async def get_combined_signature(
    request_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get combined signature for fully signed request."""
    service = SigningService(db)
    
    combined = await service.get_combined_signature(request_id)
    
    if not combined:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signing request is not fully signed or not found"
        )
    
    return {"combined_signature": combined}


@router.post("/expire-old")
async def expire_old_requests(
    db: AsyncSession = Depends(get_db_session)
):
    """Expire old signing requests (admin operation)."""
    service = SigningService(db)
    count = await service.expire_old_requests()
    
    return {"expired_count": count}
