"""
Data Models

Domain models and DTOs for the Agent Service.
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

class AgentType(str, Enum):
    """Agent type enumeration."""
    SENTIMENT = "sentiment"
    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    LIQUIDITY = "liquidity"
    PORTFOLIO = "portfolio"
    RISK = "risk"
    MASTER = "master"


class AgentStatus(str, Enum):
    """Agent status enumeration."""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    DISABLED = "disabled"


class SignalDirection(str, Enum):
    """Trading signal direction."""
    LONG = "long"
    SHORT = "short"
    NEUTRAL = "neutral"
    CLOSE = "close"


class SignalStrength(str, Enum):
    """Signal strength level."""
    STRONG = "strong"
    MODERATE = "moderate"
    WEAK = "weak"


class AssetClass(str, Enum):
    """Asset class enumeration."""
    CRYPTO = "crypto"
    EQUITY = "equity"
    FIXED_INCOME = "fixed_income"
    COMMODITY = "commodity"
    DERIVATIVE = "derivative"


class RiskLevel(str, Enum):
    """Risk level enumeration."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# =============================================================================
# Signal Models
# =============================================================================

class AgentSignal(BaseModel):
    """Individual agent signal."""
    
    id: UUID = Field(default_factory=uuid4)
    agent_type: AgentType
    agent_id: str
    symbol: str
    direction: SignalDirection
    strength: SignalStrength
    confidence: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=-100.0, le=100.0)
    price_target: Optional[Decimal] = None
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    timeframe: Optional[str] = None
    reasoning: str
    factors: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None


class AggregatedSignal(BaseModel):
    """Aggregated signal from multiple agents."""
    
    id: UUID = Field(default_factory=uuid4)
    symbol: str
    direction: SignalDirection
    strength: SignalStrength
    confidence: float = Field(ge=0.0, le=1.0)
    composite_score: float = Field(ge=-100.0, le=100.0)
    agent_signals: List[AgentSignal]
    consensus_count: int
    dissent_count: int
    risk_adjusted_score: float
    recommended_size_pct: float
    reasoning: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class TradingDecision(BaseModel):
    """Final trading decision from Master Integration Agent."""
    
    id: UUID = Field(default_factory=uuid4)
    symbol: str
    action: str  # BUY, SELL, HOLD, CLOSE
    direction: SignalDirection
    confidence: float = Field(ge=0.0, le=1.0)
    position_size_pct: float
    position_size_usd: Optional[Decimal] = None
    entry_price: Optional[Decimal] = None
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    time_horizon: Optional[str] = None
    aggregated_signal: AggregatedSignal
    risk_assessment: Dict[str, Any]
    execution_strategy: str  # MARKET, LIMIT, TWAP, VWAP
    urgency: str  # HIGH, MEDIUM, LOW
    approved: bool = True
    approval_reason: str
    created_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Agent Analysis Models
# =============================================================================

class SentimentAnalysis(BaseModel):
    """Sentiment analysis result."""
    
    symbol: str
    overall_score: float = Field(ge=-100.0, le=100.0)
    social_score: float = Field(ge=-100.0, le=100.0)
    news_score: float = Field(ge=-100.0, le=100.0)
    onchain_score: float = Field(ge=-100.0, le=100.0)
    velocity: float  # Rate of sentiment change
    divergence: float  # Price vs sentiment divergence
    key_topics: List[str]
    key_influencers: List[str]
    news_summary: str
    confidence: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class FundamentalAnalysis(BaseModel):
    """Fundamental analysis result."""
    
    symbol: str
    fair_value_estimate: Decimal
    upside_pct: float
    quality_score: float = Field(ge=0.0, le=100.0)
    growth_score: float = Field(ge=0.0, le=100.0)
    value_score: float = Field(ge=0.0, le=100.0)
    tvl: Optional[Decimal] = None
    tvl_change_7d: Optional[float] = None
    protocol_revenue_30d: Optional[Decimal] = None
    active_users_30d: Optional[int] = None
    tokenomics_score: float = Field(ge=0.0, le=100.0)
    catalyst_events: List[str]
    risks: List[str]
    confidence: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class TechnicalAnalysis(BaseModel):
    """Technical analysis result."""
    
    symbol: str
    timeframe: str
    trend: str  # BULLISH, BEARISH, SIDEWAYS
    trend_strength: float = Field(ge=0.0, le=100.0)
    support_levels: List[Decimal]
    resistance_levels: List[Decimal]
    indicators: Dict[str, Any]  # SMA, EMA, RSI, MACD, etc.
    patterns: List[str]  # Chart patterns detected
    ml_prediction: Optional[float] = None
    ml_confidence: Optional[float] = None
    key_levels: Dict[str, Decimal]
    momentum_score: float = Field(ge=-100.0, le=100.0)
    confidence: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class LiquidityAnalysis(BaseModel):
    """Liquidity analysis result."""
    
    symbol: str
    bid_depth_usd: Decimal
    ask_depth_usd: Decimal
    spread_bps: float
    imbalance: float
    impact_1pct: float  # Slippage for 1% of daily volume
    impact_5pct: float
    recommended_venues: List[str]
    execution_strategy: str
    optimal_order_size_usd: Decimal
    liquidity_score: float = Field(ge=0.0, le=100.0)
    confidence: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PortfolioAnalysis(BaseModel):
    """Portfolio analysis result."""
    
    current_allocation: Dict[str, float]
    target_allocation: Dict[str, float]
    rebalance_trades: List[Dict[str, Any]]
    position_sizing: Dict[str, float]
    diversification_score: float
    concentration_risk: float
    correlation_matrix: Dict[str, Dict[str, float]]
    expected_return: float
    expected_volatility: float
    sharpe_ratio: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class RiskAnalysis(BaseModel):
    """Risk analysis result."""
    
    portfolio_var_1d: Decimal
    portfolio_cvar_1d: Decimal
    max_drawdown: float
    current_leverage: float
    margin_utilization: float
    position_risks: Dict[str, Dict[str, Any]]
    smart_contract_risks: Dict[str, float]
    counterparty_risks: Dict[str, float]
    overall_risk_level: RiskLevel
    risk_alerts: List[str]
    hedging_recommendations: List[Dict[str, Any]]
    approved_for_trading: bool
    risk_limits_breached: List[str]
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Agent State Models
# =============================================================================

class AgentState(BaseModel):
    """Agent runtime state."""
    
    agent_id: str
    agent_type: AgentType
    status: AgentStatus
    last_run: Optional[datetime] = None
    last_signal: Optional[datetime] = None
    signals_generated: int = 0
    errors_count: int = 0
    last_error: Optional[str] = None
    avg_latency_ms: float = 0.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


class OrchestratorState(BaseModel):
    """Orchestrator state."""
    
    status: str
    agents: List[AgentState]
    active_symbols: List[str]
    pending_decisions: int
    decisions_today: int
    signals_today: int
    last_cycle: Optional[datetime] = None
    next_cycle: Optional[datetime] = None
    uptime_secs: int


# =============================================================================
# API Request/Response Models
# =============================================================================

class AgentConfigUpdate(BaseModel):
    """Agent configuration update request."""
    
    enabled: Optional[bool] = None
    weight: Optional[float] = Field(None, ge=0.0, le=1.0)
    confidence_threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    parameters: Optional[Dict[str, Any]] = None


class SignalRequest(BaseModel):
    """Request for generating signals."""
    
    symbols: List[str]
    agent_types: Optional[List[AgentType]] = None
    force: bool = False


class DecisionRequest(BaseModel):
    """Request for generating trading decision."""
    
    symbol: str
    force: bool = False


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
