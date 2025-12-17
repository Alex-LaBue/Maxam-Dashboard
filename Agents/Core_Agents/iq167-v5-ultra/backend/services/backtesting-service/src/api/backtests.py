"""
Backtests API endpoints.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.redis import redis_client
from src.models import (
    Backtest,
    BacktestResult,
    BacktestTrade,
    EquityCurvePoint,
    BacktestStatus,
    StrategyType,
    AssetClass,
)
from src.services.backtest_manager import backtest_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/backtests", tags=["Backtests"])


# Request/Response Models

class CreateBacktestRequest(BaseModel):
    """Request to create a new backtest."""
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    strategy_type: StrategyType
    strategy_name: str = Field(..., max_length=100)
    strategy_config: Dict[str, Any]
    strategy_code: Optional[str] = None
    symbols: List[str] = Field(..., min_items=1, max_items=20)
    exchange: str = Field(default="binance", max_length=50)
    timeframe: str = Field(default="1h", max_length=10)
    asset_class: AssetClass = AssetClass.CRYPTO
    start_date: datetime
    end_date: datetime
    initial_capital: float = Field(default=100000.0, gt=0)
    commission_rate: float = Field(default=0.001, ge=0, le=0.1)
    slippage_rate: float = Field(default=0.0005, ge=0, le=0.1)
    max_position_size: Optional[float] = Field(None, gt=0, le=1)
    stop_loss_pct: Optional[float] = Field(None, gt=0, le=1)
    take_profit_pct: Optional[float] = Field(None, gt=0)
    tags: Optional[List[str]] = None


class BacktestResponse(BaseModel):
    """Backtest response model."""
    id: str
    user_id: str
    name: str
    description: Optional[str]
    strategy_type: str
    strategy_name: str
    symbols: List[str]
    exchange: str
    timeframe: str
    start_date: datetime
    end_date: datetime
    initial_capital: float
    status: str
    progress: float
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    tags: Optional[List[str]]


class BacktestResultResponse(BaseModel):
    """Backtest results response."""
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    cagr: Optional[float]
    annualized_return: Optional[float]
    annualized_volatility: Optional[float]
    sharpe_ratio: Optional[float]
    sortino_ratio: Optional[float]
    calmar_ratio: Optional[float]
    max_drawdown: Optional[float]
    max_drawdown_pct: Optional[float]
    max_drawdown_duration_days: Optional[int]
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: Optional[float]
    profit_factor: Optional[float]
    avg_trade_return: Optional[float]
    total_commission: float
    total_slippage: float


class TradeResponse(BaseModel):
    """Trade response model."""
    id: str
    trade_number: int
    symbol: str
    side: str
    entry_time: datetime
    entry_price: float
    quantity: float
    exit_time: Optional[datetime]
    exit_price: Optional[float]
    exit_reason: Optional[str]
    pnl: Optional[float]
    pnl_pct: Optional[float]
    commission: float


class EquityPointResponse(BaseModel):
    """Equity curve point response."""
    timestamp: datetime
    equity: float
    cash: float
    returns: float
    cumulative_returns: float
    drawdown_pct: float


# Endpoints

@router.post("")
async def create_backtest(
    request: CreateBacktestRequest,
    user_id: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Create and queue a new backtest."""
    # Validate date range
    if request.start_date >= request.end_date:
        raise HTTPException(
            status_code=400,
            detail="End date must be after start date",
        )
    
    # Check user's backtest count
    count_result = await session.execute(
        select(func.count(Backtest.id)).where(
            Backtest.user_id == UUID(user_id),
            Backtest.status.in_([BacktestStatus.PENDING, BacktestStatus.QUEUED, BacktestStatus.RUNNING]),
        )
    )
    active_count = count_result.scalar()
    
    if active_count >= 10:
        raise HTTPException(
            status_code=429,
            detail="Maximum 10 active backtests allowed",
        )
    
    try:
        backtest = await backtest_manager.submit_backtest(
            user_id=UUID(user_id),
            name=request.name,
            description=request.description,
            strategy_type=request.strategy_type,
            strategy_name=request.strategy_name,
            strategy_config=request.strategy_config,
            strategy_code=request.strategy_code,
            symbols=request.symbols,
            exchange=request.exchange,
            timeframe=request.timeframe,
            start_date=request.start_date,
            end_date=request.end_date,
            initial_capital=request.initial_capital,
            commission_rate=request.commission_rate,
            slippage_rate=request.slippage_rate,
            max_position_size=request.max_position_size,
            stop_loss_pct=request.stop_loss_pct,
            take_profit_pct=request.take_profit_pct,
            tags=request.tags,
        )
        
        return BacktestResponse(
            id=str(backtest.id),
            user_id=str(backtest.user_id),
            name=backtest.name,
            description=backtest.description,
            strategy_type=backtest.strategy_type.value,
            strategy_name=backtest.strategy_name,
            symbols=backtest.symbols,
            exchange=backtest.exchange,
            timeframe=backtest.timeframe,
            start_date=backtest.start_date,
            end_date=backtest.end_date,
            initial_capital=backtest.initial_capital,
            status=backtest.status.value,
            progress=backtest.progress,
            created_at=backtest.created_at,
            started_at=backtest.started_at,
            completed_at=backtest.completed_at,
            error_message=backtest.error_message,
            tags=backtest.tags,
        )
    
    except Exception as e:
        logger.error(f"Error creating backtest: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("")
async def list_backtests(
    user_id: str = Query(...),
    status: Optional[BacktestStatus] = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """List backtests for a user."""
    query = select(Backtest).where(Backtest.user_id == UUID(user_id))
    
    if status:
        query = query.where(Backtest.status == status)
    
    query = query.order_by(Backtest.created_at.desc())
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    backtests = result.scalars().all()
    
    # Get total count
    count_query = select(func.count(Backtest.id)).where(
        Backtest.user_id == UUID(user_id)
    )
    if status:
        count_query = count_query.where(Backtest.status == status)
    
    count_result = await session.execute(count_query)
    total = count_result.scalar()
    
    return {
        "backtests": [
            BacktestResponse(
                id=str(bt.id),
                user_id=str(bt.user_id),
                name=bt.name,
                description=bt.description,
                strategy_type=bt.strategy_type.value,
                strategy_name=bt.strategy_name,
                symbols=bt.symbols,
                exchange=bt.exchange,
                timeframe=bt.timeframe,
                start_date=bt.start_date,
                end_date=bt.end_date,
                initial_capital=bt.initial_capital,
                status=bt.status.value,
                progress=bt.progress,
                created_at=bt.created_at,
                started_at=bt.started_at,
                completed_at=bt.completed_at,
                error_message=bt.error_message,
                tags=bt.tags,
            )
            for bt in backtests
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{backtest_id}")
async def get_backtest(
    backtest_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get backtest details."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == UUID(backtest_id))
    )
    backtest = result.scalar_one_or_none()
    
    if not backtest:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    return BacktestResponse(
        id=str(backtest.id),
        user_id=str(backtest.user_id),
        name=backtest.name,
        description=backtest.description,
        strategy_type=backtest.strategy_type.value,
        strategy_name=backtest.strategy_name,
        symbols=backtest.symbols,
        exchange=backtest.exchange,
        timeframe=backtest.timeframe,
        start_date=backtest.start_date,
        end_date=backtest.end_date,
        initial_capital=backtest.initial_capital,
        status=backtest.status.value,
        progress=backtest.progress,
        created_at=backtest.created_at,
        started_at=backtest.started_at,
        completed_at=backtest.completed_at,
        error_message=backtest.error_message,
        tags=backtest.tags,
    )


@router.get("/{backtest_id}/progress")
async def get_backtest_progress(backtest_id: str):
    """Get real-time backtest progress."""
    progress = await redis_client.get_progress(backtest_id)
    
    if not progress:
        raise HTTPException(status_code=404, detail="Progress not found")
    
    return progress


@router.get("/{backtest_id}/results")
async def get_backtest_results(
    backtest_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get backtest results."""
    result = await session.execute(
        select(BacktestResult).where(
            BacktestResult.backtest_id == UUID(backtest_id)
        )
    )
    results = result.scalar_one_or_none()
    
    if not results:
        raise HTTPException(status_code=404, detail="Results not found")
    
    return BacktestResultResponse(
        initial_capital=results.initial_capital,
        final_capital=results.final_capital,
        total_return=results.total_return,
        total_return_pct=results.total_return_pct,
        cagr=results.cagr,
        annualized_return=results.annualized_return,
        annualized_volatility=results.annualized_volatility,
        sharpe_ratio=results.sharpe_ratio,
        sortino_ratio=results.sortino_ratio,
        calmar_ratio=results.calmar_ratio,
        max_drawdown=results.max_drawdown,
        max_drawdown_pct=results.max_drawdown_pct,
        max_drawdown_duration_days=results.max_drawdown_duration_days,
        total_trades=results.total_trades,
        winning_trades=results.winning_trades,
        losing_trades=results.losing_trades,
        win_rate=results.win_rate,
        profit_factor=results.profit_factor,
        avg_trade_return=results.avg_trade_return,
        total_commission=results.total_commission,
        total_slippage=results.total_slippage,
    )


@router.get("/{backtest_id}/trades")
async def get_backtest_trades(
    backtest_id: str,
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """Get backtest trades."""
    query = (
        select(BacktestTrade)
        .where(BacktestTrade.backtest_id == UUID(backtest_id))
        .order_by(BacktestTrade.trade_number)
        .limit(limit)
        .offset(offset)
    )
    
    result = await session.execute(query)
    trades = result.scalars().all()
    
    # Get total count
    count_result = await session.execute(
        select(func.count(BacktestTrade.id)).where(
            BacktestTrade.backtest_id == UUID(backtest_id)
        )
    )
    total = count_result.scalar()
    
    return {
        "trades": [
            TradeResponse(
                id=str(t.id),
                trade_number=t.trade_number,
                symbol=t.symbol,
                side=t.side.value,
                entry_time=t.entry_time,
                entry_price=t.entry_price,
                quantity=t.quantity,
                exit_time=t.exit_time,
                exit_price=t.exit_price,
                exit_reason=t.exit_reason,
                pnl=t.pnl,
                pnl_pct=t.pnl_pct,
                commission=t.commission,
            )
            for t in trades
        ],
        "total": total,
    }


@router.get("/{backtest_id}/equity-curve")
async def get_equity_curve(
    backtest_id: str,
    sample_size: int = Query(default=500, le=5000),
    session: AsyncSession = Depends(get_session),
):
    """Get backtest equity curve."""
    # Get total count
    count_result = await session.execute(
        select(func.count(EquityCurvePoint.id)).where(
            EquityCurvePoint.backtest_id == UUID(backtest_id)
        )
    )
    total = count_result.scalar()
    
    if total == 0:
        return {"equity_curve": [], "total": 0}
    
    # Sample if too large
    if total > sample_size:
        # Use every Nth point
        step = total // sample_size
        query = (
            select(EquityCurvePoint)
            .where(EquityCurvePoint.backtest_id == UUID(backtest_id))
            .where(EquityCurvePoint.bar_index % step == 0)
            .order_by(EquityCurvePoint.bar_index)
        )
    else:
        query = (
            select(EquityCurvePoint)
            .where(EquityCurvePoint.backtest_id == UUID(backtest_id))
            .order_by(EquityCurvePoint.bar_index)
        )
    
    result = await session.execute(query)
    points = result.scalars().all()
    
    return {
        "equity_curve": [
            EquityPointResponse(
                timestamp=p.timestamp,
                equity=p.equity,
                cash=p.cash,
                returns=p.returns,
                cumulative_returns=p.cumulative_returns,
                drawdown_pct=p.drawdown_pct,
            )
            for p in points
        ],
        "total": total,
    }


@router.post("/{backtest_id}/cancel")
async def cancel_backtest(backtest_id: str):
    """Cancel a running or queued backtest."""
    success = await backtest_manager.cancel_backtest(backtest_id)
    
    if not success:
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel backtest (not running or queued)",
        )
    
    return {"success": True, "message": "Backtest cancelled"}


@router.delete("/{backtest_id}")
async def delete_backtest(backtest_id: str):
    """Delete a backtest."""
    # First try to cancel if running
    await backtest_manager.cancel_backtest(backtest_id)
    
    success = await backtest_manager.delete_backtest(UUID(backtest_id))
    
    if not success:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    return {"success": True}


@router.post("/{backtest_id}/clone")
async def clone_backtest(
    backtest_id: str,
    user_id: str = Query(...),
    new_name: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    """Clone an existing backtest configuration."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == UUID(backtest_id))
    )
    original = result.scalar_one_or_none()
    
    if not original:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    # Create new backtest with same config
    backtest = await backtest_manager.submit_backtest(
        user_id=UUID(user_id),
        name=new_name or f"{original.name} (Copy)",
        description=original.description,
        strategy_type=original.strategy_type,
        strategy_name=original.strategy_name,
        strategy_config=original.strategy_config,
        strategy_code=original.strategy_code,
        symbols=original.symbols,
        exchange=original.exchange,
        timeframe=original.timeframe,
        start_date=original.start_date,
        end_date=original.end_date,
        initial_capital=original.initial_capital,
        commission_rate=original.commission_rate,
        slippage_rate=original.slippage_rate,
        max_position_size=original.max_position_size,
        stop_loss_pct=original.stop_loss_pct,
        take_profit_pct=original.take_profit_pct,
        tags=original.tags,
    )
    
    return BacktestResponse(
        id=str(backtest.id),
        user_id=str(backtest.user_id),
        name=backtest.name,
        description=backtest.description,
        strategy_type=backtest.strategy_type.value,
        strategy_name=backtest.strategy_name,
        symbols=backtest.symbols,
        exchange=backtest.exchange,
        timeframe=backtest.timeframe,
        start_date=backtest.start_date,
        end_date=backtest.end_date,
        initial_capital=backtest.initial_capital,
        status=backtest.status.value,
        progress=backtest.progress,
        created_at=backtest.created_at,
        started_at=backtest.started_at,
        completed_at=backtest.completed_at,
        error_message=backtest.error_message,
        tags=backtest.tags,
    )
