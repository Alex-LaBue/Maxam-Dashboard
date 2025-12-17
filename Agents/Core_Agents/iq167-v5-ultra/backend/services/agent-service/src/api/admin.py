"""
Admin Endpoints

Administrative endpoints for system management.
"""

from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status

from src.core.config import settings
from src.models import AgentType

router = APIRouter()


def get_orchestrator():
    """Get orchestrator instance."""
    from src.main import get_orchestrator as _get_orchestrator
    return _get_orchestrator()


@router.get("/status")
async def get_system_status() -> Dict[str, Any]:
    """Get comprehensive system status."""
    orchestrator = get_orchestrator()
    state = orchestrator.get_state()
    
    # Collect agent health
    agent_health = {}
    for agent_state in state.agents:
        agent_health[agent_state.agent_type.value] = {
            "status": agent_state.status.value,
            "enabled": agent_state.metadata.get("enabled", True),
            "signals_generated": agent_state.signals_generated,
            "errors_count": agent_state.errors_count,
            "avg_latency_ms": agent_state.avg_latency_ms,
            "last_run": agent_state.last_run.isoformat() if agent_state.last_run else None,
        }
    
    return {
        "service": "agent-service",
        "version": "5.0.0",
        "status": state.status,
        "uptime_secs": state.uptime_secs,
        "orchestrator": {
            "active_symbols": len(state.active_symbols),
            "pending_decisions": state.pending_decisions,
            "signals_today": state.signals_today,
            "decisions_today": state.decisions_today,
            "last_cycle": state.last_cycle.isoformat() if state.last_cycle else None,
            "next_cycle": state.next_cycle.isoformat() if state.next_cycle else None,
        },
        "agents": agent_health,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/config")
async def get_system_config() -> Dict[str, Any]:
    """Get system configuration (non-sensitive)."""
    return {
        "server": {
            "host": settings.host,
            "port": settings.port,
            "workers": settings.workers,
            "debug": settings.debug,
        },
        "agents": {
            "cycle_interval_secs": settings.agent_cycle_interval_secs,
            "confidence_threshold": settings.agent_confidence_threshold,
            "consensus_required": settings.agent_consensus_required,
        },
        "technical": {
            "lookback_periods": settings.technical_lookback_periods,
            "timeframes": settings.technical_timeframes,
        },
        "portfolio": {
            "max_position_pct": settings.portfolio_max_position_pct,
            "max_concentration_pct": settings.portfolio_max_concentration_pct,
            "rebalance_threshold_pct": settings.portfolio_rebalance_threshold_pct,
        },
        "risk": {
            "max_var_pct": settings.risk_max_var_pct,
            "max_drawdown_pct": settings.risk_max_drawdown_pct,
            "max_leverage": settings.risk_max_leverage,
        },
        "liquidity": {
            "min_depth_usd": settings.liquidity_min_depth_usd,
            "max_slippage_bps": settings.liquidity_max_slippage_bps,
        },
    }


@router.post("/reset-stats")
async def reset_daily_stats() -> Dict[str, str]:
    """Reset daily statistics."""
    orchestrator = get_orchestrator()
    orchestrator.reset_daily_stats()
    
    return {
        "message": "Daily statistics reset successfully",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/agents/enable-all")
async def enable_all_agents() -> Dict[str, Any]:
    """Enable all agents."""
    orchestrator = get_orchestrator()
    
    enabled = []
    for agent_type in AgentType:
        if agent_type != AgentType.MASTER:
            success = orchestrator.update_agent_config(agent_type=agent_type, enabled=True)
            if success:
                enabled.append(agent_type.value)
    
    return {
        "enabled": enabled,
        "count": len(enabled),
    }


@router.post("/agents/disable-all")
async def disable_all_agents() -> Dict[str, Any]:
    """Disable all agents (except master)."""
    orchestrator = get_orchestrator()
    
    disabled = []
    for agent_type in AgentType:
        if agent_type != AgentType.MASTER:
            success = orchestrator.update_agent_config(agent_type=agent_type, enabled=False)
            if success:
                disabled.append(agent_type.value)
    
    return {
        "disabled": disabled,
        "count": len(disabled),
    }


@router.post("/agents/reset-errors")
async def reset_agent_errors() -> Dict[str, Any]:
    """Reset error counts for all agents."""
    orchestrator = get_orchestrator()
    
    reset = []
    for agent in orchestrator.get_all_agents():
        agent.errors_count = 0
        agent.last_error = None
        reset.append(agent.agent_type.value)
    
    return {
        "reset": reset,
        "count": len(reset),
    }


@router.get("/performance")
async def get_performance_metrics() -> Dict[str, Any]:
    """Get agent performance metrics."""
    orchestrator = get_orchestrator()
    
    metrics = {}
    for agent in orchestrator.get_all_agents():
        state = agent.get_state()
        
        # Calculate success rate
        total_runs = state.signals_generated + state.errors_count
        success_rate = (
            state.signals_generated / total_runs * 100
            if total_runs > 0 else 0
        )
        
        metrics[state.agent_type.value] = {
            "signals_generated": state.signals_generated,
            "errors_count": state.errors_count,
            "success_rate_pct": round(success_rate, 2),
            "avg_latency_ms": round(state.avg_latency_ms, 2),
            "weight": state.metadata.get("weight", 0),
            "enabled": state.metadata.get("enabled", True),
        }
    
    return {
        "metrics": metrics,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/logs")
async def get_recent_logs(
    level: str = "INFO",
    limit: int = 100,
) -> Dict[str, Any]:
    """Get recent log entries (placeholder)."""
    # In production, query from log aggregation system
    return {
        "logs": [],
        "level": level,
        "limit": limit,
        "message": "Log aggregation not configured",
    }


@router.post("/maintenance/start")
async def start_maintenance_mode() -> Dict[str, Any]:
    """Put system in maintenance mode."""
    orchestrator = get_orchestrator()
    
    # Disable all agents
    for agent_type in AgentType:
        if agent_type != AgentType.MASTER:
            orchestrator.update_agent_config(agent_type=agent_type, enabled=False)
    
    return {
        "mode": "maintenance",
        "message": "All agents disabled for maintenance",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/maintenance/end")
async def end_maintenance_mode() -> Dict[str, Any]:
    """Exit maintenance mode."""
    orchestrator = get_orchestrator()
    
    # Enable all agents
    for agent_type in AgentType:
        if agent_type != AgentType.MASTER:
            orchestrator.update_agent_config(agent_type=agent_type, enabled=True)
    
    return {
        "mode": "normal",
        "message": "All agents enabled",
        "timestamp": datetime.utcnow().isoformat(),
    }
