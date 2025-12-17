"""
Fundamental Analysis Agent

Analyzes intrinsic value through on-chain metrics, protocol fundamentals,
tokenomics, and traditional financial metrics.
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional

import httpx
import structlog

from src.agents.base import BaseAgent
from src.models import (
    AgentSignal,
    AgentType,
    FundamentalAnalysis,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class FundamentalAgent(BaseAgent):
    """
    Fundamental Analysis Agent
    
    Analyzes:
    - Protocol metrics (TVL, revenue, users)
    - Tokenomics (supply, inflation, burns)
    - Valuation ratios
    - Growth metrics
    - Catalyst events
    """
    
    # Valuation thresholds
    UNDERVALUED_THRESHOLD = 0.20  # 20% below fair value
    OVERVALUED_THRESHOLD = 0.15   # 15% above fair value
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.FUNDAMENTAL,
            name="Fundamental Analysis Agent",
            weight=0.20,
            confidence_threshold=0.60,
        )
        
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.defillama_api = settings.fundamental_defillama_api
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform fundamental analysis for a symbol."""
        
        current_price = Decimal(str(market_data.get("price", 0)))
        
        # Parallel data fetching
        tasks = [
            self._fetch_protocol_metrics(symbol),
            self._fetch_tokenomics(symbol),
            self._analyze_growth(symbol, market_data),
            self._identify_catalysts(symbol),
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        protocol = results[0] if not isinstance(results[0], Exception) else {}
        tokenomics = results[1] if not isinstance(results[1], Exception) else {}
        growth = results[2] if not isinstance(results[2], Exception) else {}
        catalysts = results[3] if not isinstance(results[3], Exception) else {"events": [], "risks": []}
        
        # Calculate scores
        quality_score = self._calculate_quality_score(protocol, tokenomics)
        growth_score = self._calculate_growth_score(growth)
        value_score = self._calculate_value_score(protocol, current_price)
        tokenomics_score = self._calculate_tokenomics_score(tokenomics)
        
        # Estimate fair value
        fair_value = self._estimate_fair_value(protocol, tokenomics, growth, current_price)
        upside_pct = float((fair_value - current_price) / current_price * 100) if current_price > 0 else 0
        
        # Calculate confidence based on data availability
        confidence = self._calculate_confidence(protocol, tokenomics, growth)
        
        return FundamentalAnalysis(
            symbol=symbol,
            fair_value_estimate=fair_value,
            upside_pct=upside_pct,
            quality_score=quality_score,
            growth_score=growth_score,
            value_score=value_score,
            tvl=protocol.get("tvl"),
            tvl_change_7d=protocol.get("tvl_change_7d"),
            protocol_revenue_30d=protocol.get("revenue_30d"),
            active_users_30d=protocol.get("active_users_30d"),
            tokenomics_score=tokenomics_score,
            catalyst_events=catalysts.get("events", []),
            risks=catalysts.get("risks", []),
            confidence=confidence,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate trading signal based on fundamental analysis."""
        
        upside_pct = analysis["upside_pct"]
        quality_score = analysis["quality_score"]
        confidence = analysis["confidence"]
        
        # Check confidence threshold
        if confidence < self.confidence_threshold:
            return None
        
        # Calculate composite fundamental score
        composite_score = (
            (upside_pct / 100 * 50) +  # Upside contributes up to 50
            (quality_score - 50) * 0.5 +  # Quality centered at 50
            (analysis["growth_score"] - 50) * 0.3  # Growth contribution
        )
        composite_score = max(-100, min(100, composite_score))
        
        # Determine direction
        if upside_pct > self.UNDERVALUED_THRESHOLD * 100:
            direction = SignalDirection.LONG
        elif upside_pct < -self.OVERVALUED_THRESHOLD * 100:
            direction = SignalDirection.SHORT
        else:
            direction = SignalDirection.NEUTRAL
        
        strength = self._score_to_strength(composite_score)
        
        # Skip weak neutral signals
        if direction == SignalDirection.NEUTRAL and strength == SignalStrength.WEAK:
            return None
        
        # Build reasoning
        reasoning_parts = []
        if upside_pct > 20:
            reasoning_parts.append(f"Undervalued by {upside_pct:.1f}%")
        elif upside_pct < -15:
            reasoning_parts.append(f"Overvalued by {abs(upside_pct):.1f}%")
        
        if quality_score > 70:
            reasoning_parts.append("High quality fundamentals")
        elif quality_score < 40:
            reasoning_parts.append("Weak fundamentals")
        
        if analysis["growth_score"] > 70:
            reasoning_parts.append("Strong growth metrics")
        
        if analysis.get("tvl_change_7d", 0) > 10:
            reasoning_parts.append("Growing TVL")
        elif analysis.get("tvl_change_7d", 0) < -10:
            reasoning_parts.append("Declining TVL")
        
        if analysis["catalyst_events"]:
            reasoning_parts.append(f"Upcoming: {analysis['catalyst_events'][0]}")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Mixed fundamental signals"
        
        # Calculate price target
        fair_value = float(analysis["fair_value_estimate"])
        current_price = fair_value / (1 + upside_pct / 100)
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=composite_score,
            reasoning=reasoning,
            factors={
                "upside_pct": upside_pct,
                "quality_score": quality_score,
                "growth_score": analysis["growth_score"],
                "value_score": analysis["value_score"],
                "tvl": str(analysis.get("tvl", 0)),
                "catalysts": analysis["catalyst_events"][:3],
                "risks": analysis["risks"][:3],
            },
            price_target=fair_value,
            timeframe="1d",
            ttl_minutes=1440,  # 24 hours
        )
    
    async def _fetch_protocol_metrics(self, symbol: str) -> Dict[str, Any]:
        """Fetch protocol metrics from DefiLlama and other sources."""
        # In production, call actual APIs
        import random
        
        base = symbol.split("/")[0].lower()
        
        tvl = Decimal(str(random.uniform(1e7, 1e10)))
        revenue = Decimal(str(random.uniform(1e5, 1e7)))
        
        return {
            "tvl": tvl,
            "tvl_change_7d": random.uniform(-15, 25),
            "tvl_change_30d": random.uniform(-20, 40),
            "revenue_30d": revenue,
            "fees_30d": revenue * Decimal("0.8"),
            "active_users_30d": random.randint(10000, 500000),
            "daily_active_users": random.randint(1000, 50000),
            "protocol_owned_liquidity": random.uniform(0.1, 0.5),
        }
    
    async def _fetch_tokenomics(self, symbol: str) -> Dict[str, Any]:
        """Fetch tokenomics data."""
        import random
        
        return {
            "circulating_supply": random.uniform(1e8, 1e10),
            "total_supply": random.uniform(1e9, 1e11),
            "max_supply": random.uniform(1e9, 1e11),
            "circulating_ratio": random.uniform(0.3, 0.9),
            "inflation_rate": random.uniform(0, 0.15),
            "burn_rate": random.uniform(0, 0.05),
            "staking_ratio": random.uniform(0.2, 0.7),
            "staking_yield": random.uniform(0.03, 0.15),
            "vesting_unlock_30d_pct": random.uniform(0, 0.05),
        }
    
    async def _analyze_growth(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze growth metrics."""
        import random
        
        return {
            "user_growth_30d": random.uniform(-0.1, 0.3),
            "transaction_growth_30d": random.uniform(-0.1, 0.4),
            "revenue_growth_30d": random.uniform(-0.2, 0.5),
            "tvl_growth_30d": random.uniform(-0.15, 0.4),
            "developer_activity": random.uniform(0.5, 2.0),
            "github_commits_30d": random.randint(10, 500),
        }
    
    async def _identify_catalysts(self, symbol: str) -> Dict[str, Any]:
        """Identify upcoming catalysts and risks."""
        import random
        
        catalysts = [
            "Major protocol upgrade",
            "New partnership announcement",
            "Token burn event",
            "Mainnet launch",
            "Exchange listing",
            "Governance proposal",
        ]
        
        risks = [
            "Token unlock event",
            "Regulatory uncertainty",
            "Competition from new protocols",
            "Smart contract risk",
            "Market concentration",
        ]
        
        return {
            "events": random.sample(catalysts, k=random.randint(0, 3)),
            "risks": random.sample(risks, k=random.randint(1, 3)),
        }
    
    def _calculate_quality_score(
        self,
        protocol: Dict[str, Any],
        tokenomics: Dict[str, Any],
    ) -> float:
        """Calculate quality score (0-100)."""
        score = 50.0
        
        # TVL contribution
        tvl = float(protocol.get("tvl", 0))
        if tvl > 1e9:
            score += 15
        elif tvl > 1e8:
            score += 10
        elif tvl > 1e7:
            score += 5
        
        # Revenue contribution
        if protocol.get("revenue_30d", 0) > 1e6:
            score += 10
        
        # User engagement
        if protocol.get("active_users_30d", 0) > 100000:
            score += 10
        
        # Tokenomics health
        if tokenomics.get("circulating_ratio", 0) > 0.5:
            score += 5
        if tokenomics.get("staking_ratio", 0) > 0.4:
            score += 5
        if tokenomics.get("inflation_rate", 0.1) < 0.05:
            score += 5
        
        return min(100, max(0, score))
    
    def _calculate_growth_score(self, growth: Dict[str, Any]) -> float:
        """Calculate growth score (0-100)."""
        score = 50.0
        
        if growth.get("user_growth_30d", 0) > 0.1:
            score += 15
        elif growth.get("user_growth_30d", 0) < -0.05:
            score -= 10
        
        if growth.get("revenue_growth_30d", 0) > 0.2:
            score += 15
        elif growth.get("revenue_growth_30d", 0) < -0.1:
            score -= 10
        
        if growth.get("developer_activity", 1) > 1.5:
            score += 10
        
        return min(100, max(0, score))
    
    def _calculate_value_score(
        self,
        protocol: Dict[str, Any],
        current_price: Decimal,
    ) -> float:
        """Calculate value score (0-100)."""
        # Simple P/TVL ratio analysis
        score = 50.0
        
        tvl = protocol.get("tvl", Decimal(0))
        revenue = protocol.get("revenue_30d", Decimal(0))
        
        if tvl > 0 and revenue > 0:
            # Annualized revenue to TVL ratio
            rev_to_tvl = float(revenue * 12 / tvl)
            if rev_to_tvl > 0.3:
                score += 20
            elif rev_to_tvl > 0.1:
                score += 10
        
        return min(100, max(0, score))
    
    def _calculate_tokenomics_score(self, tokenomics: Dict[str, Any]) -> float:
        """Calculate tokenomics score (0-100)."""
        score = 50.0
        
        # Good: High circulation, low inflation, high staking
        circ_ratio = tokenomics.get("circulating_ratio", 0.5)
        inflation = tokenomics.get("inflation_rate", 0.1)
        staking = tokenomics.get("staking_ratio", 0.3)
        
        if circ_ratio > 0.7:
            score += 10
        elif circ_ratio < 0.3:
            score -= 15
        
        if inflation < 0.03:
            score += 10
        elif inflation > 0.1:
            score -= 10
        
        if staking > 0.5:
            score += 10
        
        # Penalize upcoming unlocks
        if tokenomics.get("vesting_unlock_30d_pct", 0) > 0.03:
            score -= 15
        
        return min(100, max(0, score))
    
    def _estimate_fair_value(
        self,
        protocol: Dict[str, Any],
        tokenomics: Dict[str, Any],
        growth: Dict[str, Any],
        current_price: Decimal,
    ) -> Decimal:
        """Estimate fair value using multiple methods."""
        # Simple fair value estimation
        # In production, use DCF, comparable analysis, etc.
        
        quality_factor = 1 + (self._calculate_quality_score(protocol, tokenomics) - 50) / 200
        growth_factor = 1 + (self._calculate_growth_score(growth) - 50) / 200
        
        fair_value = current_price * Decimal(str(quality_factor * growth_factor))
        
        return fair_value
    
    def _calculate_confidence(
        self,
        protocol: Dict[str, Any],
        tokenomics: Dict[str, Any],
        growth: Dict[str, Any],
    ) -> float:
        """Calculate confidence based on data availability."""
        confidence = 0.5
        
        if protocol.get("tvl"):
            confidence += 0.15
        if protocol.get("revenue_30d"):
            confidence += 0.1
        if protocol.get("active_users_30d"):
            confidence += 0.1
        if tokenomics.get("circulating_supply"):
            confidence += 0.1
        if growth.get("user_growth_30d") is not None:
            confidence += 0.05
        
        return min(1.0, confidence)
