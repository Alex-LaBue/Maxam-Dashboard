"""
Strategies API endpoints.
"""
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.models import Strategy, StrategyType
from src.strategies import list_available_strategies, STRATEGY_REGISTRY

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/strategies", tags=["Strategies"])


# Request/Response Models

class CreateStrategyRequest(BaseModel):
    """Request to save a strategy configuration."""
    name: str = Field(..., max_length=100)
    description: Optional[str] = None
    strategy_type: StrategyType
    config: Dict[str, Any]
    code: Optional[str] = None
    default_symbols: Optional[List[str]] = None
    default_timeframe: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    default_stop_loss: Optional[float] = None
    default_take_profit: Optional[float] = None
    max_position_size: Optional[float] = None
    is_public: bool = False
    tags: Optional[List[str]] = None


class UpdateStrategyRequest(BaseModel):
    """Request to update a strategy."""
    name: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    code: Optional[str] = None
    default_symbols: Optional[List[str]] = None
    default_timeframe: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    default_stop_loss: Optional[float] = None
    default_take_profit: Optional[float] = None
    max_position_size: Optional[float] = None
    is_public: Optional[bool] = None
    tags: Optional[List[str]] = None


class StrategyResponse(BaseModel):
    """Strategy response model."""
    id: str
    user_id: str
    name: str
    description: Optional[str]
    strategy_type: str
    config: Dict[str, Any]
    default_symbols: Optional[List[str]]
    default_timeframe: Optional[str]
    parameters: Optional[Dict[str, Any]]
    default_stop_loss: Optional[float]
    default_take_profit: Optional[float]
    max_position_size: Optional[float]
    is_public: bool
    version: str
    tags: Optional[List[str]]
    created_at: str
    updated_at: str


class BuiltInStrategyResponse(BaseModel):
    """Built-in strategy info."""
    name: str
    class_name: str
    description: str
    parameters: Dict[str, Any]


# Endpoints

@router.get("/builtin")
async def list_builtin_strategies():
    """List all built-in strategies with their parameters."""
    strategies = list_available_strategies()
    
    return {
        "strategies": [
            BuiltInStrategyResponse(
                name=s["name"],
                class_name=s["class"],
                description=s["description"],
                parameters=s["parameters"],
            )
            for s in strategies
        ]
    }


@router.get("/builtin/{strategy_name}")
async def get_builtin_strategy(strategy_name: str):
    """Get details of a built-in strategy."""
    if strategy_name not in STRATEGY_REGISTRY:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    strategies = list_available_strategies()
    for s in strategies:
        if s["name"] == strategy_name:
            return BuiltInStrategyResponse(
                name=s["name"],
                class_name=s["class"],
                description=s["description"],
                parameters=s["parameters"],
            )
    
    raise HTTPException(status_code=404, detail="Strategy not found")


@router.post("")
async def create_strategy(
    request: CreateStrategyRequest,
    user_id: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Save a custom strategy configuration."""
    # Check for duplicate name
    existing = await session.execute(
        select(Strategy).where(
            Strategy.user_id == UUID(user_id),
            Strategy.name == request.name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="Strategy with this name already exists",
        )
    
    strategy = Strategy(
        user_id=UUID(user_id),
        name=request.name,
        description=request.description,
        strategy_type=request.strategy_type,
        config=request.config,
        code=request.code,
        default_symbols=request.default_symbols,
        default_timeframe=request.default_timeframe,
        parameters=request.parameters,
        default_stop_loss=request.default_stop_loss,
        default_take_profit=request.default_take_profit,
        max_position_size=request.max_position_size,
        is_public=request.is_public,
        tags=request.tags,
    )
    
    session.add(strategy)
    await session.commit()
    await session.refresh(strategy)
    
    return StrategyResponse(
        id=str(strategy.id),
        user_id=str(strategy.user_id),
        name=strategy.name,
        description=strategy.description,
        strategy_type=strategy.strategy_type.value,
        config=strategy.config,
        default_symbols=strategy.default_symbols,
        default_timeframe=strategy.default_timeframe,
        parameters=strategy.parameters,
        default_stop_loss=strategy.default_stop_loss,
        default_take_profit=strategy.default_take_profit,
        max_position_size=strategy.max_position_size,
        is_public=strategy.is_public,
        version=strategy.version,
        tags=strategy.tags,
        created_at=strategy.created_at.isoformat(),
        updated_at=strategy.updated_at.isoformat(),
    )


@router.get("")
async def list_strategies(
    user_id: str = Query(...),
    include_public: bool = Query(default=True),
    strategy_type: Optional[StrategyType] = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """List user's strategies and optionally public strategies."""
    from sqlalchemy import or_
    
    conditions = [Strategy.user_id == UUID(user_id)]
    if include_public:
        conditions = [or_(
            Strategy.user_id == UUID(user_id),
            Strategy.is_public == True,
        )]
    
    query = select(Strategy).where(*conditions)
    
    if strategy_type:
        query = query.where(Strategy.strategy_type == strategy_type)
    
    query = query.order_by(Strategy.updated_at.desc())
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    strategies = result.scalars().all()
    
    return {
        "strategies": [
            StrategyResponse(
                id=str(s.id),
                user_id=str(s.user_id),
                name=s.name,
                description=s.description,
                strategy_type=s.strategy_type.value,
                config=s.config,
                default_symbols=s.default_symbols,
                default_timeframe=s.default_timeframe,
                parameters=s.parameters,
                default_stop_loss=s.default_stop_loss,
                default_take_profit=s.default_take_profit,
                max_position_size=s.max_position_size,
                is_public=s.is_public,
                version=s.version,
                tags=s.tags,
                created_at=s.created_at.isoformat(),
                updated_at=s.updated_at.isoformat(),
            )
            for s in strategies
        ]
    }


@router.get("/{strategy_id}")
async def get_strategy(
    strategy_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get strategy details."""
    result = await session.execute(
        select(Strategy).where(Strategy.id == UUID(strategy_id))
    )
    strategy = result.scalar_one_or_none()
    
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    return StrategyResponse(
        id=str(strategy.id),
        user_id=str(strategy.user_id),
        name=strategy.name,
        description=strategy.description,
        strategy_type=strategy.strategy_type.value,
        config=strategy.config,
        default_symbols=strategy.default_symbols,
        default_timeframe=strategy.default_timeframe,
        parameters=strategy.parameters,
        default_stop_loss=strategy.default_stop_loss,
        default_take_profit=strategy.default_take_profit,
        max_position_size=strategy.max_position_size,
        is_public=strategy.is_public,
        version=strategy.version,
        tags=strategy.tags,
        created_at=strategy.created_at.isoformat(),
        updated_at=strategy.updated_at.isoformat(),
    )


@router.put("/{strategy_id}")
async def update_strategy(
    strategy_id: str,
    request: UpdateStrategyRequest,
    user_id: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Update a strategy."""
    result = await session.execute(
        select(Strategy).where(
            Strategy.id == UUID(strategy_id),
            Strategy.user_id == UUID(user_id),
        )
    )
    strategy = result.scalar_one_or_none()
    
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    # Update fields
    update_data = request.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(strategy, field, value)
    
    await session.commit()
    await session.refresh(strategy)
    
    return StrategyResponse(
        id=str(strategy.id),
        user_id=str(strategy.user_id),
        name=strategy.name,
        description=strategy.description,
        strategy_type=strategy.strategy_type.value,
        config=strategy.config,
        default_symbols=strategy.default_symbols,
        default_timeframe=strategy.default_timeframe,
        parameters=strategy.parameters,
        default_stop_loss=strategy.default_stop_loss,
        default_take_profit=strategy.default_take_profit,
        max_position_size=strategy.max_position_size,
        is_public=strategy.is_public,
        version=strategy.version,
        tags=strategy.tags,
        created_at=strategy.created_at.isoformat(),
        updated_at=strategy.updated_at.isoformat(),
    )


@router.delete("/{strategy_id}")
async def delete_strategy(
    strategy_id: str,
    user_id: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Delete a strategy."""
    from sqlalchemy import delete
    
    result = await session.execute(
        delete(Strategy).where(
            Strategy.id == UUID(strategy_id),
            Strategy.user_id == UUID(user_id),
        )
    )
    await session.commit()
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    return {"success": True}
