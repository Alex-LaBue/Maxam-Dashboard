"""
Positions API

REST endpoints for position management.
"""

from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    Position,
    PositionSummary,
    PositionUpdate,
    TaxLot,
)
from src.services.position_service import PositionService

router = APIRouter(prefix="/portfolios/{portfolio_id}/positions", tags=["Positions"])


def get_position_service(
    session: AsyncSession = Depends(get_db),
) -> PositionService:
    """Get position service instance."""
    return PositionService(session, PortfolioCache(), PortfolioEventPublisher())


@router.get("", response_model=List[Position])
async def list_positions(
    portfolio_id: UUID,
    include_closed: bool = Query(False, description="Include closed positions"),
    service: PositionService = Depends(get_position_service),
) -> List[Position]:
    """List all positions for a portfolio."""
    return await service.get_positions(portfolio_id, include_closed)


@router.get("/{position_id}", response_model=Position)
async def get_position(
    portfolio_id: UUID,
    position_id: UUID,
    service: PositionService = Depends(get_position_service),
) -> Position:
    """Get a specific position."""
    position = await service.get_position(portfolio_id, position_id)
    
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    return position


@router.patch("/{position_id}", response_model=Position)
async def update_position(
    portfolio_id: UUID,
    position_id: UUID,
    data: PositionUpdate,
    service: PositionService = Depends(get_position_service),
) -> Position:
    """Update position metadata."""
    position = await service.get_position(portfolio_id, position_id)
    
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    # Update prices if provided
    if data.current_price:
        await service.update_prices(portfolio_id, {position.symbol: data.current_price})
        position = await service.get_position(portfolio_id, position_id)
    
    return position


@router.get("/{position_id}/tax-lots", response_model=List[TaxLot])
async def get_position_tax_lots(
    portfolio_id: UUID,
    position_id: UUID,
    include_closed: bool = Query(False, description="Include closed lots"),
    service: PositionService = Depends(get_position_service),
) -> List[TaxLot]:
    """Get tax lots for a position."""
    # Verify position exists
    position = await service.get_position(portfolio_id, position_id)
    if not position:
        raise HTTPException(status_code=404, detail="Position not found")
    
    return await service.get_tax_lots(position_id, include_closed)


@router.post("/update-prices")
async def update_positions_prices(
    portfolio_id: UUID,
    prices: Dict[str, float],
    service: PositionService = Depends(get_position_service),
) -> dict:
    """Update prices for multiple positions."""
    decimal_prices = {k: Decimal(str(v)) for k, v in prices.items()}
    
    updated = await service.update_prices(portfolio_id, decimal_prices)
    
    return {
        "updated_count": len(updated),
        "symbols": [p.symbol for p in updated],
    }
