"""
Portfolio Service Models

Pydantic schemas for request/response validation.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


# =============================================================================
# Enums
# =============================================================================

class PortfolioType(str, Enum):
    """Portfolio type enum."""
    TRADING = "trading"
    INVESTMENT = "investment"
    HEDGE = "hedge"
    PAPER = "paper"


class AssetClass(str, Enum):
    """Asset class enum."""
    CRYPTO = "crypto"
    EQUITY = "equity"
    FIXED_INCOME = "fixed_income"
    COMMODITY = "commodity"
    DERIVATIVE = "derivative"
    REIT = "reit"
    CASH = "cash"


class TransactionType(str, Enum):
    """Transaction type enum."""
    BUY = "buy"
    SELL = "sell"
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    FEE = "fee"
    DIVIDEND = "dividend"
    INTEREST = "interest"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"


class PositionSide(str, Enum):
    """Position side enum."""
    LONG = "long"
    SHORT = "short"


class PnLMethod(str, Enum):
    """P&L calculation method."""
    FIFO = "fifo"
    LIFO = "lifo"
    AVERAGE = "average"


class PeriodType(str, Enum):
    """Performance period type."""
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"
    ALL_TIME = "all_time"


# =============================================================================
# Base Models
# =============================================================================

class BaseSchema(BaseModel):
    """Base schema with common configuration."""
    
    class Config:
        from_attributes = True
        populate_by_name = True


# =============================================================================
# Portfolio Models
# =============================================================================

class PortfolioCreate(BaseSchema):
    """Portfolio creation request."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    portfolio_type: PortfolioType = PortfolioType.TRADING
    base_currency: str = Field(default="USD", max_length=10)
    initial_capital: Decimal = Field(default=Decimal("0"), ge=0)
    is_paper: bool = False
    management_fee_pct: Decimal = Field(default=Decimal("0.02"), ge=0, le=1)
    performance_fee_pct: Decimal = Field(default=Decimal("0.20"), ge=0, le=1)


class PortfolioUpdate(BaseSchema):
    """Portfolio update request."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    is_active: Optional[bool] = None
    management_fee_pct: Optional[Decimal] = Field(None, ge=0, le=1)
    performance_fee_pct: Optional[Decimal] = Field(None, ge=0, le=1)


class Portfolio(BaseSchema):
    """Portfolio response."""
    id: UUID
    name: str
    description: Optional[str] = None
    owner_id: UUID
    portfolio_type: str
    base_currency: str
    is_active: bool
    is_paper: bool
    initial_capital: Decimal
    current_nav: Decimal
    high_water_mark: Decimal
    management_fee_pct: Decimal
    performance_fee_pct: Decimal
    created_at: datetime
    updated_at: datetime


class PortfolioSummary(BaseSchema):
    """Portfolio summary with key metrics."""
    id: UUID
    name: str
    portfolio_type: str
    base_currency: str
    is_active: bool
    
    # NAV
    current_nav: Decimal
    initial_capital: Decimal
    high_water_mark: Decimal
    
    # P&L
    total_pnl: Decimal
    total_pnl_pct: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    
    # Positions
    positions_count: int
    positions_value: Decimal
    cash_balance: Decimal
    
    # Performance
    daily_return_pct: Optional[Decimal] = None
    weekly_return_pct: Optional[Decimal] = None
    monthly_return_pct: Optional[Decimal] = None
    
    updated_at: datetime


# =============================================================================
# Position Models
# =============================================================================

class PositionCreate(BaseSchema):
    """Position creation (internal use)."""
    symbol: str = Field(..., min_length=1, max_length=50)
    asset_class: AssetClass
    asset_subclass: Optional[str] = None
    side: PositionSide = PositionSide.LONG
    quantity: Decimal = Field(..., gt=0)
    entry_price: Decimal = Field(..., gt=0)
    sector: Optional[str] = None
    exchange: Optional[str] = None
    custodian: Optional[str] = None


class PositionUpdate(BaseSchema):
    """Position update request."""
    current_price: Optional[Decimal] = Field(None, gt=0)
    sector: Optional[str] = None
    exchange: Optional[str] = None
    custodian: Optional[str] = None


class Position(BaseSchema):
    """Position response."""
    id: UUID
    portfolio_id: UUID
    symbol: str
    asset_class: str
    asset_subclass: Optional[str] = None
    side: str
    quantity: Decimal
    average_entry_price: Decimal
    current_price: Decimal
    market_value: Decimal
    cost_basis: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_pct: Decimal
    realized_pnl: Decimal
    weight_pct: Decimal
    sector: Optional[str] = None
    exchange: Optional[str] = None
    custodian: Optional[str] = None
    is_open: bool
    opened_at: datetime
    closed_at: Optional[datetime] = None
    updated_at: datetime


class PositionSummary(BaseSchema):
    """Simplified position for lists."""
    id: UUID
    symbol: str
    asset_class: str
    side: str
    quantity: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_pct: Decimal
    weight_pct: Decimal


# =============================================================================
# Transaction Models
# =============================================================================

class TransactionCreate(BaseSchema):
    """Transaction creation request."""
    transaction_type: TransactionType
    symbol: Optional[str] = None
    side: Optional[PositionSide] = None
    quantity: Decimal = Field(default=Decimal("0"), ge=0)
    price: Decimal = Field(default=Decimal("0"), ge=0)
    amount: Optional[Decimal] = None  # Calculated if not provided
    fee: Decimal = Field(default=Decimal("0"), ge=0)
    order_id: Optional[UUID] = None
    external_id: Optional[str] = None
    exchange: Optional[str] = None
    notes: Optional[str] = None
    executed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Transaction(BaseSchema):
    """Transaction response."""
    id: UUID
    portfolio_id: UUID
    position_id: Optional[UUID] = None
    transaction_type: str
    symbol: Optional[str] = None
    side: Optional[str] = None
    quantity: Decimal
    price: Decimal
    amount: Decimal
    fee: Decimal
    net_amount: Decimal
    realized_pnl: Decimal
    order_id: Optional[UUID] = None
    external_id: Optional[str] = None
    exchange: Optional[str] = None
    notes: Optional[str] = None
    metadata: Dict[str, Any]
    executed_at: datetime
    created_at: datetime


class TransactionSummary(BaseSchema):
    """Simplified transaction for lists."""
    id: UUID
    transaction_type: str
    symbol: Optional[str] = None
    side: Optional[str] = None
    quantity: Decimal
    price: Decimal
    net_amount: Decimal
    realized_pnl: Decimal
    executed_at: datetime


# =============================================================================
# NAV Models
# =============================================================================

class NAVSnapshot(BaseSchema):
    """NAV snapshot."""
    portfolio_id: UUID
    nav: Decimal
    total_value: Decimal
    positions_value: Decimal
    cash_balance: Decimal
    positions_count: int
    daily_pnl: Decimal
    daily_pnl_pct: Decimal
    cumulative_pnl: Decimal
    cumulative_pnl_pct: Decimal
    recorded_at: datetime


class NAVHistory(BaseSchema):
    """NAV history response."""
    portfolio_id: UUID
    snapshots: List[NAVSnapshot]
    period_start: datetime
    period_end: datetime
    total_records: int


# =============================================================================
# P&L Models
# =============================================================================

class PnLBreakdown(BaseSchema):
    """P&L breakdown by category."""
    total_pnl: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    trading_pnl: Decimal
    fee_pnl: Decimal
    dividend_pnl: Decimal
    interest_pnl: Decimal


class PnLByAssetClass(BaseSchema):
    """P&L by asset class."""
    asset_class: str
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    pnl_pct: Decimal


class PnLBySymbol(BaseSchema):
    """P&L by symbol."""
    symbol: str
    asset_class: str
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    pnl_pct: Decimal
    trades_count: int


class PnLReport(BaseSchema):
    """Comprehensive P&L report."""
    portfolio_id: UUID
    period_start: datetime
    period_end: datetime
    
    # Summary
    total_pnl: Decimal
    total_pnl_pct: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    
    # Breakdown
    breakdown: PnLBreakdown
    by_asset_class: List[PnLByAssetClass]
    by_symbol: List[PnLBySymbol]
    
    # Fees
    total_fees_paid: Decimal
    management_fees: Decimal
    performance_fees: Decimal
    trading_fees: Decimal
    
    calculated_at: datetime


# =============================================================================
# Performance Models
# =============================================================================

class PerformanceMetrics(BaseSchema):
    """Performance metrics."""
    portfolio_id: UUID
    period_type: str
    period_start: datetime
    period_end: datetime
    
    # Returns
    total_return_pct: Decimal
    annualized_return_pct: Decimal
    
    # Risk metrics
    volatility: Decimal
    sharpe_ratio: Decimal
    sortino_ratio: Decimal
    max_drawdown_pct: Decimal
    current_drawdown_pct: Decimal
    
    # Win/Loss
    win_rate: Decimal
    profit_factor: Decimal
    average_win: Decimal
    average_loss: Decimal
    
    # Trade stats
    total_trades: int
    winning_trades: int
    losing_trades: int
    
    calculated_at: datetime


class PerformanceHistory(BaseSchema):
    """Performance over time."""
    portfolio_id: UUID
    metrics: List[PerformanceMetrics]


class ReturnSeries(BaseSchema):
    """Return time series."""
    dates: List[datetime]
    returns: List[Decimal]
    cumulative_returns: List[Decimal]


# =============================================================================
# Allocation Models
# =============================================================================

class AllocationItem(BaseSchema):
    """Single allocation item."""
    category: str
    value: Decimal
    weight_pct: Decimal
    pnl: Decimal
    pnl_pct: Decimal


class PortfolioAllocation(BaseSchema):
    """Portfolio allocation breakdown."""
    portfolio_id: UUID
    total_value: Decimal
    
    by_asset_class: List[AllocationItem]
    by_sector: List[AllocationItem]
    by_exchange: List[AllocationItem]
    by_custodian: List[AllocationItem]
    
    top_positions: List[PositionSummary]
    
    calculated_at: datetime


# =============================================================================
# Cash Models
# =============================================================================

class CashBalance(BaseSchema):
    """Cash balance."""
    portfolio_id: UUID
    currency: str
    balance: Decimal
    available: Decimal
    reserved: Decimal
    updated_at: datetime


class CashFlow(BaseSchema):
    """Cash flow entry."""
    id: UUID
    portfolio_id: UUID
    flow_type: str  # deposit, withdrawal, trading, fee, dividend
    amount: Decimal
    currency: str
    balance_after: Decimal
    reference_id: Optional[UUID] = None
    notes: Optional[str] = None
    executed_at: datetime


# =============================================================================
# Tax Lot Models
# =============================================================================

class TaxLot(BaseSchema):
    """Tax lot for cost basis tracking."""
    id: UUID
    position_id: UUID
    quantity: Decimal
    remaining_quantity: Decimal
    cost_per_unit: Decimal
    total_cost: Decimal
    is_closed: bool
    acquired_at: datetime
    closed_at: Optional[datetime] = None
    realized_pnl: Decimal


# =============================================================================
# API Request/Response Models
# =============================================================================

class DepositRequest(BaseSchema):
    """Deposit request."""
    amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", max_length=10)
    notes: Optional[str] = None
    external_id: Optional[str] = None


class WithdrawalRequest(BaseSchema):
    """Withdrawal request."""
    amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", max_length=10)
    notes: Optional[str] = None
    external_id: Optional[str] = None


class TradeRequest(BaseSchema):
    """Trade execution request."""
    symbol: str = Field(..., min_length=1, max_length=50)
    side: PositionSide
    quantity: Decimal = Field(..., gt=0)
    price: Decimal = Field(..., gt=0)
    asset_class: AssetClass = AssetClass.CRYPTO
    asset_subclass: Optional[str] = None
    fee: Decimal = Field(default=Decimal("0"), ge=0)
    order_id: Optional[UUID] = None
    exchange: Optional[str] = None
    executed_at: Optional[datetime] = None


class ClosePositionRequest(BaseSchema):
    """Close position request."""
    quantity: Optional[Decimal] = None  # None = close all
    price: Decimal = Field(..., gt=0)
    fee: Decimal = Field(default=Decimal("0"), ge=0)
    order_id: Optional[UUID] = None


class RebalanceRequest(BaseSchema):
    """Rebalance request."""
    target_allocations: Dict[str, Decimal]  # symbol -> target weight
    execute: bool = False  # If True, execute trades


class RebalanceResult(BaseSchema):
    """Rebalance result."""
    portfolio_id: UUID
    current_allocations: Dict[str, Decimal]
    target_allocations: Dict[str, Decimal]
    required_trades: List[Dict[str, Any]]
    estimated_cost: Decimal
    executed: bool
    executed_trades: List[Transaction] = []


# =============================================================================
# Health/Status Models
# =============================================================================

class HealthResponse(BaseSchema):
    """Health check response."""
    status: str
    service: str = "portfolio-service"
    version: str = "5.0.0"
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseSchema):
    """Error response."""
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PaginatedResponse(BaseSchema):
    """Paginated response wrapper."""
    items: List[Any]
    total: int
    page: int
    page_size: int
    total_pages: int
