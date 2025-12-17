"""
Dashboard API endpoints.
"""
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.services.dashboard_service import dashboard_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/dashboards", tags=["Dashboards"])


def get_user_id(x_user_id: str = Header(...)) -> UUID:
    """Extract user ID from header."""
    try:
        return UUID(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user ID")


@router.get("/overview")
async def get_overview_dashboard(
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get main overview dashboard.
    
    Returns portfolio value, returns, risk metrics, and recent performance.
    """
    return await dashboard_service.get_overview_dashboard(session, user_id)


@router.get("/performance")
async def get_performance_dashboard(
    period: str = Query("30d", regex="^(7d|30d|90d|ytd|1y)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get detailed performance dashboard.
    
    Includes equity curve, daily returns, and period statistics.
    
    Args:
        period: Time period (7d, 30d, 90d, ytd, 1y)
    """
    return await dashboard_service.get_performance_dashboard(session, user_id, period)


@router.get("/trading")
async def get_trading_dashboard(
    period: str = Query("30d", regex="^(7d|30d|90d)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get trading activity dashboard.
    
    Includes trade statistics, performance by symbol, and by agent.
    """
    return await dashboard_service.get_trading_dashboard(session, user_id, period)


@router.get("/risk")
async def get_risk_dashboard(
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get risk metrics dashboard.
    
    Includes VaR, volatility, drawdown analysis, and concentration metrics.
    """
    return await dashboard_service.get_risk_dashboard(session, user_id)


@router.get("/agents")
async def get_agent_dashboard(
    period: str = Query("30d", regex="^(7d|30d|90d)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get AI agent performance dashboard.
    
    Shows performance attribution for each trading agent.
    """
    return await dashboard_service.get_agent_dashboard(session, user_id, period)


@router.get("/monthly-returns")
async def get_monthly_returns_grid(
    years: int = Query(3, ge=1, le=10),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Get monthly returns grid for heat map visualization.
    
    Args:
        years: Number of years to include (1-10)
    """
    return await dashboard_service.get_monthly_returns_grid(session, user_id, years)


@router.get("/leaderboard")
async def get_leaderboard(
    period: str = Query("30d", regex="^(7d|30d|90d|ytd)$"),
    limit: int = Query(100, ge=10, le=500),
) -> List[Dict[str, Any]]:
    """
    Get performance leaderboard.
    
    Shows top performers for the specified period.
    """
    return await dashboard_service.get_leaderboard(period, limit)
