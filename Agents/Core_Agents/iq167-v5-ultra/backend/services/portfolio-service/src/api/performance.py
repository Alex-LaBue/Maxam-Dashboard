"""
NAV and Performance API

REST endpoints for NAV, P&L, and performance metrics.
"""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    NAVSnapshot,
    NAVHistory,
    PnLReport,
    PerformanceMetrics,
    PeriodType,
)
from src.services.nav_service import NAVService
from src.services.pnl_service import PnLService
from src.services.performance_service import PerformanceService

router = APIRouter(tags=["NAV & Performance"])


def get_nav_service(
    session: AsyncSession = Depends(get_db),
) -> NAVService:
    """Get NAV service instance."""
    return NAVService(session, PortfolioCache(), PortfolioEventPublisher())


def get_pnl_service(
    session: AsyncSession = Depends(get_db),
) -> PnLService:
    """Get P&L service instance."""
    return PnLService(session, PortfolioCache(), PortfolioEventPublisher())


def get_performance_service(
    session: AsyncSession = Depends(get_db),
) -> PerformanceService:
    """Get performance service instance."""
    return PerformanceService(session)


# =============================================================================
# NAV Endpoints
# =============================================================================

@router.get("/portfolios/{portfolio_id}/nav", response_model=NAVSnapshot)
async def get_current_nav(
    portfolio_id: UUID,
    service: NAVService = Depends(get_nav_service),
) -> NAVSnapshot:
    """Get current NAV snapshot."""
    try:
        # Get cash balance from manager
        from src.main import get_portfolio_manager
        manager = get_portfolio_manager()
        cash = manager.get_cash_balance(portfolio_id)
        
        return await service.calculate_nav(portfolio_id, cash)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/portfolios/{portfolio_id}/nav/record", response_model=NAVSnapshot)
async def record_nav(
    portfolio_id: UUID,
    service: NAVService = Depends(get_nav_service),
) -> NAVSnapshot:
    """Record NAV snapshot to history."""
    try:
        from src.main import get_portfolio_manager
        manager = get_portfolio_manager()
        cash = manager.get_cash_balance(portfolio_id)
        
        return await service.record_nav(portfolio_id, cash)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/portfolios/{portfolio_id}/nav/history", response_model=NAVHistory)
async def get_nav_history(
    portfolio_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    limit: int = Query(365, ge=1, le=1000),
    service: NAVService = Depends(get_nav_service),
) -> NAVHistory:
    """Get NAV history."""
    return await service.get_nav_history(portfolio_id, start_date, end_date, limit)


@router.get("/portfolios/{portfolio_id}/drawdown")
async def get_drawdown(
    portfolio_id: UUID,
    service: NAVService = Depends(get_nav_service),
) -> dict:
    """Get current and maximum drawdown."""
    return await service.calculate_drawdown(portfolio_id)


@router.get("/portfolios/{portfolio_id}/returns")
async def get_return_series(
    portfolio_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    service: NAVService = Depends(get_nav_service),
) -> dict:
    """Get return time series."""
    return await service.get_return_series(portfolio_id, start_date, end_date)


# =============================================================================
# P&L Endpoints
# =============================================================================

@router.get("/portfolios/{portfolio_id}/pnl", response_model=PnLReport)
async def get_pnl_report(
    portfolio_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    service: PnLService = Depends(get_pnl_service),
) -> PnLReport:
    """Get comprehensive P&L report."""
    try:
        return await service.calculate_pnl(portfolio_id, start_date, end_date)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/portfolios/{portfolio_id}/pnl/daily")
async def get_daily_pnl(
    portfolio_id: UUID,
    days: int = Query(30, ge=1, le=365),
    service: PnLService = Depends(get_pnl_service),
) -> List[dict]:
    """Get daily P&L for the last N days."""
    return await service.get_daily_pnl(portfolio_id, days)


@router.get("/portfolios/{portfolio_id}/pnl/realized")
async def get_realized_pnl_summary(
    portfolio_id: UUID,
    year: Optional[int] = None,
    service: PnLService = Depends(get_pnl_service),
) -> dict:
    """Get realized P&L summary for tax purposes."""
    return await service.get_realized_pnl_summary(portfolio_id, year)


# =============================================================================
# Performance Endpoints
# =============================================================================

@router.get("/portfolios/{portfolio_id}/performance", response_model=PerformanceMetrics)
async def get_performance_metrics(
    portfolio_id: UUID,
    period: PeriodType = Query(PeriodType.MONTHLY),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    service: PerformanceService = Depends(get_performance_service),
) -> PerformanceMetrics:
    """Get performance metrics for a period."""
    return await service.calculate_metrics(portfolio_id, period, start_date, end_date)


@router.get("/portfolios/{portfolio_id}/performance/history")
async def get_performance_history(
    portfolio_id: UUID,
    period: PeriodType = Query(PeriodType.MONTHLY),
    limit: int = Query(12, ge=1, le=60),
    service: PerformanceService = Depends(get_performance_service),
) -> List[PerformanceMetrics]:
    """Get historical performance metrics."""
    return await service.get_metrics_history(portfolio_id, period, limit)


@router.get("/portfolios/{portfolio_id}/metrics")
async def get_all_metrics(
    portfolio_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Get comprehensive metrics summary."""
    nav_service = NAVService(session, PortfolioCache(), PortfolioEventPublisher())
    pnl_service = PnLService(session, PortfolioCache(), PortfolioEventPublisher())
    perf_service = PerformanceService(session)
    
    from src.main import get_portfolio_manager
    manager = get_portfolio_manager()
    cash = manager.get_cash_balance(portfolio_id)
    
    try:
        nav = await nav_service.calculate_nav(portfolio_id, cash)
        drawdown = await nav_service.calculate_drawdown(portfolio_id)
        pnl = await pnl_service.calculate_pnl(portfolio_id)
        performance = await perf_service.calculate_metrics(portfolio_id, PeriodType.MONTHLY)
        
        return {
            "nav": nav.model_dump(mode="json"),
            "drawdown": drawdown,
            "pnl_summary": {
                "total_pnl": float(pnl.total_pnl),
                "total_pnl_pct": float(pnl.total_pnl_pct),
                "realized_pnl": float(pnl.realized_pnl),
                "unrealized_pnl": float(pnl.unrealized_pnl),
            },
            "performance": {
                "total_return_pct": float(performance.total_return_pct),
                "annualized_return_pct": float(performance.annualized_return_pct),
                "sharpe_ratio": float(performance.sharpe_ratio),
                "sortino_ratio": float(performance.sortino_ratio),
                "max_drawdown_pct": float(performance.max_drawdown_pct),
                "win_rate": float(performance.win_rate),
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
