"""
IQ-167 V5.0 ULTRA - Wallets Router
Wallet management API endpoints.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import WalletType, WalletStatus, ChainType, CustodyProvider
from services import WalletService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CreateWalletRequest(BaseModel):
    """Request model for creating a wallet."""
    name: str = Field(..., min_length=1, max_length=100)
    wallet_type: WalletType = WalletType.HOT
    custody_provider: CustodyProvider = CustodyProvider.INTERNAL
    supported_chains: Optional[List[str]] = None
    is_multisig: bool = False
    required_signatures: int = Field(1, ge=1, le=10)
    total_signers: int = Field(1, ge=1, le=10)
    description: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class UpdateWalletRequest(BaseModel):
    """Request model for updating a wallet."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    status: Optional[WalletStatus] = None
    metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None


class AddSignerRequest(BaseModel):
    """Request model for adding a signer."""
    name: str = Field(..., min_length=1, max_length=100)
    public_key: str = Field(..., min_length=1)
    key_type: str = "ed25519"
    user_id: Optional[UUID] = None
    email: Optional[str] = None
    weight: int = 1


class WalletResponse(BaseModel):
    """Response model for wallet."""
    id: UUID
    name: str
    description: Optional[str]
    wallet_type: WalletType
    status: WalletStatus
    custody_provider: CustodyProvider
    is_multisig: bool
    required_signatures: int
    total_signers: int
    supported_chains: List[str]
    metadata: Dict[str, Any]
    tags: List[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class WalletBalanceResponse(BaseModel):
    """Response model for wallet balance."""
    chain: str
    asset_symbol: str
    total_balance: str
    available_balance: str
    locked_balance: str
    pending_balance: str
    balance_usd: float
    
    class Config:
        from_attributes = True


class SignerResponse(BaseModel):
    """Response model for wallet signer."""
    id: UUID
    name: str
    email: Optional[str]
    public_key: str
    key_type: str
    is_active: bool
    weight: int
    created_at: datetime
    last_signed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# ============================================================
# Wallet Endpoints
# ============================================================

@router.post("", response_model=WalletResponse, status_code=status.HTTP_201_CREATED)
async def create_wallet(
    request: CreateWalletRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new wallet."""
    service = WalletService(db)
    
    try:
        wallet = await service.create_wallet(
            name=request.name,
            wallet_type=request.wallet_type,
            custody_provider=request.custody_provider,
            supported_chains=request.supported_chains,
            is_multisig=request.is_multisig,
            required_signatures=request.required_signatures,
            total_signers=request.total_signers,
            metadata=request.metadata
        )
        return wallet
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=Dict[str, Any])
async def list_wallets(
    wallet_type: Optional[WalletType] = None,
    status_filter: Optional[WalletStatus] = Query(None, alias="status"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List wallets with optional filters."""
    service = WalletService(db)
    wallets, total = await service.list_wallets(
        wallet_type=wallet_type,
        status=status_filter,
        limit=limit,
        offset=offset
    )
    
    return {
        "wallets": [WalletResponse.model_validate(w) for w in wallets],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{wallet_id}", response_model=WalletResponse)
async def get_wallet(
    wallet_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get wallet by ID."""
    service = WalletService(db)
    wallet = await service.get_wallet(wallet_id)
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
    
    return wallet


@router.patch("/{wallet_id}", response_model=WalletResponse)
async def update_wallet(
    wallet_id: UUID,
    request: UpdateWalletRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Update wallet details."""
    service = WalletService(db)
    
    updates = request.model_dump(exclude_unset=True)
    wallet = await service.update_wallet(wallet_id, updates)
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
    
    return wallet


@router.get("/{wallet_id}/balances", response_model=List[WalletBalanceResponse])
async def get_wallet_balances(
    wallet_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get all balances for a wallet."""
    service = WalletService(db)
    wallet = await service.get_wallet(wallet_id)
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
    
    return [
        WalletBalanceResponse(
            chain=b.chain.value,
            asset_symbol=b.asset_symbol,
            total_balance=str(b.total_balance),
            available_balance=str(b.available_balance),
            locked_balance=str(b.locked_balance),
            pending_balance=str(b.pending_balance),
            balance_usd=b.balance_usd or 0
        )
        for b in wallet.balances
    ]


@router.post("/{wallet_id}/sync-balance")
async def sync_wallet_balance(
    wallet_id: UUID,
    chain: ChainType,
    asset_symbol: str,
    asset_address: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Sync wallet balance from blockchain."""
    service = WalletService(db)
    
    try:
        balance = await service.sync_balance_from_chain(
            wallet_id=wallet_id,
            chain=chain,
            asset_symbol=asset_symbol,
            asset_address=asset_address
        )
        return {
            "chain": chain.value,
            "asset_symbol": asset_symbol,
            "total_balance": str(balance.total_balance),
            "synced_at": balance.updated_at.isoformat()
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ============================================================
# Signer Endpoints
# ============================================================

@router.get("/{wallet_id}/signers", response_model=List[SignerResponse])
async def list_signers(
    wallet_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """List signers for a wallet."""
    service = WalletService(db)
    wallet = await service.get_wallet(wallet_id)
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
    
    return [SignerResponse.model_validate(s) for s in wallet.signers if s.is_active]


@router.post("/{wallet_id}/signers", response_model=SignerResponse, status_code=status.HTTP_201_CREATED)
async def add_signer(
    wallet_id: UUID,
    request: AddSignerRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Add a signer to a multi-sig wallet."""
    service = WalletService(db)
    
    try:
        signer = await service.add_signer(
            wallet_id=wallet_id,
            name=request.name,
            public_key=request.public_key,
            key_type=request.key_type,
            user_id=request.user_id,
            email=request.email,
            weight=request.weight
        )
        return signer
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.delete("/{wallet_id}/signers/{signer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_signer(
    wallet_id: UUID,
    signer_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Remove a signer from a wallet."""
    service = WalletService(db)
    
    success = await service.remove_signer(wallet_id, signer_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signer not found"
        )


@router.get("/total-balance-usd")
async def get_total_balance_usd(
    wallet_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Get total balance in USD across all or specific wallet."""
    service = WalletService(db)
    total = await service.get_total_balance_usd(wallet_id)
    
    return {
        "total_balance_usd": total,
        "wallet_id": str(wallet_id) if wallet_id else None
    }
