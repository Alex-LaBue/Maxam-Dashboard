"""
Utility Tests

Unit tests for utility functions.
"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import numpy as np
import pytest

from src.utils import (
    round_decimal,
    to_decimal,
    safe_divide,
    calculate_pnl,
    calculate_pnl_pct,
    calculate_weight,
    calculate_average_price,
    calculate_returns,
    annualize_return,
    calculate_sharpe_ratio,
    calculate_sortino_ratio,
    calculate_max_drawdown,
    format_currency,
    format_percentage,
    to_json,
)


class TestDecimalUtilities:
    """Tests for decimal utility functions."""
    
    def test_round_decimal(self):
        """Test decimal rounding."""
        value = Decimal("123.456789012345")
        
        assert round_decimal(value, 2) == Decimal("123.46")
        assert round_decimal(value, 4) == Decimal("123.4568")
        assert round_decimal(value, 8) == Decimal("123.45678901")
    
    def test_to_decimal(self):
        """Test conversion to Decimal."""
        assert to_decimal(100) == Decimal("100")
        assert to_decimal(100.5) == Decimal("100.5")
        assert to_decimal("100.5") == Decimal("100.5")
        assert to_decimal(Decimal("100")) == Decimal("100")
    
    def test_safe_divide(self):
        """Test safe division."""
        assert safe_divide(Decimal("100"), Decimal("2")) == Decimal("50")
        assert safe_divide(Decimal("100"), Decimal("0")) == Decimal("0")
        assert safe_divide(Decimal("100"), Decimal("0"), Decimal("-1")) == Decimal("-1")


class TestPnLCalculations:
    """Tests for P&L calculation functions."""
    
    def test_calculate_pnl_long_profit(self):
        """Test P&L for profitable long position."""
        pnl = calculate_pnl(
            quantity=Decimal("100"),
            entry_price=Decimal("100"),
            current_price=Decimal("150"),
            side="long",
        )
        assert pnl == Decimal("5000")
    
    def test_calculate_pnl_long_loss(self):
        """Test P&L for losing long position."""
        pnl = calculate_pnl(
            quantity=Decimal("100"),
            entry_price=Decimal("100"),
            current_price=Decimal("80"),
            side="long",
        )
        assert pnl == Decimal("-2000")
    
    def test_calculate_pnl_short_profit(self):
        """Test P&L for profitable short position."""
        pnl = calculate_pnl(
            quantity=Decimal("100"),
            entry_price=Decimal("100"),
            current_price=Decimal("80"),
            side="short",
        )
        assert pnl == Decimal("2000")
    
    def test_calculate_pnl_pct(self):
        """Test P&L percentage calculation."""
        pct = calculate_pnl_pct(
            pnl=Decimal("500"),
            cost_basis=Decimal("10000"),
        )
        assert pct == Decimal("5")
    
    def test_calculate_pnl_pct_zero_basis(self):
        """Test P&L percentage with zero cost basis."""
        pct = calculate_pnl_pct(
            pnl=Decimal("500"),
            cost_basis=Decimal("0"),
        )
        assert pct == Decimal("0")


class TestWeightCalculation:
    """Tests for weight calculations."""
    
    def test_calculate_weight(self):
        """Test position weight calculation."""
        weight = calculate_weight(
            position_value=Decimal("10000"),
            total_value=Decimal("100000"),
        )
        assert weight == Decimal("10")
    
    def test_calculate_weight_zero_total(self):
        """Test weight with zero total value."""
        weight = calculate_weight(
            position_value=Decimal("10000"),
            total_value=Decimal("0"),
        )
        assert weight == Decimal("0")


class TestAveragePrice:
    """Tests for average price calculation."""
    
    def test_calculate_average_price(self):
        """Test average price calculation."""
        avg = calculate_average_price(
            old_quantity=Decimal("100"),
            old_avg_price=Decimal("100"),
            new_quantity=Decimal("100"),
            new_price=Decimal("120"),
        )
        assert avg == Decimal("110")
    
    def test_average_price_first_purchase(self):
        """Test average price for first purchase."""
        avg = calculate_average_price(
            old_quantity=Decimal("0"),
            old_avg_price=Decimal("0"),
            new_quantity=Decimal("100"),
            new_price=Decimal("100"),
        )
        assert avg == Decimal("100")


class TestReturnCalculations:
    """Tests for return calculations."""
    
    def test_calculate_returns(self):
        """Test return calculation."""
        prices = [100, 102, 105, 103, 108]
        returns = calculate_returns(prices, log_returns=False)
        
        assert len(returns) == 4
        assert returns[0] == pytest.approx(0.02, rel=0.01)
    
    def test_annualize_return(self):
        """Test return annualization."""
        # 10% return over 30 days
        annual = annualize_return(0.10, 30)
        
        # Should be significantly higher annualized
        assert annual > 0.10
        assert annual < 10.0  # Reasonable bounds


class TestRiskMetrics:
    """Tests for risk metric calculations."""
    
    def test_sharpe_ratio_positive(self):
        """Test Sharpe ratio with positive returns."""
        returns = np.array([0.01, 0.02, 0.015, 0.025, 0.01])
        sharpe = calculate_sharpe_ratio(returns, risk_free_rate=0.05)
        
        assert sharpe > 0
    
    def test_sharpe_ratio_negative(self):
        """Test Sharpe ratio with negative returns."""
        returns = np.array([-0.01, -0.02, -0.015, -0.025, -0.01])
        sharpe = calculate_sharpe_ratio(returns, risk_free_rate=0.05)
        
        assert sharpe < 0
    
    def test_sortino_ratio(self):
        """Test Sortino ratio calculation."""
        returns = np.array([0.01, -0.005, 0.02, 0.015, -0.01, 0.025])
        sortino = calculate_sortino_ratio(returns, risk_free_rate=0.05)
        
        # Sortino should typically be higher than Sharpe for same returns
        # because it only penalizes downside volatility
        assert sortino != 0
    
    def test_max_drawdown(self):
        """Test max drawdown calculation."""
        values = [100, 110, 105, 115, 95, 100, 120]
        max_dd = calculate_max_drawdown(values)
        
        # Max drawdown should be when going from 115 to 95
        expected_dd = (115 - 95) / 115
        assert max_dd == pytest.approx(expected_dd, rel=0.01)
    
    def test_max_drawdown_no_drawdown(self):
        """Test max drawdown with always increasing values."""
        values = [100, 110, 120, 130, 140]
        max_dd = calculate_max_drawdown(values)
        
        assert max_dd == 0


class TestFormatting:
    """Tests for formatting functions."""
    
    def test_format_currency(self):
        """Test currency formatting."""
        assert format_currency(Decimal("1234.56")) == "$1,234.56"
        assert format_currency(Decimal("1000000")) == "$1,000,000.00"
        assert format_currency(Decimal("99.9"), "€") == "€99.90"
    
    def test_format_percentage(self):
        """Test percentage formatting."""
        assert format_percentage(Decimal("25.5")) == "25.50%"
        assert format_percentage(Decimal("100")) == "100.00%"
        assert format_percentage(Decimal("-5.5")) == "-5.50%"


class TestJsonSerialization:
    """Tests for JSON serialization."""
    
    def test_serialize_datetime(self):
        """Test datetime serialization."""
        data = {"timestamp": datetime(2024, 1, 15, 12, 30, 45)}
        json_str = to_json(data)
        
        assert "2024-01-15T12:30:45" in json_str
    
    def test_serialize_decimal(self):
        """Test Decimal serialization."""
        data = {"value": Decimal("123.456")}
        json_str = to_json(data)
        
        assert "123.456" in json_str
    
    def test_serialize_uuid(self):
        """Test UUID serialization."""
        test_id = uuid4()
        data = {"id": test_id}
        json_str = to_json(data)
        
        assert str(test_id) in json_str
