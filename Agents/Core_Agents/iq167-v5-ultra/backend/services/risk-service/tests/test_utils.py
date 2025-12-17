"""
Utility Function Tests

Tests for utility functions.
"""

import numpy as np
import pytest

from src.utils import (
    calculate_returns,
    calculate_volatility,
    calculate_sharpe_ratio,
    calculate_sortino_ratio,
    calculate_max_drawdown,
    calculate_current_drawdown,
    calculate_correlation_matrix,
    calculate_beta,
    kelly_criterion,
    z_score,
    validate_range,
    validate_percentage,
    format_percentage,
    format_currency,
    format_risk_level,
)


class TestFinancialCalculations:
    """Tests for financial calculation utilities."""
    
    def test_calculate_log_returns(self):
        """Test log returns calculation."""
        prices = [100, 105, 110, 108, 112]
        returns = calculate_returns(prices, log_returns=True)
        
        assert len(returns) == len(prices) - 1
        assert isinstance(returns, np.ndarray)
    
    def test_calculate_simple_returns(self):
        """Test simple returns calculation."""
        prices = [100, 110, 100]
        returns = calculate_returns(prices, log_returns=False)
        
        assert len(returns) == 2
        assert np.isclose(returns[0], 0.10)  # 10% gain
        assert np.isclose(returns[1], -0.0909, rtol=0.01)  # ~9% loss
    
    def test_calculate_volatility(self):
        """Test volatility calculation."""
        returns = np.random.normal(0.001, 0.02, 252)
        vol = calculate_volatility(returns)
        
        # Should be annualized
        assert vol > 0
        assert vol < 1.0  # Reasonable upper bound
    
    def test_calculate_sharpe_ratio(self):
        """Test Sharpe ratio calculation."""
        # Good returns
        good_returns = np.random.normal(0.002, 0.01, 252)
        sharpe = calculate_sharpe_ratio(good_returns)
        
        assert sharpe > 0
    
    def test_sharpe_ratio_negative(self):
        """Test Sharpe ratio with poor returns."""
        bad_returns = np.random.normal(-0.001, 0.02, 252)
        sharpe = calculate_sharpe_ratio(bad_returns)
        
        # Poor returns should give negative or low Sharpe
        assert sharpe < 2
    
    def test_calculate_sortino_ratio(self):
        """Test Sortino ratio calculation."""
        returns = np.random.normal(0.001, 0.02, 252)
        sortino = calculate_sortino_ratio(returns)
        
        # Sortino typically higher than Sharpe
        sharpe = calculate_sharpe_ratio(returns)
        assert sortino >= sharpe * 0.5  # Reasonable relationship
    
    def test_calculate_max_drawdown(self):
        """Test max drawdown calculation."""
        values = [100, 120, 110, 130, 100, 140]
        dd = calculate_max_drawdown(values)
        
        # Max drawdown was from 130 to 100 = 23%
        assert np.isclose(dd, 0.2308, rtol=0.01)
    
    def test_calculate_current_drawdown(self):
        """Test current drawdown calculation."""
        current = 85
        peak = 100
        
        dd = calculate_current_drawdown(current, peak)
        assert dd == 0.15  # 15% drawdown
    
    def test_calculate_current_drawdown_at_peak(self):
        """Test drawdown is zero at peak."""
        dd = calculate_current_drawdown(100, 100)
        assert dd == 0.0
    
    def test_calculate_correlation_matrix(self):
        """Test correlation matrix calculation."""
        returns = {
            "A": np.random.normal(0, 0.01, 100),
            "B": np.random.normal(0, 0.01, 100),
        }
        
        corr = calculate_correlation_matrix(returns)
        
        assert "A" in corr
        assert "B" in corr["A"]
        assert corr["A"]["A"] == 1.0  # Self-correlation
        assert -1 <= corr["A"]["B"] <= 1
    
    def test_calculate_beta(self):
        """Test beta calculation."""
        # Market returns
        market = np.random.normal(0.001, 0.01, 100)
        
        # Asset with beta > 1
        asset = market * 1.5 + np.random.normal(0, 0.005, 100)
        
        beta = calculate_beta(asset, market)
        
        # Should be close to 1.5
        assert 1.0 < beta < 2.0


class TestRiskCalculations:
    """Tests for risk calculation utilities."""
    
    def test_z_score(self):
        """Test z-score calculation."""
        z_95 = z_score(0.95)
        z_99 = z_score(0.99)
        
        assert np.isclose(z_95, 1.645, rtol=0.01)
        assert np.isclose(z_99, 2.326, rtol=0.01)
        assert z_99 > z_95
    
    def test_kelly_criterion(self):
        """Test Kelly criterion calculation."""
        # 60% win rate, 1.5 win/loss ratio
        kelly = kelly_criterion(0.60, 1.5)
        
        assert kelly > 0
        assert kelly < 1
    
    def test_kelly_criterion_half(self):
        """Test half Kelly is default."""
        full_kelly = kelly_criterion(0.60, 1.5, fraction=1.0)
        half_kelly = kelly_criterion(0.60, 1.5, fraction=0.5)
        
        assert np.isclose(half_kelly, full_kelly / 2)
    
    def test_kelly_negative_edge(self):
        """Test Kelly returns 0 for negative edge."""
        kelly = kelly_criterion(0.30, 1.0)  # Negative expected value
        assert kelly == 0.0


class TestValidation:
    """Tests for validation utilities."""
    
    def test_validate_range(self):
        """Test range validation."""
        assert validate_range(0.5, 0, 1) == 0.5
        assert validate_range(-0.5, 0, 1) == 0
        assert validate_range(1.5, 0, 1) == 1
    
    def test_validate_percentage(self):
        """Test percentage validation."""
        assert validate_percentage(0.5) == 0.5
        
        with pytest.raises(ValueError):
            validate_percentage(1.5)
        
        with pytest.raises(ValueError):
            validate_percentage(-0.1)


class TestFormatting:
    """Tests for formatting utilities."""
    
    def test_format_percentage(self):
        """Test percentage formatting."""
        assert format_percentage(0.1234) == "12.34%"
        assert format_percentage(0.1, 0) == "10%"
    
    def test_format_currency(self):
        """Test currency formatting."""
        assert format_currency(1234.56) == "$1,234.56"
        assert format_currency(1000000) == "$1,000,000.00"
    
    def test_format_risk_level(self):
        """Test risk level formatting."""
        assert format_risk_level(90) == "CRITICAL"
        assert format_risk_level(70) == "HIGH"
        assert format_risk_level(50) == "MEDIUM"
        assert format_risk_level(20) == "LOW"
