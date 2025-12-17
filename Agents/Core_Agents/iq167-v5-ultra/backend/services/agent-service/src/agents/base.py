"""
Base Agent Class

Abstract base class for all trading agents.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

import structlog

from src.models import (
    AgentSignal,
    AgentStatus,
    AgentState,
    AgentType,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class BaseAgent(ABC):
    """Abstract base class for all trading agents."""
    
    def __init__(
        self,
        agent_type: AgentType,
        name: str,
        weight: float = 1.0,
        confidence_threshold: float = 0.6,
    ):
        self.agent_id = f"{agent_type.value}_{uuid4().hex[:8]}"
        self.agent_type = agent_type
        self.name = name
        self.weight = weight
        self.confidence_threshold = confidence_threshold
        self.status = AgentStatus.IDLE
        self.enabled = True
        
        # Statistics
        self.signals_generated = 0
        self.errors_count = 0
        self.last_run: Optional[datetime] = None
        self.last_signal: Optional[datetime] = None
        self.last_error: Optional[str] = None
        self.latencies: List[float] = []
        
        # Configuration
        self.parameters: Dict[str, Any] = {}
        
        logger.info(
            "Agent initialized",
            agent_id=self.agent_id,
            agent_type=agent_type.value,
            name=name,
        )
    
    @abstractmethod
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Perform analysis for a symbol.
        
        Args:
            symbol: Trading symbol (e.g., "SOL/USDT")
            market_data: Market data dictionary
            
        Returns:
            Analysis result dictionary
        """
        pass
    
    @abstractmethod
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """
        Generate trading signal based on analysis.
        
        Args:
            symbol: Trading symbol
            analysis: Analysis result from analyze()
            
        Returns:
            AgentSignal if signal generated, None otherwise
        """
        pass
    
    async def run(self, symbol: str, market_data: Dict[str, Any]) -> Optional[AgentSignal]:
        """
        Run the agent analysis cycle.
        
        Args:
            symbol: Trading symbol
            market_data: Market data dictionary
            
        Returns:
            AgentSignal if generated, None otherwise
        """
        if not self.enabled:
            logger.debug("Agent disabled, skipping", agent_id=self.agent_id)
            return None
        
        start_time = datetime.utcnow()
        self.status = AgentStatus.RUNNING
        
        try:
            # Perform analysis
            analysis = await self.analyze(symbol, market_data)
            
            # Generate signal
            signal = await self.generate_signal(symbol, analysis)
            
            # Update statistics
            self.last_run = datetime.utcnow()
            latency = (self.last_run - start_time).total_seconds() * 1000
            self.latencies.append(latency)
            
            # Keep only last 100 latencies
            if len(self.latencies) > 100:
                self.latencies = self.latencies[-100:]
            
            if signal:
                self.signals_generated += 1
                self.last_signal = datetime.utcnow()
                logger.info(
                    "Signal generated",
                    agent_id=self.agent_id,
                    symbol=symbol,
                    direction=signal.direction.value,
                    confidence=signal.confidence,
                    score=signal.score,
                )
            
            self.status = AgentStatus.IDLE
            return signal
            
        except Exception as e:
            self.errors_count += 1
            self.last_error = str(e)
            self.status = AgentStatus.ERROR
            logger.error(
                "Agent error",
                agent_id=self.agent_id,
                symbol=symbol,
                error=str(e),
                exc_info=True,
            )
            return None
    
    def get_state(self) -> AgentState:
        """Get current agent state."""
        avg_latency = sum(self.latencies) / len(self.latencies) if self.latencies else 0.0
        
        return AgentState(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status=self.status,
            last_run=self.last_run,
            last_signal=self.last_signal,
            signals_generated=self.signals_generated,
            errors_count=self.errors_count,
            last_error=self.last_error,
            avg_latency_ms=avg_latency,
            metadata={
                "weight": self.weight,
                "enabled": self.enabled,
                "confidence_threshold": self.confidence_threshold,
            },
        )
    
    def update_config(
        self,
        enabled: Optional[bool] = None,
        weight: Optional[float] = None,
        confidence_threshold: Optional[float] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update agent configuration."""
        if enabled is not None:
            self.enabled = enabled
        if weight is not None:
            self.weight = weight
        if confidence_threshold is not None:
            self.confidence_threshold = confidence_threshold
        if parameters:
            self.parameters.update(parameters)
        
        logger.info(
            "Agent config updated",
            agent_id=self.agent_id,
            enabled=self.enabled,
            weight=self.weight,
        )
    
    def _create_signal(
        self,
        symbol: str,
        direction: SignalDirection,
        strength: SignalStrength,
        confidence: float,
        score: float,
        reasoning: str,
        factors: Optional[Dict[str, Any]] = None,
        price_target: Optional[float] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        timeframe: Optional[str] = None,
        ttl_minutes: int = 60,
    ) -> AgentSignal:
        """Helper to create an AgentSignal."""
        from decimal import Decimal
        
        return AgentSignal(
            agent_type=self.agent_type,
            agent_id=self.agent_id,
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=score,
            price_target=Decimal(str(price_target)) if price_target else None,
            stop_loss=Decimal(str(stop_loss)) if stop_loss else None,
            take_profit=Decimal(str(take_profit)) if take_profit else None,
            timeframe=timeframe,
            reasoning=reasoning,
            factors=factors or {},
            expires_at=datetime.utcnow() + timedelta(minutes=ttl_minutes),
        )
    
    @staticmethod
    def _score_to_direction(score: float) -> SignalDirection:
        """Convert score to direction."""
        if score > 30:
            return SignalDirection.LONG
        elif score < -30:
            return SignalDirection.SHORT
        return SignalDirection.NEUTRAL
    
    @staticmethod
    def _score_to_strength(score: float) -> SignalStrength:
        """Convert absolute score to strength."""
        abs_score = abs(score)
        if abs_score > 70:
            return SignalStrength.STRONG
        elif abs_score > 40:
            return SignalStrength.MODERATE
        return SignalStrength.WEAK
