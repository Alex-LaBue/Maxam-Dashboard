"""
Data export API endpoints.
"""
import csv
import io
import json
import logging
from datetime import datetime, date, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_session
from src.models import (
    DailyPerformance,
    MonthlyPerformance,
    TradeAnalytics,
    PerformanceSnapshot,
    PortfolioSnapshot,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/exports", tags=["Exports"])


# Response Models

class ExportFormatInfo(BaseModel):
    """Export format information."""
    format: str
    description: str
    mime_type: str
    extension: str


EXPORT_FORMATS = [
    ExportFormatInfo(
        format="json",
        description="JSON format",
        mime_type="application/json",
        extension=".json",
    ),
    ExportFormatInfo(
        format="csv",
        description="CSV format for spreadsheets",
        mime_type="text/csv",
        extension=".csv",
    ),
    ExportFormatInfo(
        format="xlsx",
        description="Excel format",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        extension=".xlsx",
    ),
]


# Helper functions

def dict_to_csv(data: List[dict]) -> str:
    """Convert list of dicts to CSV string."""
    if not data:
        return ""
    
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=data[0].keys())
    writer.writeheader()
    writer.writerows(data)
    return output.getvalue()


def generate_filename(prefix: str, format: str, start_date: date = None, end_date: date = None) -> str:
    """Generate export filename."""
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    if start_date and end_date:
        return f"{prefix}_{start_date}_{end_date}_{timestamp}.{format}"
    return f"{prefix}_{timestamp}.{format}"


# Endpoints

@router.get("/formats", response_model=List[ExportFormatInfo])
async def list_export_formats():
    """List available export formats."""
    return EXPORT_FORMATS


@router.get("/daily")
async def export_daily_performance(
    user_id: UUID = Query(..., description="User ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    format: str = Query("csv", regex="^(json|csv)$", description="Export format"),
    session: AsyncSession = Depends(get_session),
):
    """Export daily performance data."""
    if (end_date - start_date).days > 365:
        raise HTTPException(status_code=400, detail="Maximum export period is 365 days")
    
    query = select(DailyPerformance).where(
        and_(
            DailyPerformance.user_id == user_id,
            DailyPerformance.date >= start_date,
            DailyPerformance.date <= end_date,
        )
    ).order_by(DailyPerformance.date)
    
    result = await session.execute(query)
    data = result.scalars().all()
    
    if not data:
        raise HTTPException(status_code=404, detail="No data found for the specified period")
    
    # Convert to dict
    records = [
        {
            "date": str(d.date),
            "opening_equity": float(d.opening_equity),
            "closing_equity": float(d.closing_equity),
            "high_equity": float(d.high_equity) if d.high_equity else None,
            "low_equity": float(d.low_equity) if d.low_equity else None,
            "daily_return": d.daily_return,
            "daily_return_pct": d.daily_return_pct,
            "cumulative_return": d.cumulative_return,
            "realized_pnl": float(d.realized_pnl) if d.realized_pnl else 0,
            "fees_paid": float(d.fees_paid) if d.fees_paid else 0,
            "total_trades": d.total_trades,
            "winning_trades": d.winning_trades,
            "losing_trades": d.losing_trades,
            "volume_traded": float(d.volume_traded) if d.volume_traded else 0,
            "max_drawdown": d.max_drawdown,
            "benchmark_return": d.benchmark_return,
            "alpha": d.alpha,
            "beta": d.beta,
        }
        for d in data
    ]
    
    filename = generate_filename("daily_performance", format, start_date, end_date)
    
    if format == "json":
        return Response(
            content=json.dumps(records, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    else:  # csv
        csv_content = dict_to_csv(records)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


@router.get("/monthly")
async def export_monthly_performance(
    user_id: UUID = Query(..., description="User ID"),
    year: Optional[int] = Query(None, description="Filter by year"),
    format: str = Query("csv", regex="^(json|csv)$", description="Export format"),
    session: AsyncSession = Depends(get_session),
):
    """Export monthly performance data."""
    query = select(MonthlyPerformance).where(
        MonthlyPerformance.user_id == user_id
    )
    
    if year:
        query = query.where(MonthlyPerformance.year == year)
    
    query = query.order_by(
        MonthlyPerformance.year,
        MonthlyPerformance.month
    )
    
    result = await session.execute(query)
    data = result.scalars().all()
    
    if not data:
        raise HTTPException(status_code=404, detail="No data found")
    
    records = [
        {
            "year": m.year,
            "month": m.month,
            "opening_equity": float(m.opening_equity),
            "closing_equity": float(m.closing_equity),
            "monthly_return": m.monthly_return,
            "monthly_return_pct": m.monthly_return_pct,
            "ytd_return": m.ytd_return,
            "total_realized_pnl": float(m.total_realized_pnl) if m.total_realized_pnl else 0,
            "total_fees": float(m.total_fees) if m.total_fees else 0,
            "total_trades": m.total_trades,
            "total_volume": float(m.total_volume) if m.total_volume else 0,
            "win_rate": m.win_rate,
            "profit_factor": m.profit_factor,
            "sharpe_ratio": m.sharpe_ratio,
            "sortino_ratio": m.sortino_ratio,
            "max_drawdown": m.max_drawdown,
            "volatility": m.volatility,
            "benchmark_return": m.benchmark_return,
            "alpha": m.alpha,
            "beta": m.beta,
        }
        for m in data
    ]
    
    filename = generate_filename("monthly_performance", format)
    
    if format == "json":
        return Response(
            content=json.dumps(records, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    else:
        csv_content = dict_to_csv(records)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


@router.get("/trades")
async def export_trades(
    user_id: UUID = Query(..., description="User ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    format: str = Query("csv", regex="^(json|csv)$", description="Export format"),
    session: AsyncSession = Depends(get_session),
):
    """Export trade history."""
    if (end_date - start_date).days > 365:
        raise HTTPException(status_code=400, detail="Maximum export period is 365 days")
    
    query = select(TradeAnalytics).where(
        and_(
            TradeAnalytics.user_id == user_id,
            TradeAnalytics.entry_time >= datetime.combine(start_date, datetime.min.time()),
            TradeAnalytics.entry_time <= datetime.combine(end_date, datetime.max.time()),
        )
    )
    
    if symbol:
        query = query.where(TradeAnalytics.symbol == symbol)
    
    query = query.order_by(TradeAnalytics.entry_time)
    
    result = await session.execute(query)
    data = result.scalars().all()
    
    if not data:
        raise HTTPException(status_code=404, detail="No trades found for the specified period")
    
    records = [
        {
            "trade_id": str(t.trade_id),
            "symbol": t.symbol,
            "side": t.side,
            "entry_time": t.entry_time.isoformat(),
            "exit_time": t.exit_time.isoformat() if t.exit_time else None,
            "pnl": float(t.pnl) if t.pnl else None,
            "pnl_pct": t.pnl_pct,
            "fees": float(t.fees) if t.fees else 0,
            "slippage": float(t.slippage) if t.slippage else 0,
            "signal_source": t.signal_source,
            "strategy_name": t.strategy_name,
            "market_volatility": t.market_volatility,
            "market_trend": t.market_trend,
            "position_size_pct": t.position_size_pct,
            "risk_reward_ratio": t.risk_reward_ratio,
            "mae": t.mae,
            "mfe": t.mfe,
            "hold_duration_hours": t.hold_duration_hours,
            "tags": ",".join(t.tags) if t.tags else None,
        }
        for t in data
    ]
    
    filename = generate_filename("trades", format, start_date, end_date)
    
    if format == "json":
        return Response(
            content=json.dumps(records, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    else:
        csv_content = dict_to_csv(records)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


@router.get("/portfolio")
async def export_portfolio_snapshots(
    user_id: UUID = Query(..., description="User ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    interval: str = Query("daily", regex="^(hourly|daily)$", description="Snapshot interval"),
    format: str = Query("csv", regex="^(json|csv)$", description="Export format"),
    session: AsyncSession = Depends(get_session),
):
    """Export portfolio snapshots."""
    if (end_date - start_date).days > 90:
        raise HTTPException(status_code=400, detail="Maximum export period is 90 days")
    
    query = select(PortfolioSnapshot).where(
        and_(
            PortfolioSnapshot.user_id == user_id,
            PortfolioSnapshot.timestamp >= datetime.combine(start_date, datetime.min.time()),
            PortfolioSnapshot.timestamp <= datetime.combine(end_date, datetime.max.time()),
        )
    ).order_by(PortfolioSnapshot.timestamp)
    
    result = await session.execute(query)
    data = result.scalars().all()
    
    if not data:
        raise HTTPException(status_code=404, detail="No snapshots found for the specified period")
    
    # If daily interval, filter to one per day
    if interval == "daily":
        daily_data = {}
        for snapshot in data:
            day = snapshot.timestamp.date()
            if day not in daily_data:
                daily_data[day] = snapshot
        data = list(daily_data.values())
    
    records = [
        {
            "timestamp": s.timestamp.isoformat(),
            "total_equity": float(s.total_equity),
            "cash": float(s.cash),
            "positions_count": len(s.positions) if s.positions else 0,
            "allocation_crypto": s.allocation_crypto,
            "allocation_stocks": s.allocation_stocks,
            "allocation_bonds": s.allocation_bonds,
            "allocation_commodities": s.allocation_commodities,
            "allocation_derivatives": s.allocation_derivatives,
            "allocation_cash": s.allocation_cash,
            "top_5_concentration": s.top_5_concentration,
            "herfindahl_index": s.herfindahl_index,
        }
        for s in data
    ]
    
    filename = generate_filename("portfolio_snapshots", format, start_date, end_date)
    
    if format == "json":
        # Include full position details for JSON
        for i, s in enumerate(data):
            records[i]["positions"] = s.positions
        
        return Response(
            content=json.dumps(records, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    else:
        csv_content = dict_to_csv(records)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


@router.get("/equity-curve")
async def export_equity_curve(
    user_id: UUID = Query(..., description="User ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    format: str = Query("csv", regex="^(json|csv)$", description="Export format"),
    session: AsyncSession = Depends(get_session),
):
    """Export equity curve data."""
    if (end_date - start_date).days > 365:
        raise HTTPException(status_code=400, detail="Maximum export period is 365 days")
    
    query = select(PerformanceSnapshot).where(
        and_(
            PerformanceSnapshot.user_id == user_id,
            PerformanceSnapshot.timestamp >= datetime.combine(start_date, datetime.min.time()),
            PerformanceSnapshot.timestamp <= datetime.combine(end_date, datetime.max.time()),
        )
    ).order_by(PerformanceSnapshot.timestamp)
    
    result = await session.execute(query)
    data = result.scalars().all()
    
    if not data:
        raise HTTPException(status_code=404, detail="No data found for the specified period")
    
    # Calculate returns and drawdowns
    records = []
    peak_equity = 0
    cumulative_return = 0
    prev_equity = float(data[0].total_equity) if data else 0
    
    for s in data:
        equity = float(s.total_equity)
        if equity > peak_equity:
            peak_equity = equity
        
        drawdown = (peak_equity - equity) / peak_equity if peak_equity > 0 else 0
        daily_return = (equity - prev_equity) / prev_equity if prev_equity > 0 else 0
        cumulative_return = (equity - float(data[0].total_equity)) / float(data[0].total_equity) if float(data[0].total_equity) > 0 else 0
        
        records.append({
            "timestamp": s.timestamp.isoformat(),
            "equity": equity,
            "cash": float(s.cash_balance),
            "positions_value": float(s.positions_value),
            "daily_return": daily_return,
            "cumulative_return": cumulative_return,
            "drawdown": drawdown,
            "peak_equity": peak_equity,
        })
        
        prev_equity = equity
    
    filename = generate_filename("equity_curve", format, start_date, end_date)
    
    if format == "json":
        return Response(
            content=json.dumps(records, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    else:
        csv_content = dict_to_csv(records)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


@router.post("/bulk")
async def create_bulk_export(
    user_id: UUID = Query(..., description="User ID"),
    export_types: List[str] = Query(..., description="Types to export (daily, monthly, trades, portfolio)"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    format: str = Query("json", regex="^(json|csv)$", description="Export format"),
):
    """Create bulk export job for multiple data types."""
    valid_types = ["daily", "monthly", "trades", "portfolio", "equity_curve"]
    invalid_types = [t for t in export_types if t not in valid_types]
    
    if invalid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid export types: {invalid_types}. Valid types: {valid_types}",
        )
    
    # In a full implementation, this would queue a background job
    # For now, return a placeholder
    from uuid import uuid4
    
    job_id = uuid4()
    return {
        "job_id": str(job_id),
        "status": "queued",
        "export_types": export_types,
        "period": {"start": str(start_date), "end": str(end_date)},
        "format": format,
        "estimated_completion": datetime.utcnow() + timedelta(minutes=5),
    }
