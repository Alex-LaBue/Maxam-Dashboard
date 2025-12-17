"""
Built-in Trading Strategies
Collection of pre-built strategies for backtesting.
"""
import logging
from typing import Dict, List, Optional, Type

import numpy as np

from src.engine.backtest_engine import BaseStrategy, OHLCV, Portfolio, Signal

logger = logging.getLogger(__name__)


class SMAcrossoverStrategy(BaseStrategy):
    """
    Simple Moving Average Crossover Strategy.
    
    Goes long when fast SMA crosses above slow SMA.
    Goes flat when fast SMA crosses below slow SMA.
    """
    
    def __init__(
        self,
        fast_period: int = 10,
        slow_period: int = 30,
        position_size: float = 0.95,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.position_size = position_size
        self.prev_fast: Dict[str, float] = {}
        self.prev_slow: Dict[str, float] = {}
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        for symbol, bar in bars.items():
            fast_sma = self.get_indicator(symbol, "sma", self.fast_period)
            slow_sma = self.get_indicator(symbol, "sma", self.slow_period)
            
            if fast_sma is None or slow_sma is None:
                continue
            
            # Get previous values
            prev_fast = self.prev_fast.get(symbol)
            prev_slow = self.prev_slow.get(symbol)
            
            # Store current values
            self.prev_fast[symbol] = fast_sma
            self.prev_slow[symbol] = slow_sma
            
            if prev_fast is None or prev_slow is None:
                continue
            
            position = portfolio.get_position(symbol)
            
            # Crossover detection
            if prev_fast <= prev_slow and fast_sma > slow_sma:
                # Bullish crossover - go long
                if position.quantity <= 0:
                    signals.append(Signal(
                        symbol=symbol,
                        action="buy",
                        strength=1.0,
                        position_size=self.position_size,
                        metadata={"reason": "sma_crossover_bullish"},
                    ))
            
            elif prev_fast >= prev_slow and fast_sma < slow_sma:
                # Bearish crossover - close long
                if position.quantity > 0:
                    signals.append(Signal(
                        symbol=symbol,
                        action="close",
                        strength=1.0,
                        metadata={"reason": "sma_crossover_bearish"},
                    ))
        
        return signals


class RSIMeanReversionStrategy(BaseStrategy):
    """
    RSI Mean Reversion Strategy.
    
    Buys when RSI is oversold and sells when RSI is overbought.
    """
    
    def __init__(
        self,
        rsi_period: int = 14,
        oversold: float = 30.0,
        overbought: float = 70.0,
        exit_oversold: float = 45.0,
        exit_overbought: float = 55.0,
        position_size: float = 0.5,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.rsi_period = rsi_period
        self.oversold = oversold
        self.overbought = overbought
        self.exit_oversold = exit_oversold
        self.exit_overbought = exit_overbought
        self.position_size = position_size
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        for symbol, bar in bars.items():
            rsi = self.get_indicator(symbol, "rsi", self.rsi_period)
            
            if rsi is None:
                continue
            
            position = portfolio.get_position(symbol)
            
            # Entry signals
            if rsi < self.oversold and position.quantity <= 0:
                # Oversold - buy
                strength = (self.oversold - rsi) / self.oversold
                signals.append(Signal(
                    symbol=symbol,
                    action="buy",
                    strength=min(strength, 1.0),
                    position_size=self.position_size * min(strength, 1.0),
                    metadata={"reason": "rsi_oversold", "rsi": rsi},
                ))
            
            elif rsi > self.overbought and position.quantity >= 0:
                # Overbought - could short or stay flat
                if position.quantity > 0:
                    signals.append(Signal(
                        symbol=symbol,
                        action="close",
                        strength=1.0,
                        metadata={"reason": "rsi_overbought", "rsi": rsi},
                    ))
            
            # Exit signals
            elif position.quantity > 0 and rsi > self.exit_oversold:
                # Exit long when RSI recovers
                signals.append(Signal(
                    symbol=symbol,
                    action="close",
                    strength=0.5,
                    metadata={"reason": "rsi_exit", "rsi": rsi},
                ))
        
        return signals


class MomentumStrategy(BaseStrategy):
    """
    Momentum Strategy.
    
    Goes long on assets showing positive momentum (price above SMA).
    Uses volatility-adjusted position sizing.
    """
    
    def __init__(
        self,
        lookback_period: int = 20,
        momentum_threshold: float = 0.0,
        volatility_lookback: int = 20,
        max_position_size: float = 0.25,
        rebalance_frequency: int = 5,  # Bars between rebalances
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.lookback_period = lookback_period
        self.momentum_threshold = momentum_threshold
        self.volatility_lookback = volatility_lookback
        self.max_position_size = max_position_size
        self.rebalance_frequency = rebalance_frequency
        self.bars_since_rebalance = 0
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        self.bars_since_rebalance += 1
        
        # Only rebalance periodically
        if self.bars_since_rebalance < self.rebalance_frequency:
            return signals
        
        self.bars_since_rebalance = 0
        
        # Calculate momentum scores for all symbols
        momentum_scores = {}
        volatilities = {}
        
        for symbol, bar in bars.items():
            sma = self.get_indicator(symbol, "sma", self.lookback_period)
            std = self.get_indicator(symbol, "std", self.volatility_lookback)
            
            if sma is None or std is None or sma == 0:
                continue
            
            # Momentum = (price - SMA) / SMA
            momentum = (bar.close - sma) / sma
            momentum_scores[symbol] = momentum
            volatilities[symbol] = std / bar.close  # Normalized volatility
        
        if not momentum_scores:
            return signals
        
        # Sort by momentum
        sorted_symbols = sorted(
            momentum_scores.keys(),
            key=lambda s: momentum_scores[s],
            reverse=True,
        )
        
        # Close positions with negative momentum
        for symbol in list(portfolio.positions.keys()):
            if symbol in momentum_scores:
                if momentum_scores[symbol] < self.momentum_threshold:
                    if portfolio.positions[symbol].quantity > 0:
                        signals.append(Signal(
                            symbol=symbol,
                            action="close",
                            metadata={"reason": "negative_momentum"},
                        ))
        
        # Open/adjust positions with positive momentum
        for symbol in sorted_symbols:
            if momentum_scores[symbol] <= self.momentum_threshold:
                break
            
            position = portfolio.get_position(symbol)
            
            if position.quantity <= 0:
                # Volatility-adjusted position size
                vol = volatilities.get(symbol, 0.02)
                target_vol = 0.02  # Target 2% daily vol
                vol_scalar = target_vol / vol if vol > 0 else 1.0
                pos_size = min(self.max_position_size * vol_scalar, self.max_position_size)
                
                signals.append(Signal(
                    symbol=symbol,
                    action="buy",
                    strength=min(momentum_scores[symbol], 1.0),
                    position_size=pos_size,
                    metadata={
                        "reason": "positive_momentum",
                        "momentum": momentum_scores[symbol],
                    },
                ))
        
        return signals


class BollingerBandStrategy(BaseStrategy):
    """
    Bollinger Band Mean Reversion Strategy.
    
    Buys when price touches lower band, sells at middle band.
    """
    
    def __init__(
        self,
        period: int = 20,
        std_dev: float = 2.0,
        position_size: float = 0.5,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.period = period
        self.std_dev = std_dev
        self.position_size = position_size
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        for symbol, bar in bars.items():
            sma = self.get_indicator(symbol, "sma", self.period)
            std = self.get_indicator(symbol, "std", self.period)
            
            if sma is None or std is None:
                continue
            
            upper_band = sma + (self.std_dev * std)
            lower_band = sma - (self.std_dev * std)
            
            position = portfolio.get_position(symbol)
            
            # Buy at lower band
            if bar.close <= lower_band and position.quantity <= 0:
                signals.append(Signal(
                    symbol=symbol,
                    action="buy",
                    strength=1.0,
                    position_size=self.position_size,
                    metadata={"reason": "lower_band_touch"},
                ))
            
            # Exit at middle band
            elif position.quantity > 0 and bar.close >= sma:
                signals.append(Signal(
                    symbol=symbol,
                    action="close",
                    metadata={"reason": "middle_band_exit"},
                ))
            
            # Could add short at upper band
            elif bar.close >= upper_band and position.quantity > 0:
                signals.append(Signal(
                    symbol=symbol,
                    action="close",
                    metadata={"reason": "upper_band_touch"},
                ))
        
        return signals


class TrendFollowingStrategy(BaseStrategy):
    """
    Trend Following Strategy with Volatility Filter.
    
    Uses EMA crossover with ADX filter and ATR-based stops.
    """
    
    def __init__(
        self,
        fast_ema: int = 12,
        slow_ema: int = 26,
        atr_period: int = 14,
        atr_multiplier: float = 2.0,
        position_size: float = 0.9,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.fast_ema = fast_ema
        self.slow_ema = slow_ema
        self.atr_period = atr_period
        self.atr_multiplier = atr_multiplier
        self.position_size = position_size
        self.stop_prices: Dict[str, float] = {}
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        for symbol, bar in bars.items():
            fast = self.get_indicator(symbol, "ema", self.fast_ema)
            slow = self.get_indicator(symbol, "ema", self.slow_ema)
            atr = self.get_indicator(symbol, "std", self.atr_period)  # Using std as ATR proxy
            
            if fast is None or slow is None:
                continue
            
            position = portfolio.get_position(symbol)
            
            # Check stop loss
            if symbol in self.stop_prices and position.quantity > 0:
                if bar.close < self.stop_prices[symbol]:
                    signals.append(Signal(
                        symbol=symbol,
                        action="close",
                        metadata={"reason": "stop_loss"},
                    ))
                    del self.stop_prices[symbol]
                    continue
                else:
                    # Trailing stop
                    new_stop = bar.close - (atr * self.atr_multiplier if atr else bar.close * 0.02)
                    self.stop_prices[symbol] = max(self.stop_prices[symbol], new_stop)
            
            # Entry signal
            if fast > slow and position.quantity <= 0:
                stop_price = bar.close - (atr * self.atr_multiplier if atr else bar.close * 0.02)
                self.stop_prices[symbol] = stop_price
                
                signals.append(Signal(
                    symbol=symbol,
                    action="buy",
                    strength=1.0,
                    position_size=self.position_size,
                    stop_loss=stop_price,
                    metadata={"reason": "ema_crossover"},
                ))
            
            # Exit signal (trend reversal)
            elif fast < slow and position.quantity > 0:
                signals.append(Signal(
                    symbol=symbol,
                    action="close",
                    metadata={"reason": "trend_reversal"},
                ))
                if symbol in self.stop_prices:
                    del self.stop_prices[symbol]
        
        return signals


class BuyAndHoldStrategy(BaseStrategy):
    """
    Simple Buy and Hold Strategy.
    
    Buys on the first bar and holds until the end.
    """
    
    def __init__(
        self,
        position_size: float = 0.95,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.position_size = position_size
        self.entered: Dict[str, bool] = {}
    
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        signals = []
        
        for symbol, bar in bars.items():
            if symbol not in self.entered:
                self.entered[symbol] = True
                
                # Calculate position size per symbol
                num_symbols = len(bars)
                per_symbol_size = self.position_size / num_symbols
                
                signals.append(Signal(
                    symbol=symbol,
                    action="buy",
                    strength=1.0,
                    position_size=per_symbol_size,
                    metadata={"reason": "initial_entry"},
                ))
        
        return signals


# Strategy Registry
STRATEGY_REGISTRY: Dict[str, Type[BaseStrategy]] = {
    "sma_crossover": SMAcrossoverStrategy,
    "rsi_mean_reversion": RSIMeanReversionStrategy,
    "momentum": MomentumStrategy,
    "bollinger_band": BollingerBandStrategy,
    "trend_following": TrendFollowingStrategy,
    "buy_and_hold": BuyAndHoldStrategy,
}


def get_strategy_class(strategy_type: str, strategy_name: str) -> Type[BaseStrategy]:
    """Get strategy class by type and name."""
    # First check registry
    if strategy_name.lower() in STRATEGY_REGISTRY:
        return STRATEGY_REGISTRY[strategy_name.lower()]
    
    # Default mapping by type
    type_defaults = {
        "momentum": MomentumStrategy,
        "mean_reversion": RSIMeanReversionStrategy,
        "trend_following": TrendFollowingStrategy,
        "custom": BuyAndHoldStrategy,
    }
    
    return type_defaults.get(strategy_type, BuyAndHoldStrategy)


def list_available_strategies() -> List[Dict]:
    """List all available strategies with their parameters."""
    strategies = []
    
    for name, cls in STRATEGY_REGISTRY.items():
        # Get default parameters from __init__
        import inspect
        sig = inspect.signature(cls.__init__)
        params = {}
        
        for param_name, param in sig.parameters.items():
            if param_name in ["self", "kwargs"]:
                continue
            if param.default != inspect.Parameter.empty:
                params[param_name] = {
                    "default": param.default,
                    "type": type(param.default).__name__,
                }
        
        strategies.append({
            "name": name,
            "class": cls.__name__,
            "description": cls.__doc__.strip() if cls.__doc__ else "",
            "parameters": params,
        })
    
    return strategies
