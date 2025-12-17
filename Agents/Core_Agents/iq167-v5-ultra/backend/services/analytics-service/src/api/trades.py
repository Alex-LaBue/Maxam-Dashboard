"""
Trade analytics API endpoints.
"""
import logging
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Header
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import TradeAnalytics

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/trades", tags=["Trades"])


def get_user_id(x_user_id: str = Header(...)) -> UUID:
    """Extract user ID from header."""
    try:
        return UUID(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user ID")


class TradeAnalyticsRequest(BaseModel):
    """Request to record trade analytics."""
    trade_id: UUID
    symbol: str
    side: str
    entry_time: datetime
    exit_time: Optional[datetime] = None
    pnl: Optional[float] = None
    pnl_pct: Optional[float] = None
    fees: Optional[float] = None
    slippage: Optional[float] = None
    signal_source: Optional[str] = None
    strategy_name: Optional[str] = None
    position_size_pct: Optional[float] = None
    market_volatility: Optional[float] = None
    market_trend: Optional[str] = None
    tags: Optional[List[str]] = None


@router.post("")
async def record_trade_analytics(
    request: TradeAnalyticsRequest,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Record trade analytics data."""
    
    trade = TradeAnalytics(
        user_id=user_id,
        trade_id=request.trade_id,
        symbol=request.symbol,
        side=request.side,
        entry_time=request.entry_time,
        exit_time=request.exit_time,
        pnl=request.pnl,
        pnl_pct=request.pnl_pct,
        fees=request.fees,
        slippage=request.slippage,
        signal_source=request.signal_source,
        strategy_name=request.strategy_name,
        position_size_pct=request.position_size_pct,
        market_volatility=request.market_volatility,
        market_trend=request.market_trend,
        tags=request.tags,
    )
    
    session.add(trade)
    await session.flush()
    
    return {
        "id": str(trade.id),
        "trade_id": str(trade.trade_id),
        "message": "Trade analytics recorded",
    }


@router.get("")
async def list_trades(
    symbol: Optional[str] = None,
    side: Optional[str] = None,
    signal_source: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    min_pnl: Optional[float] = None,
    max_pnl: Optional[float] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """List trades with filtering."""
    
    conditions = [TradeAnalytics.user_id == user_id]
    
    if symbol:
        conditions.append(TradeAnalytics.symbol == symbol)
    if side:
        conditions.append(TradeAnalytics.side == side)
    if signal_source:
        conditions.append(TradeAnalytics.signal_source == signal_source)
    if start_date:
        conditions.append(
            TradeAnalytics.entry_time >= datetime.combine(start_date, datetime.min.time())
        )
    if end_date:
        conditions.append(
            TradeAnalytics.entry_time <= datetime.combine(end_date, datetime.max.time())
        )
    if min_pnl is not None:
        conditions.append(TradeAnalytics.pnl >= min_pnl)
    if max_pnl is not None:
        conditions.append(TradeAnalytics.pnl <= max_pnl)
    
    # Get total count
    count_stmt = select(func.count()).select_from(TradeAnalytics).where(and_(*conditions))
    count_result = await session.execute(count_stmt)
    total = count_result.scalar()
    
    # Get paginated results
    stmt = (
        select(TradeAnalytics)
        .where(and_(*conditions))
        .order_by(desc(TradeAnalytics.entry_time))
        .offset(offset)
        .limit(limit)
    )
    
    result = await session.execute(stmt)
    trades = result.scalars().all()
    
    return {
        "trades": [
            {
                "id": str(t.id),
                "trade_id": str(t.trade_id),
                "symbol": t.symbol,
                "side": t.side,
                "entry_time": t.entry_time.isoformat(),
                "exit_time": t.exit_time.isoformat() if t.exit_time else None,
                "pnl": float(t.pnl) if t.pnl else None,
                "pnl_pct": t.pnl_pct,
                "fees": float(t.fees) if t.fees else None,
                "slippage": float(t.slippage) if t.slippage else None,
                "signal_source": t.signal_source,
                "strategy_name": t.strategy_name,
                "position_size_pct": t.position_size_pct,
                "market_trend": t.market_trend,
                "hold_duration_hours": t.hold_duration_hours,
                "mae": t.mae,
                "mfe": t.mfe,
                "tags": t.tags,
            }
            for t in trades
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/summary")
async def get_trade_summary(
    period: str = Query("30d", regex="^(7d|30d|90d|ytd|1y)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get trade summary for period."""
    
    end_date = datetime.utcnow()
    if period == "7d":
        start_date = end_date - timedelta(days=7)
    elif period == "30d":
        start_date = end_date - timedelta(days=30)
    elif period == "90d":
        start_date = end_date - timedelta(days=90)
    elif period == "ytd":
        start_date = datetime(end_date.year, 1, 1)
    else:  # 1y
        start_date = end_date - timedelta(days=365)
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= start_date,
        )
    )
    
    result = await session.execute(stmt)
    trades = result.scalars().all()
    
    if not trades:
        return {
            "period": period,
            "total_trades": 0,
            "summary": {},
        }
    
    # Calculate statistics
    pnls = [float(t.pnl or 0) for t in trades]
    winners = [p for p in pnls if p > 0]
    losers = [p for p in pnls if p < 0]
    
    gross_profit = sum(winners) if winners else 0
    gross_loss = abs(sum(losers)) if losers else 0
    
    return {
        "period": period,
        "total_trades": len(trades),
        "summary": {
            "winning_trades": len(winners),
            "losing_trades": len(losers),
            "win_rate": len(winners) / len(trades) * 100 if trades else 0,
            "total_pnl": sum(pnls),
            "gross_profit": gross_profit,
            "gross_loss": gross_loss,
            "profit_factor": gross_profit / gross_loss if gross_loss > 0 else None,
            "avg_trade": sum(pnls) / len(pnls) if pnls else 0,
            "avg_winner": sum(winners) / len(winners) if winners else 0,
            "avg_loser": sum(losers) / len(losers) if losers else 0,
            "largest_win": max(winners) if winners else 0,
            "largest_loss": min(losers) if losers else 0,
            "total_fees": sum(float(t.fees or 0) for t in trades),
        },
    }


@router.get("/by-symbol")
async def get_trades_by_symbol(
    period: str = Query("30d", regex="^(7d|30d|90d)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get trade performance grouped by symbol."""
    
    end_date = datetime.utcnow()
    if period == "7d":
        start_date = end_date - timedelta(days=7)
    elif period == "30d":
        start_date = end_date - timedelta(days=30)
    else:
        start_date = end_date - timedelta(days=90)
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= start_date,
        )
    )
    
    result = await session.execute(stmt)
    trades = result.scalars().all()
    
    # Group by symbol
    by_symbol: Dict[str, Dict] = {}
    for t in trades:
        if t.symbol not in by_symbol:
            by_symbol[t.symbol] = {
                "trades": 0,
                "winners": 0,
                "pnl": 0,
                "fees": 0,
            }
        by_symbol[t.symbol]["trades"] += 1
        by_symbol[t.symbol]["pnl"] += float(t.pnl or 0)
        by_symbol[t.symbol]["fees"] += float(t.fees or 0)
        if t.pnl and t.pnl > 0:
            by_symbol[t.symbol]["winners"] += 1
    
    symbols = [
        {
            "symbol": sym,
            "trades": stats["trades"],
            "total_pnl": stats["pnl"],
            "win_rate": stats["winners"] / stats["trades"] * 100 if stats["trades"] > 0 else 0,
            "avg_trade": stats["pnl"] / stats["trades"] if stats["trades"] > 0 else 0,
            "total_fees": stats["fees"],
        }
        for sym, stats in by_symbol.items()
    ]
    
    # Sort by PnL
    symbols.sort(key=lambda x: x["total_pnl"], reverse=True)
    
    return {
        "period": period,
        "symbols": symbols,
    }


@router.get("/by-agent")
async def get_trades_by_agent(
    period: str = Query("30d", regex="^(7d|30d|90d)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get trade performance grouped by signal source/agent."""
    
    end_date = datetime.utcnow()
    if period == "7d":
        start_date = end_date - timedelta(days=7)
    elif period == "30d":
        start_date = end_date - timedelta(days=30)
    else:
        start_date = end_date - timedelta(days=90)
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= start_date,
        )
    )
    
    result = await session.execute(stmt)
    trades = result.scalars().all()
    
    # Group by agent
    by_agent: Dict[str, Dict] = {}
    for t in trades:
        agent = t.signal_source or "manual"
        if agent not in by_agent:
            by_agent[agent] = {
                "trades": 0,
                "winners": 0,
                "pnl": 0,
            }
        by_agent[agent]["trades"] += 1
        by_agent[agent]["pnl"] += float(t.pnl or 0)
        if t.pnl and t.pnl > 0:
            by_agent[agent]["winners"] += 1
    
    agents = [
        {
            "agent": agent,
            "trades": stats["trades"],
            "total_pnl": stats["pnl"],
            "win_rate": stats["winners"] / stats["trades"] * 100 if stats["trades"] > 0 else 0,
            "avg_trade": stats["pnl"] / stats["trades"] if stats["trades"] > 0 else 0,
        }
        for agent, stats in by_agent.items()
    ]
    
    # Sort by PnL
    agents.sort(key=lambda x: x["total_pnl"], reverse=True)
    
    return {
        "period": period,
        "agents": agents,
    }


@router.get("/time-analysis")
async def get_time_analysis(
    period: str = Query("30d", regex="^(7d|30d|90d)$"),
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get trade performance by time (hour, day of week)."""
    
    end_date = datetime.utcnow()
    if period == "7d":
        start_date = end_date - timedelta(days=7)
    elif period == "30d":
        start_date = end_date - timedelta(days=30)
    else:
        start_date = end_date - timedelta(days=90)
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= start_date,
        )
    )
    
    result = await session.execute(stmt)
    trades = result.scalars().all()
    
    # By hour
    by_hour: Dict[int, Dict] = {h: {"trades": 0, "pnl": 0} for h in range(24)}
    for t in trades:
        hour = t.entry_time.hour
        by_hour[hour]["trades"] += 1
        by_hour[hour]["pnl"] += float(t.pnl or 0)
    
    # By day of week
    by_dow: Dict[int, Dict] = {d: {"trades": 0, "pnl": 0} for d in range(7)}
    for t in trades:
        dow = t.entry_time.weekday()
        by_dow[dow]["trades"] += 1
        by_dow[dow]["pnl"] += float(t.pnl or 0)
    
    dow_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    
    return {
        "period": period,
        "by_hour": [
            {"hour": h, "trades": by_hour[h]["trades"], "pnl": by_hour[h]["pnl"]}
            for h in range(24)
        ],
        "by_day_of_week": [
            {"day": dow_names[d], "trades": by_dow[d]["trades"], "pnl": by_dow[d]["pnl"]}
            for d in range(7)
        ],
        "best_hour": max(by_hour.items(), key=lambda x: x[1]["pnl"])[0],
        "best_day": dow_names[max(by_dow.items(), key=lambda x: x[1]["pnl"])[0]],
    }


@router.get("/{trade_id}")
async def get_trade_details(
    trade_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Get detailed trade analytics."""
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.trade_id == trade_id,
            TradeAnalytics.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    trade = result.scalar_one_or_none()
    
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")
    
    return {
        "id": str(trade.id),
        "trade_id": str(trade.trade_id),
        "symbol": trade.symbol,
        "side": trade.side,
        "entry_time": trade.entry_time.isoformat(),
        "exit_time": trade.exit_time.isoformat() if trade.exit_time else None,
        "pnl": float(trade.pnl) if trade.pnl else None,
        "pnl_pct": trade.pnl_pct,
        "fees": float(trade.fees) if trade.fees else None,
        "slippage": float(trade.slippage) if trade.slippage else None,
        "signal_source": trade.signal_source,
        "strategy_name": trade.strategy_name,
        "position_size_pct": trade.position_size_pct,
        "risk_reward_ratio": trade.risk_reward_ratio,
        "market_volatility": trade.market_volatility,
        "market_trend": trade.market_trend,
        "volume_percentile": trade.volume_percentile,
        "expected_price": float(trade.expected_price) if trade.expected_price else None,
        "actual_avg_price": float(trade.actual_avg_price) if trade.actual_avg_price else None,
        "price_improvement": trade.price_improvement,
        "mae": trade.mae,
        "mfe": trade.mfe,
        "hold_duration_hours": trade.hold_duration_hours,
        "time_to_profit_hours": trade.time_to_profit_hours,
        "tags": trade.tags,
        "created_at": trade.created_at.isoformat(),
    }


@router.put("/{trade_id}")
async def update_trade_analytics(
    trade_id: UUID,
    request: TradeAnalyticsRequest,
    user_id: UUID = Depends(get_user_id),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """Update trade analytics (e.g., when trade is closed)."""
    
    stmt = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.trade_id == trade_id,
            TradeAnalytics.user_id == user_id,
        )
    )
    
    result = await session.execute(stmt)
    trade = result.scalar_one_or_none()
    
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")
    
    # Update fields
    if request.exit_time:
        trade.exit_time = request.exit_time
        # Calculate hold duration
        trade.hold_duration_hours = (
            request.exit_time - trade.entry_time
        ).total_seconds() / 3600
    
    if request.pnl is not None:
        trade.pnl = request.pnl
    if request.pnl_pct is not None:
        trade.pnl_pct = request.pnl_pct
    if request.fees is not None:
        trade.fees = request.fees
    if request.slippage is not None:
        trade.slippage = request.slippage
    if request.tags:
        trade.tags = request.tags
    
    await session.flush()
    
    return {
        "id": str(trade.id),
        "trade_id": str(trade.trade_id),
        "message": "Trade analytics updated",
    }
