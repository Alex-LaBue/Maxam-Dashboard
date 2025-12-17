"""
Utility Functions

Helper functions for the risk service.
"""

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, TypeVar, Union
from uuid import UUID

import numpy as np


T = TypeVar("T")


# =============================================================================
# JSON Serialization
# =============================================================================

class RiskJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder for risk service types."""
    
    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, UUID):
            return str(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.integer):
            return int(obj)
        if hasattr(obj, "model_dump"):
            return obj.model_dump(mode="json")
        return super().default(obj)


def to_json(obj: Any, **kwargs) -> str:
    """Serialize object to JSON string."""
    return json.dumps(obj, cls=RiskJSONEncoder, **kwargs)


def from_json(data: str) -> Any:
    """Deserialize JSON string."""
    return json.loads(data)


# =============================================================================
# Financial Calculations
# =============================================================================

def calculate_returns(prices: List[float], log_returns: bool = True) -> np.ndarray:
    """
    Calculate returns from price series.
    
    Args:
        prices: List of prices
        log_returns: If True, calculate log returns; else simple returns
    
    Returns:
        Array of returns
    """
    prices_array = np.array(prices)
    
    if log_returns:
        return np.diff(np.log(prices_array))
    else:
        return np.diff(prices_array) / prices_array[:-1]


def calculate_volatility(
    returns: np.ndarray,
    annualization_factor: int = 252,
) -> float:
    """
    Calculate annualized volatility.
    
    Args:
        returns: Array of returns
        annualization_factor: Trading days per year
    
    Returns:
        Annualized volatility
    """
    if len(returns) == 0:
        return 0.0
    
    return float(np.std(returns) * np.sqrt(annualization_factor))


def calculate_sharpe_ratio(
    returns: np.ndarray,
    risk_free_rate: float = 0.05,
    annualization_factor: int = 252,
) -> float:
    """
    Calculate Sharpe ratio.
    
    Args:
        returns: Array of returns
        risk_free_rate: Annual risk-free rate
        annualization_factor: Trading days per year
    
    Returns:
        Sharpe ratio
    """
    if len(returns) == 0:
        return 0.0
    
    excess_returns = returns - risk_free_rate / annualization_factor
    mean_excess = np.mean(excess_returns)
    std_returns = np.std(returns)
    
    if std_returns == 0:
        return 0.0
    
    return float(mean_excess / std_returns * np.sqrt(annualization_factor))


def calculate_sortino_ratio(
    returns: np.ndarray,
    risk_free_rate: float = 0.05,
    annualization_factor: int = 252,
) -> float:
    """
    Calculate Sortino ratio (uses downside deviation).
    
    Args:
        returns: Array of returns
        risk_free_rate: Annual risk-free rate
        annualization_factor: Trading days per year
    
    Returns:
        Sortino ratio
    """
    if len(returns) == 0:
        return 0.0
    
    daily_rf = risk_free_rate / annualization_factor
    excess_returns = returns - daily_rf
    mean_excess = np.mean(excess_returns)
    
    # Calculate downside deviation
    negative_returns = returns[returns < 0]
    if len(negative_returns) == 0:
        return float("inf") if mean_excess > 0 else 0.0
    
    downside_std = np.std(negative_returns)
    
    if downside_std == 0:
        return 0.0
    
    return float(mean_excess / downside_std * np.sqrt(annualization_factor))


def calculate_max_drawdown(values: List[float]) -> float:
    """
    Calculate maximum drawdown.
    
    Args:
        values: Portfolio values over time
    
    Returns:
        Maximum drawdown as a decimal (e.g., 0.15 for 15%)
    """
    if len(values) < 2:
        return 0.0
    
    values_array = np.array(values)
    peak = np.maximum.accumulate(values_array)
    drawdown = (peak - values_array) / peak
    
    return float(np.max(drawdown))


def calculate_current_drawdown(current_value: float, peak_value: float) -> float:
    """
    Calculate current drawdown from peak.
    
    Args:
        current_value: Current portfolio value
        peak_value: Peak portfolio value
    
    Returns:
        Current drawdown as a decimal
    """
    if peak_value == 0:
        return 0.0
    
    return max(0.0, (peak_value - current_value) / peak_value)


def calculate_correlation_matrix(
    returns_dict: Dict[str, np.ndarray],
) -> Dict[str, Dict[str, float]]:
    """
    Calculate correlation matrix from returns.
    
    Args:
        returns_dict: Dictionary of symbol -> returns array
    
    Returns:
        Correlation matrix as nested dict
    """
    symbols = list(returns_dict.keys())
    n = len(symbols)
    
    if n == 0:
        return {}
    
    # Align lengths
    min_len = min(len(r) for r in returns_dict.values())
    aligned = np.column_stack([
        returns_dict[s][:min_len] for s in symbols
    ])
    
    # Calculate correlation
    corr_matrix = np.corrcoef(aligned.T)
    
    # Handle single asset case
    if corr_matrix.ndim == 0:
        return {symbols[0]: {symbols[0]: 1.0}}
    
    return {
        symbols[i]: {
            symbols[j]: float(corr_matrix[i, j])
            for j in range(n)
        }
        for i in range(n)
    }


def calculate_beta(
    asset_returns: np.ndarray,
    market_returns: np.ndarray,
) -> float:
    """
    Calculate beta of asset relative to market.
    
    Args:
        asset_returns: Asset returns
        market_returns: Market/benchmark returns
    
    Returns:
        Beta coefficient
    """
    if len(asset_returns) != len(market_returns) or len(asset_returns) == 0:
        return 1.0
    
    cov = np.cov(asset_returns, market_returns)[0, 1]
    var = np.var(market_returns)
    
    if var == 0:
        return 1.0
    
    return float(cov / var)


# =============================================================================
# Risk Calculations
# =============================================================================

def z_score(confidence_level: float) -> float:
    """
    Get z-score for confidence level.
    
    Args:
        confidence_level: Confidence level (e.g., 0.95)
    
    Returns:
        Z-score
    """
    from scipy import stats
    return float(stats.norm.ppf(confidence_level))


def calculate_parametric_var(
    portfolio_value: float,
    volatility: float,
    confidence_level: float = 0.95,
    holding_period: int = 1,
) -> float:
    """
    Calculate parametric VaR.
    
    Args:
        portfolio_value: Total portfolio value
        volatility: Portfolio volatility (daily)
        confidence_level: VaR confidence level
        holding_period: Holding period in days
    
    Returns:
        VaR amount
    """
    z = z_score(confidence_level)
    return portfolio_value * volatility * z * np.sqrt(holding_period)


def kelly_criterion(
    win_probability: float,
    win_loss_ratio: float,
    fraction: float = 0.5,
) -> float:
    """
    Calculate Kelly criterion position size.
    
    Args:
        win_probability: Probability of winning
        win_loss_ratio: Average win / average loss
        fraction: Kelly fraction (0.5 = half Kelly)
    
    Returns:
        Optimal position size as fraction of capital
    """
    if win_loss_ratio <= 0:
        return 0.0
    
    q = 1 - win_probability
    kelly = (win_probability * win_loss_ratio - q) / win_loss_ratio
    
    return max(0.0, kelly * fraction)


# =============================================================================
# Time Utilities
# =============================================================================

def utc_now() -> datetime:
    """Get current UTC datetime."""
    return datetime.utcnow()


def trading_days_between(start: datetime, end: datetime) -> int:
    """
    Estimate trading days between two dates.
    
    Args:
        start: Start date
        end: End date
    
    Returns:
        Approximate number of trading days
    """
    calendar_days = (end - start).days
    return int(calendar_days * 252 / 365)


def is_market_hours(
    dt: Optional[datetime] = None,
    market: str = "crypto",
) -> bool:
    """
    Check if given time is during market hours.
    
    Args:
        dt: Datetime to check (default: now)
        market: Market type (crypto is always open)
    
    Returns:
        True if market is open
    """
    if market == "crypto":
        return True  # 24/7
    
    dt = dt or datetime.utcnow()
    
    # Simplified US market hours check (9:30 AM - 4:00 PM ET)
    # In production, use proper timezone handling
    hour = dt.hour
    weekday = dt.weekday()
    
    if weekday >= 5:  # Weekend
        return False
    
    # Assuming UTC, adjust for ET (UTC-5 or UTC-4 DST)
    et_hour = (hour - 5) % 24
    return 9 <= et_hour < 16


# =============================================================================
# Validation Utilities
# =============================================================================

def validate_range(
    value: float,
    min_val: float,
    max_val: float,
    name: str = "value",
) -> float:
    """
    Validate and clamp value to range.
    
    Args:
        value: Value to validate
        min_val: Minimum allowed value
        max_val: Maximum allowed value
        name: Name for error messages
    
    Returns:
        Clamped value
    """
    return max(min_val, min(max_val, value))


def validate_positive(value: float, name: str = "value") -> float:
    """Validate that value is positive."""
    if value < 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return value


def validate_percentage(value: float, name: str = "value") -> float:
    """Validate that value is a valid percentage (0-1)."""
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")
    return value


# =============================================================================
# Formatting Utilities
# =============================================================================

def format_percentage(value: float, decimals: int = 2) -> str:
    """Format value as percentage string."""
    return f"{value * 100:.{decimals}f}%"


def format_currency(value: float, symbol: str = "$", decimals: int = 2) -> str:
    """Format value as currency string."""
    return f"{symbol}{value:,.{decimals}f}"


def format_number(value: float, decimals: int = 2) -> str:
    """Format number with thousands separators."""
    return f"{value:,.{decimals}f}"


def format_risk_level(score: float) -> str:
    """Format risk score as level string."""
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    return "LOW"


# =============================================================================
# Hash Utilities
# =============================================================================

def generate_hash(data: str) -> str:
    """Generate SHA-256 hash of data."""
    return hashlib.sha256(data.encode()).hexdigest()


def generate_cache_key(*args: Any) -> str:
    """Generate cache key from arguments."""
    key_parts = [str(arg) for arg in args]
    return generate_hash(":".join(key_parts))[:16]
