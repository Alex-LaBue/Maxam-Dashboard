"""
Stress Testing Service

Performs stress tests and scenario analysis on portfolios.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

import numpy as np
import structlog

from src.core.config import settings
from src.models import (
    Position,
    StressScenario,
    StressTestResult,
    StressTestSuite,
)

logger = structlog.get_logger(__name__)


# Predefined stress scenarios with shock factors
STRESS_SCENARIOS = {
    StressScenario.MARKET_CRASH_2008: {
        "description": "2008 Financial Crisis scenario",
        "shocks": {
            "equity": -0.50,  # 50% drop
            "crypto": -0.80,  # 80% drop
            "fixed_income": 0.05,  # 5% gain (flight to safety)
            "commodity": -0.30,  # 30% drop
            "gold": 0.20,  # 20% gain
        },
        "volatility_multiplier": 3.0,
        "correlation_spike": 0.90,
    },
    StressScenario.COVID_CRASH_2020: {
        "description": "March 2020 COVID market crash",
        "shocks": {
            "equity": -0.35,
            "crypto": -0.50,
            "fixed_income": 0.08,
            "commodity": -0.40,
            "gold": -0.05,
        },
        "volatility_multiplier": 4.0,
        "correlation_spike": 0.95,
    },
    StressScenario.CRYPTO_WINTER_2022: {
        "description": "2022 Crypto winter and contagion",
        "shocks": {
            "equity": -0.15,
            "crypto": -0.70,
            "fixed_income": -0.10,
            "commodity": -0.10,
            "gold": 0.05,
        },
        "volatility_multiplier": 2.5,
        "correlation_spike": 0.85,
    },
    StressScenario.FLASH_CRASH: {
        "description": "Sudden flash crash scenario",
        "shocks": {
            "equity": -0.10,
            "crypto": -0.25,
            "fixed_income": 0.02,
            "commodity": -0.05,
            "gold": 0.03,
        },
        "volatility_multiplier": 5.0,
        "correlation_spike": 0.80,
        "recovery_days": 3,
    },
    StressScenario.RATE_SHOCK: {
        "description": "Sudden interest rate spike (+200bps)",
        "shocks": {
            "equity": -0.20,
            "crypto": -0.15,
            "fixed_income": -0.15,  # Duration impact
            "commodity": -0.05,
            "gold": -0.10,
        },
        "volatility_multiplier": 2.0,
        "correlation_spike": 0.70,
    },
    StressScenario.LIQUIDITY_CRISIS: {
        "description": "Market liquidity crisis",
        "shocks": {
            "equity": -0.25,
            "crypto": -0.60,
            "fixed_income": -0.05,
            "commodity": -0.20,
            "gold": 0.10,
        },
        "volatility_multiplier": 3.5,
        "correlation_spike": 0.88,
        "liquidity_impact": "severe",
    },
    StressScenario.CORRELATION_BREAKDOWN: {
        "description": "Traditional correlations break down",
        "shocks": {
            "equity": -0.30,
            "crypto": 0.10,  # Decorrelates
            "fixed_income": -0.20,  # Stocks and bonds fall together
            "commodity": 0.15,
            "gold": 0.25,
        },
        "volatility_multiplier": 2.5,
        "correlation_spike": 0.50,  # Lower correlation
    },
}


class StressTestingService:
    """
    Stress Testing Service.
    
    Runs stress scenarios and generates portfolio impact analysis.
    """
    
    def __init__(self):
        self.enabled = settings.stress_test_enabled
        self.default_scenarios = [
            StressScenario(s) for s in settings.stress_test_scenarios
        ]
    
    async def run_stress_tests(
        self,
        portfolio_id: str,
        positions: List[Position],
        scenarios: Optional[List[StressScenario]] = None,
        custom_scenarios: Optional[List[Dict[str, Any]]] = None,
    ) -> StressTestSuite:
        """
        Run stress tests on a portfolio.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: Current positions
            scenarios: List of predefined scenarios to run
            custom_scenarios: Custom scenario definitions
        
        Returns:
            StressTestSuite with all results
        """
        if not self.enabled:
            return StressTestSuite(
                portfolio_id=portfolio_id,
                scenarios_run=0,
                worst_case_loss_pct=0.0,
                worst_case_scenario="stress_testing_disabled",
                average_loss_pct=0.0,
                results=[],
                recommendations=["Stress testing is disabled"],
                calculated_at=datetime.utcnow(),
            )
        
        scenarios_to_run = scenarios or self.default_scenarios
        results = []
        
        # Run predefined scenarios
        for scenario in scenarios_to_run:
            if scenario in STRESS_SCENARIOS:
                result = await self._run_scenario(
                    portfolio_id=portfolio_id,
                    positions=positions,
                    scenario=scenario,
                    scenario_params=STRESS_SCENARIOS[scenario],
                )
                results.append(result)
        
        # Run custom scenarios
        if custom_scenarios:
            for i, custom in enumerate(custom_scenarios):
                result = await self._run_custom_scenario(
                    portfolio_id=portfolio_id,
                    positions=positions,
                    scenario_name=f"custom_{i}",
                    params=custom,
                )
                results.append(result)
        
        # Analyze results
        if results:
            worst_case = min(results, key=lambda x: -x.portfolio_loss_pct)
            worst_loss = worst_case.portfolio_loss_pct
            worst_scenario = worst_case.scenario.value
            avg_loss = np.mean([r.portfolio_loss_pct for r in results])
        else:
            worst_loss = 0.0
            worst_scenario = "none"
            avg_loss = 0.0
        
        # Generate recommendations
        recommendations = self._generate_recommendations(results, positions)
        
        return StressTestSuite(
            portfolio_id=portfolio_id,
            scenarios_run=len(results),
            worst_case_loss_pct=worst_loss,
            worst_case_scenario=worst_scenario,
            average_loss_pct=avg_loss,
            results=results,
            recommendations=recommendations,
            calculated_at=datetime.utcnow(),
        )
    
    async def _run_scenario(
        self,
        portfolio_id: str,
        positions: List[Position],
        scenario: StressScenario,
        scenario_params: Dict[str, Any],
    ) -> StressTestResult:
        """Run a single stress scenario."""
        portfolio_value = sum(pos.market_value for pos in positions)
        position_impacts = {}
        total_loss = Decimal("0")
        
        for pos in positions:
            # Get shock factor for asset class
            asset_class = pos.asset_class.lower()
            shock = scenario_params["shocks"].get(asset_class, -0.10)
            
            # Apply volatility multiplier for uncertainty
            vol_mult = scenario_params.get("volatility_multiplier", 1.0)
            adjusted_shock = shock * (1 + np.random.normal(0, 0.1) * vol_mult)
            
            # Calculate position loss
            position_loss = pos.market_value * Decimal(str(adjusted_shock))
            total_loss += position_loss
            
            position_impacts[pos.symbol] = adjusted_shock
        
        # Calculate portfolio loss percentage
        portfolio_loss_pct = float(total_loss / portfolio_value) if portfolio_value > 0 else 0.0
        
        # Identify worst positions
        worst_positions = sorted(
            position_impacts.items(),
            key=lambda x: x[1]
        )[:5]
        
        # VaR impact estimation
        var_impact = abs(portfolio_loss_pct) * scenario_params.get("volatility_multiplier", 1.0) / 3
        
        # Estimated recovery
        recovery_days = scenario_params.get("recovery_days", 60)
        liquidity_impact = scenario_params.get("liquidity_impact", "moderate")
        
        return StressTestResult(
            id=uuid4(),
            portfolio_id=portfolio_id,
            scenario=scenario,
            scenario_description=scenario_params["description"],
            portfolio_loss_pct=portfolio_loss_pct,
            portfolio_loss_amount=total_loss,
            var_impact_pct=var_impact,
            position_impacts=position_impacts,
            worst_positions=[p[0] for p in worst_positions],
            estimated_recovery_days=recovery_days,
            liquidity_impact=liquidity_impact,
            calculated_at=datetime.utcnow(),
        )
    
    async def _run_custom_scenario(
        self,
        portfolio_id: str,
        positions: List[Position],
        scenario_name: str,
        params: Dict[str, Any],
    ) -> StressTestResult:
        """Run a custom stress scenario."""
        portfolio_value = sum(pos.market_value for pos in positions)
        position_impacts = {}
        total_loss = Decimal("0")
        
        # Get custom shocks or use defaults
        shocks = params.get("shocks", {})
        default_shock = params.get("default_shock", -0.20)
        
        for pos in positions:
            # Get shock for specific symbol or asset class
            shock = shocks.get(
                pos.symbol,
                shocks.get(pos.asset_class.lower(), default_shock)
            )
            
            position_loss = pos.market_value * Decimal(str(shock))
            total_loss += position_loss
            position_impacts[pos.symbol] = shock
        
        portfolio_loss_pct = float(total_loss / portfolio_value) if portfolio_value > 0 else 0.0
        
        return StressTestResult(
            id=uuid4(),
            portfolio_id=portfolio_id,
            scenario=StressScenario.MARKET_CRASH_2008,  # Placeholder
            scenario_description=params.get("description", f"Custom scenario: {scenario_name}"),
            portfolio_loss_pct=portfolio_loss_pct,
            portfolio_loss_amount=total_loss,
            var_impact_pct=abs(portfolio_loss_pct) * 0.5,
            position_impacts=position_impacts,
            worst_positions=list(position_impacts.keys())[:5],
            estimated_recovery_days=params.get("recovery_days", 30),
            liquidity_impact=params.get("liquidity_impact", "unknown"),
            calculated_at=datetime.utcnow(),
        )
    
    def _generate_recommendations(
        self,
        results: List[StressTestResult],
        positions: List[Position],
    ) -> List[str]:
        """Generate recommendations based on stress test results."""
        recommendations = []
        
        if not results:
            return ["No stress test results to analyze"]
        
        # Check for severe scenarios
        severe_scenarios = [r for r in results if r.portfolio_loss_pct < -0.30]
        if severe_scenarios:
            recommendations.append(
                f"CRITICAL: {len(severe_scenarios)} scenarios show losses exceeding 30%. "
                "Consider immediate risk reduction."
            )
        
        # Check for common vulnerable positions
        all_worst_positions = []
        for result in results:
            all_worst_positions.extend(result.worst_positions)
        
        position_frequency = {}
        for pos in all_worst_positions:
            position_frequency[pos] = position_frequency.get(pos, 0) + 1
        
        frequently_impacted = [
            pos for pos, count in position_frequency.items()
            if count >= len(results) * 0.7
        ]
        
        if frequently_impacted:
            recommendations.append(
                f"HIGH RISK: Positions {', '.join(frequently_impacted)} are vulnerable "
                "across most stress scenarios. Consider hedging or reducing exposure."
            )
        
        # Check for liquidity concerns
        liquidity_issues = [r for r in results if r.liquidity_impact == "severe"]
        if liquidity_issues:
            recommendations.append(
                "LIQUIDITY: Some scenarios show severe liquidity impact. "
                "Ensure adequate cash reserves and consider reducing illiquid positions."
            )
        
        # Check average loss
        avg_loss = np.mean([r.portfolio_loss_pct for r in results])
        if avg_loss < -0.25:
            recommendations.append(
                f"EXPOSURE: Average loss across scenarios is {avg_loss:.1%}. "
                "Portfolio has significant downside exposure."
            )
        elif avg_loss > -0.10:
            recommendations.append(
                f"Portfolio shows resilience with average stress loss of {avg_loss:.1%}."
            )
        
        # Diversification recommendation
        asset_classes = set(pos.asset_class for pos in positions)
        if len(asset_classes) < 3:
            recommendations.append(
                "DIVERSIFICATION: Portfolio concentrated in few asset classes. "
                "Consider adding uncorrelated assets like gold or bonds."
            )
        
        return recommendations
    
    async def run_sensitivity_analysis(
        self,
        portfolio_id: str,
        positions: List[Position],
        factor: str,
        shock_range: List[float],
    ) -> Dict[str, Any]:
        """
        Run sensitivity analysis for a specific factor.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: Current positions
            factor: Risk factor to stress (e.g., "equity", "rates", "vol")
            shock_range: List of shock values to test
        
        Returns:
            Sensitivity analysis results
        """
        portfolio_value = sum(pos.market_value for pos in positions)
        results = []
        
        for shock in shock_range:
            total_impact = Decimal("0")
            
            for pos in positions:
                # Simple linear sensitivity
                sensitivity = self._get_factor_sensitivity(pos, factor)
                impact = pos.market_value * Decimal(str(shock * sensitivity))
                total_impact += impact
            
            results.append({
                "shock": shock,
                "portfolio_impact": float(total_impact),
                "portfolio_impact_pct": float(total_impact / portfolio_value) if portfolio_value > 0 else 0,
            })
        
        return {
            "portfolio_id": portfolio_id,
            "factor": factor,
            "shock_range": shock_range,
            "results": results,
            "calculated_at": datetime.utcnow().isoformat(),
        }
    
    def _get_factor_sensitivity(self, position: Position, factor: str) -> float:
        """Get position sensitivity to a risk factor."""
        # Simplified sensitivities
        sensitivities = {
            "equity": {"crypto": 1.5, "equity": 1.0, "fixed_income": -0.3, "commodity": 0.5},
            "rates": {"crypto": -0.2, "equity": -0.5, "fixed_income": -1.0, "commodity": -0.1},
            "vol": {"crypto": 1.0, "equity": 0.8, "fixed_income": 0.2, "commodity": 0.6},
            "fx": {"crypto": 0.1, "equity": 0.3, "fixed_income": 0.1, "commodity": 0.5},
        }
        
        factor_sens = sensitivities.get(factor, {})
        return factor_sens.get(position.asset_class.lower(), 0.5)
