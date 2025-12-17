"""
IQ-167 V5.0 ULTRA - Addresses Router
Address management API endpoints.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ChainType, AddressType, AddressStatus
from services import WalletService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class GenerateAddressRequest(BaseModel):
    """Request model for generating an address."""
    wallet_id: UUID
    chain: ChainType
    address_type: AddressType = AddressType.DEPOSIT
    user_id: Optional[UUID] = None
    label: Optional[str] = Field(None, max_length=100)


class AddressResponse(BaseModel):
    """Response model for address."""
    id: UUID
    wallet_id: UUID
    address: str
    chain: ChainType
    address_type: AddressType
    status: AddressStatus
    derivation_path: Optional[str]
    user_id: Optional[UUID]
    label: Optional[str]
    created_at: datetime
    last_used_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# ============================================================
# Address Endpoints
# ============================================================

@router.post("", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
async def generate_address(
    request: GenerateAddressRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Generate a new blockchain address."""
    service = WalletService(db)
    
    try:
        address = await service.generate_address(
            wallet_id=request.wallet_id,
            chain=request.chain,
            address_type=request.address_type,
            user_id=request.user_id,
            label=request.label
        )
        return address
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=Dict[str, Any])
async def list_addresses(
    wallet_id: Optional[UUID] = None,
    chain: Optional[ChainType] = None,
    user_id: Optional[UUID] = None,
    status_filter: Optional[AddressStatus] = Query(None, alias="status"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List addresses with optional filters."""
    service = WalletService(db)
    addresses, total = await service.list_addresses(
        wallet_id=wallet_id,
        chain=chain,
        user_id=user_id,
        status=status_filter,
        limit=limit,
        offset=offset
    )
    
    return {
        "addresses": [AddressResponse.model_validate(a) for a in addresses],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{address}", response_model=AddressResponse)
async def get_address(
    address: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get address by address string."""
    service = WalletService(db)
    addr = await service.get_address(address)
    
    if not addr:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Address not found"
        )
    
    return addr


@router.get("/user/{user_id}", response_model=Dict[str, Any])
async def get_user_addresses(
    user_id: UUID,
    chain: Optional[ChainType] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Get all addresses for a user."""
    service = WalletService(db)
    addresses, total = await service.list_addresses(
        user_id=user_id,
        chain=chain,
        status=AddressStatus.ACTIVE
    )
    
    return {
        "addresses": [AddressResponse.model_validate(a) for a in addresses],
        "total": total
    }
