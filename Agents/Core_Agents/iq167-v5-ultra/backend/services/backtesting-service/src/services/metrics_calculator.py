"""
Performance Metrics Calculator
Calculates comprehensive trading metrics from backtest results.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from src.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class MetricsResult:
    """Container for all calculated metrics."""
    # Returns
    total_return: float
    total_return_pct: float
    cagr: float
    annualized_return: float
    annualized_volatility: float
    
    # Risk Metrics
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_drawdown: float
    max_drawdown_pct: float
    max_drawdown_duration_days: int
    avg_drawdown: float
    
    # VaR
    var_95: float
    var_99: float
    cvar_95: float
    
    # Trade Stats
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    
    # P&L
    gross_profit: float
    gross_loss: float
    net_profit: float
    profit_factor: float
    
    # Trade Metrics
    avg_trade_return: float
    avg_winning_trade: float
    avg_losing_trade: float
    largest_winning_trade: float
    largest_losing_trade: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    
    # Time
    avg_trade_duration_hours: float
    avg_bars_in_trade: float
    
    # Exposure
    avg_exposure: float
    max_exposure: float
    
    # Costs
    total_commission: float
    total_slippage: float
    
    # Alpha/Beta
    alpha: Optional[float]
    beta: Optional[float]
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "total_return": self.total_return,
            "total_return_pct": self.total_return_pct,
            "cagr": self.cagr,
            "annualized_return": self.annualized_return,
            "annualized_volatility": self.annualized_volatility,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "calmar_ratio": self.calmar_ratio,
            "max_drawdown": self.max_drawdown,
            "max_drawdown_pct": self.max_drawdown_pct,
            "max_drawdown_duration_days": self.max_drawdown_duration_days,
            "avg_drawdown": self.avg_drawdown,
            "var_95": self.var_95,
            "var_99": self.var_99,
            "cvar_95": self.cvar_95,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": self.win_rate,
            "gross_profit": self.gross_profit,
            "gross_loss": self.gross_loss,
            "net_profit": self.net_profit,
            "profit_factor": self.profit_factor,
            "avg_trade_return": self.avg_trade_return,
            "avg_winning_trade": self.avg_winning_trade,
            "avg_losing_trade": self.avg_losing_trade,
            "largest_winning_trade": self.largest_winning_trade,
            "largest_losing_trade": self.largest_losing_trade,
            "max_consecutive_wins": self.max_consecutive_wins,
            "max_consecutive_losses": self.max_consecutive_losses,
            "avg_trade_duration_hours": self.avg_trade_duration_hours,
            "avg_bars_in_trade": self.avg_bars_in_trade,
            "avg_exposure": self.avg_exposure,
            "max_exposure": self.max_exposure,
            "total_commission": self.total_commission,
            "total_slippage": self.total_slippage,
            "alpha": self.alpha,
            "beta": self.beta,
        }


class MetricsCalculator:
    """
    Calculates comprehensive trading performance metrics.
    
    Metrics include:
    - Return metrics (total, CAGR, annualized)
    - Risk metrics (Sharpe, Sortino, Calmar, VaR, CVaR)
    - Drawdown analysis
    - Trade statistics
    - Alpha/Beta (if benchmark provided)
    """
    
    def __init__(
        self,
        equity_curve: List[Dict],
        trades: List[Any],  # Trade objects
        initial_capital: float,
        risk_free_rate: float = 0.05,
        benchmark_returns: Optional[List[float]] = None,
        trading_days_per_year: int = 365,
    ):
        self.equity_curve = equity_curve
        self.trades = trades
        self.initial_capital = initial_capital
        self.risk_free_rate = risk_free_rate
        self.benchmark_returns = benchmark_returns
        self.trading_days_per_year = trading_days_per_year
        
        # Convert to DataFrames for easier analysis
        self.equity_df = pd.DataFrame(equity_curve) if equity_curve else pd.DataFrame()
        self.returns = self._extract_returns()
    
    def _extract_returns(self) -> np.ndarray:
        """Extract returns series from equity curve."""
        if self.equity_df.empty or "returns" not in self.equity_df.columns:
            return np.array([])
        return self.equity_df["returns"].values
    
    def calculate_all(self) -> Dict:
        """Calculate all metrics and return as dictionary."""
        if self.equity_df.empty:
            return self._empty_results()
        
        # Capital metrics
        final_equity = self.equity_df["equity"].iloc[-1]
        total_return = final_equity - self.initial_capital
        total_return_pct = (total_return / self.initial_capital) * 100
        
        # Time-based calculations
        if "timestamp" in self.equity_df.columns:
            start_date = pd.to_datetime(self.equity_df["timestamp"].iloc[0])
            end_date = pd.to_datetime(self.equity_df["timestamp"].iloc[-1])
            years = (end_date - start_date).days / 365
        else:
            years = len(self.equity_df) / self.trading_days_per_year
        
        # CAGR
        cagr = self._calculate_cagr(final_equity, years)
        
        # Annualized metrics
        ann_return, ann_vol = self._calculate_annualized_metrics()
        
        # Risk ratios
        sharpe = self._calculate_sharpe_ratio(ann_return, ann_vol)
        sortino = self._calculate_sortino_ratio()
        calmar = self._calculate_calmar_ratio(ann_return)
        
        # Drawdown
        max_dd, max_dd_pct, max_dd_duration = self._calculate_max_drawdown()
        avg_dd = self._calculate_avg_drawdown()
        
        # VaR
        var_95, var_99, cvar_95 = self._calculate_var()
        
        # Trade statistics
        trade_stats = self._calculate_trade_statistics()
        
        # Exposure
        avg_exp, max_exp = self._calculate_exposure()
        
        # Costs
        total_commission, total_slippage = self._calculate_costs()
        
        # Alpha/Beta
        alpha, beta = self._calculate_alpha_beta()
        
        return {
            "initial_capital": self.initial_capital,
            "final_capital": final_equity,
            "total_return": total_return,
            "total_return_pct": total_return_pct,
            "cagr": cagr,
            "annualized_return": ann_return,
            "annualized_volatility": ann_vol,
            "sharpe_ratio": sharpe,
            "sortino_ratio": sortino,
            "calmar_ratio": calmar,
            "max_drawdown": max_dd,
            "max_drawdown_pct": max_dd_pct,
            "max_drawdown_duration_days": max_dd_duration,
            "avg_drawdown": avg_dd,
            "var_95": var_95,
            "var_99": var_99,
            "cvar_95": cvar_95,
            **trade_stats,
            "avg_exposure": avg_exp,
            "max_exposure": max_exp,
            "total_commission": total_commission,
            "total_slippage": total_slippage,
            "alpha": alpha,
            "beta": beta,
        }
    
    def _empty_results(self) -> Dict:
        """Return empty results structure."""
        return {
            "initial_capital": self.initial_capital,
            "final_capital": self.initial_capital,
            "total_return": 0.0,
            "total_return_pct": 0.0,
            "cagr": 0.0,
            "annualized_return": 0.0,
            "annualized_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "calmar_ratio": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "max_drawdown_duration_days": 0,
            "avg_drawdown": 0.0,
            "var_95": 0.0,
            "var_99": 0.0,
            "cvar_95": 0.0,
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "net_profit": 0.0,
            "profit_factor": 0.0,
            "avg_trade_return": 0.0,
            "avg_winning_trade": 0.0,
            "avg_losing_trade": 0.0,
            "largest_winning_trade": 0.0,
            "largest_losing_trade": 0.0,
            "max_consecutive_wins": 0,
            "max_consecutive_losses": 0,
            "avg_trade_duration_hours": 0.0,
            "avg_bars_in_trade": 0.0,
            "avg_exposure": 0.0,
            "max_exposure": 0.0,
            "total_commission": 0.0,
            "total_slippage": 0.0,
            "alpha": None,
            "beta": None,
        }
    
    def _calculate_cagr(self, final_equity: float, years: float) -> float:
        """Calculate Compound Annual Growth Rate."""
        if years <= 0 or self.initial_capital <= 0:
            return 0.0
        
        return ((final_equity / self.initial_capital) ** (1 / years) - 1) * 100
    
    def _calculate_annualized_metrics(self) -> Tuple[float, float]:
        """Calculate annualized return and volatility."""
        if len(self.returns) < 2:
            return 0.0, 0.0
        
        # Daily returns to annualized
        mean_return = np.mean(self.returns)
        std_return = np.std(self.returns, ddof=1)
        
        ann_return = mean_return * self.trading_days_per_year * 100
        ann_vol = std_return * np.sqrt(self.trading_days_per_year) * 100
        
        return ann_return, ann_vol
    
    def _calculate_sharpe_ratio(self, ann_return: float, ann_vol: float) -> float:
        """Calculate Sharpe Ratio."""
        if ann_vol == 0:
            return 0.0
        
        excess_return = ann_return - (self.risk_free_rate * 100)
        return excess_return / ann_vol
    
    def _calculate_sortino_ratio(self) -> float:
        """Calculate Sortino Ratio (uses downside deviation)."""
        if len(self.returns) < 2:
            return 0.0
        
        mean_return = np.mean(self.returns)
        negative_returns = self.returns[self.returns < 0]
        
        if len(negative_returns) == 0:
            return float("inf") if mean_return > 0 else 0.0
        
        downside_std = np.std(negative_returns, ddof=1)
        
        if downside_std == 0:
            return 0.0
        
        daily_rf = self.risk_free_rate / self.trading_days_per_year
        excess_return = mean_return - daily_rf
        
        ann_excess = excess_return * self.trading_days_per_year
        ann_downside = downside_std * np.sqrt(self.trading_days_per_year)
        
        return (ann_excess / ann_downside) if ann_downside > 0 else 0.0
    
    def _calculate_calmar_ratio(self, ann_return: float) -> float:
        """Calculate Calmar Ratio (return / max drawdown)."""
        if "drawdown_pct" not in self.equity_df.columns:
            return 0.0
        
        max_dd = self.equity_df["drawdown_pct"].max()
        
        if max_dd == 0:
            return float("inf") if ann_return > 0 else 0.0
        
        return ann_return / max_dd
    
    def _calculate_max_drawdown(self) -> Tuple[float, float, int]:
        """Calculate maximum drawdown and duration."""
        if "drawdown" not in self.equity_df.columns:
            return 0.0, 0.0, 0
        
        drawdowns = self.equity_df["drawdown"].values
        max_dd = np.max(drawdowns) * self.initial_capital
        max_dd_pct = np.max(drawdowns) * 100
        
        # Calculate duration
        in_drawdown = drawdowns > 0
        max_duration = 0
        current_duration = 0
        
        for is_dd in in_drawdown:
            if is_dd:
                current_duration += 1
                max_duration = max(max_duration, current_duration)
            else:
                current_duration = 0
        
        # Convert bars to days (approximate)
        duration_days = max_duration  # Assuming daily bars
        
        return max_dd, max_dd_pct, duration_days
    
    def _calculate_avg_drawdown(self) -> float:
        """Calculate average drawdown."""
        if "drawdown_pct" not in self.equity_df.columns:
            return 0.0
        
        drawdowns = self.equity_df["drawdown_pct"].values
        non_zero = drawdowns[drawdowns > 0]
        
        if len(non_zero) == 0:
            return 0.0
        
        return float(np.mean(non_zero))
    
    def _calculate_var(self) -> Tuple[float, float, float]:
        """Calculate Value at Risk and Conditional VaR."""
        if len(self.returns) < 10:
            return 0.0, 0.0, 0.0
        
        # VaR (percentile of losses)
        var_95 = np.percentile(self.returns, 5) * -100  # Convert to positive loss
        var_99 = np.percentile(self.returns, 1) * -100
        
        # CVaR (expected shortfall)
        threshold = np.percentile(self.returns, 5)
        cvar_95 = np.mean(self.returns[self.returns <= threshold]) * -100
        
        return var_95, var_99, cvar_95
    
    def _calculate_trade_statistics(self) -> Dict:
        """Calculate trade-level statistics."""
        if not self.trades:
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0,
                "gross_profit": 0.0,
                "gross_loss": 0.0,
                "net_profit": 0.0,
                "profit_factor": 0.0,
                "avg_trade_return": 0.0,
                "avg_winning_trade": 0.0,
                "avg_losing_trade": 0.0,
                "largest_winning_trade": 0.0,
                "largest_losing_trade": 0.0,
                "max_consecutive_wins": 0,
                "max_consecutive_losses": 0,
                "avg_trade_duration_hours": 0.0,
                "avg_bars_in_trade": 0.0,
            }
        
        # Filter closed trades
        closed_trades = [t for t in self.trades if getattr(t, "exit_time", None) is not None]
        
        if not closed_trades:
            return self._empty_trade_stats()
        
        # P&L arrays
        pnls = [t.pnl for t in closed_trades]
        pnl_pcts = [t.pnl_pct * 100 for t in closed_trades]
        
        winning = [p for p in pnls if p > 0]
        losing = [p for p in pnls if p < 0]
        
        # Basic stats
        total_trades = len(closed_trades)
        winning_trades = len(winning)
        losing_trades = len(losing)
        win_rate = (winning_trades / total_trades) * 100 if total_trades > 0 else 0.0
        
        gross_profit = sum(winning)
        gross_loss = abs(sum(losing))
        net_profit = gross_profit - gross_loss
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")
        
        # Average trades
        avg_trade_return = np.mean(pnl_pcts) if pnl_pcts else 0.0
        avg_winning = np.mean(winning) if winning else 0.0
        avg_losing = np.mean(losing) if losing else 0.0
        
        largest_win = max(pnls) if pnls else 0.0
        largest_loss = min(pnls) if pnls else 0.0
        
        # Consecutive wins/losses
        max_wins, max_losses = self._calculate_consecutive_streaks(pnls)
        
        # Duration
        durations = []
        for t in closed_trades:
            if t.entry_time and t.exit_time:
                duration = (t.exit_time - t.entry_time).total_seconds() / 3600
                durations.append(duration)
        
        avg_duration = np.mean(durations) if durations else 0.0
        
        return {
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": losing_trades,
            "win_rate": win_rate,
            "gross_profit": gross_profit,
            "gross_loss": gross_loss,
            "net_profit": net_profit,
            "profit_factor": profit_factor if profit_factor != float("inf") else 999.99,
            "avg_trade_return": avg_trade_return,
            "avg_winning_trade": avg_winning,
            "avg_losing_trade": avg_losing,
            "largest_winning_trade": largest_win,
            "largest_losing_trade": largest_loss,
            "max_consecutive_wins": max_wins,
            "max_consecutive_losses": max_losses,
            "avg_trade_duration_hours": avg_duration,
            "avg_bars_in_trade": 0.0,  # Would need bar data
        }
    
    def _empty_trade_stats(self) -> Dict:
        """Return empty trade statistics."""
        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "net_profit": 0.0,
            "profit_factor": 0.0,
            "avg_trade_return": 0.0,
            "avg_winning_trade": 0.0,
            "avg_losing_trade": 0.0,
            "largest_winning_trade": 0.0,
            "largest_losing_trade": 0.0,
            "max_consecutive_wins": 0,
            "max_consecutive_losses": 0,
            "avg_trade_duration_hours": 0.0,
            "avg_bars_in_trade": 0.0,
        }
    
    def _calculate_consecutive_streaks(self, pnls: List[float]) -> Tuple[int, int]:
        """Calculate max consecutive wins and losses."""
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
        
        return max_wins, max_losses
    
    def _calculate_exposure(self) -> Tuple[float, float]:
        """Calculate average and maximum exposure."""
        if "positions_value" not in self.equity_df.columns:
            return 0.0, 0.0
        
        exposures = self.equity_df["positions_value"] / self.equity_df["equity"]
        exposures = exposures.fillna(0)
        
        avg_exp = float(np.mean(exposures)) * 100
        max_exp = float(np.max(exposures)) * 100
        
        return avg_exp, max_exp
    
    def _calculate_costs(self) -> Tuple[float, float]:
        """Calculate total commission and slippage."""
        total_commission = sum(getattr(t, "commission", 0) for t in self.trades)
        total_slippage = sum(getattr(t, "slippage", 0) for t in self.trades)
        
        return total_commission, total_slippage
    
    def _calculate_alpha_beta(self) -> Tuple[Optional[float], Optional[float]]:
        """Calculate Alpha and Beta vs benchmark."""
        if self.benchmark_returns is None or len(self.benchmark_returns) != len(self.returns):
            return None, None
        
        if len(self.returns) < 30:
            return None, None
        
        try:
            # Linear regression
            slope, intercept, r_value, p_value, std_err = stats.linregress(
                self.benchmark_returns, self.returns
            )
            
            beta = slope
            alpha = intercept * self.trading_days_per_year * 100  # Annualized
            
            return alpha, beta
        except Exception:
            return None, None
    
    def calculate_monthly_returns(self) -> pd.DataFrame:
        """Calculate monthly return breakdown."""
        if self.equity_df.empty or "timestamp" not in self.equity_df.columns:
            return pd.DataFrame()
        
        df = self.equity_df.copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df.set_index("timestamp", inplace=True)
        
        # Resample to monthly
        monthly = df["equity"].resample("M").last()
        monthly_returns = monthly.pct_change() * 100
        
        return monthly_returns.to_frame("return")
    
    def calculate_drawdown_analysis(self) -> List[Dict]:
        """Analyze individual drawdown periods."""
        if "drawdown" not in self.equity_df.columns:
            return []
        
        drawdowns = []
        in_drawdown = False
        current_dd = None
        
        for i, row in self.equity_df.iterrows():
            if row["drawdown"] > 0:
                if not in_drawdown:
                    in_drawdown = True
                    current_dd = {
                        "start_index": i,
                        "start_time": row.get("timestamp"),
                        "peak_equity": row.get("peak_equity", 0),
                        "max_drawdown": row["drawdown"],
                    }
                else:
                    if row["drawdown"] > current_dd["max_drawdown"]:
                        current_dd["max_drawdown"] = row["drawdown"]
                        current_dd["trough_index"] = i
                        current_dd["trough_time"] = row.get("timestamp")
            else:
                if in_drawdown and current_dd:
                    current_dd["end_index"] = i
                    current_dd["end_time"] = row.get("timestamp")
                    current_dd["recovery_equity"] = row["equity"]
                    drawdowns.append(current_dd)
                    current_dd = None
                    in_drawdown = False
        
        # Sort by severity
        drawdowns.sort(key=lambda x: x["max_drawdown"], reverse=True)
        
        return drawdowns[:10]  # Top 10 drawdowns
