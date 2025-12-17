"""
VaR Calculator Tests

Tests for Value at Risk calculations.
"""

import numpy as np
import pytest

from src.services.var_calculator import VaRCalculator


class TestVaRCalculator:
    """Tests for VaR calculator."""
    
    @pytest.mark.asyncio
    async def test_parametric_var(self, var_calculator, sample_positions, sample_returns):
        """Test parametric VaR calculation."""
        result = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            method="parametric",
            confidence_level=0.95,
        )
        
        assert result is not None
        assert result.calculation_method == "parametric"
        assert result.confidence_level == 0.95
        assert result.var_amount > 0
        assert result.var_pct > 0
        assert result.cvar_amount >= result.var_amount
    
    @pytest.mark.asyncio
    async def test_historical_var(self, var_calculator, sample_positions, sample_returns):
        """Test historical VaR calculation."""
        result = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            method="historical",
            confidence_level=0.95,
        )
        
        assert result is not None
        assert result.calculation_method == "historical"
        assert result.var_amount > 0
    
    @pytest.mark.asyncio
    async def test_monte_carlo_var(self, var_calculator, sample_positions, sample_returns):
        """Test Monte Carlo VaR calculation."""
        # Reduce simulations for test speed
        var_calculator.mc_simulations = 1000
        
        result = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            method="monte_carlo",
            confidence_level=0.95,
        )
        
        assert result is not None
        assert result.calculation_method == "monte_carlo"
        assert result.var_amount > 0
    
    @pytest.mark.asyncio
    async def test_var_confidence_levels(self, var_calculator, sample_positions, sample_returns):
        """Test VaR at different confidence levels."""
        var_95 = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            confidence_level=0.95,
        )
        
        var_99 = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            confidence_level=0.99,
        )
        
        # 99% VaR should be higher than 95% VaR
        assert var_99.var_amount > var_95.var_amount
    
    @pytest.mark.asyncio
    async def test_var_holding_period_scaling(self, var_calculator, sample_positions, sample_returns):
        """Test VaR scales with holding period."""
        var_1d = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            holding_period=1,
        )
        
        var_10d = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
            holding_period=10,
        )
        
        # 10-day VaR should be approximately sqrt(10) times 1-day VaR
        ratio = float(var_10d.var_amount / var_1d.var_amount)
        expected_ratio = np.sqrt(10)
        
        assert 0.9 * expected_ratio <= ratio <= 1.1 * expected_ratio
    
    @pytest.mark.asyncio
    async def test_position_contributions(self, var_calculator, sample_positions, sample_returns):
        """Test position VaR contributions are calculated."""
        result = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=sample_positions,
            returns_data=sample_returns,
        )
        
        # Should have contribution for each position
        assert len(result.position_contributions) == len(sample_positions)
        
        # Check contribution properties
        for contrib in result.position_contributions:
            assert contrib.var_contribution >= 0
            assert 0 <= contrib.var_contribution_pct <= 100
    
    @pytest.mark.asyncio
    async def test_empty_positions(self, var_calculator):
        """Test handling of empty positions."""
        result = await var_calculator.calculate_var(
            portfolio_id="test-portfolio",
            positions=[],
            returns_data={},
        )
        
        assert result.var_amount == 0
        assert result.var_pct == 0
    
    def test_parametric_var_method(self, var_calculator):
        """Test parametric VaR calculation method directly."""
        returns = np.random.normal(0.001, 0.02, 252)
        weights = np.array([1.0])
        
        var, cvar = var_calculator._parametric_var(
            returns.reshape(-1, 1),
            weights,
            0.95,
        )
        
        assert var >= 0
        assert cvar >= var
    
    def test_historical_var_method(self, var_calculator):
        """Test historical VaR calculation method directly."""
        returns = np.random.normal(0.001, 0.02, 252)
        weights = np.array([1.0])
        
        var, cvar = var_calculator._historical_var(
            returns.reshape(-1, 1),
            weights,
            0.95,
        )
        
        assert var >= 0
        assert cvar >= var
    
    def test_portfolio_volatility_calculation(self, var_calculator):
        """Test portfolio volatility calculation."""
        returns = np.random.normal(0.001, 0.02, 252)
        weights = np.array([1.0])
        
        vol = var_calculator._calculate_portfolio_volatility(
            returns.reshape(-1, 1),
            weights,
        )
        
        # Should be annualized
        assert vol > 0
        assert vol < 1.0  # Reasonable bound
