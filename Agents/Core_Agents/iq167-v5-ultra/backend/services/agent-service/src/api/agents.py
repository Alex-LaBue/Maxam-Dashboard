"""
Agent Endpoints

API endpoints for interacting with trading agents.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from src.models import (
    AgentConfigUpdate,
    AgentState,
    AgentType,
    ErrorResponse,
    OrchestratorState,
)

router = APIRouter()


def get_orchestrator():
    """Get orchestrator instance."""
    from src.main import get_orchestrator as _get_orchestrator
    return _get_orchestrator()


@router.get("", response_model=OrchestratorState)
async def get_orchestrator_state() -> OrchestratorState:
    """
    Get current orchestrator state.
    
    Returns the status of all agents and orchestrator metrics.
    """
    orchestrator = get_orchestrator()
    return orchestrator.get_state()


@router.get("/list", response_model=List[AgentState])
async def list_agents() -> List[AgentState]:
    """
    List all agents and their states.
    """
    orchestrator = get_orchestrator()
    return [agent.get_state() for agent in orchestrator.get_all_agents()]


@router.get("/{agent_type}", response_model=AgentState)
async def get_agent_state(agent_type: AgentType) -> AgentState:
    """
    Get state of a specific agent.
    
    Args:
        agent_type: Type of agent to query
    """
    orchestrator = get_orchestrator()
    agent = orchestrator.get_agent(agent_type)
    
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent not found: {agent_type.value}",
        )
    
    return agent.get_state()


@router.patch("/{agent_type}", response_model=AgentState)
async def update_agent_config(
    agent_type: AgentType,
    config: AgentConfigUpdate,
) -> AgentState:
    """
    Update agent configuration.
    
    Args:
        agent_type: Type of agent to update
        config: Configuration updates
    """
    orchestrator = get_orchestrator()
    
    success = orchestrator.update_agent_config(
        agent_type=agent_type,
        enabled=config.enabled,
        weight=config.weight,
        confidence_threshold=config.confidence_threshold,
        parameters=config.parameters,
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent not found: {agent_type.value}",
        )
    
    agent = orchestrator.get_agent(agent_type)
    return agent.get_state()


@router.post("/{agent_type}/enable", response_model=AgentState)
async def enable_agent(agent_type: AgentType) -> AgentState:
    """Enable an agent."""
    orchestrator = get_orchestrator()
    
    success = orchestrator.update_agent_config(agent_type=agent_type, enabled=True)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent not found: {agent_type.value}",
        )
    
    agent = orchestrator.get_agent(agent_type)
    return agent.get_state()


@router.post("/{agent_type}/disable", response_model=AgentState)
async def disable_agent(agent_type: AgentType) -> AgentState:
    """Disable an agent."""
    orchestrator = get_orchestrator()
    
    success = orchestrator.update_agent_config(agent_type=agent_type, enabled=False)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent not found: {agent_type.value}",
        )
    
    agent = orchestrator.get_agent(agent_type)
    return agent.get_state()


@router.post("/{agent_type}/run")
async def run_agent(
    agent_type: AgentType,
    symbol: str = Query(..., description="Trading symbol to analyze"),
) -> Dict[str, Any]:
    """
    Run a specific agent for a symbol.
    
    Triggers an immediate analysis cycle for the specified agent.
    """
    orchestrator = get_orchestrator()
    
    signals = await orchestrator.run_specific_agents(symbol, [agent_type])
    
    return {
        "symbol": symbol,
        "agent_type": agent_type.value,
        "signals": [s.model_dump(mode="json") for s in signals],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/{agent_type}/history")
async def get_agent_history(
    agent_type: AgentType,
    symbol: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
) -> Dict[str, Any]:
    """
    Get historical signals from an agent.
    
    Args:
        agent_type: Type of agent
        symbol: Optional filter by symbol
        limit: Maximum number of records to return
    """
    # In production, query from database
    return {
        "agent_type": agent_type.value,
        "symbol": symbol,
        "signals": [],
        "total": 0,
        "limit": limit,
    }


@router.get("/symbols/active")
async def get_active_symbols() -> Dict[str, Any]:
    """Get list of actively monitored symbols."""
    orchestrator = get_orchestrator()
    
    return {
        "symbols": orchestrator.active_symbols,
        "count": len(orchestrator.active_symbols),
    }


@router.post("/symbols/add")
async def add_symbol(symbol: str = Query(...)) -> Dict[str, Any]:
    """Add a symbol to active monitoring."""
    orchestrator = get_orchestrator()
    
    added = orchestrator.add_symbol(symbol)
    
    return {
        "symbol": symbol,
        "added": added,
        "active_symbols": orchestrator.active_symbols,
    }


@router.post("/symbols/remove")
async def remove_symbol(symbol: str = Query(...)) -> Dict[str, Any]:
    """Remove a symbol from active monitoring."""
    orchestrator = get_orchestrator()
    
    removed = orchestrator.remove_symbol(symbol)
    
    return {
        "symbol": symbol,
        "removed": removed,
        "active_symbols": orchestrator.active_symbols,
    }
