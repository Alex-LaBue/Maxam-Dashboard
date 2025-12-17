"""
Historical Data API endpoints.
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_session
from src.models import HistoricalDataset, AssetClass
from src.services.data_provider import data_provider

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/data", tags=["Historical Data"])


# Request/Response Models

class OHLCVResponse(BaseModel):
    """OHLCV data response."""
    symbol: str
    exchange: str
    timeframe: str
    candles: List[Dict[str, Any]]
    total_bars: int


class DatasetResponse(BaseModel):
    """Dataset metadata response."""
    id: str
    symbol: str
    exchange: str
    timeframe: str
    asset_class: str
    start_date: str
    end_date: str
    total_bars: int
    quality_score: Optional[float]
    last_updated: str


class SymbolInfo(BaseModel):
    """Symbol information."""
    symbol: str
    exchange: str
    asset_class: str
    base_currency: str
    quote_currency: str


# Endpoints

@router.get("/historical")
async def get_historical_data(
    symbol: str = Query(..., description="Trading pair symbol"),
    exchange: str = Query(default="binance"),
    timeframe: str = Query(default="1h"),
    start: datetime = Query(..., description="Start datetime"),
    end: datetime = Query(..., description="End datetime"),
    limit: Optional[int] = Query(default=None, le=10000),
):
    """Fetch historical OHLCV data."""
    if start >= end:
        raise HTTPException(
            status_code=400,
            detail="End date must be after start date",
        )
    
    try:
        data = await data_provider.get_historical_data(
            symbol=symbol,
            exchange=exchange,
            timeframe=timeframe,
            start_date=start,
            end_date=end,
        )
        
        if data.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No data found for {symbol} on {exchange}",
            )
        
        # Convert to list of dicts
        candles = data.to_dict(orient="records")
        
        # Apply limit
        if limit and len(candles) > limit:
            candles = candles[-limit:]
        
        # Convert timestamps
        for c in candles:
            if hasattr(c["timestamp"], "isoformat"):
                c["timestamp"] = c["timestamp"].isoformat()
        
        return OHLCVResponse(
            symbol=symbol,
            exchange=exchange,
            timeframe=timeframe,
            candles=candles,
            total_bars=len(candles),
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching historical data: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/datasets")
async def list_datasets(
    exchange: Optional[str] = None,
    asset_class: Optional[AssetClass] = None,
    session: AsyncSession = Depends(get_session),
):
    """List available cached datasets."""
    query = select(HistoricalDataset)
    
    if exchange:
        query = query.where(HistoricalDataset.exchange == exchange)
    if asset_class:
        query = query.where(HistoricalDataset.asset_class == asset_class)
    
    query = query.order_by(HistoricalDataset.symbol)
    
    result = await session.execute(query)
    datasets = result.scalars().all()
    
    return {
        "datasets": [
            DatasetResponse(
                id=str(d.id),
                symbol=d.symbol,
                exchange=d.exchange,
                timeframe=d.timeframe,
                asset_class=d.asset_class.value,
                start_date=d.start_date.isoformat(),
                end_date=d.end_date.isoformat(),
                total_bars=d.total_bars,
                quality_score=d.quality_score,
                last_updated=d.last_updated.isoformat(),
            )
            for d in datasets
        ]
    }


@router.get("/symbols")
async def list_symbols(
    exchange: str = Query(default="binance"),
):
    """List available trading symbols for an exchange."""
    try:
        symbols = await data_provider.get_available_symbols(exchange)
        
        return {
            "exchange": exchange,
            "symbols": symbols[:500],  # Limit response size
            "total": len(symbols),
        }
    
    except Exception as e:
        logger.error(f"Error fetching symbols: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/exchanges")
async def list_exchanges():
    """List supported exchanges."""
    return {
        "exchanges": [
            {
                "name": "binance",
                "display_name": "Binance",
                "type": "cex",
                "asset_classes": ["crypto"],
            },
            {
                "name": "coinbase",
                "display_name": "Coinbase",
                "type": "cex",
                "asset_classes": ["crypto"],
            },
            {
                "name": "jupiter",
                "display_name": "Jupiter (Solana)",
                "type": "dex",
                "asset_classes": ["crypto"],
            },
            {
                "name": "raydium",
                "display_name": "Raydium (Solana)",
                "type": "dex",
                "asset_classes": ["crypto"],
            },
        ]
    }


@router.get("/timeframes")
async def list_timeframes():
    """List supported timeframes."""
    return {
        "timeframes": [
            {"value": "1m", "label": "1 Minute", "seconds": 60},
            {"value": "5m", "label": "5 Minutes", "seconds": 300},
            {"value": "15m", "label": "15 Minutes", "seconds": 900},
            {"value": "30m", "label": "30 Minutes", "seconds": 1800},
            {"value": "1h", "label": "1 Hour", "seconds": 3600},
            {"value": "4h", "label": "4 Hours", "seconds": 14400},
            {"value": "1d", "label": "1 Day", "seconds": 86400},
            {"value": "1w", "label": "1 Week", "seconds": 604800},
        ]
    }


@router.post("/synthetic")
async def generate_synthetic_data(
    symbol: str = Query(default="SYNTHETIC/USD"),
    start: datetime = Query(...),
    end: datetime = Query(...),
    timeframe: str = Query(default="1h"),
    initial_price: float = Query(default=100.0),
    volatility: float = Query(default=0.02, ge=0.001, le=0.5),
    drift: float = Query(default=0.0001, ge=-0.01, le=0.01),
):
    """Generate synthetic OHLCV data for testing."""
    if start >= end:
        raise HTTPException(
            status_code=400,
            detail="End date must be after start date",
        )
    
    data = data_provider.generate_synthetic_data(
        symbol=symbol,
        start_date=start,
        end_date=end,
        timeframe=timeframe,
        initial_price=initial_price,
        volatility=volatility,
        drift=drift,
    )
    
    candles = data.to_dict(orient="records")
    for c in candles:
        if hasattr(c["timestamp"], "isoformat"):
            c["timestamp"] = c["timestamp"].isoformat()
    
    return OHLCVResponse(
        symbol=symbol,
        exchange="synthetic",
        timeframe=timeframe,
        candles=candles,
        total_bars=len(candles),
    )
