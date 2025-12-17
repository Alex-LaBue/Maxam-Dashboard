"""
Transactions API

REST endpoints for transaction management.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    Transaction,
    TransactionType,
    TradeRequest,
    DepositRequest,
    WithdrawalRequest,
    ClosePositionRequest,
    Position,
)
from src.services.transaction_service import TransactionService

router = APIRouter(tags=["Transactions"])


def get_transaction_service(
    session: AsyncSession = Depends(get_db),
) -> TransactionService:
    """Get transaction service instance."""
    return TransactionService(session, PortfolioEventPublisher())


def get_portfolio_manager():
    """Get portfolio manager instance."""
    from src.main import get_portfolio_manager as get_manager
    return get_manager()


# =============================================================================
# Transactions
# =============================================================================

@router.get(
    "/portfolios/{portfolio_id}/transactions",
    response_model=List[Transaction],
)
async def list_transactions(
    portfolio_id: UUID,
    transaction_type: Optional[TransactionType] = None,
    symbol: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    service: TransactionService = Depends(get_transaction_service),
) -> List[Transaction]:
    """List transactions for a portfolio."""
    transactions, total = await service.get_transactions(
        portfolio_id,
        transaction_type,
        symbol,
        start_date,
        end_date,
        limit,
        offset,
    )
    return transactions


@router.get(
    "/portfolios/{portfolio_id}/transactions/{transaction_id}",
    response_model=Transaction,
)
async def get_transaction(
    portfolio_id: UUID,
    transaction_id: UUID,
    service: TransactionService = Depends(get_transaction_service),
) -> Transaction:
    """Get a specific transaction."""
    transaction = await service.get_transaction(portfolio_id, transaction_id)
    
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    
    return transaction


@router.get("/portfolios/{portfolio_id}/transactions/summary")
async def get_trading_summary(
    portfolio_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    service: TransactionService = Depends(get_transaction_service),
) -> dict:
    """Get trading statistics summary."""
    return await service.get_trading_summary(portfolio_id, start_date, end_date)


# =============================================================================
# Trading Operations
# =============================================================================

@router.post("/portfolios/{portfolio_id}/trade")
async def execute_trade(
    portfolio_id: UUID,
    trade: TradeRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Execute a buy/sell trade."""
    manager = get_portfolio_manager()
    
    try:
        position, transaction = await manager.execute_trade(
            session, portfolio_id, trade
        )
        
        return {
            "status": "success",
            "position": position.model_dump(mode="json"),
            "transaction": transaction.model_dump(mode="json"),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/portfolios/{portfolio_id}/positions/{position_id}/close")
async def close_position(
    portfolio_id: UUID,
    position_id: UUID,
    request: ClosePositionRequest,
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Close a position (full or partial)."""
    manager = get_portfolio_manager()
    
    try:
        position, transaction = await manager.close_position(
            session, portfolio_id, position_id, request
        )
        
        return {
            "status": "success",
            "position": position.model_dump(mode="json"),
            "transaction": transaction.model_dump(mode="json"),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# =============================================================================
# Cash Operations
# =============================================================================

@router.post("/portfolios/{portfolio_id}/deposit", response_model=Transaction)
async def deposit(
    portfolio_id: UUID,
    request: DepositRequest,
    session: AsyncSession = Depends(get_db),
) -> Transaction:
    """Deposit funds to portfolio."""
    manager = get_portfolio_manager()
    
    try:
        return await manager.deposit(session, portfolio_id, request)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/portfolios/{portfolio_id}/withdraw", response_model=Transaction)
async def withdraw(
    portfolio_id: UUID,
    request: WithdrawalRequest,
    session: AsyncSession = Depends(get_db),
) -> Transaction:
    """Withdraw funds from portfolio."""
    manager = get_portfolio_manager()
    
    try:
        return await manager.withdraw(session, portfolio_id, request)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/portfolios/{portfolio_id}/cash")
async def get_cash_balance(
    portfolio_id: UUID,
) -> dict:
    """Get current cash balance."""
    manager = get_portfolio_manager()
    balance = manager.get_cash_balance(portfolio_id)
    
    return {
        "portfolio_id": str(portfolio_id),
        "cash_balance": float(balance),
        "currency": "USD",
    }
