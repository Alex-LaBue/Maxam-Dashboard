"""
Performance analytics API endpoints.
"""
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_session
from src.core.redis import redis_client
from src.models import (
    PerformanceSnapshot,
    DailyPerformance,
    MonthlyPerformance,
    TradeAnalytics,
    AgentPerformance,
    AggregationPeriod,
)
from src.services.performance_calculator import PerformanceCalculator, PerformanceMetrics

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/performance", tags=["Performance"])

calculator = PerformanceCalculator()


# Request/Response Models

class PerformanceOverview(BaseModel):
    """Performance overview response."""
    total_equity: float
    total_return: float
    total_return_pct: float
    return_24h: Optional[float] = None
    return_7d: Optional[float] = None
    return_30d: Optional[float] = None
    return_ytd: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    sortino_ratio: Optional[float] = None
    max_drawdown: Optional[float] = None
    current_drawdown: Optional[float] = None
    win_rate: Optional[float] = None
    total_trades: int = 0
    last_updated: datetime


class DailyReturnResponse(BaseModel):
    """Daily return data point."""
    date: date
    return_pct: float
    cumulative_return: float
    equity: float
    benchmark_return: Optional[float] = None


class MonthlyReturnResponse(BaseModel):
    """Monthly return data point."""
    year: int
    month: int
    return_pct: float
    ytd_return: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    max_drawdown: Optional[float] = None


class DrawdownResponse(BaseModel):
    """Drawdown analysis response."""
    current_drawdown: float
    max_drawdown: float
    max_drawdown_date: Optional[date] = None
    max_drawdown_duration_days: int = 0
    recovery_factor: Optional[float] = None
    drawdown_periods: List[dict] = []


class TradeStatsResponse(BaseModel):
    """Trade statistics response."""
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    profit_factor: Optional[float] = None
    avg_trade_return: float
    avg_winning_trade: float
    avg_losing_trade: float
    largest_win: float
    largest_loss: float
    avg_hold_time_hours: Optional[float] = None
    best_symbol: Optional[str] = None
    worst_symbol: Optional[str] = None


class AgentStatsResponse(BaseModel):
    """Agent performance statistics."""
    agent_name: str
    total_signals: int
    signals_followed: int
    hit_rate: Optional[float] = None
    total_pnl_contribution: Optional[float] = None
    avg_signal_confidence: Optional[float] = None


class RiskMetricsResponse(BaseModel):
    """Risk metrics response."""
    volatility_30d: Optional[float] = None
    volatility_annualized: Optional[float] = None
    var_95: Optional[float] = None
    var_99: Optional[float] = None
    cvar_95: Optional[float] = None
    beta: Optional[float] = None
    alpha: Optional[float] = None
    correlation_to_benchmark: Optional[float] = None
    skewness: Optional[float] = None
    kurtosis: Optional[float] = None


class MetricsDetailResponse(BaseModel):
    """Full performance metrics response."""
    overview: PerformanceOverview
    risk: RiskMetricsResponse
    trade_stats: TradeStatsResponse
    period: str
    calculated_at: datetime


# Endpoints

@router.get("/overview", response_model=PerformanceOverview)
async def get_performance_overview(
    user_id: UUID = Query(..., description="User ID"),
    portfolio_id: Optional[UUID] = Query(None, description="Portfolio ID"),
    session: AsyncSession = Depends(get_session),
):
    """Get performance overview for a user."""
    # Try cache first
    cache_key = f"overview:{user_id}"
    cached = await redis_client.get_performance(str(user_id), "overview")
    if cached:
        return PerformanceOverview(**cached)
    
    # Get latest snapshot
    query = select(PerformanceSnapshot).where(
        PerformanceSnapshot.user_id == user_id
    ).order_by(desc(PerformanceSnapshot.timestamp)).limit(1)
    
    if portfolio_id:
        query = query.where(PerformanceSnapshot.portfolio_id == portfolio_id)
    
    result = await session.execute(query)
    snapshot = result.scalar_one_or_none()
    
    if not snapshot:
        raise HTTPException(status_code=404, detail="No performance data found")
    
    overview = PerformanceOverview(
        total_equity=float(snapshot.total_equity),
        total_return=float(snapshot.realized_pnl_day or 0),
        total_return_pct=snapshot.return_all_time or 0,
        return_24h=snapshot.return_24h,
        return_7d=snapshot.return_7d,
        return_30d=snapshot.return_30d,
        return_ytd=snapshot.return_ytd,
        sharpe_ratio=snapshot.sharpe_ratio_30d,
        sortino_ratio=snapshot.sortino_ratio_30d,
        max_drawdown=snapshot.max_drawdown_30d,
        current_drawdown=snapshot.current_drawdown,
        win_rate=snapshot.win_rate_30d,
        total_trades=snapshot.trades_today,
        last_updated=snapshot.timestamp,
    )
    
    # Cache result
    await redis_client.cache_performance(str(user_id), "overview", overview.model_dump(), ttl=60)
    
    return overview


@router.get("/daily", response_model=List[DailyReturnResponse])
async def get_daily_returns(
    user_id: UUID = Query(..., description="User ID"),
    start_date: Optional[date] = Query(None, description="Start date"),
    end_date: Optional[date] = Query(None, description="End date"),
    limit: int = Query(30, ge=1, le=365, description="Number of days"),
    session: AsyncSession = Depends(get_session),
):
    """Get daily return history."""
    query = select(DailyPerformance).where(
        DailyPerformance.user_id == user_id
    )
    
    if start_date:
        query = query.where(DailyPerformance.date >= start_date)
    if end_date:
        query = query.where(DailyPerformance.date <= end_date)
    
    query = query.order_by(desc(DailyPerformance.date)).limit(limit)
    
    result = await session.execute(query)
    daily_data = result.scalars().all()
    
    return [
        DailyReturnResponse(
            date=d.date,
            return_pct=d.daily_return_pct,
            cumulative_return=d.cumulative_return or 0,
            equity=float(d.closing_equity),
            benchmark_return=d.benchmark_return,
        )
        for d in reversed(daily_data)
    ]


@router.get("/monthly", response_model=List[MonthlyReturnResponse])
async def get_monthly_returns(
    user_id: UUID = Query(..., description="User ID"),
    year: Optional[int] = Query(None, description="Filter by year"),
    limit: int = Query(12, ge=1, le=60, description="Number of months"),
    session: AsyncSession = Depends(get_session),
):
    """Get monthly return history."""
    query = select(MonthlyPerformance).where(
        MonthlyPerformance.user_id == user_id
    )
    
    if year:
        query = query.where(MonthlyPerformance.year == year)
    
    query = query.order_by(
        desc(MonthlyPerformance.year),
        desc(MonthlyPerformance.month)
    ).limit(limit)
    
    result = await session.execute(query)
    monthly_data = result.scalars().all()
    
    return [
        MonthlyReturnResponse(
            year=m.year,
            month=m.month,
            return_pct=m.monthly_return_pct,
            ytd_return=m.ytd_return,
            sharpe_ratio=m.sharpe_ratio,
            max_drawdown=m.max_drawdown,
        )
        for m in reversed(monthly_data)
    ]


@router.get("/drawdown", response_model=DrawdownResponse)
async def get_drawdown_analysis(
    user_id: UUID = Query(..., description="User ID"),
    period_days: int = Query(90, ge=7, le=365, description="Analysis period"),
    session: AsyncSession = Depends(get_session),
):
    """Get drawdown analysis."""
    start_date = date.today() - timedelta(days=period_days)
    
    query = select(DailyPerformance).where(
        and_(
            DailyPerformance.user_id == user_id,
            DailyPerformance.date >= start_date,
        )
    ).order_by(DailyPerformance.date)
    
    result = await session.execute(query)
    daily_data = result.scalars().all()
    
    if not daily_data:
        raise HTTPException(status_code=404, detail="No performance data found")
    
    # Calculate drawdown metrics
    equities = [float(d.closing_equity) for d in daily_data]
    max_dd, max_dd_date, dd_duration = calculator._calculate_drawdown_metrics(
        equities,
        [d.date for d in daily_data]
    )
    
    # Current drawdown
    peak = max(equities)
    current = equities[-1] if equities else 0
    current_dd = (peak - current) / peak if peak > 0 else 0
    
    return DrawdownResponse(
        current_drawdown=current_dd,
        max_drawdown=max_dd,
        max_drawdown_date=max_dd_date,
        max_drawdown_duration_days=dd_duration,
        recovery_factor=abs(sum(d.daily_return_pct for d in daily_data) / max_dd) if max_dd != 0 else None,
        drawdown_periods=[],
    )


@router.get("/trades", response_model=TradeStatsResponse)
async def get_trade_statistics(
    user_id: UUID = Query(..., description="User ID"),
    period_days: int = Query(30, ge=1, le=365, description="Analysis period"),
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    session: AsyncSession = Depends(get_session),
):
    """Get trade statistics."""
    start_date = datetime.utcnow() - timedelta(days=period_days)
    
    query = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= start_date,
        )
    )
    
    if symbol:
        query = query.where(TradeAnalytics.symbol == symbol)
    
    result = await session.execute(query)
    trades = result.scalars().all()
    
    if not trades:
        return TradeStatsResponse(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0,
            avg_trade_return=0,
            avg_winning_trade=0,
            avg_losing_trade=0,
            largest_win=0,
            largest_loss=0,
        )
    
    # Calculate statistics
    winning = [t for t in trades if t.pnl and float(t.pnl) > 0]
    losing = [t for t in trades if t.pnl and float(t.pnl) < 0]
    
    total_trades = len(trades)
    winning_trades = len(winning)
    losing_trades = len(losing)
    
    win_rate = winning_trades / total_trades if total_trades > 0 else 0
    
    pnls = [float(t.pnl) for t in trades if t.pnl]
    winning_pnls = [float(t.pnl) for t in winning]
    losing_pnls = [float(t.pnl) for t in losing]
    
    gross_profit = sum(winning_pnls) if winning_pnls else 0
    gross_loss = abs(sum(losing_pnls)) if losing_pnls else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else None
    
    # Calculate hold times
    hold_times = [
        t.hold_duration_hours for t in trades
        if t.hold_duration_hours is not None
    ]
    avg_hold = sum(hold_times) / len(hold_times) if hold_times else None
    
    # Best/worst symbols
    symbol_pnl = {}
    for t in trades:
        if t.pnl:
            symbol_pnl[t.symbol] = symbol_pnl.get(t.symbol, 0) + float(t.pnl)
    
    best_symbol = max(symbol_pnl, key=symbol_pnl.get) if symbol_pnl else None
    worst_symbol = min(symbol_pnl, key=symbol_pnl.get) if symbol_pnl else None
    
    return TradeStatsResponse(
        total_trades=total_trades,
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        win_rate=win_rate,
        profit_factor=profit_factor,
        avg_trade_return=sum(pnls) / len(pnls) if pnls else 0,
        avg_winning_trade=sum(winning_pnls) / len(winning_pnls) if winning_pnls else 0,
        avg_losing_trade=sum(losing_pnls) / len(losing_pnls) if losing_pnls else 0,
        largest_win=max(winning_pnls) if winning_pnls else 0,
        largest_loss=min(losing_pnls) if losing_pnls else 0,
        avg_hold_time_hours=avg_hold,
        best_symbol=best_symbol,
        worst_symbol=worst_symbol,
    )


@router.get("/risk", response_model=RiskMetricsResponse)
async def get_risk_metrics(
    user_id: UUID = Query(..., description="User ID"),
    period_days: int = Query(30, ge=7, le=365, description="Analysis period"),
    session: AsyncSession = Depends(get_session),
):
    """Get risk metrics."""
    # Get latest snapshot for risk metrics
    query = select(PerformanceSnapshot).where(
        PerformanceSnapshot.user_id == user_id
    ).order_by(desc(PerformanceSnapshot.timestamp)).limit(1)
    
    result = await session.execute(query)
    snapshot = result.scalar_one_or_none()
    
    if not snapshot:
        raise HTTPException(status_code=404, detail="No performance data found")
    
    return RiskMetricsResponse(
        volatility_30d=snapshot.volatility_30d,
        volatility_annualized=snapshot.volatility_30d * (365 ** 0.5) if snapshot.volatility_30d else None,
        var_95=snapshot.var_95,
        var_99=None,
        cvar_95=None,
        beta=None,
        alpha=None,
        correlation_to_benchmark=None,
        skewness=None,
        kurtosis=None,
    )


@router.get("/agents", response_model=List[AgentStatsResponse])
async def get_agent_performance(
    user_id: UUID = Query(..., description="User ID"),
    period: AggregationPeriod = Query(AggregationPeriod.MONTHLY, description="Aggregation period"),
    session: AsyncSession = Depends(get_session),
):
    """Get AI agent performance breakdown."""
    query = select(AgentPerformance).where(
        and_(
            AgentPerformance.user_id == user_id,
            AgentPerformance.period == period,
        )
    ).order_by(desc(AgentPerformance.period_start)).limit(20)
    
    result = await session.execute(query)
    agent_data = result.scalars().all()
    
    # Group by agent name
    agent_stats = {}
    for ap in agent_data:
        if ap.agent_name not in agent_stats:
            agent_stats[ap.agent_name] = {
                "total_signals": 0,
                "signals_followed": 0,
                "signals_profitable": 0,
                "total_pnl": 0,
                "confidences": [],
            }
        stats = agent_stats[ap.agent_name]
        stats["total_signals"] += ap.total_signals
        stats["signals_followed"] += ap.signals_followed
        stats["signals_profitable"] += ap.signals_profitable
        if ap.total_pnl_contribution:
            stats["total_pnl"] += float(ap.total_pnl_contribution)
        if ap.avg_signal_confidence:
            stats["confidences"].append(ap.avg_signal_confidence)
    
    return [
        AgentStatsResponse(
            agent_name=name,
            total_signals=stats["total_signals"],
            signals_followed=stats["signals_followed"],
            hit_rate=stats["signals_profitable"] / stats["signals_followed"] if stats["signals_followed"] > 0 else None,
            total_pnl_contribution=stats["total_pnl"],
            avg_signal_confidence=sum(stats["confidences"]) / len(stats["confidences"]) if stats["confidences"] else None,
        )
        for name, stats in agent_stats.items()
    ]


@router.get("/metrics", response_model=MetricsDetailResponse)
async def get_detailed_metrics(
    user_id: UUID = Query(..., description="User ID"),
    period_days: int = Query(30, ge=7, le=365, description="Analysis period"),
    session: AsyncSession = Depends(get_session),
):
    """Get comprehensive performance metrics."""
    overview = await get_performance_overview(user_id, None, session)
    risk = await get_risk_metrics(user_id, period_days, session)
    trade_stats = await get_trade_statistics(user_id, period_days, None, session)
    
    return MetricsDetailResponse(
        overview=overview,
        risk=risk,
        trade_stats=trade_stats,
        period=f"{period_days}d",
        calculated_at=datetime.utcnow(),
    )


@router.get("/comparison")
async def compare_periods(
    user_id: UUID = Query(..., description="User ID"),
    period1_start: date = Query(..., description="Period 1 start"),
    period1_end: date = Query(..., description="Period 1 end"),
    period2_start: date = Query(..., description="Period 2 start"),
    period2_end: date = Query(..., description="Period 2 end"),
    session: AsyncSession = Depends(get_session),
):
    """Compare performance between two periods."""
    async def get_period_stats(start: date, end: date):
        query = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date >= start,
                DailyPerformance.date <= end,
            )
        )
        result = await session.execute(query)
        data = result.scalars().all()
        
        if not data:
            return None
        
        returns = [d.daily_return_pct for d in data]
        return {
            "total_return": sum(returns),
            "avg_daily_return": sum(returns) / len(returns),
            "volatility": calculator._calculate_volatility(returns),
            "max_drawdown": max(d.max_drawdown for d in data if d.max_drawdown) if any(d.max_drawdown for d in data) else 0,
            "total_trades": sum(d.total_trades for d in data),
            "win_rate": sum(d.winning_trades for d in data) / sum(d.total_trades for d in data) if sum(d.total_trades for d in data) > 0 else 0,
        }
    
    period1 = await get_period_stats(period1_start, period1_end)
    period2 = await get_period_stats(period2_start, period2_end)
    
    if not period1 or not period2:
        raise HTTPException(status_code=404, detail="Insufficient data for comparison")
    
    return {
        "period1": {
            "start": period1_start,
            "end": period1_end,
            "metrics": period1,
        },
        "period2": {
            "start": period2_start,
            "end": period2_end,
            "metrics": period2,
        },
        "comparison": {
            "return_diff": period2["total_return"] - period1["total_return"],
            "volatility_diff": period2["volatility"] - period1["volatility"],
            "win_rate_diff": period2["win_rate"] - period1["win_rate"],
        },
    }
