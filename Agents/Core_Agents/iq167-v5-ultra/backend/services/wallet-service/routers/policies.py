"""
IQ-167 V5.0 ULTRA - Policies Router
Policy and whitelist management API endpoints.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ChainType, PolicyType, PolicyStatus
from services import PolicyService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CreatePolicyRequest(BaseModel):
    """Request model for creating a policy."""
    name: str = Field(..., min_length=1, max_length=100)
    policy_type: PolicyType
    rules: Dict[str, Any]
    wallet_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    chain: Optional[ChainType] = None
    priority: int = Field(0, ge=0, le=1000)
    description: Optional[str] = None


class UpdatePolicyRequest(BaseModel):
    """Request model for updating a policy."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    rules: Optional[Dict[str, Any]] = None
    priority: Optional[int] = Field(None, ge=0, le=1000)
    description: Optional[str] = None
    status: Optional[PolicyStatus] = None


class AddToWhitelistRequest(BaseModel):
    """Request model for adding to whitelist."""
    address: str = Field(..., min_length=1)
    chain: ChainType
    label: str = Field(..., min_length=1, max_length=100)
    user_id: Optional[UUID] = None
    wallet_id: Optional[UUID] = None
    description: Optional[str] = None
    skip_cooling_period: bool = False


class PolicyResponse(BaseModel):
    """Response model for policy."""
    id: UUID
    name: str
    description: Optional[str]
    policy_type: PolicyType
    status: PolicyStatus
    wallet_id: Optional[UUID]
    user_id: Optional[UUID]
    chain: Optional[ChainType]
    rules: Dict[str, Any]
    priority: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class WhitelistedAddressResponse(BaseModel):
    """Response model for whitelisted address."""
    id: UUID
    address: str
    chain: ChainType
    user_id: Optional[UUID]
    wallet_id: Optional[UUID]
    label: str
    description: Optional[str]
    is_active: bool
    is_verified: bool
    cooling_period_end: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================
# Policy Endpoints
# ============================================================

@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
async def create_policy(
    request: CreatePolicyRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new policy."""
    service = PolicyService(db)
    
    try:
        policy = await service.create_policy(
            name=request.name,
            policy_type=request.policy_type,
            rules=request.rules,
            wallet_id=request.wallet_id,
            user_id=request.user_id,
            chain=request.chain,
            priority=request.priority,
            description=request.description
        )
        return policy
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=Dict[str, Any])
async def list_policies(
    policy_type: Optional[PolicyType] = None,
    status_filter: Optional[PolicyStatus] = Query(None, alias="status"),
    wallet_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
    chain: Optional[ChainType] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List policies with optional filters."""
    service = PolicyService(db)
    policies, total = await service.list_policies(
        policy_type=policy_type,
        status=status_filter,
        wallet_id=wallet_id,
        user_id=user_id,
        chain=chain,
        limit=limit,
        offset=offset
    )
    
    return {
        "policies": [PolicyResponse.model_validate(p) for p in policies],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{policy_id}", response_model=PolicyResponse)
async def get_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get policy by ID."""
    service = PolicyService(db)
    policy = await service.get_policy(policy_id)
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found"
        )
    
    return policy


@router.patch("/{policy_id}", response_model=PolicyResponse)
async def update_policy(
    policy_id: UUID,
    request: UpdatePolicyRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Update a policy."""
    service = PolicyService(db)
    
    updates = request.model_dump(exclude_unset=True)
    policy = await service.update_policy(policy_id, updates)
    
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found"
        )
    
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_policy(
    policy_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Deactivate a policy."""
    service = PolicyService(db)
    
    success = await service.deactivate_policy(policy_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy not found"
        )


# ============================================================
# Whitelist Endpoints
# ============================================================

@router.post("/whitelist", response_model=WhitelistedAddressResponse, status_code=status.HTTP_201_CREATED)
async def add_to_whitelist(
    request: AddToWhitelistRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Add an address to whitelist."""
    service = PolicyService(db)
    
    try:
        whitelisted = await service.add_to_whitelist(
            address=request.address,
            chain=request.chain,
            label=request.label,
            user_id=request.user_id,
            wallet_id=request.wallet_id,
            description=request.description,
            skip_cooling_period=request.skip_cooling_period
        )
        return whitelisted
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/whitelist", response_model=Dict[str, Any])
async def list_whitelisted_addresses(
    user_id: Optional[UUID] = None,
    wallet_id: Optional[UUID] = None,
    chain: Optional[ChainType] = None,
    is_active: bool = True,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List whitelisted addresses."""
    service = PolicyService(db)
    addresses, total = await service.list_whitelisted_addresses(
        user_id=user_id,
        wallet_id=wallet_id,
        chain=chain,
        is_active=is_active,
        limit=limit,
        offset=offset
    )
    
    return {
        "addresses": [WhitelistedAddressResponse.model_validate(a) for a in addresses],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.delete("/whitelist/{chain}/{address}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_whitelist(
    chain: ChainType,
    address: str,
    user_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Remove an address from whitelist."""
    service = PolicyService(db)
    
    success = await service.remove_from_whitelist(
        address=address,
        chain=chain,
        user_id=user_id
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Address not found in whitelist"
        )
