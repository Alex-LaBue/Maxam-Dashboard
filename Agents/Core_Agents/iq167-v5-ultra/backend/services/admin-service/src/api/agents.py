"""
IQ-167 V5.0 ULTRA - Admin Service Agent Configuration Endpoints
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_

from src.models import AgentConfig

router = APIRouter()


# ==================== Request/Response Models ====================

class AgentConfigCreate(BaseModel):
    agent_type: str = Field(..., min_length=1, max_length=100)
    agent_name: str = Field(..., min_length=1, max_length=200)
    is_enabled: bool = True
    parameters: Dict[str, Any] = {}
    weights: Dict[str, float] = {}
    thresholds: Dict[str, float] = {}
    model_config_data: Dict[str, Any] = {}
    model_version: Optional[str] = None
    max_position_size: Optional[float] = None
    max_daily_trades: Optional[int] = None
    allowed_assets: List[str] = []
    blocked_assets: List[str] = []
    max_drawdown: Optional[float] = None
    stop_loss_pct: Optional[float] = None
    take_profit_pct: Optional[float] = None
    trading_hours: Optional[Dict[str, Any]] = None
    cooldown_period: int = 0


class AgentConfigUpdate(BaseModel):
    is_enabled: Optional[bool] = None
    parameters: Optional[Dict[str, Any]] = None
    weights: Optional[Dict[str, float]] = None
    thresholds: Optional[Dict[str, float]] = None
    model_config_data: Optional[Dict[str, Any]] = None
    model_version: Optional[str] = None
    max_position_size: Optional[float] = None
    max_daily_trades: Optional[int] = None
    allowed_assets: Optional[List[str]] = None
    blocked_assets: Optional[List[str]] = None
    max_drawdown: Optional[float] = None
    stop_loss_pct: Optional[float] = None
    take_profit_pct: Optional[float] = None
    trading_hours: Optional[Dict[str, Any]] = None
    cooldown_period: Optional[int] = None


# ==================== Endpoints ====================

@router.get("")
async def list_agents(
    request: Request,
    agent_type: Optional[str] = None,
    is_enabled: Optional[bool] = None
):
    """List all agent configurations."""
    async with request.app.state.db_session_factory() as session:
        query = select(AgentConfig)
        
        conditions = []
        if agent_type:
            conditions.append(AgentConfig.agent_type == agent_type)
        if is_enabled is not None:
            conditions.append(AgentConfig.is_enabled == is_enabled)
        
        if conditions:
            query = query.where(and_(*conditions))
        
        query = query.order_by(AgentConfig.agent_type, AgentConfig.agent_name)
        
        result = await session.execute(query)
        agents = result.scalars().all()
        
        return {
            "items": [_serialize_agent(a) for a in agents],
            "total": len(agents)
        }


@router.get("/types")
async def list_agent_types(request: Request):
    """List all unique agent types."""
    async with request.app.state.db_session_factory() as session:
        from sqlalchemy import distinct
        
        result = await session.execute(
            select(distinct(AgentConfig.agent_type))
        )
        types = [row[0] for row in result.all()]
        
        return {
            "agent_types": types,
            "predefined_types": [
                "sentiment",
                "fundamental",
                "technical",
                "liquidity",
                "portfolio",
                "risk",
                "master"
            ]
        }


@router.post("")
async def create_agent_config(
    config: AgentConfigCreate,
    request: Request
):
    """Create a new agent configuration."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        # Check for existing
        existing = await session.execute(
            select(AgentConfig).where(
                and_(
                    AgentConfig.agent_type == config.agent_type,
                    AgentConfig.agent_name == config.agent_name
                )
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail=f"Agent config '{config.agent_type}:{config.agent_name}' already exists"
            )
        
        agent_config = AgentConfig(
            agent_type=config.agent_type,
            agent_name=config.agent_name,
            is_enabled=config.is_enabled,
            parameters=config.parameters,
            weights=config.weights,
            thresholds=config.thresholds,
            model_config=config.model_config_data,
            model_version=config.model_version,
            max_position_size=config.max_position_size,
            max_daily_trades=config.max_daily_trades,
            allowed_assets=config.allowed_assets,
            blocked_assets=config.blocked_assets,
            max_drawdown=config.max_drawdown,
            stop_loss_pct=config.stop_loss_pct,
            take_profit_pct=config.take_profit_pct,
            trading_hours=config.trading_hours,
            cooldown_period=config.cooldown_period,
            updated_by=user_id
        )
        session.add(agent_config)
        await session.commit()
        await session.refresh(agent_config)
        
        return _serialize_agent(agent_config)


@router.get("/{agent_id}")
async def get_agent_config(
    agent_id: str,
    request: Request
):
    """Get a specific agent configuration."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.id == agent_id)
        )
        agent = result.scalar_one_or_none()
        
        if not agent:
            raise HTTPException(status_code=404, detail="Agent configuration not found")
        
        return _serialize_agent(agent)


@router.put("/{agent_id}")
async def update_agent_config(
    agent_id: str,
    update: AgentConfigUpdate,
    request: Request
):
    """Update an agent configuration."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.id == agent_id)
        )
        agent = result.scalar_one_or_none()
        
        if not agent:
            raise HTTPException(status_code=404, detail="Agent configuration not found")
        
        update_data = update.model_dump(exclude_none=True)
        
        # Handle model_config_data -> model_config mapping
        if "model_config_data" in update_data:
            update_data["model_config"] = update_data.pop("model_config_data")
        
        for field, value in update_data.items():
            if hasattr(agent, field):
                setattr(agent, field, value)
        
        agent.version += 1
        agent.updated_at = datetime.utcnow()
        agent.updated_by = user_id
        
        await session.commit()
        await session.refresh(agent)
        
        return _serialize_agent(agent)


@router.delete("/{agent_id}")
async def delete_agent_config(
    agent_id: str,
    request: Request
):
    """Delete an agent configuration."""
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.id == agent_id)
        )
        agent = result.scalar_one_or_none()
        
        if not agent:
            raise HTTPException(status_code=404, detail="Agent configuration not found")
        
        await session.delete(agent)
        await session.commit()
        
        return {"message": f"Agent configuration '{agent.agent_name}' deleted"}


@router.post("/{agent_id}/enable")
async def enable_agent(
    agent_id: str,
    request: Request
):
    """Enable an agent."""
    return await _set_agent_enabled(agent_id, True, request)


@router.post("/{agent_id}/disable")
async def disable_agent(
    agent_id: str,
    request: Request
):
    """Disable an agent."""
    return await _set_agent_enabled(agent_id, False, request)


async def _set_agent_enabled(agent_id: str, enabled: bool, request: Request):
    """Helper to enable/disable agent."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.id == agent_id)
        )
        agent = result.scalar_one_or_none()
        
        if not agent:
            raise HTTPException(status_code=404, detail="Agent configuration not found")
        
        agent.is_enabled = enabled
        agent.updated_at = datetime.utcnow()
        agent.updated_by = user_id
        
        await session.commit()
        
        return {
            "message": f"Agent {'enabled' if enabled else 'disabled'}",
            "agent_id": agent_id,
            "is_enabled": enabled
        }


@router.post("/{agent_id}/clone")
async def clone_agent_config(
    agent_id: str,
    new_name: str,
    request: Request
):
    """Clone an agent configuration with a new name."""
    user_id = getattr(request.state, 'user_id', None)
    
    async with request.app.state.db_session_factory() as session:
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.id == agent_id)
        )
        source = result.scalar_one_or_none()
        
        if not source:
            raise HTTPException(status_code=404, detail="Agent configuration not found")
        
        # Check new name doesn't exist
        existing = await session.execute(
            select(AgentConfig).where(
                and_(
                    AgentConfig.agent_type == source.agent_type,
                    AgentConfig.agent_name == new_name
                )
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail=f"Agent '{new_name}' already exists for type '{source.agent_type}'"
            )
        
        # Create clone
        clone = AgentConfig(
            agent_type=source.agent_type,
            agent_name=new_name,
            is_enabled=False,  # Start disabled
            parameters=source.parameters.copy() if source.parameters else {},
            weights=source.weights.copy() if source.weights else {},
            thresholds=source.thresholds.copy() if source.thresholds else {},
            model_config=source.model_config.copy() if source.model_config else {},
            model_version=source.model_version,
            max_position_size=source.max_position_size,
            max_daily_trades=source.max_daily_trades,
            allowed_assets=source.allowed_assets.copy() if source.allowed_assets else [],
            blocked_assets=source.blocked_assets.copy() if source.blocked_assets else [],
            max_drawdown=source.max_drawdown,
            stop_loss_pct=source.stop_loss_pct,
            take_profit_pct=source.take_profit_pct,
            trading_hours=source.trading_hours.copy() if source.trading_hours else None,
            cooldown_period=source.cooldown_period,
            updated_by=user_id
        )
        session.add(clone)
        await session.commit()
        await session.refresh(clone)
        
        return _serialize_agent(clone)


def _serialize_agent(agent: AgentConfig) -> Dict[str, Any]:
    """Serialize agent configuration for API response."""
    return {
        "id": str(agent.id),
        "agent_type": agent.agent_type,
        "agent_name": agent.agent_name,
        "is_enabled": agent.is_enabled,
        "is_active": agent.is_active,
        "parameters": agent.parameters,
        "weights": agent.weights,
        "thresholds": agent.thresholds,
        "model_config": agent.model_config,
        "model_version": agent.model_version,
        "max_position_size": agent.max_position_size,
        "max_daily_trades": agent.max_daily_trades,
        "allowed_assets": agent.allowed_assets,
        "blocked_assets": agent.blocked_assets,
        "max_drawdown": agent.max_drawdown,
        "stop_loss_pct": agent.stop_loss_pct,
        "take_profit_pct": agent.take_profit_pct,
        "trading_hours": agent.trading_hours,
        "cooldown_period": agent.cooldown_period,
        "version": agent.version,
        "created_at": agent.created_at.isoformat(),
        "updated_at": agent.updated_at.isoformat() if agent.updated_at else None
    }
