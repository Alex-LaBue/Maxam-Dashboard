"""
Core Backtesting Engine
Event-driven backtesting framework with support for multiple assets and strategies.
"""
import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import UUID

import numpy as np
import pandas as pd

from src.core.config import settings

logger = logging.getLogger(__name__)


# Data Classes

@dataclass
class OHLCV:
    """OHLCV bar data."""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    symbol: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "symbol": self.symbol,
        }


@dataclass
class Order:
    """Order representation."""
    id: str
    symbol: str
    side: str  # "buy" or "sell"
    order_type: str  # "market", "limit", "stop", "stop_limit"
    quantity: float
    price: Optional[float] = None  # For limit orders
    stop_price: Optional[float] = None  # For stop orders
    time_in_force: str = "GTC"
    created_at: datetime = field(default_factory=datetime.utcnow)
    filled_at: Optional[datetime] = None
    filled_price: Optional[float] = None
    filled_quantity: float = 0.0
    status: str = "pending"  # pending, filled, cancelled, rejected
    commission: float = 0.0
    slippage: float = 0.0
    metadata: Dict = field(default_factory=dict)


@dataclass
class Position:
    """Position tracking."""
    symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    current_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    
    @property
    def side(self) -> Optional[str]:
        if self.quantity > 0:
            return "long"
        elif self.quantity < 0:
            return "short"
        return None
    
    @property
    def market_value(self) -> float:
        return abs(self.quantity) * self.current_price
    
    def update_price(self, price: float):
        """Update current price and unrealized P&L."""
        self.current_price = price
        if self.quantity != 0:
            self.unrealized_pnl = (price - self.avg_entry_price) * self.quantity


@dataclass
class Portfolio:
    """Portfolio state."""
    cash: float
    positions: Dict[str, Position] = field(default_factory=dict)
    initial_capital: float = 0.0
    
    @property
    def equity(self) -> float:
        """Total portfolio value."""
        positions_value = sum(p.market_value for p in self.positions.values())
        return self.cash + positions_value
    
    @property
    def total_unrealized_pnl(self) -> float:
        return sum(p.unrealized_pnl for p in self.positions.values())
    
    @property
    def total_realized_pnl(self) -> float:
        return sum(p.realized_pnl for p in self.positions.values())
    
    def get_position(self, symbol: str) -> Position:
        if symbol not in self.positions:
            self.positions[symbol] = Position(symbol=symbol)
        return self.positions[symbol]


@dataclass
class Trade:
    """Completed trade record."""
    id: str
    symbol: str
    side: str
    entry_time: datetime
    entry_price: float
    quantity: float
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    pnl: float = 0.0
    pnl_pct: float = 0.0
    commission: float = 0.0
    slippage: float = 0.0
    exit_reason: str = ""
    metadata: Dict = field(default_factory=dict)
    
    @property
    def is_closed(self) -> bool:
        return self.exit_time is not None


@dataclass
class Signal:
    """Trading signal."""
    symbol: str
    action: str  # "buy", "sell", "close"
    strength: float = 1.0  # 0-1
    price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    position_size: Optional[float] = None  # Fraction of portfolio
    metadata: Dict = field(default_factory=dict)


class BacktestEngine:
    """
    Event-driven backtesting engine.
    
    Supports:
    - Multiple assets
    - Various order types
    - Commission and slippage modeling
    - Position sizing
    - Risk management
    """
    
    def __init__(
        self,
        initial_capital: float = 100000.0,
        commission_rate: float = 0.001,
        slippage_rate: float = 0.0005,
        risk_free_rate: float = 0.05,
    ):
        self.initial_capital = initial_capital
        self.commission_rate = commission_rate
        self.slippage_rate = slippage_rate
        self.risk_free_rate = risk_free_rate
        
        # State
        self.portfolio = Portfolio(cash=initial_capital, initial_capital=initial_capital)
        self.orders: List[Order] = []
        self.trades: List[Trade] = []
        self.open_trades: Dict[str, Trade] = {}  # symbol -> Trade
        self.equity_curve: List[Dict] = []
        
        # Current bar data
        self.current_bar: Dict[str, OHLCV] = {}
        self.current_time: Optional[datetime] = None
        self.bar_index: int = 0
        
        # Historical data
        self.data: Dict[str, pd.DataFrame] = {}
        
        # Metrics
        self.peak_equity: float = initial_capital
        self.max_drawdown: float = 0.0
        
        # Callbacks
        self._on_bar_callbacks: List[Callable] = []
        self._on_order_filled_callbacks: List[Callable] = []
        self._on_trade_closed_callbacks: List[Callable] = []
    
    def set_data(self, symbol: str, data: pd.DataFrame):
        """
        Set historical data for a symbol.
        
        DataFrame should have columns: timestamp, open, high, low, close, volume
        """
        required_cols = ["timestamp", "open", "high", "low", "close", "volume"]
        if not all(col in data.columns for col in required_cols):
            raise ValueError(f"Data must contain columns: {required_cols}")
        
        # Ensure timestamp is datetime
        if not pd.api.types.is_datetime64_any_dtype(data["timestamp"]):
            data["timestamp"] = pd.to_datetime(data["timestamp"])
        
        # Sort by timestamp
        data = data.sort_values("timestamp").reset_index(drop=True)
        self.data[symbol] = data
        logger.info(f"Loaded {len(data)} bars for {symbol}")
    
    def on_bar(self, callback: Callable):
        """Register callback for bar updates."""
        self._on_bar_callbacks.append(callback)
    
    def on_order_filled(self, callback: Callable):
        """Register callback for filled orders."""
        self._on_order_filled_callbacks.append(callback)
    
    def on_trade_closed(self, callback: Callable):
        """Register callback for closed trades."""
        self._on_trade_closed_callbacks.append(callback)
    
    def submit_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "market",
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        metadata: Optional[Dict] = None,
    ) -> Order:
        """Submit an order."""
        order = Order(
            id=f"order_{len(self.orders) + 1}",
            symbol=symbol,
            side=side.lower(),
            order_type=order_type.lower(),
            quantity=abs(quantity),
            price=price,
            stop_price=stop_price,
            created_at=self.current_time,
            metadata=metadata or {},
        )
        self.orders.append(order)
        logger.debug(f"Order submitted: {order.side} {order.quantity} {order.symbol}")
        return order
    
    def close_position(self, symbol: str, reason: str = "signal") -> Optional[Order]:
        """Close position for symbol."""
        position = self.portfolio.get_position(symbol)
        if position.quantity == 0:
            return None
        
        side = "sell" if position.quantity > 0 else "buy"
        return self.submit_order(
            symbol=symbol,
            side=side,
            quantity=abs(position.quantity),
            order_type="market",
            metadata={"close_reason": reason},
        )
    
    def _process_orders(self):
        """Process pending orders against current bar."""
        for order in self.orders:
            if order.status != "pending":
                continue
            
            bar = self.current_bar.get(order.symbol)
            if not bar:
                continue
            
            filled = False
            fill_price = None
            
            if order.order_type == "market":
                filled = True
                fill_price = bar.open  # Fill at bar open
            
            elif order.order_type == "limit":
                if order.side == "buy" and bar.low <= order.price:
                    filled = True
                    fill_price = min(order.price, bar.open)
                elif order.side == "sell" and bar.high >= order.price:
                    filled = True
                    fill_price = max(order.price, bar.open)
            
            elif order.order_type == "stop":
                if order.side == "buy" and bar.high >= order.stop_price:
                    filled = True
                    fill_price = max(order.stop_price, bar.open)
                elif order.side == "sell" and bar.low <= order.stop_price:
                    filled = True
                    fill_price = min(order.stop_price, bar.open)
            
            if filled:
                self._fill_order(order, fill_price)
    
    def _fill_order(self, order: Order, fill_price: float):
        """Execute order fill."""
        # Apply slippage
        slippage = fill_price * self.slippage_rate
        if order.side == "buy":
            fill_price += slippage
        else:
            fill_price -= slippage
        
        # Calculate commission
        order_value = order.quantity * fill_price
        commission = order_value * self.commission_rate
        
        # Update order
        order.status = "filled"
        order.filled_at = self.current_time
        order.filled_price = fill_price
        order.filled_quantity = order.quantity
        order.commission = commission
        order.slippage = slippage * order.quantity
        
        # Update position
        position = self.portfolio.get_position(order.symbol)
        
        if order.side == "buy":
            # Buying
            total_cost = order_value + commission
            if total_cost > self.portfolio.cash:
                order.status = "rejected"
                order.metadata["reject_reason"] = "insufficient_funds"
                return
            
            self.portfolio.cash -= total_cost
            
            # Update position
            if position.quantity >= 0:
                # Adding to long or opening new long
                total_value = (position.quantity * position.avg_entry_price) + (order.quantity * fill_price)
                position.quantity += order.quantity
                position.avg_entry_price = total_value / position.quantity if position.quantity else 0
            else:
                # Closing short
                closed_qty = min(order.quantity, abs(position.quantity))
                pnl = (position.avg_entry_price - fill_price) * closed_qty
                position.realized_pnl += pnl
                position.quantity += order.quantity
                
                # Handle trade closure
                self._close_trade(order.symbol, fill_price, closed_qty, "signal")
                
                if position.quantity > 0:
                    position.avg_entry_price = fill_price
        
        else:
            # Selling
            self.portfolio.cash += order_value - commission
            
            if position.quantity <= 0:
                # Adding to short or opening new short
                total_value = (abs(position.quantity) * position.avg_entry_price) + (order.quantity * fill_price)
                position.quantity -= order.quantity
                position.avg_entry_price = total_value / abs(position.quantity) if position.quantity else 0
            else:
                # Closing long
                closed_qty = min(order.quantity, position.quantity)
                pnl = (fill_price - position.avg_entry_price) * closed_qty
                position.realized_pnl += pnl
                position.quantity -= order.quantity
                
                # Handle trade closure
                self._close_trade(order.symbol, fill_price, closed_qty, "signal")
                
                if position.quantity < 0:
                    position.avg_entry_price = fill_price
        
        # Open new trade if entering position
        if order.symbol not in self.open_trades or self.open_trades[order.symbol].is_closed:
            if position.quantity != 0:
                self._open_trade(order)
        
        # Callbacks
        for callback in self._on_order_filled_callbacks:
            callback(order)
        
        logger.debug(f"Order filled: {order.side} {order.quantity} {order.symbol} @ {fill_price}")
    
    def _open_trade(self, order: Order):
        """Open a new trade."""
        trade = Trade(
            id=f"trade_{len(self.trades) + 1}",
            symbol=order.symbol,
            side="long" if order.side == "buy" else "short",
            entry_time=order.filled_at,
            entry_price=order.filled_price,
            quantity=order.filled_quantity,
            commission=order.commission,
            slippage=order.slippage,
            metadata=order.metadata.copy(),
        )
        self.open_trades[order.symbol] = trade
        self.trades.append(trade)
    
    def _close_trade(self, symbol: str, exit_price: float, quantity: float, reason: str):
        """Close an open trade."""
        if symbol not in self.open_trades:
            return
        
        trade = self.open_trades[symbol]
        if trade.is_closed:
            return
        
        trade.exit_time = self.current_time
        trade.exit_price = exit_price
        trade.exit_reason = reason
        
        # Calculate P&L
        if trade.side == "long":
            trade.pnl = (exit_price - trade.entry_price) * trade.quantity
        else:
            trade.pnl = (trade.entry_price - exit_price) * trade.quantity
        
        trade.pnl -= trade.commission  # Subtract entry commission
        trade.pnl -= exit_price * trade.quantity * self.commission_rate  # Exit commission
        
        if trade.entry_price > 0:
            trade.pnl_pct = trade.pnl / (trade.entry_price * trade.quantity)
        
        # Callbacks
        for callback in self._on_trade_closed_callbacks:
            callback(trade)
        
        logger.debug(f"Trade closed: {trade.symbol} P&L: {trade.pnl:.2f}")
    
    def _update_equity(self):
        """Update equity curve."""
        equity = self.portfolio.equity
        
        # Update peak and drawdown
        if equity > self.peak_equity:
            self.peak_equity = equity
        
        drawdown = (self.peak_equity - equity) / self.peak_equity if self.peak_equity > 0 else 0
        if drawdown > self.max_drawdown:
            self.max_drawdown = drawdown
        
        # Record equity point
        prev_equity = self.equity_curve[-1]["equity"] if self.equity_curve else self.initial_capital
        returns = (equity - prev_equity) / prev_equity if prev_equity > 0 else 0
        cum_returns = (equity - self.initial_capital) / self.initial_capital
        
        self.equity_curve.append({
            "timestamp": self.current_time,
            "bar_index": self.bar_index,
            "equity": equity,
            "cash": self.portfolio.cash,
            "positions_value": equity - self.portfolio.cash,
            "returns": returns,
            "cumulative_returns": cum_returns,
            "peak_equity": self.peak_equity,
            "drawdown": drawdown,
            "drawdown_pct": drawdown * 100,
        })
    
    async def run(
        self,
        strategy: "BaseStrategy",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        progress_callback: Optional[Callable] = None,
    ) -> Dict:
        """
        Run backtest with given strategy.
        
        Args:
            strategy: Strategy instance
            start_date: Start of backtest period
            end_date: End of backtest period
            progress_callback: Optional callback for progress updates
        
        Returns:
            Backtest results dictionary
        """
        if not self.data:
            raise ValueError("No data loaded. Use set_data() first.")
        
        # Get common time range
        all_timestamps = set()
        for symbol, df in self.data.items():
            if start_date:
                df = df[df["timestamp"] >= start_date]
            if end_date:
                df = df[df["timestamp"] <= end_date]
            all_timestamps.update(df["timestamp"].tolist())
        
        sorted_timestamps = sorted(all_timestamps)
        total_bars = len(sorted_timestamps)
        
        if total_bars == 0:
            raise ValueError("No data in specified date range")
        
        logger.info(f"Starting backtest: {total_bars} bars from {sorted_timestamps[0]} to {sorted_timestamps[-1]}")
        
        # Initialize strategy
        strategy.initialize(self)
        
        # Main loop
        for i, timestamp in enumerate(sorted_timestamps):
            self.current_time = timestamp
            self.bar_index = i
            
            # Get current bars for all symbols
            self.current_bar = {}
            for symbol, df in self.data.items():
                bar_data = df[df["timestamp"] == timestamp]
                if not bar_data.empty:
                    row = bar_data.iloc[0]
                    self.current_bar[symbol] = OHLCV(
                        timestamp=timestamp,
                        open=row["open"],
                        high=row["high"],
                        low=row["low"],
                        close=row["close"],
                        volume=row["volume"],
                        symbol=symbol,
                    )
            
            # Update position prices
            for symbol, bar in self.current_bar.items():
                if symbol in self.portfolio.positions:
                    self.portfolio.positions[symbol].update_price(bar.close)
            
            # Process pending orders
            self._process_orders()
            
            # Call strategy
            signals = strategy.on_bar(self.current_bar, self.portfolio)
            
            # Process signals
            for signal in signals:
                self._process_signal(signal)
            
            # Update equity curve
            self._update_equity()
            
            # Progress callback
            if progress_callback and i % 100 == 0:
                progress = (i + 1) / total_bars
                await progress_callback(progress, f"Processing bar {i + 1}/{total_bars}")
            
            # Yield control periodically for async
            if i % 1000 == 0:
                await asyncio.sleep(0)
        
        # Close any remaining positions
        for symbol in list(self.portfolio.positions.keys()):
            if self.portfolio.positions[symbol].quantity != 0:
                self.close_position(symbol, reason="end_of_backtest")
                self._process_orders()
        
        # Final equity update
        self._update_equity()
        
        logger.info(f"Backtest complete: {len(self.trades)} trades")
        
        return self._calculate_results()
    
    def _process_signal(self, signal: Signal):
        """Convert signal to order."""
        if signal.action == "close":
            self.close_position(signal.symbol, reason="signal")
            return
        
        # Calculate position size
        if signal.position_size:
            target_value = self.portfolio.equity * signal.position_size
        else:
            target_value = self.portfolio.equity * 0.1  # Default 10%
        
        bar = self.current_bar.get(signal.symbol)
        if not bar:
            return
        
        price = signal.price or bar.close
        quantity = target_value / price
        
        # Get current position
        position = self.portfolio.get_position(signal.symbol)
        
        if signal.action == "buy":
            if position.quantity < 0:
                # Close short first
                self.close_position(signal.symbol, reason="reversal")
            self.submit_order(
                symbol=signal.symbol,
                side="buy",
                quantity=quantity,
                metadata={"signal_strength": signal.strength},
            )
        
        elif signal.action == "sell":
            if position.quantity > 0:
                # Close long first
                self.close_position(signal.symbol, reason="reversal")
            self.submit_order(
                symbol=signal.symbol,
                side="sell",
                quantity=quantity,
                metadata={"signal_strength": signal.strength},
            )
    
    def _calculate_results(self) -> Dict:
        """Calculate backtest metrics."""
        from src.services.metrics_calculator import MetricsCalculator
        
        calculator = MetricsCalculator(
            equity_curve=self.equity_curve,
            trades=self.trades,
            initial_capital=self.initial_capital,
            risk_free_rate=self.risk_free_rate,
        )
        
        return calculator.calculate_all()


class BaseStrategy(ABC):
    """Base class for trading strategies."""
    
    def __init__(self, **params):
        self.params = params
        self.engine: Optional[BacktestEngine] = None
    
    def initialize(self, engine: BacktestEngine):
        """Initialize strategy with engine reference."""
        self.engine = engine
    
    @abstractmethod
    def on_bar(self, bars: Dict[str, OHLCV], portfolio: Portfolio) -> List[Signal]:
        """
        Called on each bar.
        
        Args:
            bars: Current OHLCV data for each symbol
            portfolio: Current portfolio state
        
        Returns:
            List of trading signals
        """
        pass
    
    def get_indicator(self, symbol: str, indicator: str, period: int) -> Optional[float]:
        """Helper to get technical indicators."""
        if not self.engine or symbol not in self.engine.data:
            return None
        
        df = self.engine.data[symbol]
        idx = self.engine.bar_index
        
        if idx < period:
            return None
        
        closes = df["close"].iloc[max(0, idx - period + 1):idx + 1].values
        
        if indicator == "sma":
            return float(np.mean(closes))
        elif indicator == "ema":
            return float(pd.Series(closes).ewm(span=period).mean().iloc[-1])
        elif indicator == "std":
            return float(np.std(closes))
        elif indicator == "rsi":
            return self._calculate_rsi(closes)
        
        return None
    
    def _calculate_rsi(self, prices: np.ndarray, period: int = 14) -> float:
        """Calculate RSI."""
        if len(prices) < period + 1:
            return 50.0
        
        deltas = np.diff(prices)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        return 100 - (100 / (1 + rs))
