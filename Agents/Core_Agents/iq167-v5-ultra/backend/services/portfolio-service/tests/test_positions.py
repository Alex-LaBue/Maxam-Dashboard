"""
Position Tests

Unit tests for position management.
"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.models import (
    AssetClass,
    Position,
    PositionCreate,
    PositionSide,
    PositionSummary,
    PositionUpdate,
)


class TestPositionCreate:
    """Tests for position creation."""
    
    def test_create_long_position(self, position_create_data):
        """Test creating a long position."""
        assert position_create_data.symbol == "SOL"
        assert position_create_data.asset_class == AssetClass.CRYPTO
        assert position_create_data.side == PositionSide.LONG
        assert position_create_data.quantity == Decimal("1000")
        assert position_create_data.entry_price == Decimal("100.50")
    
    def test_create_short_position(self):
        """Test creating a short position."""
        data = PositionCreate(
            symbol="BTC",
            asset_class=AssetClass.CRYPTO,
            side=PositionSide.SHORT,
            quantity=Decimal("1"),
            entry_price=Decimal("45000"),
        )
        
        assert data.side == PositionSide.SHORT
        assert data.quantity == Decimal("1")
    
    def test_position_with_metadata(self):
        """Test position with full metadata."""
        data = PositionCreate(
            symbol="SPY",
            asset_class=AssetClass.EQUITY,
            asset_subclass="etf",
            side=PositionSide.LONG,
            quantity=Decimal("100"),
            entry_price=Decimal("450"),
            sector="Technology",
            exchange="NYSE",
            custodian="IBKR",
        )
        
        assert data.asset_class == AssetClass.EQUITY
        assert data.asset_subclass == "etf"
        assert data.sector == "Technology"
        assert data.exchange == "NYSE"
        assert data.custodian == "IBKR"


class TestPositionModel:
    """Tests for Position model."""
    
    def test_position_attributes(self, sample_position):
        """Test position attributes."""
        assert sample_position.symbol == "SOL"
        assert sample_position.asset_class == "crypto"
        assert sample_position.side == "long"
        assert sample_position.is_open is True
    
    def test_position_pnl_calculation(self, sample_position):
        """Test P&L values."""
        assert sample_position.market_value == Decimal("125750")
        assert sample_position.cost_basis == Decimal("100500")
        assert sample_position.unrealized_pnl == Decimal("25250")
    
    def test_position_serialization(self, sample_position):
        """Test position JSON serialization."""
        data = sample_position.model_dump(mode="json")
        
        assert data["symbol"] == "SOL"
        assert isinstance(data["id"], str)
        assert isinstance(data["quantity"], float)


class TestPositionPnL:
    """Tests for position P&L calculations."""
    
    def test_profitable_position(self):
        """Test profitable position P&L."""
        position = Position(
            id=uuid4(),
            portfolio_id=uuid4(),
            symbol="SOL",
            asset_class="crypto",
            side="long",
            quantity=Decimal("100"),
            average_entry_price=Decimal("100"),
            current_price=Decimal("150"),
            market_value=Decimal("15000"),
            cost_basis=Decimal("10000"),
            unrealized_pnl=Decimal("5000"),
            unrealized_pnl_pct=Decimal("50"),
            realized_pnl=Decimal("0"),
            weight_pct=Decimal("10"),
            is_open=True,
            opened_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        
        assert position.unrealized_pnl > 0
        assert position.unrealized_pnl_pct == Decimal("50")
    
    def test_losing_position(self):
        """Test losing position P&L."""
        position = Position(
            id=uuid4(),
            portfolio_id=uuid4(),
            symbol="ETH",
            asset_class="crypto",
            side="long",
            quantity=Decimal("10"),
            average_entry_price=Decimal("3000"),
            current_price=Decimal("2500"),
            market_value=Decimal("25000"),
            cost_basis=Decimal("30000"),
            unrealized_pnl=Decimal("-5000"),
            unrealized_pnl_pct=Decimal("-16.67"),
            realized_pnl=Decimal("0"),
            weight_pct=Decimal("8"),
            is_open=True,
            opened_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        
        assert position.unrealized_pnl < 0
        assert position.unrealized_pnl_pct < 0


class TestPositionSummary:
    """Tests for PositionSummary."""
    
    def test_position_summary(self, sample_position):
        """Test creating position summary."""
        summary = PositionSummary(
            id=sample_position.id,
            symbol=sample_position.symbol,
            asset_class=sample_position.asset_class,
            side=sample_position.side,
            quantity=sample_position.quantity,
            current_price=sample_position.current_price,
            market_value=sample_position.market_value,
            unrealized_pnl=sample_position.unrealized_pnl,
            unrealized_pnl_pct=sample_position.unrealized_pnl_pct,
            weight_pct=sample_position.weight_pct,
        )
        
        assert summary.symbol == "SOL"
        assert summary.market_value == sample_position.market_value


class TestAssetClasses:
    """Tests for different asset classes."""
    
    @pytest.mark.parametrize("asset_class,symbol", [
        (AssetClass.CRYPTO, "SOL"),
        (AssetClass.EQUITY, "AAPL"),
        (AssetClass.FIXED_INCOME, "TLT"),
        (AssetClass.COMMODITY, "GLD"),
        (AssetClass.DERIVATIVE, "BTC-PERP"),
        (AssetClass.REIT, "VNQ"),
    ])
    def test_asset_class_positions(self, asset_class, symbol):
        """Test positions for each asset class."""
        data = PositionCreate(
            symbol=symbol,
            asset_class=asset_class,
            side=PositionSide.LONG,
            quantity=Decimal("100"),
            entry_price=Decimal("100"),
        )
        
        assert data.asset_class == asset_class
        assert data.symbol == symbol


class TestPositionWeight:
    """Tests for position weight calculations."""
    
    def test_weight_calculation(self, sample_positions):
        """Test weight percentages sum correctly."""
        total_weight = sum(p.weight_pct for p in sample_positions)
        # Weights should sum to 100% (allowing for rounding)
        assert Decimal("99") <= total_weight <= Decimal("101")
    
    def test_concentration(self, sample_positions):
        """Test position concentration."""
        max_weight = max(p.weight_pct for p in sample_positions)
        # SOL should have highest weight (50%)
        assert max_weight == Decimal("50")
