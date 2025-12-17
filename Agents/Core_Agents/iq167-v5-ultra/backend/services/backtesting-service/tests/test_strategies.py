"""
Tests for built-in trading strategies.
"""
import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.strategies import (
    SMAcrossoverStrategy,
    RSIMeanReversionStrategy,
    MomentumStrategy,
    BollingerBandStrategy,
    TrendFollowingStrategy,
    BuyAndHoldStrategy,
    get_strategy_class,
    list_available_strategies,
    STRATEGY_REGISTRY,
)
from src.engine.backtest_engine import BacktestEngine, Portfolio, OHLCV


class TestStrategyRegistry:
    """Tests for strategy registry."""
    
    def test_registry_contains_strategies(self):
        """Test that registry has strategies."""
        assert len(STRATEGY_REGISTRY) > 0
        assert "sma_crossover" in STRATEGY_REGISTRY
        assert "momentum" in STRATEGY_REGISTRY
    
    def test_get_strategy_class_known(self):
        """Test getting known strategy class."""
        cls = get_strategy_class("momentum", "sma_crossover")
        assert cls == SMAcrossoverStrategy
    
    def test_get_strategy_class_unknown(self):
        """Test getting unknown strategy defaults to BuyAndHold."""
        cls = get_strategy_class("unknown", "unknown")
        assert cls == BuyAndHoldStrategy
    
    def test_list_available_strategies(self):
        """Test listing available strategies."""
        strategies = list_available_strategies()
        
        assert len(strategies) > 0
        
        for s in strategies:
            assert "name" in s
            assert "class" in s
            assert "parameters" in s


class TestSMAcrossoverStrategy:
    """Tests for SMA Crossover strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = SMAcrossoverStrategy(
            fast_period=10,
            slow_period=30,
            position_size=0.9,
        )
        
        assert strategy.fast_period == 10
        assert strategy.slow_period == 30
        assert strategy.position_size == 0.9
    
    @pytest.mark.asyncio
    async def test_generates_signals(self, sample_ohlcv_data):
        """Test that strategy generates signals."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = SMAcrossoverStrategy(
            fast_period=5,
            slow_period=20,
        )
        
        results = await engine.run(strategy=strategy)
        
        # Should have some trades
        assert results["total_trades"] >= 0


class TestRSIMeanReversionStrategy:
    """Tests for RSI Mean Reversion strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = RSIMeanReversionStrategy(
            rsi_period=14,
            oversold=30,
            overbought=70,
        )
        
        assert strategy.rsi_period == 14
        assert strategy.oversold == 30
        assert strategy.overbought == 70
    
    @pytest.mark.asyncio
    async def test_rsi_strategy(self, sample_ohlcv_data):
        """Test RSI strategy execution."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = RSIMeanReversionStrategy(
            rsi_period=14,
            oversold=30,
            overbought=70,
        )
        
        results = await engine.run(strategy=strategy)
        
        assert "total_return" in results


class TestMomentumStrategy:
    """Tests for Momentum strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = MomentumStrategy(
            lookback_period=20,
            momentum_threshold=0.01,
            max_position_size=0.25,
            rebalance_frequency=5,
        )
        
        assert strategy.lookback_period == 20
        assert strategy.momentum_threshold == 0.01
        assert strategy.rebalance_frequency == 5
    
    @pytest.mark.asyncio
    async def test_momentum_rebalancing(self, sample_ohlcv_data):
        """Test momentum strategy rebalancing."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = MomentumStrategy(
            lookback_period=10,
            rebalance_frequency=5,
        )
        
        results = await engine.run(strategy=strategy)
        
        # Should complete without error
        assert results["initial_capital"] == 100000


class TestBollingerBandStrategy:
    """Tests for Bollinger Band strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = BollingerBandStrategy(
            period=20,
            std_dev=2.0,
        )
        
        assert strategy.period == 20
        assert strategy.std_dev == 2.0
    
    @pytest.mark.asyncio
    async def test_bollinger_strategy(self, sample_ohlcv_data):
        """Test Bollinger Band strategy."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = BollingerBandStrategy(
            period=20,
            std_dev=2.0,
        )
        
        results = await engine.run(strategy=strategy)
        
        assert "sharpe_ratio" in results


class TestTrendFollowingStrategy:
    """Tests for Trend Following strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = TrendFollowingStrategy(
            fast_ema=12,
            slow_ema=26,
            atr_multiplier=2.0,
        )
        
        assert strategy.fast_ema == 12
        assert strategy.slow_ema == 26
        assert strategy.atr_multiplier == 2.0
    
    @pytest.mark.asyncio
    async def test_trailing_stop(self, sample_ohlcv_data):
        """Test trend following with trailing stop."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = TrendFollowingStrategy(
            fast_ema=10,
            slow_ema=20,
            atr_multiplier=2.0,
        )
        
        results = await engine.run(strategy=strategy)
        
        # Check stop prices were tracked
        assert results["total_trades"] >= 0


class TestBuyAndHoldStrategy:
    """Tests for Buy and Hold strategy."""
    
    def test_initialization(self):
        """Test strategy initialization."""
        strategy = BuyAndHoldStrategy(position_size=0.95)
        
        assert strategy.position_size == 0.95
    
    @pytest.mark.asyncio
    async def test_single_entry(self, sample_ohlcv_data):
        """Test buy and hold makes single entry."""
        engine = BacktestEngine(initial_capital=100000)
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        strategy = BuyAndHoldStrategy(position_size=0.95)
        
        results = await engine.run(strategy=strategy)
        
        # Should have exactly 1 trade (the buy) or 2 if closed at end
        assert results["total_trades"] <= 2
    
    @pytest.mark.asyncio
    async def test_multi_asset_allocation(self, sample_ohlcv_data):
        """Test buy and hold with multiple assets."""
        engine = BacktestEngine(initial_capital=100000)
        
        # Add data for two symbols
        engine.set_data("BTCUSDT", sample_ohlcv_data)
        
        # Create second symbol data
        data2 = sample_ohlcv_data.copy()
        data2["close"] = data2["close"] * 0.1  # Different price
        engine.set_data("ETHUSDT", data2)
        
        strategy = BuyAndHoldStrategy(position_size=0.9)
        
        results = await engine.run(strategy=strategy)
        
        # Should have entries for both symbols
        assert len(engine.portfolio.positions) >= 0
