"""
Price alerts API endpoints.
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import PriceAlert, NotificationChannel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alerts", tags=["Price Alerts"])


# Request/Response Models

class CreatePriceAlertRequest(BaseModel):
    """Request to create a price alert."""
    symbol: str = Field(..., max_length=20)
    condition: str = Field(..., pattern=r"^(above|below|crosses_above|crosses_below)$")
    price: str  # String to preserve precision
    recurring: bool = False
    cooldown_minutes: int = Field(default=60, ge=1, le=1440)
    channels: List[str]
    expires_at: Optional[datetime] = None


class UpdatePriceAlertRequest(BaseModel):
    """Request to update a price alert."""
    condition: Optional[str] = Field(None, pattern=r"^(above|below|crosses_above|crosses_below)$")
    price: Optional[str] = None
    recurring: Optional[bool] = None
    cooldown_minutes: Optional[int] = Field(None, ge=1, le=1440)
    channels: Optional[List[str]] = None
    enabled: Optional[bool] = None
    expires_at: Optional[datetime] = None


class PriceAlertResponse(BaseModel):
    """Price alert response."""
    id: str
    user_id: str
    symbol: str
    condition: str
    price: str
    recurring: bool
    cooldown_minutes: int
    channels: List[str]
    enabled: bool
    triggered: bool
    triggered_at: Optional[datetime]
    triggered_price: Optional[str]
    created_at: datetime
    expires_at: Optional[datetime]


# Endpoints

@router.post("")
async def create_price_alert(
    user_id: str,
    request: CreatePriceAlertRequest,
    session: AsyncSession = Depends(get_session),
):
    """Create a new price alert."""
    # Validate channels
    valid_channels = [c.value for c in NotificationChannel]
    for channel in request.channels:
        if channel not in valid_channels:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid channel: {channel}",
            )
    
    # Check existing alerts limit (e.g., max 50 per user)
    count_result = await session.execute(
        select(func.count(PriceAlert.id)).where(
            PriceAlert.user_id == UUID(user_id)
        )
    )
    current_count = count_result.scalar()
    
    if current_count >= 50:
        raise HTTPException(
            status_code=400,
            detail="Maximum number of alerts reached (50)",
        )
    
    alert = PriceAlert(
        id=uuid4(),
        user_id=UUID(user_id),
        symbol=request.symbol.upper(),
        condition=request.condition,
        price=request.price,
        recurring=request.recurring,
        cooldown_minutes=request.cooldown_minutes,
        channels=request.channels,
        expires_at=request.expires_at,
    )
    session.add(alert)
    await session.commit()
    
    return PriceAlertResponse(
        id=str(alert.id),
        user_id=str(alert.user_id),
        symbol=alert.symbol,
        condition=alert.condition,
        price=alert.price,
        recurring=alert.recurring,
        cooldown_minutes=alert.cooldown_minutes,
        channels=alert.channels,
        enabled=alert.enabled,
        triggered=alert.triggered,
        triggered_at=alert.triggered_at,
        triggered_price=alert.triggered_price,
        created_at=alert.created_at,
        expires_at=alert.expires_at,
    )


@router.get("")
async def list_price_alerts(
    user_id: str,
    symbol: Optional[str] = None,
    enabled: Optional[bool] = None,
    triggered: Optional[bool] = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """List price alerts for a user."""
    query = select(PriceAlert).where(
        PriceAlert.user_id == UUID(user_id)
    ).order_by(PriceAlert.created_at.desc())
    
    if symbol:
        query = query.where(PriceAlert.symbol == symbol.upper())
    
    if enabled is not None:
        query = query.where(PriceAlert.enabled == enabled)
    
    if triggered is not None:
        query = query.where(PriceAlert.triggered == triggered)
    
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    alerts = result.scalars().all()
    
    # Get total count
    count_query = select(func.count(PriceAlert.id)).where(
        PriceAlert.user_id == UUID(user_id)
    )
    if symbol:
        count_query = count_query.where(PriceAlert.symbol == symbol.upper())
    if enabled is not None:
        count_query = count_query.where(PriceAlert.enabled == enabled)
    if triggered is not None:
        count_query = count_query.where(PriceAlert.triggered == triggered)
    
    count_result = await session.execute(count_query)
    total = count_result.scalar()
    
    return {
        "alerts": [
            PriceAlertResponse(
                id=str(a.id),
                user_id=str(a.user_id),
                symbol=a.symbol,
                condition=a.condition,
                price=a.price,
                recurring=a.recurring,
                cooldown_minutes=a.cooldown_minutes,
                channels=a.channels,
                enabled=a.enabled,
                triggered=a.triggered,
                triggered_at=a.triggered_at,
                triggered_price=a.triggered_price,
                created_at=a.created_at,
                expires_at=a.expires_at,
            )
            for a in alerts
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{alert_id}")
async def get_price_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get a specific price alert."""
    result = await session.execute(
        select(PriceAlert).where(PriceAlert.id == UUID(alert_id))
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    return PriceAlertResponse(
        id=str(alert.id),
        user_id=str(alert.user_id),
        symbol=alert.symbol,
        condition=alert.condition,
        price=alert.price,
        recurring=alert.recurring,
        cooldown_minutes=alert.cooldown_minutes,
        channels=alert.channels,
        enabled=alert.enabled,
        triggered=alert.triggered,
        triggered_at=alert.triggered_at,
        triggered_price=alert.triggered_price,
        created_at=alert.created_at,
        expires_at=alert.expires_at,
    )


@router.put("/{alert_id}")
async def update_price_alert(
    alert_id: str,
    request: UpdatePriceAlertRequest,
    session: AsyncSession = Depends(get_session),
):
    """Update a price alert."""
    result = await session.execute(
        select(PriceAlert).where(PriceAlert.id == UUID(alert_id))
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Update fields
    if request.condition is not None:
        alert.condition = request.condition
    
    if request.price is not None:
        alert.price = request.price
        # Reset triggered state when price changes
        alert.triggered = False
        alert.triggered_at = None
        alert.triggered_price = None
    
    if request.recurring is not None:
        alert.recurring = request.recurring
    
    if request.cooldown_minutes is not None:
        alert.cooldown_minutes = request.cooldown_minutes
    
    if request.channels is not None:
        valid_channels = [c.value for c in NotificationChannel]
        for channel in request.channels:
            if channel not in valid_channels:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid channel: {channel}",
                )
        alert.channels = request.channels
    
    if request.enabled is not None:
        alert.enabled = request.enabled
    
    if request.expires_at is not None:
        alert.expires_at = request.expires_at
    
    await session.commit()
    
    return PriceAlertResponse(
        id=str(alert.id),
        user_id=str(alert.user_id),
        symbol=alert.symbol,
        condition=alert.condition,
        price=alert.price,
        recurring=alert.recurring,
        cooldown_minutes=alert.cooldown_minutes,
        channels=alert.channels,
        enabled=alert.enabled,
        triggered=alert.triggered,
        triggered_at=alert.triggered_at,
        triggered_price=alert.triggered_price,
        created_at=alert.created_at,
        expires_at=alert.expires_at,
    )


@router.delete("/{alert_id}")
async def delete_price_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete a price alert."""
    result = await session.execute(
        delete(PriceAlert).where(PriceAlert.id == UUID(alert_id))
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await session.commit()
    return {"success": True}


@router.post("/{alert_id}/enable")
async def enable_price_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Enable a price alert."""
    result = await session.execute(
        update(PriceAlert)
        .where(PriceAlert.id == UUID(alert_id))
        .values(enabled=True)
        .returning(PriceAlert.id)
    )
    
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await session.commit()
    return {"success": True}


@router.post("/{alert_id}/disable")
async def disable_price_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Disable a price alert."""
    result = await session.execute(
        update(PriceAlert)
        .where(PriceAlert.id == UUID(alert_id))
        .values(enabled=False)
        .returning(PriceAlert.id)
    )
    
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await session.commit()
    return {"success": True}


@router.post("/{alert_id}/reset")
async def reset_price_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Reset a triggered price alert."""
    result = await session.execute(
        update(PriceAlert)
        .where(PriceAlert.id == UUID(alert_id))
        .values(
            triggered=False,
            triggered_at=None,
            triggered_price=None,
        )
        .returning(PriceAlert.id)
    )
    
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await session.commit()
    return {"success": True}


@router.delete("")
async def delete_all_alerts(
    user_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Delete all price alerts for a user."""
    result = await session.execute(
        delete(PriceAlert).where(PriceAlert.user_id == UUID(user_id))
    )
    await session.commit()
    
    return {"success": True, "deleted": result.rowcount}
