"""
Portfolio Tests

Unit tests for portfolio management.
"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.models import (
    Portfolio,
    PortfolioCreate,
    PortfolioSummary,
    PortfolioType,
    PortfolioUpdate,
)


class TestPortfolioCreate:
    """Tests for portfolio creation."""
    
    def test_create_valid_portfolio(self, portfolio_create_data):
        """Test creating a valid portfolio."""
        assert portfolio_create_data.name == "Test Portfolio"
        assert portfolio_create_data.portfolio_type == PortfolioType.TRADING
        assert portfolio_create_data.base_currency == "USD"
        assert portfolio_create_data.initial_capital == Decimal("1000000")
    
    def test_portfolio_defaults(self):
        """Test portfolio default values."""
        data = PortfolioCreate(name="Test")
        
        assert data.portfolio_type == PortfolioType.TRADING
        assert data.base_currency == "USD"
        assert data.initial_capital == Decimal("0")
        assert data.is_paper is False
        assert data.management_fee_pct == Decimal("0.02")
        assert data.performance_fee_pct == Decimal("0.20")
    
    def test_portfolio_with_custom_fees(self):
        """Test portfolio with custom fee structure."""
        data = PortfolioCreate(
            name="Custom Fees",
            management_fee_pct=Decimal("0.01"),
            performance_fee_pct=Decimal("0.15"),
        )
        
        assert data.management_fee_pct == Decimal("0.01")
        assert data.performance_fee_pct == Decimal("0.15")


class TestPortfolioModel:
    """Tests for Portfolio model."""
    
    def test_portfolio_attributes(self, sample_portfolio):
        """Test portfolio attributes."""
        assert sample_portfolio.name == "Test Portfolio"
        assert sample_portfolio.portfolio_type == "trading"
        assert sample_portfolio.is_active is True
        assert sample_portfolio.current_nav == Decimal("1150000")
    
    def test_portfolio_serialization(self, sample_portfolio):
        """Test portfolio JSON serialization."""
        data = sample_portfolio.model_dump(mode="json")
        
        assert data["name"] == "Test Portfolio"
        assert data["portfolio_type"] == "trading"
        assert isinstance(data["id"], str)
        assert isinstance(data["created_at"], str)


class TestPortfolioUpdate:
    """Tests for portfolio updates."""
    
    def test_partial_update(self):
        """Test partial portfolio update."""
        update = PortfolioUpdate(name="Updated Name")
        
        assert update.name == "Updated Name"
        assert update.description is None
        assert update.is_active is None
    
    def test_full_update(self):
        """Test full portfolio update."""
        update = PortfolioUpdate(
            name="Updated Name",
            description="Updated description",
            is_active=False,
            management_fee_pct=Decimal("0.015"),
        )
        
        assert update.name == "Updated Name"
        assert update.description == "Updated description"
        assert update.is_active is False
        assert update.management_fee_pct == Decimal("0.015")


class TestPortfolioSummary:
    """Tests for portfolio summary."""
    
    def test_portfolio_summary_calculation(self, sample_portfolio):
        """Test portfolio summary metrics."""
        summary = PortfolioSummary(
            id=sample_portfolio.id,
            name=sample_portfolio.name,
            portfolio_type=sample_portfolio.portfolio_type,
            base_currency=sample_portfolio.base_currency,
            is_active=sample_portfolio.is_active,
            current_nav=Decimal("1150000"),
            initial_capital=Decimal("1000000"),
            high_water_mark=Decimal("1200000"),
            total_pnl=Decimal("150000"),
            total_pnl_pct=Decimal("15"),
            unrealized_pnl=Decimal("100000"),
            realized_pnl=Decimal("50000"),
            positions_count=5,
            positions_value=Decimal("1100000"),
            cash_balance=Decimal("50000"),
            updated_at=datetime.utcnow(),
        )
        
        assert summary.total_pnl == Decimal("150000")
        assert summary.total_pnl_pct == Decimal("15")
        assert summary.positions_count == 5


class TestPortfolioTypes:
    """Tests for different portfolio types."""
    
    def test_trading_portfolio(self):
        """Test trading portfolio type."""
        data = PortfolioCreate(
            name="Trading",
            portfolio_type=PortfolioType.TRADING,
        )
        assert data.portfolio_type == PortfolioType.TRADING
    
    def test_investment_portfolio(self):
        """Test investment portfolio type."""
        data = PortfolioCreate(
            name="Investment",
            portfolio_type=PortfolioType.INVESTMENT,
        )
        assert data.portfolio_type == PortfolioType.INVESTMENT
    
    def test_hedge_portfolio(self):
        """Test hedge portfolio type."""
        data = PortfolioCreate(
            name="Hedge",
            portfolio_type=PortfolioType.HEDGE,
        )
        assert data.portfolio_type == PortfolioType.HEDGE
    
    def test_paper_portfolio(self):
        """Test paper trading portfolio."""
        data = PortfolioCreate(
            name="Paper Trading",
            is_paper=True,
        )
        assert data.is_paper is True
