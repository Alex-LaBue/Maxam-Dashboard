"""
Portfolio API

REST endpoints for portfolio management.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.models import (
    Portfolio,
    PortfolioCreate,
    PortfolioSummary,
    PortfolioUpdate,
    PortfolioAllocation,
    ErrorResponse,
)

router = APIRouter(prefix="/portfolios", tags=["Portfolios"])


def get_portfolio_manager():
    """Get portfolio manager instance."""
    from src.main import get_portfolio_manager as get_manager
    return get_manager()


# =============================================================================
# Portfolio CRUD
# =============================================================================

@router.post("", response_model=Portfolio, status_code=201)
async def create_portfolio(
    data: PortfolioCreate,
    owner_id: UUID = Query(..., description="Owner user ID"),
    session: AsyncSession = Depends(get_db),
) -> Portfolio:
    """Create a new portfolio."""
    manager = get_portfolio_manager()
    
    try:
        return await manager.create_portfolio(session, owner_id, data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[Portfolio])
async def list_portfolios(
    owner_id: UUID = Query(..., description="Owner user ID"),
    include_inactive: bool = Query(False, description="Include inactive portfolios"),
    session: AsyncSession = Depends(get_db),
) -> List[Portfolio]:
    """List all portfolios for an owner."""
    manager = get_portfolio_manager()
    return await manager.get_portfolios(session, owner_id, include_inactive)


@router.get("/{portfolio_id}", response_model=Portfolio)
async def get_portfolio(
    portfolio_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> Portfolio:
    """Get a portfolio by ID."""
    manager = get_portfolio_manager()
    portfolio = await manager.get_portfolio(session, portfolio_id)
    
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    
    return portfolio


@router.patch("/{portfolio_id}", response_model=Portfolio)
async def update_portfolio(
    portfolio_id: UUID,
    data: PortfolioUpdate,
    session: AsyncSession = Depends(get_db),
) -> Portfolio:
    """Update a portfolio."""
    manager = get_portfolio_manager()
    portfolio = await manager.update_portfolio(session, portfolio_id, data)
    
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    
    return portfolio


@router.get("/{portfolio_id}/summary", response_model=PortfolioSummary)
async def get_portfolio_summary(
    portfolio_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> PortfolioSummary:
    """Get portfolio summary with key metrics."""
    manager = get_portfolio_manager()
    summary = await manager.get_portfolio_summary(session, portfolio_id)
    
    if not summary:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    
    return summary


@router.get("/{portfolio_id}/allocation", response_model=PortfolioAllocation)
async def get_portfolio_allocation(
    portfolio_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> PortfolioAllocation:
    """Get portfolio allocation breakdown."""
    manager = get_portfolio_manager()
    
    try:
        return await manager.get_allocation(session, portfolio_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
