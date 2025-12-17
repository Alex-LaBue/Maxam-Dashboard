"""
Risk Service Data Models

Domain models and DTOs for risk management.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================

class RiskLevel(str, Enum):
    """Risk level classification."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertSeverity(str, Enum):
    """Alert severity level."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertType(str, Enum):
    """Risk alert type."""
    VAR_BREACH = "var_breach"
    CVAR_BREACH = "cvar_breach"
    DRAWDOWN_BREACH = "drawdown_breach"
    LEVERAGE_BREACH = "leverage_breach"
    CONCENTRATION_BREACH = "concentration_breach"
    COUNTERPARTY_BREACH = "counterparty_breach"
    MARGIN_CALL = "margin_call"
    LIQUIDATION_RISK = "liquidation_risk"
    SMART_CONTRACT_RISK = "smart_contract_risk"
    CORRELATION_SPIKE = "correlation_spike"


class LimitType(str, Enum):
    """Risk limit type."""
    VAR = "var"
    CVAR = "cvar"
    DRAWDOWN = "drawdown"
    LEVERAGE = "leverage"
    POSITION_SIZE = "position_size"
    SECTOR_CONCENTRATION = "sector_concentration"
    COUNTERPARTY = "counterparty"
    CORRELATION = "correlation"


class HedgeType(str, Enum):
    """Hedging strategy type."""
    DELTA_HEDGE = "delta_hedge"
    PORTFOLIO_INSURANCE = "portfolio_insurance"
    PAIRS_TRADE = "pairs_trade"
    OPTIONS_COLLAR = "options_collar"
    FUTURES_HEDGE = "futures_hedge"
    DIVERSIFICATION = "diversification"


class StressScenario(str, Enum):
    """Predefined stress test scenarios."""
    MARKET_CRASH_2008 = "market_crash_2008"
    COVID_CRASH_2020 = "covid_crash_2020"
    CRYPTO_WINTER_2022 = "crypto_winter_2022"
    FLASH_CRASH = "flash_crash"
    RATE_SHOCK = "rate_shock"
    LIQUIDITY_CRISIS = "liquidity_crisis"
    CORRELATION_BREAKDOWN = "correlation_breakdown"


# =============================================================================
# Position Models
# =============================================================================

class Position(BaseModel):
    """Trading position."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    symbol: str
    asset_class: str
    quantity: Decimal
    entry_price: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal = Decimal("0")
    weight_pct: float
    sector: Optional[str] = None
    exchange: Optional[str] = None
    custodian: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class PositionRisk(BaseModel):
    """Risk metrics for a position."""
    
    symbol: str
    position_id: UUID
    var_contribution: Decimal
    var_contribution_pct: float
    cvar_contribution: Decimal
    beta: float
    volatility_30d: float
    correlation_to_portfolio: float
    max_loss_1d: Decimal
    liquidity_score: float
    smart_contract_risk: Optional[float] = None
    counterparty_risk: Optional[float] = None


# =============================================================================
# VaR Models
# =============================================================================

class VaRResult(BaseModel):
    """Value at Risk calculation result."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    calculation_method: str  # parametric, historical, monte_carlo
    confidence_level: float
    holding_period_days: int
    
    # VaR Values
    var_amount: Decimal
    var_pct: float
    cvar_amount: Decimal
    cvar_pct: float
    
    # Additional Metrics
    expected_shortfall: Decimal
    portfolio_volatility: float
    portfolio_value: Decimal
    
    # Position Contributions
    position_contributions: List[PositionRisk] = []
    
    # Metadata
    lookback_days: int
    data_points: int
    calculated_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


class VaRBreakdown(BaseModel):
    """Detailed VaR breakdown by factor."""
    
    total_var: Decimal
    systematic_var: Decimal  # Market risk
    idiosyncratic_var: Decimal  # Asset-specific risk
    correlation_var: Decimal  # Correlation contribution
    
    # By Asset Class
    crypto_var: Decimal
    equity_var: Decimal
    fixed_income_var: Decimal
    commodity_var: Decimal
    derivative_var: Decimal


# =============================================================================
# Risk Limits Models
# =============================================================================

class RiskLimit(BaseModel):
    """Individual risk limit."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    limit_type: LimitType
    limit_value: float
    current_value: float
    utilization_pct: float
    breach_threshold_pct: float = 0.80
    is_breached: bool = False
    is_warning: bool = False
    description: str
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class RiskLimits(BaseModel):
    """Complete set of risk limits for a portfolio."""
    
    portfolio_id: str
    
    # VaR Limits
    max_var_pct: float
    current_var_pct: float
    var_utilization: float
    
    # CVaR Limits
    max_cvar_pct: float
    current_cvar_pct: float
    cvar_utilization: float
    
    # Drawdown Limits
    max_drawdown_pct: float
    current_drawdown_pct: float
    drawdown_utilization: float
    
    # Leverage Limits
    max_leverage: float
    current_leverage: float
    leverage_utilization: float
    
    # Concentration Limits
    max_position_pct: float
    max_position_current: float
    max_sector_pct: float
    max_sector_current: float
    max_counterparty_pct: float
    max_counterparty_current: float
    
    # Status
    limits: List[RiskLimit] = []
    breaches: List[str] = []
    warnings: List[str] = []
    overall_status: RiskLevel
    
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Alert Models
# =============================================================================

class RiskAlert(BaseModel):
    """Risk alert notification."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    alert_type: AlertType
    severity: AlertSeverity
    title: str
    message: str
    current_value: float
    threshold_value: float
    utilization_pct: float
    recommended_action: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    acknowledged: bool = False
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


# =============================================================================
# Hedging Models
# =============================================================================

class HedgeRecommendation(BaseModel):
    """Hedging recommendation."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    hedge_type: HedgeType
    target_exposure: str  # What risk to hedge
    hedge_instrument: str
    hedge_quantity: Decimal
    hedge_notional: Decimal
    expected_var_reduction: float
    expected_cost_pct: float
    effectiveness: float  # Hedge effectiveness ratio
    rationale: str
    urgency: str  # high, medium, low
    created_at: datetime = Field(default_factory=datetime.utcnow)
    valid_until: datetime


class HedgePosition(BaseModel):
    """Active hedge position."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    hedge_type: HedgeType
    instrument: str
    quantity: Decimal
    notional: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    hedged_exposure: str
    effectiveness: float
    opened_at: datetime
    expires_at: Optional[datetime] = None


# =============================================================================
# Stress Testing Models
# =============================================================================

class StressTestResult(BaseModel):
    """Stress test scenario result."""
    
    id: UUID = Field(default_factory=uuid4)
    portfolio_id: str
    scenario: StressScenario
    scenario_description: str
    
    # Impact
    portfolio_loss_pct: float
    portfolio_loss_amount: Decimal
    var_impact_pct: float
    
    # Position Impacts
    position_impacts: Dict[str, float] = {}  # symbol -> loss_pct
    worst_positions: List[str] = []
    
    # Recovery
    estimated_recovery_days: int
    liquidity_impact: str
    
    calculated_at: datetime = Field(default_factory=datetime.utcnow)


class StressTestSuite(BaseModel):
    """Complete stress test suite results."""
    
    portfolio_id: str
    scenarios_run: int
    worst_case_loss_pct: float
    worst_case_scenario: str
    average_loss_pct: float
    results: List[StressTestResult] = []
    recommendations: List[str] = []
    calculated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Greeks Models (for Derivatives)
# =============================================================================

class GreeksPosition(BaseModel):
    """Greeks for a derivatives position."""
    
    symbol: str
    position_id: UUID
    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float
    notional: Decimal


class PortfolioGreeks(BaseModel):
    """Aggregate portfolio Greeks."""
    
    portfolio_id: str
    total_delta: float
    total_gamma: float
    total_vega: float
    total_theta: float
    total_rho: float
    
    delta_equivalent_usd: Decimal
    gamma_pnl_1pct_move: Decimal
    vega_pnl_1vol_point: Decimal
    theta_daily_decay: Decimal
    
    position_greeks: List[GreeksPosition] = []
    calculated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Portfolio Risk Summary
# =============================================================================

class PortfolioRiskSummary(BaseModel):
    """Complete portfolio risk summary."""
    
    portfolio_id: str
    portfolio_value: Decimal
    
    # VaR Metrics
    var_1d_95: Decimal
    var_1d_99: Decimal
    cvar_1d_95: Decimal
    
    # Performance Metrics
    current_drawdown_pct: float
    max_drawdown_pct: float
    current_leverage: float
    sharpe_ratio: float
    sortino_ratio: float
    
    # Risk Level
    overall_risk_level: RiskLevel
    risk_score: float  # 0-100
    
    # Concentrations
    largest_position_pct: float
    largest_sector_pct: float
    largest_counterparty_pct: float
    
    # Limits Status
    limits_status: RiskLimits
    active_alerts: List[RiskAlert] = []
    
    # Hedging
    hedge_recommendations: List[HedgeRecommendation] = []
    active_hedges: List[HedgePosition] = []
    
    # Greeks (if applicable)
    portfolio_greeks: Optional[PortfolioGreeks] = None
    
    # Stress Tests
    stress_test_results: Optional[StressTestSuite] = None
    
    # Metadata
    positions_count: int
    asset_classes: List[str]
    calculated_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# API Request/Response Models
# =============================================================================

class VaRCalculationRequest(BaseModel):
    """Request for VaR calculation."""
    
    portfolio_id: str
    method: str = "parametric"  # parametric, historical, monte_carlo
    confidence_level: float = 0.95
    holding_period_days: int = 1
    include_contributions: bool = True


class StressTestRequest(BaseModel):
    """Request for stress testing."""
    
    portfolio_id: str
    scenarios: Optional[List[StressScenario]] = None
    custom_scenarios: Optional[List[Dict[str, Any]]] = None


class HedgeRequest(BaseModel):
    """Request for hedge recommendation."""
    
    portfolio_id: str
    target_var_reduction_pct: Optional[float] = None
    max_hedge_cost_pct: float = 0.02
    allowed_instruments: Optional[List[str]] = None


class LimitUpdateRequest(BaseModel):
    """Request to update risk limits."""
    
    portfolio_id: str
    limit_type: LimitType
    new_value: float
    reason: str


class AlertAcknowledgeRequest(BaseModel):
    """Request to acknowledge alert."""
    
    alert_id: UUID
    acknowledged_by: str
    notes: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response."""
    
    status: str
    service: str
    version: str
    timestamp: datetime


class ErrorResponse(BaseModel):
    """Error response."""
    
    error: str
    code: str
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
