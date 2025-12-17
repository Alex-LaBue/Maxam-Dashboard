"""
Performance metrics calculation service.
"""
import logging
import math
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np
from scipy import stats

from src.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class PerformanceMetrics:
    """Complete performance metrics."""
    # Returns
    total_return: float = 0.0
    total_return_pct: float = 0.0
    cagr: float = 0.0
    annualized_return: float = 0.0
    annualized_volatility: float = 0.0
    
    # Risk-Adjusted
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0
    omega_ratio: float = 0.0
    information_ratio: float = 0.0
    
    # Drawdown
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    max_drawdown_duration_days: int = 0
    current_drawdown: float = 0.0
    avg_drawdown: float = 0.0
    
    # Value at Risk
    var_95: float = 0.0
    var_99: float = 0.0
    cvar_95: float = 0.0
    
    # Trade Statistics
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    avg_trade_return: float = 0.0
    avg_winning_trade: float = 0.0
    avg_losing_trade: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    
    # Time Analysis
    avg_hold_time_hours: float = 0.0
    avg_time_to_profit_hours: float = 0.0
    best_hour: int = 0
    best_day_of_week: int = 0
    best_month: int = 0
    
    # Exposure
    avg_exposure: float = 0.0
    max_exposure: float = 0.0
    time_in_market_pct: float = 0.0
    
    # Costs
    total_fees: float = 0.0
    total_slippage: float = 0.0
    fees_pct_of_pnl: float = 0.0
    
    # Benchmark Comparison
    alpha: float = 0.0
    beta: float = 0.0
    correlation: float = 0.0
    tracking_error: float = 0.0
    
    # Additional
    skewness: float = 0.0
    kurtosis: float = 0.0
    recovery_factor: float = 0.0


@dataclass
class EquityPoint:
    """Single equity curve point."""
    timestamp: datetime
    equity: float
    cash: float
    positions_value: float
    returns: float = 0.0
    cumulative_returns: float = 0.0
    drawdown: float = 0.0


@dataclass
class Trade:
    """Trade for analysis."""
    trade_id: str
    symbol: str
    side: str
    entry_time: datetime
    exit_time: Optional[datetime]
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    pnl: float = 0.0
    pnl_pct: float = 0.0
    fees: float = 0.0
    signal_source: Optional[str] = None


class PerformanceCalculator:
    """Calculate comprehensive performance metrics."""
    
    def __init__(
        self,
        risk_free_rate: float = None,
        trading_days_per_year: int = None,
    ):
        self.risk_free_rate = risk_free_rate or settings.risk_free_rate
        self.trading_days = trading_days_per_year or settings.trading_days_per_year
    
    def calculate_all(
        self,
        equity_curve: List[EquityPoint],
        trades: List[Trade],
        initial_capital: float,
        benchmark_returns: Optional[List[float]] = None,
    ) -> PerformanceMetrics:
        """Calculate all performance metrics."""
        metrics = PerformanceMetrics()
        
        if not equity_curve:
            return metrics
        
        # Extract returns
        equities = [p.equity for p in equity_curve]
        returns = self._calculate_returns(equities)
        
        # Calculate return metrics
        metrics.total_return = equities[-1] - initial_capital
        metrics.total_return_pct = (equities[-1] / initial_capital - 1) * 100 if initial_capital > 0 else 0
        
        if len(equity_curve) > 1:
            days = (equity_curve[-1].timestamp - equity_curve[0].timestamp).days
            years = max(days / 365, 0.01)
            metrics.cagr = self._calculate_cagr(initial_capital, equities[-1], years)
            metrics.annualized_return = np.mean(returns) * self.trading_days * 100 if returns else 0
            metrics.annualized_volatility = np.std(returns) * np.sqrt(self.trading_days) * 100 if returns else 0
        
        # Risk-adjusted metrics
        if returns:
            metrics.sharpe_ratio = self._calculate_sharpe(returns)
            metrics.sortino_ratio = self._calculate_sortino(returns)
            metrics.omega_ratio = self._calculate_omega(returns)
            
            # Statistical measures
            if len(returns) > 2:
                metrics.skewness = float(stats.skew(returns))
                metrics.kurtosis = float(stats.kurtosis(returns))
        
        # Drawdown analysis
        drawdown_metrics = self._calculate_drawdown_metrics(equities)
        metrics.max_drawdown = drawdown_metrics["max_drawdown"]
        metrics.max_drawdown_pct = drawdown_metrics["max_drawdown_pct"]
        metrics.max_drawdown_duration_days = drawdown_metrics["max_duration_days"]
        metrics.current_drawdown = drawdown_metrics["current_drawdown"]
        metrics.avg_drawdown = drawdown_metrics["avg_drawdown"]
        
        # Calmar ratio
        if metrics.max_drawdown_pct > 0:
            metrics.calmar_ratio = metrics.cagr / abs(metrics.max_drawdown_pct)
        
        # Recovery factor
        if metrics.max_drawdown > 0:
            metrics.recovery_factor = metrics.total_return / metrics.max_drawdown
        
        # VaR calculations
        if returns:
            metrics.var_95 = self._calculate_var(returns, 0.05)
            metrics.var_99 = self._calculate_var(returns, 0.01)
            metrics.cvar_95 = self._calculate_cvar(returns, 0.05)
        
        # Trade analysis
        if trades:
            trade_metrics = self._calculate_trade_metrics(trades)
            metrics.total_trades = trade_metrics["total_trades"]
            metrics.winning_trades = trade_metrics["winning_trades"]
            metrics.losing_trades = trade_metrics["losing_trades"]
            metrics.win_rate = trade_metrics["win_rate"]
            metrics.profit_factor = trade_metrics["profit_factor"]
            metrics.avg_trade_return = trade_metrics["avg_trade_return"]
            metrics.avg_winning_trade = trade_metrics["avg_winning_trade"]
            metrics.avg_losing_trade = trade_metrics["avg_losing_trade"]
            metrics.largest_win = trade_metrics["largest_win"]
            metrics.largest_loss = trade_metrics["largest_loss"]
            metrics.max_consecutive_wins = trade_metrics["max_consecutive_wins"]
            metrics.max_consecutive_losses = trade_metrics["max_consecutive_losses"]
            
            # Time analysis
            time_metrics = self._calculate_time_analysis(trades)
            metrics.avg_hold_time_hours = time_metrics["avg_hold_time_hours"]
            metrics.best_hour = time_metrics["best_hour"]
            metrics.best_day_of_week = time_metrics["best_day_of_week"]
            metrics.best_month = time_metrics["best_month"]
            
            # Costs
            metrics.total_fees = sum(t.fees for t in trades)
            if metrics.total_return > 0:
                metrics.fees_pct_of_pnl = (metrics.total_fees / metrics.total_return) * 100
        
        # Benchmark comparison
        if benchmark_returns and len(benchmark_returns) == len(returns):
            benchmark_metrics = self._calculate_benchmark_metrics(returns, benchmark_returns)
            metrics.alpha = benchmark_metrics["alpha"]
            metrics.beta = benchmark_metrics["beta"]
            metrics.correlation = benchmark_metrics["correlation"]
            metrics.tracking_error = benchmark_metrics["tracking_error"]
            metrics.information_ratio = benchmark_metrics["information_ratio"]
        
        return metrics
    
    def _calculate_returns(self, equities: List[float]) -> List[float]:
        """Calculate period returns from equity curve."""
        if len(equities) < 2:
            return []
        returns = []
        for i in range(1, len(equities)):
            if equities[i-1] > 0:
                ret = (equities[i] / equities[i-1]) - 1
                returns.append(ret)
        return returns
    
    def _calculate_cagr(
        self,
        initial: float,
        final: float,
        years: float,
    ) -> float:
        """Calculate Compound Annual Growth Rate."""
        if initial <= 0 or years <= 0:
            return 0.0
        return ((final / initial) ** (1 / years) - 1) * 100
    
    def _calculate_sharpe(self, returns: List[float]) -> float:
        """Calculate Sharpe Ratio."""
        if not returns or len(returns) < 2:
            return 0.0
        
        excess_returns = [r - (self.risk_free_rate / self.trading_days) for r in returns]
        mean_excess = np.mean(excess_returns)
        std_returns = np.std(returns, ddof=1)
        
        if std_returns == 0:
            return 0.0
        
        return (mean_excess / std_returns) * np.sqrt(self.trading_days)
    
    def _calculate_sortino(self, returns: List[float]) -> float:
        """Calculate Sortino Ratio (downside deviation)."""
        if not returns or len(returns) < 2:
            return 0.0
        
        target = self.risk_free_rate / self.trading_days
        excess_returns = [r - target for r in returns]
        downside_returns = [min(r, 0) for r in excess_returns]
        
        downside_std = np.std(downside_returns, ddof=1)
        if downside_std == 0:
            return 0.0
        
        return (np.mean(excess_returns) / downside_std) * np.sqrt(self.trading_days)
    
    def _calculate_omega(self, returns: List[float], threshold: float = 0.0) -> float:
        """Calculate Omega Ratio."""
        if not returns:
            return 0.0
        
        gains = sum(max(r - threshold, 0) for r in returns)
        losses = sum(max(threshold - r, 0) for r in returns)
        
        if losses == 0:
            return float('inf') if gains > 0 else 0.0
        
        return gains / losses
    
    def _calculate_drawdown_metrics(self, equities: List[float]) -> Dict[str, Any]:
        """Calculate drawdown-related metrics."""
        if not equities:
            return {
                "max_drawdown": 0,
                "max_drawdown_pct": 0,
                "max_duration_days": 0,
                "current_drawdown": 0,
                "avg_drawdown": 0,
            }
        
        peak = equities[0]
        max_drawdown = 0
        max_drawdown_pct = 0
        drawdowns = []
        
        # Track drawdown duration
        in_drawdown = False
        drawdown_start = 0
        max_duration = 0
        current_duration = 0
        
        for i, equity in enumerate(equities):
            if equity > peak:
                peak = equity
                if in_drawdown:
                    max_duration = max(max_duration, current_duration)
                    current_duration = 0
                    in_drawdown = False
            else:
                drawdown = peak - equity
                drawdown_pct = (drawdown / peak) * 100 if peak > 0 else 0
                drawdowns.append(drawdown_pct)
                
                if drawdown > max_drawdown:
                    max_drawdown = drawdown
                    max_drawdown_pct = drawdown_pct
                
                if not in_drawdown:
                    in_drawdown = True
                    drawdown_start = i
                current_duration = i - drawdown_start
        
        # Current drawdown
        current_drawdown = 0
        if equities:
            current_peak = max(equities)
            current_drawdown = ((current_peak - equities[-1]) / current_peak) * 100 if current_peak > 0 else 0
        
        return {
            "max_drawdown": max_drawdown,
            "max_drawdown_pct": max_drawdown_pct,
            "max_duration_days": max_duration,
            "current_drawdown": current_drawdown,
            "avg_drawdown": np.mean(drawdowns) if drawdowns else 0,
        }
    
    def _calculate_var(self, returns: List[float], confidence: float) -> float:
        """Calculate Value at Risk."""
        if not returns:
            return 0.0
        return abs(np.percentile(returns, confidence * 100)) * 100
    
    def _calculate_cvar(self, returns: List[float], confidence: float) -> float:
        """Calculate Conditional Value at Risk (Expected Shortfall)."""
        if not returns:
            return 0.0
        var = np.percentile(returns, confidence * 100)
        tail_returns = [r for r in returns if r <= var]
        if not tail_returns:
            return abs(var) * 100
        return abs(np.mean(tail_returns)) * 100
    
    def _calculate_trade_metrics(self, trades: List[Trade]) -> Dict[str, Any]:
        """Calculate trade statistics."""
        if not trades:
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0,
                "profit_factor": 0,
                "avg_trade_return": 0,
                "avg_winning_trade": 0,
                "avg_losing_trade": 0,
                "largest_win": 0,
                "largest_loss": 0,
                "max_consecutive_wins": 0,
                "max_consecutive_losses": 0,
            }
        
        # Filter completed trades
        completed = [t for t in trades if t.exit_time is not None]
        if not completed:
            return {
                "total_trades": len(trades),
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0,
                "profit_factor": 0,
                "avg_trade_return": 0,
                "avg_winning_trade": 0,
                "avg_losing_trade": 0,
                "largest_win": 0,
                "largest_loss": 0,
                "max_consecutive_wins": 0,
                "max_consecutive_losses": 0,
            }
        
        pnls = [t.pnl for t in completed]
        winners = [p for p in pnls if p > 0]
        losers = [p for p in pnls if p < 0]
        
        gross_profit = sum(winners) if winners else 0
        gross_loss = abs(sum(losers)) if losers else 0
        
        # Consecutive streaks
        max_wins = 0
        max_losses = 0
        current_wins = 0
        current_losses = 0
        
        for pnl in pnls:
            if pnl > 0:
                current_wins += 1
                current_losses = 0
                max_wins = max(max_wins, current_wins)
            elif pnl < 0:
                current_losses += 1
                current_wins = 0
                max_losses = max(max_losses, current_losses)
        
        return {
            "total_trades": len(completed),
            "winning_trades": len(winners),
            "losing_trades": len(losers),
            "win_rate": (len(winners) / len(completed)) * 100 if completed else 0,
            "profit_factor": gross_profit / gross_loss if gross_loss > 0 else float('inf'),
            "avg_trade_return": np.mean(pnls) if pnls else 0,
            "avg_winning_trade": np.mean(winners) if winners else 0,
            "avg_losing_trade": np.mean(losers) if losers else 0,
            "largest_win": max(winners) if winners else 0,
            "largest_loss": min(losers) if losers else 0,
            "max_consecutive_wins": max_wins,
            "max_consecutive_losses": max_losses,
        }
    
    def _calculate_time_analysis(self, trades: List[Trade]) -> Dict[str, Any]:
        """Analyze trade timing patterns."""
        if not trades:
            return {
                "avg_hold_time_hours": 0,
                "best_hour": 0,
                "best_day_of_week": 0,
                "best_month": 0,
            }
        
        # Hold times
        hold_times = []
        for t in trades:
            if t.exit_time:
                hours = (t.exit_time - t.entry_time).total_seconds() / 3600
                hold_times.append(hours)
        
        # PnL by hour
        hourly_pnl: Dict[int, float] = {}
        for t in trades:
            hour = t.entry_time.hour
            hourly_pnl[hour] = hourly_pnl.get(hour, 0) + t.pnl
        
        # PnL by day of week
        daily_pnl: Dict[int, float] = {}
        for t in trades:
            dow = t.entry_time.weekday()
            daily_pnl[dow] = daily_pnl.get(dow, 0) + t.pnl
        
        # PnL by month
        monthly_pnl: Dict[int, float] = {}
        for t in trades:
            month = t.entry_time.month
            monthly_pnl[month] = monthly_pnl.get(month, 0) + t.pnl
        
        best_hour = max(hourly_pnl.items(), key=lambda x: x[1])[0] if hourly_pnl else 0
        best_dow = max(daily_pnl.items(), key=lambda x: x[1])[0] if daily_pnl else 0
        best_month = max(monthly_pnl.items(), key=lambda x: x[1])[0] if monthly_pnl else 0
        
        return {
            "avg_hold_time_hours": np.mean(hold_times) if hold_times else 0,
            "best_hour": best_hour,
            "best_day_of_week": best_dow,
            "best_month": best_month,
        }
    
    def _calculate_benchmark_metrics(
        self,
        returns: List[float],
        benchmark_returns: List[float],
    ) -> Dict[str, float]:
        """Calculate benchmark comparison metrics."""
        if not returns or not benchmark_returns:
            return {
                "alpha": 0,
                "beta": 0,
                "correlation": 0,
                "tracking_error": 0,
                "information_ratio": 0,
            }
        
        # Beta (covariance / variance)
        cov_matrix = np.cov(returns, benchmark_returns)
        beta = cov_matrix[0, 1] / cov_matrix[1, 1] if cov_matrix[1, 1] != 0 else 0
        
        # Alpha (Jensen's alpha)
        portfolio_return = np.mean(returns) * self.trading_days
        benchmark_return = np.mean(benchmark_returns) * self.trading_days
        rf = self.risk_free_rate
        alpha = portfolio_return - (rf + beta * (benchmark_return - rf))
        
        # Correlation
        correlation = np.corrcoef(returns, benchmark_returns)[0, 1]
        
        # Tracking error
        excess_returns = [r - b for r, b in zip(returns, benchmark_returns)]
        tracking_error = np.std(excess_returns) * np.sqrt(self.trading_days) * 100
        
        # Information ratio
        avg_excess = np.mean(excess_returns) * self.trading_days
        info_ratio = avg_excess / tracking_error if tracking_error != 0 else 0
        
        return {
            "alpha": alpha * 100,
            "beta": beta,
            "correlation": correlation,
            "tracking_error": tracking_error,
            "information_ratio": info_ratio,
        }
    
    def calculate_rolling_metrics(
        self,
        equity_curve: List[EquityPoint],
        window: int = 30,
    ) -> List[Dict[str, Any]]:
        """Calculate rolling performance metrics."""
        results = []
        
        if len(equity_curve) < window:
            return results
        
        equities = [p.equity for p in equity_curve]
        
        for i in range(window, len(equity_curve) + 1):
            window_equities = equities[i-window:i]
            window_returns = self._calculate_returns(window_equities)
            
            if window_returns:
                results.append({
                    "timestamp": equity_curve[i-1].timestamp,
                    "return": (window_equities[-1] / window_equities[0] - 1) * 100,
                    "volatility": np.std(window_returns) * np.sqrt(self.trading_days) * 100,
                    "sharpe": self._calculate_sharpe(window_returns),
                    "max_drawdown": self._calculate_drawdown_metrics(window_equities)["max_drawdown_pct"],
                })
        
        return results
    
    def calculate_monthly_returns(
        self,
        equity_curve: List[EquityPoint],
    ) -> Dict[Tuple[int, int], float]:
        """Calculate monthly returns grid."""
        if not equity_curve:
            return {}
        
        # Group by month
        monthly: Dict[Tuple[int, int], List[float]] = {}
        
        for point in equity_curve:
            key = (point.timestamp.year, point.timestamp.month)
            if key not in monthly:
                monthly[key] = []
            monthly[key].append(point.equity)
        
        # Calculate monthly returns
        returns = {}
        sorted_keys = sorted(monthly.keys())
        
        for i, key in enumerate(sorted_keys):
            month_equities = monthly[key]
            if i == 0:
                # First month - no previous
                if len(month_equities) > 1:
                    returns[key] = (month_equities[-1] / month_equities[0] - 1) * 100
            else:
                prev_key = sorted_keys[i-1]
                prev_equity = monthly[prev_key][-1]
                returns[key] = (month_equities[-1] / prev_equity - 1) * 100
        
        return returns
