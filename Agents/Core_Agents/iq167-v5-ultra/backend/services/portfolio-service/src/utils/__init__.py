"""
Utility Functions

Helper functions for the portfolio service.
"""

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, TypeVar, Union
from uuid import UUID

import numpy as np

T = TypeVar("T")


# =============================================================================
# JSON Serialization
# =============================================================================

class PortfolioJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder for portfolio types."""
    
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
    return json.dumps(obj, cls=PortfolioJSONEncoder, **kwargs)


def from_json(data: str) -> Any:
    """Deserialize JSON string."""
    return json.loads(data)


# =============================================================================
# Decimal Utilities
# =============================================================================

def round_decimal(value: Decimal, places: int = 8) -> Decimal:
    """Round decimal to specified places."""
    quantize_str = "0." + "0" * places
    return value.quantize(Decimal(quantize_str), rounding=ROUND_HALF_UP)


def to_decimal(value: Union[int, float, str, Decimal]) -> Decimal:
    """Convert value to Decimal."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def safe_divide(
    numerator: Decimal,
    denominator: Decimal,
    default: Decimal = Decimal("0"),
) -> Decimal:
    """Safe division that returns default on zero denominator."""
    if denominator == 0:
        return default
    return numerator / denominator


# =============================================================================
# Financial Calculations
# =============================================================================

def calculate_pnl(
    quantity: Decimal,
    entry_price: Decimal,
    current_price: Decimal,
    side: str = "long",
) -> Decimal:
    """Calculate P&L for a position."""
    if side == "long":
        return quantity * (current_price - entry_price)
    else:  # short
        return quantity * (entry_price - current_price)


def calculate_pnl_pct(
    pnl: Decimal,
    cost_basis: Decimal,
) -> Decimal:
    """Calculate P&L percentage."""
    return safe_divide(pnl, cost_basis) * 100


def calculate_weight(
    position_value: Decimal,
    total_value: Decimal,
) -> Decimal:
    """Calculate position weight percentage."""
    return safe_divide(position_value, total_value) * 100


def calculate_average_price(
    old_quantity: Decimal,
    old_avg_price: Decimal,
    new_quantity: Decimal,
    new_price: Decimal,
) -> Decimal:
    """Calculate new average price after adding to position."""
    old_value = old_quantity * old_avg_price
    new_value = new_quantity * new_price
    total_quantity = old_quantity + new_quantity
    
    return safe_divide(old_value + new_value, total_quantity)


def calculate_returns(prices: List[float], log_returns: bool = True) -> np.ndarray:
    """Calculate returns from price series."""
    prices_array = np.array(prices)
    
    if log_returns:
        return np.diff(np.log(prices_array))
    else:
        return np.diff(prices_array) / prices_array[:-1]


def annualize_return(return_pct: float, days: int) -> float:
    """Annualize a return over a given number of days."""
    if days <= 0:
        return 0.0
    return (1 + return_pct) ** (365 / days) - 1


def calculate_sharpe_ratio(
    returns: np.ndarray,
    risk_free_rate: float = 0.05,
) -> float:
    """Calculate Sharpe ratio."""
    if len(returns) == 0:
        return 0.0
    
    daily_rf = risk_free_rate / 252
    excess_returns = returns - daily_rf
    
    if np.std(returns) == 0:
        return 0.0
    
    return float(np.mean(excess_returns) / np.std(returns) * np.sqrt(252))


def calculate_sortino_ratio(
    returns: np.ndarray,
    risk_free_rate: float = 0.05,
) -> float:
    """Calculate Sortino ratio."""
    if len(returns) == 0:
        return 0.0
    
    daily_rf = risk_free_rate / 252
    excess_returns = returns - daily_rf
    
    negative_returns = returns[returns < 0]
    if len(negative_returns) == 0:
        return float("inf") if np.mean(excess_returns) > 0 else 0.0
    
    downside_std = np.std(negative_returns)
    if downside_std == 0:
        return 0.0
    
    return float(np.mean(excess_returns) / downside_std * np.sqrt(252))


def calculate_max_drawdown(values: List[float]) -> float:
    """Calculate maximum drawdown."""
    if len(values) < 2:
        return 0.0
    
    values_array = np.array(values)
    peak = np.maximum.accumulate(values_array)
    drawdown = (peak - values_array) / peak
    
    return float(np.max(drawdown))


# =============================================================================
# Time Utilities
# =============================================================================

def utc_now() -> datetime:
    """Get current UTC datetime."""
    return datetime.utcnow()


def start_of_day(dt: Optional[datetime] = None) -> datetime:
    """Get start of day for a datetime."""
    dt = dt or utc_now()
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def end_of_day(dt: Optional[datetime] = None) -> datetime:
    """Get end of day for a datetime."""
    dt = dt or utc_now()
    return dt.replace(hour=23, minute=59, second=59, microsecond=999999)


def trading_days_between(start: datetime, end: datetime) -> int:
    """Estimate trading days between two dates."""
    calendar_days = (end - start).days
    return int(calendar_days * 252 / 365)


# =============================================================================
# Formatting Utilities
# =============================================================================

def format_currency(value: Decimal, symbol: str = "$", decimals: int = 2) -> str:
    """Format value as currency string."""
    return f"{symbol}{float(value):,.{decimals}f}"


def format_percentage(value: Decimal, decimals: int = 2) -> str:
    """Format value as percentage string."""
    return f"{float(value):.{decimals}f}%"


def format_quantity(value: Decimal, decimals: int = 8) -> str:
    """Format quantity with appropriate precision."""
    return f"{float(value):,.{decimals}f}".rstrip("0").rstrip(".")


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
