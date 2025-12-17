"""
IQ-167 V5.0 ULTRA - Withdrawals Router
Withdrawal management API endpoints.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db_session
from models import ChainType, WithdrawalStatus
from services import WithdrawalService

router = APIRouter()


# ============================================================
# Request/Response Models
# ============================================================

class CreateWithdrawalRequest(BaseModel):
    """Request model for creating a withdrawal."""
    user_id: UUID
    wallet_id: UUID
    chain: ChainType
    to_address: str = Field(..., min_length=1)
    asset_symbol: str = Field(..., min_length=1, max_length=20)
    amount: Decimal = Field(..., gt=0)
    asset_address: Optional[str] = None
    memo: Optional[str] = Field(None, max_length=500)
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")
    two_factor_code: Optional[str] = None


class ApproveWithdrawalRequest(BaseModel):
    """Request model for approving a withdrawal."""
    approver_id: UUID
    approver_email: Optional[str] = None
    comment: Optional[str] = None


class RejectWithdrawalRequest(BaseModel):
    """Request model for rejecting a withdrawal."""
    rejector_id: UUID
    reason: str = Field(..., min_length=1, max_length=500)


class WithdrawalResponse(BaseModel):
    """Response model for withdrawal."""
    id: UUID
    request_id: str
    user_id: UUID
    wallet_id: UUID
    status: WithdrawalStatus
    chain: ChainType
    from_address: Optional[str]
    to_address: str
    asset_symbol: str
    amount: str
    amount_usd: Optional[float]
    estimated_fee: Optional[str]
    actual_fee: Optional[str]
    priority: str
    required_approvals: int
    current_approvals: int
    risk_score: Optional[float]
    risk_flags: List[str]
    tx_hash: Optional[str]
    memo: Optional[str]
    rejection_reason: Optional[str]
    created_at: datetime
    approved_at: Optional[datetime]
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class WithdrawalApprovalResponse(BaseModel):
    """Response model for withdrawal approval."""
    id: UUID
    approver_id: UUID
    approver_email: Optional[str]
    approved: bool
    comment: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================
# Withdrawal Endpoints
# ============================================================

@router.post("", response_model=WithdrawalResponse, status_code=status.HTTP_201_CREATED)
async def create_withdrawal(
    request_body: CreateWithdrawalRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session)
):
    """Create a new withdrawal request."""
    service = WithdrawalService(db)
    
    # Get client info
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    
    try:
        withdrawal = await service.create_withdrawal(
            user_id=request_body.user_id,
            wallet_id=request_body.wallet_id,
            chain=request_body.chain,
            to_address=request_body.to_address,
            asset_symbol=request_body.asset_symbol,
            amount=request_body.amount,
            asset_address=request_body.asset_address,
            memo=request_body.memo,
            priority=request_body.priority,
            ip_address=ip_address,
            user_agent=user_agent,
            two_factor_verified=request_body.two_factor_code is not None
        )
        return _format_withdrawal(withdrawal)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("", response_model=Dict[str, Any])
async def list_withdrawals(
    user_id: Optional[UUID] = None,
    wallet_id: Optional[UUID] = None,
    status_filter: Optional[WithdrawalStatus] = Query(None, alias="status"),
    chain: Optional[ChainType] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List withdrawals with optional filters."""
    service = WithdrawalService(db)
    withdrawals, total = await service.list_withdrawals(
        user_id=user_id,
        wallet_id=wallet_id,
        status=status_filter,
        chain=chain,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset
    )
    
    return {
        "withdrawals": [_format_withdrawal(w) for w in withdrawals],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{withdrawal_id}", response_model=WithdrawalResponse)
async def get_withdrawal(
    withdrawal_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get withdrawal by ID."""
    service = WithdrawalService(db)
    withdrawal = await service.get_withdrawal(withdrawal_id)
    
    if not withdrawal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Withdrawal not found"
        )
    
    return _format_withdrawal(withdrawal)


@router.get("/request/{request_id}", response_model=WithdrawalResponse)
async def get_withdrawal_by_request_id(
    request_id: str,
    db: AsyncSession = Depends(get_db_session)
):
    """Get withdrawal by request ID."""
    service = WithdrawalService(db)
    withdrawal = await service.get_withdrawal_by_request_id(request_id)
    
    if not withdrawal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Withdrawal not found"
        )
    
    return _format_withdrawal(withdrawal)


@router.post("/{withdrawal_id}/approve", response_model=WithdrawalResponse)
async def approve_withdrawal(
    withdrawal_id: UUID,
    request: ApproveWithdrawalRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Approve a withdrawal request."""
    service = WithdrawalService(db)
    
    try:
        withdrawal = await service.approve_withdrawal(
            withdrawal_id=withdrawal_id,
            approver_id=request.approver_id,
            approver_email=request.approver_email,
            comment=request.comment
        )
        return _format_withdrawal(withdrawal)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/{withdrawal_id}/reject", response_model=WithdrawalResponse)
async def reject_withdrawal(
    withdrawal_id: UUID,
    request: RejectWithdrawalRequest,
    db: AsyncSession = Depends(get_db_session)
):
    """Reject a withdrawal request."""
    service = WithdrawalService(db)
    
    try:
        withdrawal = await service.reject_withdrawal(
            withdrawal_id=withdrawal_id,
            rejector_id=request.rejector_id,
            reason=request.reason
        )
        return _format_withdrawal(withdrawal)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/{withdrawal_id}/cancel", response_model=WithdrawalResponse)
async def cancel_withdrawal(
    withdrawal_id: UUID,
    user_id: UUID,
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db_session)
):
    """Cancel a withdrawal request."""
    service = WithdrawalService(db)
    
    try:
        withdrawal = await service.cancel_withdrawal(
            withdrawal_id=withdrawal_id,
            user_id=user_id,
            reason=reason
        )
        return _format_withdrawal(withdrawal)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/{withdrawal_id}/approvals", response_model=List[WithdrawalApprovalResponse])
async def get_withdrawal_approvals(
    withdrawal_id: UUID,
    db: AsyncSession = Depends(get_db_session)
):
    """Get approvals for a withdrawal."""
    service = WithdrawalService(db)
    withdrawal = await service.get_withdrawal(withdrawal_id)
    
    if not withdrawal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Withdrawal not found"
        )
    
    return [WithdrawalApprovalResponse.model_validate(a) for a in withdrawal.approvals]


@router.get("/pending-approval")
async def list_pending_approvals(
    wallet_id: Optional[UUID] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session)
):
    """List withdrawals pending approval."""
    service = WithdrawalService(db)
    withdrawals, total = await service.list_withdrawals(
        wallet_id=wallet_id,
        status=WithdrawalStatus.PENDING_APPROVAL,
        limit=limit,
        offset=offset
    )
    
    return {
        "withdrawals": [_format_withdrawal(w) for w in withdrawals],
        "total": total
    }


def _format_withdrawal(w) -> Dict[str, Any]:
    """Format withdrawal for response."""
    return WithdrawalResponse(
        id=w.id,
        request_id=w.request_id,
        user_id=w.user_id,
        wallet_id=w.wallet_id,
        status=w.status,
        chain=w.chain,
        from_address=w.from_address,
        to_address=w.to_address,
        asset_symbol=w.asset_symbol,
        amount=str(w.amount),
        amount_usd=w.amount_usd,
        estimated_fee=str(w.estimated_fee) if w.estimated_fee else None,
        actual_fee=str(w.actual_fee) if w.actual_fee else None,
        priority=w.priority,
        required_approvals=w.required_approvals,
        current_approvals=w.current_approvals,
        risk_score=w.risk_score,
        risk_flags=w.risk_flags or [],
        tx_hash=w.tx_hash,
        memo=w.memo,
        rejection_reason=w.rejection_reason,
        created_at=w.created_at,
        approved_at=w.approved_at,
        completed_at=w.completed_at
    )
