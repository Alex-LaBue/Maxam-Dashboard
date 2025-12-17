"""
Tests for the backtesting engine.
"""
import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.engine.backtest_engine import (
    BacktestEngine,
    BaseStrategy,
    OHLCV,
    Order,
    Position,
    Portfolio,
    Signal,
)


class TestOHLCV:
    """Tests for OHLCV data class."""
    
    def test_ohlcv_creation(self):
        """Test OHLCV creation."""
        bar = OHLCV(
            timestamp=datetime.now(),
            open=100.0,
            high=105.0,
            low=98.0,
            close=103.0,
            volume=1000000.0,
            symbol="BTCUSDT",
        )
        
        assert bar.open == 100.0
        assert bar.high == 105.0
        assert bar.low == 98.0
        assert bar.close == 103.0
        assert bar.volume == 1000000.0
        assert bar.symbol == "BTCUSDT"
    
    def test_ohlcv_to_dict(self):
        """Test OHLCV to dictionary conversion."""
        bar = OHLCV(
            timestamp=datetime(2024, 1, 1, 12, 0, 0),
            open=100.0,
            high=105.0,
            low=98.0,
            close=103.0,
            volume=1000000.0,
        )
        
        data = bar.to_dict()
        
        assert "timestamp" in data
        assert data["open"] == 100.0
        assert data["close"] == 103.0


class TestPosition:
    """Tests for Position class."""
    
    def test_position_long(self):
        """Test long position."""
        pos = Position(
            symbol="BTCUSDT",
            quantity=1.0,
            avg_entry_price=50000.0,
            current_price=52000.0,
        )
        pos.update_price(52000.0)
        
        assert pos.side == "long"
        assert pos.market_value == 52000.0
        assert pos.unrealized_pnl == 2000.0
    
    def test_position_short(self):
        """Test short position."""
        pos = Position(
            symbol="BTCUSDT",
            quantity=-1.0,
            avg_entry_price=50000.0,
            current_price=48000.0,
        )
        pos.update_price(48000.0)
        
        assert pos.side == "short"
        assert pos.market_value == 48000.0
        assert pos.unrealized_pnl == 2000.0  # Short profit
    
    def test_position_flat(self):
        """Test flat position."""
        pos = Position(symbol="BTCUSDT")
        
        assert pos.side is None
        assert pos.quantity == 0
        assert pos.market_value == 0


class TestPortfolio:
    """Tests for Portfolio class."""
    
    def test_portfolio_equity(self):
        """Test portfolio equity calculation."""
        portfolio = Portfolio(cash=50000.0, initial_capital=100000.0)
        
        # Add a position
        pos = Position(
            symbol="BTCUSDT",
            quantity=1.0,
            avg_entry_price=50000.0,
            current_price=52000.0,
        )
        pos.unrealized_pnl = 2000.0
        portfolio.positions["BTCUSDT"] = pos
        
        assert portfolio.equity == 50000.0 + 52000.0  # cash + position value
    
    def test_portfolio_get_position(self):
        """Test getting or creating position."""
        portfolio = Portfolio(cash=100000.0)
        
        pos = portfolio.get_position("BTCUSDT")
        
        assert pos.symbol == "BTCUSDT"
        assert pos.quantity == 0
        assert "BTCUSDT" in portfolio.positions


class TestBacktestEngine:
    """Tests for BacktestEngine."""
    
    def test_engine_initialization(self):
        """Test engine initialization."""
        engine = BacktestEngine(
            initial_capital=100000.0,
            commission_rate=0.001,
            slippage_rate=0.0005,
        )
        
        assert engine.initial_capital == 100000.0
        assert engine.portfolio.cash == 100000.0
        assert engine.commission_rate == 0.001
        assert engine.slippage_rate == 0.0005
    
    def test_set_data(self, sample_ohlcv_data):
        """Test loading data."""
        engine = BacktestEngine()
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        assert "BTCUSDT" in engine.data
        assert len(engine.data["BTCUSDT"]) == 500
    
    def test_submit_order(self, backtest_engine):
        """Test order submission."""
        backtest_engine.current_time = datetime.now()
        
        order = backtest_engine.submit_order(
            symbol="BTCUSDT",
            side="buy",
            quantity=1.0,
            order_type="market",
        )
        
        assert order.symbol == "BTCUSDT"
        assert order.side == "buy"
        assert order.quantity == 1.0
        assert order.status == "pending"
        assert len(backtest_engine.orders) == 1
    
    def test_close_position_no_position(self, backtest_engine):
        """Test closing when no position exists."""
        order = backtest_engine.close_position("BTCUSDT")
        
        assert order is None
    
    @pytest.mark.asyncio
    async def test_run_backtest(self, backtest_engine, sample_ohlcv_data):
        """Test running a backtest."""
        # Simple buy and hold strategy
        class SimpleStrategy(BaseStrategy):
            def __init__(self):
                super().__init__()
                self.entered = False
            
            def on_bar(self, bars, portfolio):
                if not self.entered and "BTCUSDT" in bars:
                    self.entered = True
                    return [Signal(
                        symbol="BTCUSDT",
                        action="buy",
                        position_size=0.95,
                    )]
                return []
        
        backtest_engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        results = await backtest_engine.run(
            strategy=SimpleStrategy(),
            start_date=sample_ohlcv_data["timestamp"].iloc[0],
            end_date=sample_ohlcv_data["timestamp"].iloc[-1],
        )
        
        assert "total_return" in results
        assert "sharpe_ratio" in results
        assert "max_drawdown" in results
        assert len(backtest_engine.equity_curve) > 0


class TestMetrics:
    """Tests for metrics calculation."""
    
    @pytest.mark.asyncio
    async def test_metrics_calculated(self, backtest_engine, sample_ohlcv_data):
        """Test that metrics are calculated."""
        from src.strategies import BuyAndHoldStrategy
        
        backtest_engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        results = await backtest_engine.run(
            strategy=BuyAndHoldStrategy(position_size=0.95),
        )
        
        # Check all required metrics are present
        required_metrics = [
            "initial_capital",
            "final_capital",
            "total_return",
            "total_return_pct",
            "sharpe_ratio",
            "max_drawdown",
            "total_trades",
            "win_rate",
        ]
        
        for metric in required_metrics:
            assert metric in results, f"Missing metric: {metric}"
    
    def test_sharpe_ratio_calculation(self):
        """Test Sharpe ratio calculation."""
        from src.services.metrics_calculator import MetricsCalculator
        
        # Create equity curve with known returns
        equity_curve = []
        equity = 100000
        np.random.seed(42)
        
        for i in range(252):  # One year
            ret = np.random.normal(0.001, 0.02)  # 0.1% mean, 2% std
            equity *= (1 + ret)
            equity_curve.append({
                "timestamp": datetime(2024, 1, 1) + timedelta(days=i),
                "bar_index": i,
                "equity": equity,
                "cash": equity * 0.1,
                "positions_value": equity * 0.9,
                "returns": ret,
                "cumulative_returns": (equity / 100000) - 1,
                "peak_equity": max(100000, equity),
                "drawdown": max(0, 1 - equity / 100000),
                "drawdown_pct": max(0, (1 - equity / 100000) * 100),
            })
        
        calculator = MetricsCalculator(
            equity_curve=equity_curve,
            trades=[],
            initial_capital=100000,
        )
        
        results = calculator.calculate_all()
        
        # Sharpe should be reasonable for this data
        assert results["sharpe_ratio"] != 0
        assert -5 < results["sharpe_ratio"] < 5
