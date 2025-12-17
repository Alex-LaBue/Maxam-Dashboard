"""
Signal Endpoints

API endpoints for trading signals and decisions.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from src.models import (
    AgentSignal,
    AgentType,
    AggregatedSignal,
    DecisionRequest,
    SignalRequest,
    TradingDecision,
)

router = APIRouter()


def get_orchestrator():
    """Get orchestrator instance."""
    from src.main import get_orchestrator as _get_orchestrator
    return _get_orchestrator()


@router.post("/generate", response_model=Dict[str, Any])
async def generate_signals(request: SignalRequest) -> Dict[str, Any]:
    """
    Generate trading signals for specified symbols.
    
    Triggers analysis across all (or specified) agents.
    """
    orchestrator = get_orchestrator()
    
    results = {}
    for symbol in request.symbols:
        if request.agent_types:
            signals = await orchestrator.run_specific_agents(symbol, request.agent_types)
        else:
            # Run all agents
            signals = await orchestrator.run_specific_agents(
                symbol, list(AgentType)
            )
        
        results[symbol] = [s.model_dump(mode="json") for s in signals]
    
    return {
        "symbols": request.symbols,
        "results": results,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/decision", response_model=Dict[str, Any])
async def generate_decision(request: DecisionRequest) -> Dict[str, Any]:
    """
    Generate a complete trading decision for a symbol.
    
    Runs all agents and synthesizes a final decision.
    """
    orchestrator = get_orchestrator()
    
    decision = await orchestrator.run_single_symbol(
        symbol=request.symbol,
        force=request.force,
    )
    
    if not decision:
        return {
            "symbol": request.symbol,
            "decision": None,
            "reason": "No actionable decision generated",
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    return {
        "symbol": request.symbol,
        "decision": decision.model_dump(mode="json"),
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/pending")
async def get_pending_decisions() -> Dict[str, Any]:
    """Get pending trading decisions awaiting execution."""
    orchestrator = get_orchestrator()
    decisions = orchestrator.get_pending_decisions()
    
    return {
        "pending": [d.model_dump(mode="json") for d in decisions],
        "count": len(decisions),
    }


@router.delete("/pending")
async def clear_pending_decisions() -> Dict[str, Any]:
    """Clear all pending decisions."""
    orchestrator = get_orchestrator()
    count = orchestrator.clear_pending_decisions()
    
    return {
        "cleared": count,
        "message": f"Cleared {count} pending decisions",
    }


@router.get("/history")
async def get_signal_history(
    symbol: Optional[str] = None,
    agent_type: Optional[AgentType] = None,
    direction: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """
    Get historical signals with filtering.
    
    Args:
        symbol: Filter by trading symbol
        agent_type: Filter by agent type
        direction: Filter by signal direction (long/short/neutral)
        start_date: Filter signals after this date
        end_date: Filter signals before this date
        limit: Maximum number of records
        offset: Pagination offset
    """
    # In production, query from database
    return {
        "signals": [],
        "total": 0,
        "limit": limit,
        "offset": offset,
        "filters": {
            "symbol": symbol,
            "agent_type": agent_type.value if agent_type else None,
            "direction": direction,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
    }


@router.get("/decisions/history")
async def get_decision_history(
    symbol: Optional[str] = None,
    action: Optional[str] = None,
    approved: Optional[bool] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """
    Get historical trading decisions with filtering.
    """
    # In production, query from database
    return {
        "decisions": [],
        "total": 0,
        "limit": limit,
        "offset": offset,
        "filters": {
            "symbol": symbol,
            "action": action,
            "approved": approved,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
    }


@router.get("/stats")
async def get_signal_stats() -> Dict[str, Any]:
    """Get signal and decision statistics."""
    orchestrator = get_orchestrator()
    state = orchestrator.get_state()
    
    return {
        "signals_today": state.signals_today,
        "decisions_today": state.decisions_today,
        "pending_decisions": state.pending_decisions,
        "active_symbols": len(state.active_symbols),
        "last_cycle": state.last_cycle.isoformat() if state.last_cycle else None,
        "next_cycle": state.next_cycle.isoformat() if state.next_cycle else None,
    }


@router.get("/latest/{symbol}")
async def get_latest_signals(
    symbol: str,
    agent_types: Optional[List[AgentType]] = Query(None),
) -> Dict[str, Any]:
    """
    Get the latest signals for a symbol.
    
    Args:
        symbol: Trading symbol
        agent_types: Optional filter by agent types
    """
    # In production, fetch from cache/database
    return {
        "symbol": symbol,
        "signals": [],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/aggregate")
async def aggregate_signals(signals: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Manually aggregate a list of signals.
    
    Useful for testing or manual decision synthesis.
    """
    if not signals:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No signals provided",
        )
    
    # Convert to AgentSignal objects
    try:
        agent_signals = [AgentSignal(**s) for s in signals]
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid signal format: {str(e)}",
        )
    
    # Get master agent to aggregate
    orchestrator = get_orchestrator()
    master = orchestrator.master_agent
    
    if not master:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Master agent not available",
        )
    
    # Aggregate signals
    aggregated = master._aggregate_signals(
        symbol=agent_signals[0].symbol,
        signals=agent_signals,
    )
    
    return {
        "aggregated": aggregated.model_dump(mode="json"),
        "input_count": len(signals),
    }
