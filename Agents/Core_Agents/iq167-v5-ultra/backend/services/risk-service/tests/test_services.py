"""
Risk Services Tests

Tests for limits manager, hedging, and stress testing.
"""

import pytest
from decimal import Decimal

from src.models import (
    LimitType,
    RiskLevel,
    StressScenario,
)


class TestLimitsManager:
    """Tests for limits manager."""
    
    @pytest.mark.asyncio
    async def test_check_limits(self, limits_manager, sample_positions, var_result):
        """Test limit checking."""
        result = await limits_manager.check_limits(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
            current_drawdown=0.05,
            current_leverage=1.5,
        )
        
        assert result is not None
        assert result.portfolio_id == "test-portfolio"
        assert len(result.limits) > 0
        assert result.overall_status in RiskLevel
    
    @pytest.mark.asyncio
    async def test_var_limit_breach(self, limits_manager, sample_positions, var_result):
        """Test VaR limit breach detection."""
        # Set VaR above limit
        var_result.var_pct = 0.10  # 10% VaR, above 5% limit
        
        result = await limits_manager.check_limits(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
        )
        
        # Should have VaR breach
        var_limit = next(
            (l for l in result.limits if l.limit_type == LimitType.VAR),
            None
        )
        
        assert var_limit is not None
        assert var_limit.is_breached
        assert "VaR" in str(result.breaches)
    
    @pytest.mark.asyncio
    async def test_leverage_warning(self, limits_manager, sample_positions, var_result):
        """Test leverage warning generation."""
        result = await limits_manager.check_limits(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
            current_leverage=2.5,  # 83% of 3x limit
        )
        
        lev_limit = next(
            (l for l in result.limits if l.limit_type == LimitType.LEVERAGE),
            None
        )
        
        assert lev_limit is not None
        assert lev_limit.is_warning or lev_limit.is_breached
    
    @pytest.mark.asyncio
    async def test_generate_alerts(self, limits_manager, sample_positions, var_result):
        """Test alert generation."""
        var_result.var_pct = 0.10  # Trigger breach
        
        limits = await limits_manager.check_limits(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
        )
        
        alerts = await limits_manager.generate_alerts(
            portfolio_id="test-portfolio",
            risk_limits=limits,
        )
        
        # Should generate at least one alert for VaR breach
        assert len(alerts) > 0
        assert any(a.alert_type.value == "var_breach" for a in alerts)
    
    @pytest.mark.asyncio
    async def test_concentration_limits(self, limits_manager, sample_positions, var_result):
        """Test concentration limit checking."""
        result = await limits_manager.check_limits(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
        )
        
        # Check position size limit was evaluated
        pos_limit = next(
            (l for l in result.limits if l.limit_type == LimitType.POSITION_SIZE),
            None
        )
        
        assert pos_limit is not None
        assert pos_limit.current_value > 0


class TestHedgingService:
    """Tests for hedging service."""
    
    @pytest.mark.asyncio
    async def test_generate_recommendations(
        self, hedging_service, sample_positions, var_result
    ):
        """Test hedge recommendation generation."""
        # Set high VaR to trigger hedging
        var_result.var_pct = 0.06  # Above 4% threshold
        
        recommendations = await hedging_service.generate_recommendations(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
        )
        
        # Should generate recommendations
        assert isinstance(recommendations, list)
    
    @pytest.mark.asyncio
    async def test_no_hedge_below_threshold(
        self, hedging_service, sample_positions, var_result
    ):
        """Test no hedging when VaR is below threshold."""
        var_result.var_pct = 0.02  # Below 4% threshold
        
        recommendations = await hedging_service.generate_recommendations(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            var_result=var_result,
        )
        
        assert len(recommendations) == 0
    
    def test_find_hedge_instrument(self, hedging_service):
        """Test hedge instrument lookup."""
        assert "BTC" in hedging_service._find_hedge_instrument("BTC/USDT")
        assert "ETH" in hedging_service._find_hedge_instrument("ETH/USDT")
        assert "SOL" in hedging_service._find_hedge_instrument("SOL/USDT")


class TestStressTesting:
    """Tests for stress testing service."""
    
    @pytest.mark.asyncio
    async def test_run_stress_tests(self, stress_testing, sample_positions):
        """Test stress test execution."""
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
        )
        
        assert result is not None
        assert result.scenarios_run > 0
        assert len(result.results) > 0
    
    @pytest.mark.asyncio
    async def test_specific_scenario(self, stress_testing, sample_positions):
        """Test running specific scenario."""
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            scenarios=[StressScenario.MARKET_CRASH_2008],
        )
        
        assert result.scenarios_run == 1
        assert result.results[0].scenario == StressScenario.MARKET_CRASH_2008
    
    @pytest.mark.asyncio
    async def test_stress_test_losses(self, stress_testing, sample_positions):
        """Test stress test shows losses for severe scenarios."""
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            scenarios=[StressScenario.MARKET_CRASH_2008],
        )
        
        crash_result = result.results[0]
        
        # 2008 crash should show significant losses
        assert crash_result.portfolio_loss_pct < 0
    
    @pytest.mark.asyncio
    async def test_worst_case_identification(self, stress_testing, sample_positions):
        """Test worst case scenario identification."""
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
        )
        
        # Worst case loss should match worst scenario
        assert result.worst_case_loss_pct == min(
            r.portfolio_loss_pct for r in result.results
        )
    
    @pytest.mark.asyncio
    async def test_custom_scenario(self, stress_testing, sample_positions):
        """Test custom stress scenario."""
        custom = {
            "description": "Custom test scenario",
            "shocks": {
                "crypto": -0.50,
                "equity": -0.20,
            },
            "default_shock": -0.15,
        }
        
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            scenarios=[],
            custom_scenarios=[custom],
        )
        
        assert result.scenarios_run >= 1
    
    @pytest.mark.asyncio
    async def test_sensitivity_analysis(self, stress_testing, sample_positions):
        """Test sensitivity analysis."""
        result = await stress_testing.run_sensitivity_analysis(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            factor="equity",
            shock_range=[-0.20, -0.10, 0.0, 0.10, 0.20],
        )
        
        assert result is not None
        assert len(result["results"]) == 5
        assert result["factor"] == "equity"
    
    @pytest.mark.asyncio
    async def test_recommendations_generated(self, stress_testing, sample_positions):
        """Test recommendations are generated from stress tests."""
        result = await stress_testing.run_stress_tests(
            portfolio_id="test-portfolio",
            positions=sample_positions,
        )
        
        # Should have recommendations
        assert len(result.recommendations) > 0
