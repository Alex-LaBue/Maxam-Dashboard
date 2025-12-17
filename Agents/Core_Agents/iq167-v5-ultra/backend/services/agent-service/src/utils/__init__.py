"""
Utility functions and helpers for the Agent Service.
"""

import hashlib
import json
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, TypeVar, Union
from uuid import UUID

import structlog

logger = structlog.get_logger(__name__)

T = TypeVar("T")


# =============================================================================
# JSON Serialization Helpers
# =============================================================================

class CustomJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder for complex types."""
    
    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, UUID):
            return str(obj)
        if hasattr(obj, "model_dump"):
            return obj.model_dump()
        if hasattr(obj, "__dict__"):
            return obj.__dict__
        return super().default(obj)


def json_dumps(obj: Any) -> str:
    """Serialize object to JSON string."""
    return json.dumps(obj, cls=CustomJSONEncoder)


def json_loads(s: str) -> Any:
    """Deserialize JSON string to object."""
    return json.loads(s)


# =============================================================================
# Time Utilities
# =============================================================================

def utc_now() -> datetime:
    """Get current UTC datetime."""
    return datetime.utcnow()


def parse_timeframe(timeframe: str) -> timedelta:
    """Parse timeframe string to timedelta."""
    unit = timeframe[-1].lower()
    value = int(timeframe[:-1])
    
    if unit == "s":
        return timedelta(seconds=value)
    elif unit == "m":
        return timedelta(minutes=value)
    elif unit == "h":
        return timedelta(hours=value)
    elif unit == "d":
        return timedelta(days=value)
    elif unit == "w":
        return timedelta(weeks=value)
    else:
        raise ValueError(f"Invalid timeframe unit: {unit}")


def timeframe_to_seconds(timeframe: str) -> int:
    """Convert timeframe string to seconds."""
    return int(parse_timeframe(timeframe).total_seconds())


def is_market_hours(symbol: str) -> bool:
    """Check if market is open for a symbol."""
    # Crypto markets are 24/7
    if is_crypto_symbol(symbol):
        return True
    
    # TradFi market hours (simplified)
    now = datetime.utcnow()
    # NYSE hours: 14:30 - 21:00 UTC
    if 14 <= now.hour < 21:
        return now.weekday() < 5
    
    return False


# =============================================================================
# Symbol Utilities
# =============================================================================

def is_crypto_symbol(symbol: str) -> bool:
    """Check if symbol is cryptocurrency."""
    crypto_quotes = ["USDT", "USDC", "USD", "BTC", "ETH", "SOL"]
    base, quote = parse_symbol(symbol)
    return quote.upper() in crypto_quotes or base.upper() in ["BTC", "ETH", "SOL", "BNB", "XRP", "ADA"]


def parse_symbol(symbol: str) -> tuple[str, str]:
    """Parse trading symbol into base and quote."""
    if "/" in symbol:
        parts = symbol.split("/")
    elif "-" in symbol:
        parts = symbol.split("-")
    else:
        # Assume last 3-4 chars are quote
        if symbol.endswith("USDT"):
            parts = [symbol[:-4], "USDT"]
        elif symbol.endswith("USDC"):
            parts = [symbol[:-4], "USDC"]
        elif symbol.endswith("USD"):
            parts = [symbol[:-3], "USD"]
        else:
            parts = [symbol, "USD"]
    
    return parts[0], parts[1] if len(parts) > 1 else "USD"


def normalize_symbol(symbol: str, format: str = "slash") -> str:
    """Normalize symbol to specified format."""
    base, quote = parse_symbol(symbol)
    
    if format == "slash":
        return f"{base.upper()}/{quote.upper()}"
    elif format == "hyphen":
        return f"{base.upper()}-{quote.upper()}"
    elif format == "concat":
        return f"{base.upper()}{quote.upper()}"
    else:
        return symbol


# =============================================================================
# Calculation Utilities
# =============================================================================

def calculate_pct_change(old_value: float, new_value: float) -> float:
    """Calculate percentage change."""
    if old_value == 0:
        return 0.0
    return ((new_value - old_value) / old_value) * 100


def normalize_score(value: float, min_val: float, max_val: float) -> float:
    """Normalize value to 0-100 range."""
    if max_val == min_val:
        return 50.0
    normalized = (value - min_val) / (max_val - min_val) * 100
    return max(0, min(100, normalized))


def weighted_average(values: List[float], weights: Optional[List[float]] = None) -> float:
    """Calculate weighted average."""
    if not values:
        return 0.0
    
    if weights is None:
        return sum(values) / len(values)
    
    if len(values) != len(weights):
        raise ValueError("Values and weights must have same length")
    
    total_weight = sum(weights)
    if total_weight == 0:
        return 0.0
    
    return sum(v * w for v, w in zip(values, weights)) / total_weight


def exponential_moving_average(
    values: List[float],
    period: int,
    smoothing: float = 2.0,
) -> float:
    """Calculate exponential moving average."""
    if not values or period <= 0:
        return 0.0
    
    multiplier = smoothing / (period + 1)
    ema = values[0]
    
    for value in values[1:]:
        ema = (value - ema) * multiplier + ema
    
    return ema


# =============================================================================
# Hashing and Validation
# =============================================================================

def generate_hash(*args: Any) -> str:
    """Generate SHA256 hash from arguments."""
    content = "|".join(str(arg) for arg in args)
    return hashlib.sha256(content.encode()).hexdigest()


def validate_range(value: float, min_val: float, max_val: float, name: str = "value") -> float:
    """Validate and clamp value to range."""
    if value < min_val:
        logger.warning(f"{name} below minimum, clamping", value=value, min=min_val)
        return min_val
    if value > max_val:
        logger.warning(f"{name} above maximum, clamping", value=value, max=max_val)
        return max_val
    return value


# =============================================================================
# Retry Utilities
# =============================================================================

async def retry_async(
    func,
    max_retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple = (Exception,),
):
    """Retry async function with exponential backoff."""
    import asyncio
    
    last_exception = None
    
    for attempt in range(max_retries):
        try:
            return await func()
        except exceptions as e:
            last_exception = e
            if attempt < max_retries - 1:
                wait_time = delay * (backoff ** attempt)
                logger.warning(
                    "Retrying after error",
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    wait_time=wait_time,
                    error=str(e),
                )
                await asyncio.sleep(wait_time)
    
    raise last_exception


# =============================================================================
# Formatting Utilities
# =============================================================================

def format_decimal(value: Union[float, Decimal], decimals: int = 2) -> str:
    """Format decimal to string with specified precision."""
    if isinstance(value, float):
        value = Decimal(str(value))
    return f"{value:.{decimals}f}"


def format_percentage(value: float, decimals: int = 2) -> str:
    """Format value as percentage string."""
    return f"{value:.{decimals}f}%"


def format_currency(value: Union[float, Decimal], currency: str = "USD") -> str:
    """Format value as currency string."""
    if isinstance(value, Decimal):
        value = float(value)
    
    if currency == "USD":
        return f"${value:,.2f}"
    else:
        return f"{value:,.2f} {currency}"


def truncate_string(s: str, max_length: int = 100, suffix: str = "...") -> str:
    """Truncate string to maximum length."""
    if len(s) <= max_length:
        return s
    return s[:max_length - len(suffix)] + suffix
