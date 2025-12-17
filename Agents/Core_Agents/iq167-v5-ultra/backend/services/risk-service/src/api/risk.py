"""
Risk Endpoints

API endpoints for risk management operations.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from src.models import (
    AlertAcknowledgeRequest,
    HedgeRequest,
    LimitType,
    LimitUpdateRequest,
    PortfolioRiskSummary,
    RiskAlert,
    RiskLimits,
    StressScenario,
    StressTestRequest,
    StressTestSuite,
    VaRCalculationRequest,
    VaRResult,
)

router = APIRouter()


def get_risk_manager():
    """Get risk manager instance."""
    from src.main import get_risk_manager as _get_risk_manager
    return _get_risk_manager()


@router.get("/summary/{portfolio_id}", response_model=PortfolioRiskSummary)
async def get_portfolio_risk_summary(
    portfolio_id: str,
    include_stress_tests: bool = Query(True, description="Include stress test results"),
    include_greeks: bool = Query(True, description="Include Greeks for derivatives"),
) -> PortfolioRiskSummary:
    """
    Get comprehensive risk summary for a portfolio.
    
    Includes VaR, limits, alerts, hedging recommendations, and stress tests.
    """
    manager = get_risk_manager()
    
    return await manager.calculate_portfolio_risk(
        portfolio_id=portfolio_id,
        include_stress_tests=include_stress_tests,
        include_greeks=include_greeks,
    )


@router.post("/var", response_model=VaRResult)
async def calculate_var(request: VaRCalculationRequest) -> VaRResult:
    """
    Calculate Value at Risk for a portfolio.
    
    Supports parametric, historical, and Monte Carlo methods.
    """
    manager = get_risk_manager()
    
    return await manager.get_var(
        portfolio_id=request.portfolio_id,
        method=request.method,
        confidence_level=request.confidence_level,
        holding_period=request.holding_period_days,
    )


@router.get("/var/{portfolio_id}", response_model=VaRResult)
async def get_var(
    portfolio_id: str,
    method: str = Query("parametric", description="Calculation method"),
    confidence: float = Query(0.95, ge=0.90, le=0.99, description="Confidence level"),
    holding_period: int = Query(1, ge=1, le=30, description="Holding period in days"),
) -> VaRResult:
    """Get VaR for a portfolio."""
    manager = get_risk_manager()
    
    return await manager.get_var(
        portfolio_id=portfolio_id,
        method=method,
        confidence_level=confidence,
        holding_period=holding_period,
    )


@router.get("/limits/{portfolio_id}", response_model=RiskLimits)
async def get_risk_limits(portfolio_id: str) -> RiskLimits:
    """Get current risk limits and utilization for a portfolio."""
    manager = get_risk_manager()
    
    # Get full summary to access limits
    summary = await manager.calculate_portfolio_risk(
        portfolio_id=portfolio_id,
        include_stress_tests=False,
        include_greeks=False,
    )
    
    return summary.limits_status


@router.patch("/limits/{portfolio_id}")
async def update_risk_limit(
    portfolio_id: str,
    request: LimitUpdateRequest,
) -> Dict[str, Any]:
    """Update a risk limit."""
    manager = get_risk_manager()
    
    updated_limit = await manager.limits_manager.update_limit(
        portfolio_id=portfolio_id,
        limit_type=request.limit_type,
        new_value=request.new_value,
        reason=request.reason,
    )
    
    return {
        "message": "Limit updated successfully",
        "limit": updated_limit.model_dump(mode="json"),
    }


@router.get("/alerts/{portfolio_id}", response_model=List[RiskAlert])
async def get_alerts(
    portfolio_id: str,
    severity: Optional[str] = Query(None, description="Filter by severity"),
    acknowledged: Optional[bool] = Query(None, description="Filter by acknowledgment status"),
) -> List[RiskAlert]:
    """Get risk alerts for a portfolio."""
    manager = get_risk_manager()
    
    alerts = await manager.get_active_alerts(
        portfolio_id=portfolio_id,
        severity=severity,
    )
    
    if acknowledged is not None:
        alerts = [a for a in alerts if a.acknowledged == acknowledged]
    
    return alerts


@router.post("/alerts/acknowledge")
async def acknowledge_alert(request: AlertAcknowledgeRequest) -> Dict[str, Any]:
    """Acknowledge a risk alert."""
    manager = get_risk_manager()
    
    success = await manager.acknowledge_alert(
        alert_id=str(request.alert_id),
        acknowledged_by=request.acknowledged_by,
        notes=request.notes,
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found",
        )
    
    return {
        "message": "Alert acknowledged",
        "alert_id": str(request.alert_id),
        "acknowledged_at": datetime.utcnow().isoformat(),
    }


@router.post("/stress-test", response_model=StressTestSuite)
async def run_stress_test(request: StressTestRequest) -> StressTestSuite:
    """
    Run stress tests on a portfolio.
    
    Supports predefined and custom scenarios.
    """
    manager = get_risk_manager()
    
    return await manager.stress_testing.run_stress_tests(
        portfolio_id=request.portfolio_id,
        positions=None,  # Will be fetched
        scenarios=request.scenarios,
        custom_scenarios=request.custom_scenarios,
    )


@router.get("/stress-test/{portfolio_id}", response_model=StressTestSuite)
async def get_stress_test_results(
    portfolio_id: str,
    scenarios: Optional[List[StressScenario]] = Query(None),
) -> StressTestSuite:
    """Get stress test results for a portfolio."""
    manager = get_risk_manager()
    
    positions = await manager._fetch_positions(portfolio_id)
    
    return await manager.stress_testing.run_stress_tests(
        portfolio_id=portfolio_id,
        positions=positions,
        scenarios=scenarios,
    )


@router.post("/hedge", response_model=Dict[str, Any])
async def get_hedge_recommendations(request: HedgeRequest) -> Dict[str, Any]:
    """
    Get hedging recommendations for a portfolio.
    
    Analyzes portfolio risk and suggests hedging strategies.
    """
    manager = get_risk_manager()
    
    # Calculate VaR first
    var_result = await manager.get_var(portfolio_id=request.portfolio_id)
    positions = await manager._fetch_positions(request.portfolio_id)
    
    recommendations = await manager.hedging_service.generate_recommendations(
        portfolio_id=request.portfolio_id,
        positions=positions,
        var_result=var_result,
        max_hedge_cost_pct=request.max_hedge_cost_pct,
    )
    
    return {
        "portfolio_id": request.portfolio_id,
        "current_var": var_result.var_pct,
        "recommendations": [r.model_dump(mode="json") for r in recommendations],
        "count": len(recommendations),
    }


@router.post("/check-trade")
async def check_trade_risk(
    portfolio_id: str = Query(..., description="Portfolio ID"),
    symbol: str = Query(..., description="Trading symbol"),
    side: str = Query(..., description="Trade side (buy/sell)"),
    quantity: float = Query(..., gt=0, description="Trade quantity"),
    price: float = Query(..., gt=0, description="Trade price"),
) -> Dict[str, Any]:
    """
    Check risk impact of a proposed trade.
    
    Returns approval status and risk analysis.
    """
    manager = get_risk_manager()
    
    return await manager.check_trade_risk(
        portfolio_id=portfolio_id,
        symbol=symbol,
        side=side,
        quantity=Decimal(str(quantity)),
        price=Decimal(str(price)),
    )


@router.get("/greeks/{portfolio_id}")
async def get_portfolio_greeks(portfolio_id: str) -> Dict[str, Any]:
    """Get portfolio Greeks for derivative positions."""
    manager = get_risk_manager()
    
    summary = await manager.calculate_portfolio_risk(
        portfolio_id=portfolio_id,
        include_stress_tests=False,
        include_greeks=True,
    )
    
    if summary.portfolio_greeks:
        return summary.portfolio_greeks.model_dump(mode="json")
    
    return {
        "message": "No derivative positions found",
        "portfolio_id": portfolio_id,
    }


@router.get("/sensitivity/{portfolio_id}")
async def run_sensitivity_analysis(
    portfolio_id: str,
    factor: str = Query(..., description="Risk factor (equity, rates, vol, fx)"),
    min_shock: float = Query(-0.30, description="Minimum shock"),
    max_shock: float = Query(0.30, description="Maximum shock"),
    steps: int = Query(10, ge=3, le=20, description="Number of steps"),
) -> Dict[str, Any]:
    """Run sensitivity analysis for a risk factor."""
    manager = get_risk_manager()
    
    positions = await manager._fetch_positions(portfolio_id)
    shock_range = [
        min_shock + i * (max_shock - min_shock) / (steps - 1)
        for i in range(steps)
    ]
    
    return await manager.stress_testing.run_sensitivity_analysis(
        portfolio_id=portfolio_id,
        positions=positions,
        factor=factor,
        shock_range=shock_range,
    )


@router.get("/correlation/{portfolio_id}")
async def get_correlation_matrix(portfolio_id: str) -> Dict[str, Any]:
    """Get correlation matrix for portfolio positions."""
    from src.core.redis import RiskCache
    
    cache = RiskCache()
    cached = await cache.get_correlation_matrix(portfolio_id)
    
    if cached:
        return cached
    
    # Calculate and return mock correlation
    manager = get_risk_manager()
    positions = await manager._fetch_positions(portfolio_id)
    
    symbols = [p.symbol for p in positions]
    n = len(symbols)
    
    # Generate mock correlation matrix
    import numpy as np
    corr = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            corr[i, j] = corr[j, i] = np.random.uniform(0.3, 0.8)
    
    matrix = {
        symbols[i]: {
            symbols[j]: float(corr[i, j])
            for j in range(n)
        }
        for i in range(n)
    }
    
    await cache.set_correlation_matrix(portfolio_id, matrix)
    
    return {
        "portfolio_id": portfolio_id,
        "symbols": symbols,
        "correlation_matrix": matrix,
        "calculated_at": datetime.utcnow().isoformat(),
    }
