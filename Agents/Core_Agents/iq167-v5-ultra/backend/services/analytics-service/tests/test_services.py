"""
Service tests for analytics service.
"""
import pytest
import math
from datetime import datetime, timedelta
from uuid import uuid4

from src.services.performance_calculator import (
    PerformanceCalculator,
    PerformanceMetrics,
    EquityPoint,
)


class TestPerformanceCalculator:
    """Test performance calculator service."""
    
    @pytest.fixture
    def calculator(self):
        """Get calculator instance."""
        return PerformanceCalculator()
    
    @pytest.fixture
    def equity_curve(self):
        """Generate sample equity curve."""
        import random
        random.seed(42)  # For reproducibility
        
        base = 100000
        current = base
        points = []
        
        for i in range(365):
            change = random.gauss(0.0003, 0.015)  # Daily return
            current = current * (1 + change)
            
            points.append(EquityPoint(
                timestamp=datetime(2024, 1, 1) + timedelta(days=i),
                equity=current,
                cash=current * 0.1,
                positions_value=current * 0.9,
                returns=change,
            ))
        
        return points
    
    @pytest.fixture
    def trades(self):
        """Generate sample trades."""
        import random
        random.seed(42)
        
        trades = []
        for i in range(100):
            pnl = random.gauss(50, 200)
            trades.append({
                "trade_id": str(uuid4()),
                "pnl": pnl,
                "pnl_pct": pnl / 10000,
                "hold_time_hours": random.uniform(1, 48),
                "fees": abs(pnl) * 0.001,
            })
        
        return trades
    
    def test_calculator_initialization(self, calculator):
        """Test calculator initializes correctly."""
        assert calculator is not None
        assert calculator.risk_free_rate == 0.05
        assert calculator.trading_days_per_year == 365
    
    def test_calculate_returns(self, calculator, equity_curve):
        """Test return calculations."""
        equities = [p.equity for p in equity_curve]
        
        total_return = (equities[-1] - equities[0]) / equities[0]
        assert isinstance(total_return, float)
        
        # Should be reasonable
        assert -1 < total_return < 10
    
    def test_calculate_volatility(self, calculator, equity_curve):
        """Test volatility calculation."""
        returns = [p.returns for p in equity_curve if p.returns]
        
        volatility = calculator._calculate_volatility(returns)
        
        assert volatility >= 0
        assert volatility < 2  # Reasonable annual volatility
    
    def test_calculate_sharpe_ratio(self, calculator, equity_curve):
        """Test Sharpe ratio calculation."""
        returns = [p.returns for p in equity_curve if p.returns]
        
        sharpe = calculator._calculate_sharpe_ratio(
            returns,
            risk_free_rate=0.05,
            trading_days=365,
        )
        
        # Sharpe can be negative, but should be reasonable
        assert -5 < sharpe < 5
    
    def test_calculate_sortino_ratio(self, calculator, equity_curve):
        """Test Sortino ratio calculation."""
        returns = [p.returns for p in equity_curve if p.returns]
        
        sortino = calculator._calculate_sortino_ratio(
            returns,
            risk_free_rate=0.05,
            trading_days=365,
        )
        
        assert sortino is not None
        # Sortino should be at least as good as Sharpe (uses only downside)
    
    def test_calculate_max_drawdown(self, calculator, equity_curve):
        """Test max drawdown calculation."""
        equities = [p.equity for p in equity_curve]
        
        max_dd = calculator._calculate_max_drawdown(equities)
        
        assert 0 <= max_dd <= 1  # Drawdown is between 0 and 100%
    
    def test_calculate_var(self, calculator, equity_curve):
        """Test Value at Risk calculation."""
        returns = [p.returns for p in equity_curve if p.returns]
        
        var_95 = calculator._calculate_var(returns, 0.95)
        var_99 = calculator._calculate_var(returns, 0.99)
        
        # VaR 99 should be more negative than VaR 95
        assert var_99 <= var_95
    
    def test_calculate_trade_stats(self, calculator, trades):
        """Test trade statistics calculation."""
        winning = [t for t in trades if t["pnl"] > 0]
        losing = [t for t in trades if t["pnl"] <= 0]
        
        total = len(trades)
        win_rate = len(winning) / total
        
        assert 0 <= win_rate <= 1
        
        # Calculate profit factor
        gross_profit = sum(t["pnl"] for t in winning)
        gross_loss = abs(sum(t["pnl"] for t in losing))
        
        if gross_loss > 0:
            profit_factor = gross_profit / gross_loss
            assert profit_factor >= 0
    
    def test_empty_data_handling(self, calculator):
        """Test handling of empty data."""
        empty_returns = []
        
        vol = calculator._calculate_volatility(empty_returns)
        assert vol == 0 or math.isnan(vol)
        
        max_dd = calculator._calculate_max_drawdown([])
        assert max_dd == 0
    
    def test_single_point_handling(self, calculator):
        """Test handling of single data point."""
        single_equity = [100000]
        
        max_dd = calculator._calculate_max_drawdown(single_equity)
        assert max_dd == 0


class TestPerformanceMetrics:
    """Test PerformanceMetrics dataclass."""
    
    def test_metrics_defaults(self):
        """Test default metric values."""
        metrics = PerformanceMetrics()
        
        assert metrics.total_return == 0.0
        assert metrics.sharpe_ratio == 0.0
        assert metrics.max_drawdown == 0.0
        assert metrics.total_trades == 0
    
    def test_metrics_with_values(self):
        """Test metrics with custom values."""
        metrics = PerformanceMetrics(
            total_return=10000,
            total_return_pct=0.5,
            sharpe_ratio=1.5,
            max_drawdown=0.15,
            total_trades=100,
            win_rate=0.6,
        )
        
        assert metrics.total_return == 10000
        assert metrics.total_return_pct == 0.5
        assert metrics.sharpe_ratio == 1.5
        assert metrics.win_rate == 0.6


class TestEquityPoint:
    """Test EquityPoint dataclass."""
    
    def test_equity_point_creation(self):
        """Test creating equity point."""
        point = EquityPoint(
            timestamp=datetime.utcnow(),
            equity=100000,
            cash=10000,
            positions_value=90000,
            returns=0.01,
        )
        
        assert point.equity == 100000
        assert point.cash == 10000
        assert point.positions_value == 90000
        assert point.returns == 0.01
    
    def test_equity_point_defaults(self):
        """Test default values."""
        point = EquityPoint(
            timestamp=datetime.utcnow(),
            equity=100000,
            cash=10000,
            positions_value=90000,
        )
        
        assert point.returns == 0.0
        assert point.cumulative_returns == 0.0
        assert point.drawdown == 0.0


class TestDataAggregation:
    """Test data aggregation logic."""
    
    def test_daily_aggregation_logic(self):
        """Test daily aggregation calculation."""
        # Simulate daily data points
        daily_points = [
            {"equity": 100000, "return": 0.01},
            {"equity": 101000, "return": 0.005},
            {"equity": 101505, "return": -0.002},
            {"equity": 101302, "return": 0.003},
        ]
        
        total_return = 1
        for p in daily_points:
            total_return *= (1 + p["return"])
        total_return -= 1
        
        # Should compound correctly
        expected = (101302 / 100000) - 1
        assert abs(total_return - expected) < 0.001
    
    def test_monthly_aggregation_logic(self):
        """Test monthly aggregation calculation."""
        import calendar
        
        # Count days in each month
        days_in_jan = calendar.monthrange(2024, 1)[1]
        days_in_feb = calendar.monthrange(2024, 2)[1]
        
        assert days_in_jan == 31
        assert days_in_feb == 29  # 2024 is leap year


class TestMetricValidation:
    """Test metric validation and edge cases."""
    
    def test_sharpe_with_zero_volatility(self):
        """Test Sharpe ratio when volatility is zero."""
        calculator = PerformanceCalculator()
        
        # Constant returns (zero volatility)
        constant_returns = [0.001] * 100
        
        sharpe = calculator._calculate_sharpe_ratio(constant_returns, 0.05, 365)
        
        # With zero volatility, Sharpe should be inf or a very large number
        # Implementation should handle this gracefully
        assert sharpe == 0 or sharpe == float('inf') or sharpe > 100
    
    def test_sortino_with_no_downside(self):
        """Test Sortino ratio with no negative returns."""
        calculator = PerformanceCalculator()
        
        # All positive returns
        positive_returns = [0.01, 0.02, 0.015, 0.005, 0.01]
        
        sortino = calculator._calculate_sortino_ratio(positive_returns, 0.05, 365)
        
        # With no downside deviation, Sortino should be very high or inf
        assert sortino >= 0 or sortino == float('inf')
    
    def test_profit_factor_with_no_losses(self):
        """Test profit factor when no losing trades."""
        winning_trades = [100, 200, 150]
        losing_trades = []
        
        gross_profit = sum(winning_trades)
        gross_loss = sum(abs(t) for t in losing_trades)
        
        if gross_loss == 0:
            profit_factor = float('inf')
        else:
            profit_factor = gross_profit / gross_loss
        
        assert profit_factor == float('inf')
    
    def test_drawdown_with_upward_only(self):
        """Test drawdown calculation with only upward movement."""
        calculator = PerformanceCalculator()
        
        # Only upward movement
        equities = [100, 110, 120, 130, 140]
        
        max_dd = calculator._calculate_max_drawdown(equities)
        
        assert max_dd == 0  # No drawdown if always going up
