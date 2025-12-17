"""
IQ-167 V5.0 ULTRA - Transactions Router
Transaction management API endpoints.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ChainType, TransactionType, TransactionStatus
from services import TransactionService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CreateTransactionRequest(BaseModel):
    """Request model for creating a transaction."""
    wallet_id: UUID
    transaction_type: TransactionType
    chain: ChainType
    to_address: str = Field(..., min_length=1)
    asset_symbol: str = Field(..., min_length=1, max_length=20)
    amount: Decimal = Field(..., gt=0)
    from_address: Optional[str] = None
    asset_address: Optional[str] = None
    memo: Optional[str] = Field(None, max_length=500)
    metadata: Optional[Dict[str, Any]] = None


class SubmitTransactionRequest(BaseModel):
    """Request model for submitting a signed transaction."""
    signed_transaction: str = Field(..., min_length=1)


class FeeEstimateRequest(BaseModel):
    """Request model for fee estimation."""
    chain: ChainType
    from_address: str
    to_address: str
    amount: Decimal
    asset_address: Optional[str] = None


class TransactionResponse(BaseModel):
    """Response model for transaction."""
    id: UUID
    internal_id: str
    tx_hash: Optional[str]
    wallet_id: UUID
    transaction_type: TransactionType
    status: TransactionStatus
    chain: ChainType
    from_address: Optional[str]
    to_address: str
    asset_symbol: str
    amount: str
    amount_usd: Optional[float]
    fee_amount: Optional[str]
    fee_asset: Optional[str]
    confirmations: int
    required_confirmations: int
    memo: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    submitted_at: Optional[datetime]
    confirmed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# ============================================================
# Transaction Endpoints
# ============================================================

@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    request: CreateTransactionRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new transaction."""
    service = TransactionService(db)
    
    try:
        transaction = await service.create_transaction(
            wallet_id=request.wallet_id,
            transaction_type=request.transaction_type,
            chain=request.chain,
            to_address=request.to_address,
            asset_symbol=request.asset_symbol,
            amount=request.amount,
            from_address=request.from_address,
            asset_address=request.asset_address,
            memo=request.memo,
            metadata=request.metadata
        )
        return _format_transaction(transaction)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=Dict[str, Any])
async def list_transactions(
    wallet_id: Optional[UUID] = None,
    chain: Optional[ChainType] = None,
    transaction_type: Optional[TransactionType] = None,
    status_filter: Optional[TransactionStatus] = Query(None, alias="status"),
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List transactions with optional filters."""
    service = TransactionService(db)
    transactions, total = await service.list_transactions(
        wallet_id=wallet_id,
        chain=chain,
        transaction_type=transaction_type,
        status=status_filter,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset
    )
    
    return {
        "transactions": [_format_transaction(t) for t in transactions],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get transaction by ID."""
    service = TransactionService(db)
    transaction = await service.get_transaction(transaction_id)
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    return _format_transaction(transaction)


@router.get("/internal/{internal_id}", response_model=TransactionResponse)
async def get_transaction_by_internal_id(
    internal_id: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get transaction by internal ID."""
    service = TransactionService(db)
    transaction = await service.get_transaction_by_internal_id(internal_id)
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    return _format_transaction(transaction)


@router.get("/hash/{tx_hash}", response_model=TransactionResponse)
async def get_transaction_by_hash(
    tx_hash: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get transaction by blockchain hash."""
    service = TransactionService(db)
    transaction = await service.get_transaction_by_hash(tx_hash)
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    return _format_transaction(transaction)


@router.post("/{transaction_id}/submit", response_model=TransactionResponse)
async def submit_transaction(
    transaction_id: UUID,
    request: SubmitTransactionRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Submit a signed transaction to the blockchain."""
    service = TransactionService(db)
    
    try:
        transaction = await service.submit_transaction(
            transaction_id=transaction_id,
            signed_transaction=request.signed_transaction
        )
        return _format_transaction(transaction)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/{transaction_id}/refresh", response_model=TransactionResponse)
async def refresh_transaction_status(
    transaction_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Refresh transaction status from blockchain."""
    service = TransactionService(db)
    
    transaction = await service.update_transaction_status(transaction_id)
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    return _format_transaction(transaction)


@router.post("/estimate-fee")
async def estimate_fee(
    request: FeeEstimateRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Estimate transaction fee."""
    service = TransactionService(db)
    
    try:
        estimate = await service.estimate_transaction_fee(
            chain=request.chain,
            from_address=request.from_address,
            to_address=request.to_address,
            amount=request.amount,
            asset_address=request.asset_address
        )
        return estimate
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


def _format_transaction(tx) -> Dict[str, Any]:
    """Format transaction for response."""
    return TransactionResponse(
        id=tx.id,
        internal_id=tx.internal_id,
        tx_hash=tx.tx_hash,
        wallet_id=tx.wallet_id,
        transaction_type=tx.transaction_type,
        status=tx.status,
        chain=tx.chain,
        from_address=tx.from_address,
        to_address=tx.to_address,
        asset_symbol=tx.asset_symbol,
        amount=str(tx.amount),
        amount_usd=tx.amount_usd,
        fee_amount=str(tx.fee_amount) if tx.fee_amount else None,
        fee_asset=tx.fee_asset,
        confirmations=tx.confirmations,
        required_confirmations=tx.required_confirmations,
        memo=tx.memo,
        error_message=tx.error_message,
        created_at=tx.created_at,
        submitted_at=tx.submitted_at,
        confirmed_at=tx.confirmed_at
    )
