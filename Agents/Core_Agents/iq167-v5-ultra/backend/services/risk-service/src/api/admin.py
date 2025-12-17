"""
Admin Endpoints

Administrative endpoints for system management.
"""

from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter

from src.core.config import settings

router = APIRouter()


def get_risk_manager():
    """Get risk manager instance."""
    from src.main import get_risk_manager as _get_risk_manager
    return _get_risk_manager()


@router.get("/status")
async def get_system_status() -> Dict[str, Any]:
    """Get comprehensive system status."""
    manager = get_risk_manager()
    
    return {
        "service": "risk-service",
        "version": "5.0.0",
        "status": "running",
        "components": {
            "var_calculator": "healthy",
            "limits_manager": "healthy",
            "hedging_service": "healthy" if settings.hedging_enabled else "disabled",
            "stress_testing": "healthy" if settings.stress_test_enabled else "disabled",
        },
        "configuration": {
            "var_confidence": settings.var_confidence_level,
            "var_holding_period": settings.var_holding_period_days,
            "var_lookback_days": settings.var_lookback_days,
            "hedging_enabled": settings.hedging_enabled,
            "stress_test_enabled": settings.stress_test_enabled,
        },
        "last_calculations": manager.last_calculation,
        "active_alerts_count": sum(
            len(alerts) for alerts in manager.active_alerts.values()
        ),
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
        "risk_limits": {
            "max_portfolio_var_pct": settings.max_portfolio_var_pct,
            "max_portfolio_cvar_pct": settings.max_portfolio_cvar_pct,
            "max_drawdown_pct": settings.max_drawdown_pct,
            "max_leverage": settings.max_leverage,
            "max_single_position_pct": settings.max_single_position_pct,
            "max_sector_concentration_pct": settings.max_sector_concentration_pct,
            "max_counterparty_exposure_pct": settings.max_counterparty_exposure_pct,
        },
        "var_config": {
            "confidence_level": settings.var_confidence_level,
            "holding_period_days": settings.var_holding_period_days,
            "lookback_days": settings.var_lookback_days,
            "monte_carlo_simulations": settings.var_monte_carlo_simulations,
        },
        "alert_thresholds": {
            "var_threshold_pct": settings.alert_var_threshold_pct,
            "drawdown_threshold_pct": settings.alert_drawdown_threshold_pct,
            "leverage_threshold_pct": settings.alert_leverage_threshold_pct,
        },
        "hedging": {
            "enabled": settings.hedging_enabled,
            "threshold_var_pct": settings.hedging_threshold_var_pct,
            "target_var_pct": settings.hedging_target_var_pct,
        },
        "stress_testing": {
            "enabled": settings.stress_test_enabled,
            "scenarios": settings.stress_test_scenarios,
        },
    }


@router.get("/limits/default")
async def get_default_limits() -> Dict[str, Any]:
    """Get default risk limits."""
    return {
        "limits": {
            "max_portfolio_var_pct": settings.max_portfolio_var_pct,
            "max_portfolio_cvar_pct": settings.max_portfolio_cvar_pct,
            "max_drawdown_pct": settings.max_drawdown_pct,
            "max_leverage": settings.max_leverage,
            "max_single_position_pct": settings.max_single_position_pct,
            "max_sector_concentration_pct": settings.max_sector_concentration_pct,
            "max_counterparty_exposure_pct": settings.max_counterparty_exposure_pct,
        },
        "description": {
            "max_portfolio_var_pct": "Maximum Value at Risk as % of portfolio",
            "max_portfolio_cvar_pct": "Maximum Conditional VaR as % of portfolio",
            "max_drawdown_pct": "Maximum allowed drawdown from peak",
            "max_leverage": "Maximum gross leverage ratio",
            "max_single_position_pct": "Maximum single position as % of portfolio",
            "max_sector_concentration_pct": "Maximum sector concentration as % of portfolio",
            "max_counterparty_exposure_pct": "Maximum counterparty exposure as % of portfolio",
        },
    }


@router.get("/scenarios")
async def get_available_scenarios() -> Dict[str, Any]:
    """Get available stress test scenarios."""
    from src.services.stress_testing import STRESS_SCENARIOS
    
    scenarios = []
    for scenario_enum, params in STRESS_SCENARIOS.items():
        scenarios.append({
            "id": scenario_enum.value,
            "description": params["description"],
            "shocks": params["shocks"],
            "volatility_multiplier": params.get("volatility_multiplier", 1.0),
        })
    
    return {
        "scenarios": scenarios,
        "count": len(scenarios),
    }


@router.post("/clear-cache/{portfolio_id}")
async def clear_portfolio_cache(portfolio_id: str) -> Dict[str, Any]:
    """Clear cached risk data for a portfolio."""
    from src.core.redis import get_redis
    
    redis = get_redis()
    
    # Clear VaR cache
    await redis.delete(f"risk:var:{portfolio_id}")
    
    # Clear limits cache
    await redis.delete(f"risk:limits:{portfolio_id}")
    
    # Clear correlation cache
    await redis.delete(f"risk:corr:{portfolio_id}")
    
    return {
        "message": f"Cache cleared for portfolio {portfolio_id}",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.post("/clear-alerts/{portfolio_id}")
async def clear_portfolio_alerts(portfolio_id: str) -> Dict[str, Any]:
    """Clear alerts for a portfolio."""
    manager = get_risk_manager()
    
    cleared_count = len(manager.active_alerts.get(portfolio_id, []))
    manager.active_alerts[portfolio_id] = []
    
    # Also clear from Redis
    from src.core.redis import get_redis
    redis = get_redis()
    await redis.delete(f"risk:alerts:{portfolio_id}")
    
    return {
        "message": f"Cleared {cleared_count} alerts for portfolio {portfolio_id}",
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/metrics")
async def get_risk_metrics() -> Dict[str, Any]:
    """Get service metrics."""
    manager = get_risk_manager()
    
    return {
        "portfolios_tracked": len(manager.last_calculation),
        "active_alerts": sum(
            len(alerts) for alerts in manager.active_alerts.values()
        ),
        "alerts_by_portfolio": {
            pid: len(alerts)
            for pid, alerts in manager.active_alerts.items()
        },
        "last_calculations": {
            pid: calc.isoformat()
            for pid, calc in manager.last_calculation.items()
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/health/detailed")
async def detailed_health_check() -> Dict[str, Any]:
    """Detailed health check with component status."""
    checks = {
        "database": "unknown",
        "redis": "unknown",
        "kafka": "unknown",
        "var_calculator": "healthy",
        "limits_manager": "healthy",
        "hedging_service": "healthy",
        "stress_testing": "healthy",
    }
    
    # Check database
    try:
        from src.core.database import get_session_factory
        factory = get_session_factory()
        async with factory() as session:
            await session.execute("SELECT 1")
        checks["database"] = "healthy"
    except Exception as e:
        checks["database"] = f"unhealthy: {str(e)}"
    
    # Check Redis
    try:
        from src.core.redis import get_redis
        redis = get_redis()
        await redis.ping()
        checks["redis"] = "healthy"
    except Exception as e:
        checks["redis"] = f"unhealthy: {str(e)}"
    
    # Check Kafka
    try:
        from src.core.kafka import get_kafka_producer
        producer = get_kafka_producer()
        checks["kafka"] = "healthy"
    except Exception as e:
        checks["kafka"] = f"unhealthy: {str(e)}"
    
    all_healthy = all(
        v == "healthy" for v in checks.values()
    )
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat(),
    }
