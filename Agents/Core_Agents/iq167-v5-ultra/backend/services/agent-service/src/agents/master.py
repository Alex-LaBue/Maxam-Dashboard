"""
Master Integration Agent

Synthesizes outputs from all specialized agents, resolves conflicts,
computes final confidence scores, and dispatches trading decisions.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

import numpy as np
import structlog

from src.agents.base import BaseAgent
from src.models import (
    AgentSignal,
    AgentType,
    AggregatedSignal,
    TradingDecision,
    SignalDirection,
    SignalStrength,
    RiskLevel,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class MasterIntegrationAgent(BaseAgent):
    """
    Master Integration Agent
    
    Responsibilities:
    - Aggregate signals from all specialized agents
    - Resolve conflicting signals
    - Apply confidence weighting
    - Risk-adjust final decisions
    - Dispatch execution commands
    """
    
    # Agent weights for signal aggregation
    AGENT_WEIGHTS = {
        AgentType.TECHNICAL: 0.30,
        AgentType.SENTIMENT: 0.25,
        AgentType.FUNDAMENTAL: 0.20,
        AgentType.LIQUIDITY: 0.15,
        AgentType.PORTFOLIO: 0.05,
        AgentType.RISK: 0.05,  # Risk has veto, not high weight
    }
    
    # Confidence thresholds for different actions
    THRESHOLDS = {
        "large_position": 0.85,
        "medium_position": 0.70,
        "small_position": 0.60,
        "position_increase": 0.75,
        "position_reduction": 0.50,
        "emergency_exit": 0.40,
    }
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.MASTER,
            name="Master Integration Agent",
            weight=1.0,  # Master agent's output is the final decision
            confidence_threshold=0.55,
        )
        
        self.consensus_required = settings.agent_consensus_required
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        This method is called differently for Master agent.
        It receives pre-computed signals from other agents.
        """
        # Master agent doesn't do independent analysis
        # It synthesizes other agent outputs
        return {}
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """
        Generate final trading signal from aggregated inputs.
        """
        # This is handled by synthesize_decision instead
        return None
    
    async def synthesize_decision(
        self,
        symbol: str,
        agent_signals: List[AgentSignal],
        market_data: Dict[str, Any],
    ) -> Optional[TradingDecision]:
        """
        Synthesize final trading decision from all agent signals.
        
        Args:
            symbol: Trading symbol
            agent_signals: List of signals from specialized agents
            market_data: Current market data
            
        Returns:
            TradingDecision if action warranted, None otherwise
        """
        if not agent_signals:
            logger.debug("No agent signals to synthesize", symbol=symbol)
            return None
        
        # Check for risk agent veto
        risk_signal = next(
            (s for s in agent_signals if s.agent_type == AgentType.RISK),
            None
        )
        
        if risk_signal and risk_signal.direction == SignalDirection.CLOSE:
            # Risk agent veto - emergency exit
            logger.warning(
                "Risk agent veto triggered",
                symbol=symbol,
                reason=risk_signal.reasoning,
            )
            return self._create_emergency_decision(symbol, risk_signal, agent_signals)
        
        # Aggregate signals
        aggregated = self._aggregate_signals(symbol, agent_signals)
        
        # Check consensus
        if aggregated.consensus_count < self.consensus_required:
            logger.debug(
                "Insufficient consensus",
                symbol=symbol,
                consensus=aggregated.consensus_count,
                required=self.consensus_required,
            )
            return None
        
        # Check confidence threshold
        if aggregated.confidence < self.confidence_threshold:
            logger.debug(
                "Confidence below threshold",
                symbol=symbol,
                confidence=aggregated.confidence,
            )
            return None
        
        # Determine action and sizing
        action, position_size_pct = self._determine_action(aggregated)
        
        if action == "HOLD":
            return None
        
        # Calculate price targets
        entry_price = Decimal(str(market_data.get("price", 0)))
        stop_loss, take_profit = self._calculate_targets(aggregated, entry_price)
        
        # Determine execution strategy
        execution_strategy = self._determine_execution_strategy(aggregated, market_data)
        
        # Determine urgency
        urgency = self._determine_urgency(aggregated)
        
        # Final approval check
        approved, approval_reason = self._final_approval_check(
            aggregated, position_size_pct, risk_signal
        )
        
        decision = TradingDecision(
            symbol=symbol,
            action=action,
            direction=aggregated.direction,
            confidence=aggregated.confidence,
            position_size_pct=position_size_pct,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            time_horizon=self._determine_time_horizon(aggregated),
            aggregated_signal=aggregated,
            risk_assessment=self._compile_risk_assessment(risk_signal),
            execution_strategy=execution_strategy,
            urgency=urgency,
            approved=approved,
            approval_reason=approval_reason,
        )
        
        logger.info(
            "Trading decision generated",
            symbol=symbol,
            action=action,
            direction=aggregated.direction.value,
            confidence=aggregated.confidence,
            position_size=position_size_pct,
            approved=approved,
        )
        
        return decision
    
    def _aggregate_signals(
        self,
        symbol: str,
        signals: List[AgentSignal],
    ) -> AggregatedSignal:
        """Aggregate signals from multiple agents."""
        
        # Separate signals by direction
        long_signals = [s for s in signals if s.direction == SignalDirection.LONG]
        short_signals = [s for s in signals if s.direction == SignalDirection.SHORT]
        neutral_signals = [s for s in signals if s.direction == SignalDirection.NEUTRAL]
        
        # Calculate weighted scores
        weighted_score = 0
        total_weight = 0
        confidence_sum = 0
        
        for signal in signals:
            weight = self.AGENT_WEIGHTS.get(signal.agent_type, 0.1)
            weighted_score += signal.score * weight * signal.confidence
            total_weight += weight * signal.confidence
            confidence_sum += signal.confidence
        
        composite_score = weighted_score / total_weight if total_weight > 0 else 0
        avg_confidence = confidence_sum / len(signals) if signals else 0
        
        # Determine consensus
        if len(long_signals) > len(short_signals) + len(neutral_signals):
            direction = SignalDirection.LONG
            consensus_count = len(long_signals)
            dissent_count = len(short_signals)
        elif len(short_signals) > len(long_signals) + len(neutral_signals):
            direction = SignalDirection.SHORT
            consensus_count = len(short_signals)
            dissent_count = len(long_signals)
        else:
            direction = SignalDirection.NEUTRAL
            consensus_count = len(neutral_signals)
            dissent_count = max(len(long_signals), len(short_signals))
        
        # Determine strength
        abs_score = abs(composite_score)
        if abs_score > 70:
            strength = SignalStrength.STRONG
        elif abs_score > 40:
            strength = SignalStrength.MODERATE
        else:
            strength = SignalStrength.WEAK
        
        # Apply confidence penalty for dissent
        confidence = avg_confidence * (1 - dissent_count * 0.1)
        confidence = max(0, min(1, confidence))
        
        # Risk-adjusted score
        risk_signal = next(
            (s for s in signals if s.agent_type == AgentType.RISK),
            None
        )
        risk_adjustment = 1.0
        if risk_signal:
            # Reduce score if risk signal is negative
            if risk_signal.score < 0:
                risk_adjustment = 1 + risk_signal.score / 200  # 0.5 to 1.0
        
        risk_adjusted_score = composite_score * risk_adjustment
        
        # Calculate recommended position size
        recommended_size = self._calculate_position_size(
            composite_score, confidence, risk_adjusted_score
        )
        
        # Build reasoning
        reasoning = self._build_reasoning(signals, direction, confidence)
        
        return AggregatedSignal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            composite_score=composite_score,
            agent_signals=signals,
            consensus_count=consensus_count,
            dissent_count=dissent_count,
            risk_adjusted_score=risk_adjusted_score,
            recommended_size_pct=recommended_size,
            reasoning=reasoning,
        )
    
    def _determine_action(
        self,
        aggregated: AggregatedSignal,
    ) -> tuple[str, float]:
        """Determine trading action and position size."""
        
        direction = aggregated.direction
        confidence = aggregated.confidence
        score = abs(aggregated.composite_score)
        
        if direction == SignalDirection.NEUTRAL:
            return "HOLD", 0.0
        
        # Size based on confidence and score
        base_size = aggregated.recommended_size_pct
        
        if direction == SignalDirection.LONG:
            action = "BUY"
        elif direction == SignalDirection.SHORT:
            action = "SELL"
        elif direction == SignalDirection.CLOSE:
            action = "CLOSE"
            base_size = 1.0  # Close entire position
        else:
            return "HOLD", 0.0
        
        return action, base_size
    
    def _calculate_position_size(
        self,
        score: float,
        confidence: float,
        risk_adjusted_score: float,
    ) -> float:
        """Calculate recommended position size percentage."""
        
        # Base size from score
        abs_score = abs(score)
        
        if abs_score > 70 and confidence > self.THRESHOLDS["large_position"]:
            base_size = 0.10  # 10% of portfolio
        elif abs_score > 50 and confidence > self.THRESHOLDS["medium_position"]:
            base_size = 0.05  # 5% of portfolio
        elif abs_score > 30 and confidence > self.THRESHOLDS["small_position"]:
            base_size = 0.02  # 2% of portfolio
        else:
            base_size = 0.01  # 1% minimum
        
        # Adjust for confidence
        size = base_size * confidence
        
        # Apply risk adjustment
        risk_factor = abs(risk_adjusted_score) / max(abs_score, 1)
        size *= risk_factor
        
        # Cap at maximum position size
        max_size = settings.portfolio_max_position_pct
        return min(size, max_size)
    
    def _calculate_targets(
        self,
        aggregated: AggregatedSignal,
        entry_price: Decimal,
    ) -> tuple[Optional[Decimal], Optional[Decimal]]:
        """Calculate stop loss and take profit levels."""
        
        if entry_price <= 0:
            return None, None
        
        # Get targets from agent signals if available
        stop_losses = [
            s.stop_loss for s in aggregated.agent_signals
            if s.stop_loss is not None
        ]
        take_profits = [
            s.take_profit for s in aggregated.agent_signals
            if s.take_profit is not None
        ]
        
        # Use median if multiple suggestions
        if stop_losses:
            stop_loss = Decimal(str(np.median([float(sl) for sl in stop_losses])))
        else:
            # Default 5% stop loss
            multiplier = Decimal("0.95") if aggregated.direction == SignalDirection.LONG else Decimal("1.05")
            stop_loss = entry_price * multiplier
        
        if take_profits:
            take_profit = Decimal(str(np.median([float(tp) for tp in take_profits])))
        else:
            # Default 10% take profit
            multiplier = Decimal("1.10") if aggregated.direction == SignalDirection.LONG else Decimal("0.90")
            take_profit = entry_price * multiplier
        
        return stop_loss, take_profit
    
    def _determine_execution_strategy(
        self,
        aggregated: AggregatedSignal,
        market_data: Dict[str, Any],
    ) -> str:
        """Determine execution strategy."""
        
        # Get liquidity agent's recommendation
        liquidity_signal = next(
            (s for s in aggregated.agent_signals if s.agent_type == AgentType.LIQUIDITY),
            None
        )
        
        if liquidity_signal and "execution_strategy" in liquidity_signal.factors:
            return liquidity_signal.factors["execution_strategy"]
        
        # Default based on urgency and size
        if aggregated.strength == SignalStrength.STRONG:
            return "MARKET"
        elif aggregated.recommended_size_pct > 0.05:
            return "TWAP"
        else:
            return "LIMIT"
    
    def _determine_urgency(self, aggregated: AggregatedSignal) -> str:
        """Determine execution urgency."""
        
        if aggregated.strength == SignalStrength.STRONG and aggregated.confidence > 0.8:
            return "HIGH"
        elif aggregated.strength == SignalStrength.MODERATE:
            return "MEDIUM"
        else:
            return "LOW"
    
    def _determine_time_horizon(self, aggregated: AggregatedSignal) -> str:
        """Determine time horizon for the trade."""
        
        # Get most common timeframe from signals
        timeframes = [
            s.timeframe for s in aggregated.agent_signals
            if s.timeframe
        ]
        
        if not timeframes:
            return "4h"
        
        # Return most common
        from collections import Counter
        return Counter(timeframes).most_common(1)[0][0]
    
    def _final_approval_check(
        self,
        aggregated: AggregatedSignal,
        position_size: float,
        risk_signal: Optional[AgentSignal],
    ) -> tuple[bool, str]:
        """Final approval check before execution."""
        
        # Check risk agent
        if risk_signal:
            factors = risk_signal.factors or {}
            if not factors.get("approved_for_trading", True):
                return False, f"Risk limits breached: {factors.get('limits_breached', [])}"
        
        # Check minimum consensus
        if aggregated.consensus_count < self.consensus_required:
            return False, f"Insufficient consensus: {aggregated.consensus_count}/{self.consensus_required}"
        
        # Check minimum confidence
        if aggregated.confidence < self.confidence_threshold:
            return False, f"Low confidence: {aggregated.confidence:.2f}"
        
        # Check for high dissent
        if aggregated.dissent_count >= aggregated.consensus_count:
            return False, "High dissent among agents"
        
        return True, "All checks passed"
    
    def _compile_risk_assessment(
        self,
        risk_signal: Optional[AgentSignal],
    ) -> Dict[str, Any]:
        """Compile risk assessment from risk agent signal."""
        
        if not risk_signal:
            return {"available": False}
        
        factors = risk_signal.factors or {}
        
        return {
            "available": True,
            "overall_risk_level": factors.get("overall_risk_level", "unknown"),
            "var_1d": factors.get("var_1d"),
            "max_drawdown": factors.get("max_drawdown"),
            "current_leverage": factors.get("current_leverage"),
            "approved_for_trading": factors.get("approved_for_trading", True),
            "risk_alerts": factors.get("risk_alerts", []),
        }
    
    def _build_reasoning(
        self,
        signals: List[AgentSignal],
        direction: SignalDirection,
        confidence: float,
    ) -> str:
        """Build human-readable reasoning for the decision."""
        
        parts = []
        
        # Direction summary
        if direction == SignalDirection.LONG:
            parts.append("Bullish consensus")
        elif direction == SignalDirection.SHORT:
            parts.append("Bearish consensus")
        else:
            parts.append("Mixed/neutral signals")
        
        # Key agent insights
        for signal in signals:
            if signal.confidence > 0.7:
                agent_name = signal.agent_type.value.capitalize()
                parts.append(f"{agent_name}: {signal.reasoning[:50]}")
        
        # Confidence note
        if confidence > 0.8:
            parts.append("High confidence")
        elif confidence < 0.6:
            parts.append("Moderate confidence")
        
        return ". ".join(parts[:5])  # Limit length
    
    def _create_emergency_decision(
        self,
        symbol: str,
        risk_signal: AgentSignal,
        agent_signals: List[AgentSignal],
    ) -> TradingDecision:
        """Create emergency exit decision when risk agent vetoes."""
        
        aggregated = AggregatedSignal(
            symbol=symbol,
            direction=SignalDirection.CLOSE,
            strength=SignalStrength.STRONG,
            confidence=1.0,
            composite_score=-100,
            agent_signals=agent_signals,
            consensus_count=1,
            dissent_count=0,
            risk_adjusted_score=-100,
            recommended_size_pct=1.0,
            reasoning=f"EMERGENCY: {risk_signal.reasoning}",
        )
        
        return TradingDecision(
            symbol=symbol,
            action="CLOSE",
            direction=SignalDirection.CLOSE,
            confidence=1.0,
            position_size_pct=1.0,
            entry_price=None,
            stop_loss=None,
            take_profit=None,
            time_horizon="immediate",
            aggregated_signal=aggregated,
            risk_assessment=self._compile_risk_assessment(risk_signal),
            execution_strategy="MARKET",
            urgency="HIGH",
            approved=True,
            approval_reason="Risk agent emergency veto",
        )
