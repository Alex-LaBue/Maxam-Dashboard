"""
Utility Tests

Unit tests for utility functions.
"""

import pytest
from datetime import timedelta
from decimal import Decimal

from src.utils import (
    parse_timeframe,
    timeframe_to_seconds,
    is_crypto_symbol,
    parse_symbol,
    normalize_symbol,
    calculate_pct_change,
    normalize_score,
    weighted_average,
    format_decimal,
    format_percentage,
    format_currency,
    truncate_string,
    validate_range,
)


class TestTimeframeUtils:
    """Tests for timeframe utilities."""
    
    def test_parse_timeframe_seconds(self):
        """Test parsing seconds timeframe."""
        assert parse_timeframe("30s") == timedelta(seconds=30)
    
    def test_parse_timeframe_minutes(self):
        """Test parsing minutes timeframe."""
        assert parse_timeframe("5m") == timedelta(minutes=5)
        assert parse_timeframe("15m") == timedelta(minutes=15)
    
    def test_parse_timeframe_hours(self):
        """Test parsing hours timeframe."""
        assert parse_timeframe("1h") == timedelta(hours=1)
        assert parse_timeframe("4h") == timedelta(hours=4)
    
    def test_parse_timeframe_days(self):
        """Test parsing days timeframe."""
        assert parse_timeframe("1d") == timedelta(days=1)
    
    def test_timeframe_to_seconds(self):
        """Test timeframe to seconds conversion."""
        assert timeframe_to_seconds("1m") == 60
        assert timeframe_to_seconds("1h") == 3600
        assert timeframe_to_seconds("1d") == 86400
    
    def test_invalid_timeframe(self):
        """Test invalid timeframe raises error."""
        with pytest.raises(ValueError):
            parse_timeframe("1x")


class TestSymbolUtils:
    """Tests for symbol utilities."""
    
    def test_is_crypto_symbol(self):
        """Test crypto symbol detection."""
        assert is_crypto_symbol("BTC/USDT") is True
        assert is_crypto_symbol("SOL/USDC") is True
        assert is_crypto_symbol("ETH-USD") is True
    
    def test_parse_symbol_slash(self):
        """Test parsing symbol with slash."""
        base, quote = parse_symbol("SOL/USDT")
        assert base == "SOL"
        assert quote == "USDT"
    
    def test_parse_symbol_hyphen(self):
        """Test parsing symbol with hyphen."""
        base, quote = parse_symbol("BTC-USD")
        assert base == "BTC"
        assert quote == "USD"
    
    def test_normalize_symbol(self):
        """Test symbol normalization."""
        assert normalize_symbol("sol/usdt", "slash") == "SOL/USDT"
        assert normalize_symbol("BTC-USD", "hyphen") == "BTC-USD"
        assert normalize_symbol("eth/usdc", "concat") == "ETHUSDC"


class TestCalculationUtils:
    """Tests for calculation utilities."""
    
    def test_calculate_pct_change(self):
        """Test percentage change calculation."""
        assert calculate_pct_change(100, 110) == 10.0
        assert calculate_pct_change(100, 90) == -10.0
        assert calculate_pct_change(0, 100) == 0.0
    
    def test_normalize_score(self):
        """Test score normalization."""
        assert normalize_score(50, 0, 100) == 50.0
        assert normalize_score(0, 0, 100) == 0.0
        assert normalize_score(100, 0, 100) == 100.0
        assert normalize_score(150, 0, 100) == 100.0  # Clamped
        assert normalize_score(-50, 0, 100) == 0.0  # Clamped
    
    def test_weighted_average(self):
        """Test weighted average calculation."""
        values = [10, 20, 30]
        weights = [1, 2, 1]
        
        # (10*1 + 20*2 + 30*1) / 4 = 80/4 = 20
        assert weighted_average(values, weights) == 20.0
    
    def test_weighted_average_equal_weights(self):
        """Test weighted average with equal weights."""
        values = [10, 20, 30]
        
        # Simple average
        assert weighted_average(values) == 20.0
    
    def test_validate_range(self):
        """Test range validation."""
        assert validate_range(50, 0, 100, "test") == 50
        assert validate_range(-10, 0, 100, "test") == 0
        assert validate_range(150, 0, 100, "test") == 100


class TestFormattingUtils:
    """Tests for formatting utilities."""
    
    def test_format_decimal(self):
        """Test decimal formatting."""
        assert format_decimal(123.456, 2) == "123.46"
        assert format_decimal(Decimal("123.456"), 2) == "123.46"
    
    def test_format_percentage(self):
        """Test percentage formatting."""
        assert format_percentage(12.345, 2) == "12.35%"
        assert format_percentage(-5.5, 1) == "-5.5%"
    
    def test_format_currency(self):
        """Test currency formatting."""
        assert format_currency(1234.56) == "$1,234.56"
        assert format_currency(1000000) == "$1,000,000.00"
    
    def test_truncate_string(self):
        """Test string truncation."""
        long_string = "This is a very long string that should be truncated"
        
        truncated = truncate_string(long_string, 20)
        assert len(truncated) == 20
        assert truncated.endswith("...")
        
        short_string = "Short"
        assert truncate_string(short_string, 20) == "Short"
