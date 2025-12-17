"""
Liquidity Analysis Agent

Analyzes market liquidity, order book depth, and execution conditions.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
import structlog

from src.agents.base import BaseAgent
from src.models import (
    AgentSignal,
    AgentType,
    LiquidityAnalysis,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class LiquidityAgent(BaseAgent):
    """
    Liquidity Analysis Agent
    
    Analyzes:
    - Order book depth
    - Bid-ask spread
    - Market impact estimation
    - Venue liquidity comparison
    - Execution strategy recommendation
    """
    
    # Liquidity score thresholds
    HIGH_LIQUIDITY_THRESHOLD = 75
    LOW_LIQUIDITY_THRESHOLD = 40
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.LIQUIDITY,
            name="Liquidity Analysis Agent",
            weight=0.15,
            confidence_threshold=0.60,
        )
        
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.min_depth_usd = settings.liquidity_min_depth_usd
        self.max_slippage_bps = settings.liquidity_max_slippage_bps
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform liquidity analysis for a symbol."""
        
        # Fetch order book data
        orderbook = await self._fetch_orderbook(symbol)
        
        # Analyze depth
        bid_depth = self._calculate_depth(orderbook.get("bids", []))
        ask_depth = self._calculate_depth(orderbook.get("asks", []))
        
        # Calculate spread
        spread_bps = self._calculate_spread(orderbook)
        
        # Calculate imbalance
        imbalance = self._calculate_imbalance(bid_depth, ask_depth)
        
        # Estimate market impact
        impact_1pct = self._estimate_impact(orderbook, 0.01)
        impact_5pct = self._estimate_impact(orderbook, 0.05)
        
        # Get venue recommendations
        venues = await self._get_venue_recommendations(symbol)
        
        # Determine execution strategy
        execution_strategy = self._recommend_execution_strategy(
            bid_depth, ask_depth, spread_bps, impact_1pct
        )
        
        # Calculate optimal order size
        optimal_size = self._calculate_optimal_size(orderbook, spread_bps)
        
        # Calculate liquidity score
        liquidity_score = self._calculate_liquidity_score(
            bid_depth, ask_depth, spread_bps, impact_1pct
        )
        
        # Calculate confidence
        confidence = self._calculate_confidence(orderbook, liquidity_score)
        
        return LiquidityAnalysis(
            symbol=symbol,
            bid_depth_usd=Decimal(str(bid_depth)),
            ask_depth_usd=Decimal(str(ask_depth)),
            spread_bps=spread_bps,
            imbalance=imbalance,
            impact_1pct=impact_1pct,
            impact_5pct=impact_5pct,
            recommended_venues=venues,
            execution_strategy=execution_strategy,
            optimal_order_size_usd=Decimal(str(optimal_size)),
            liquidity_score=liquidity_score,
            confidence=confidence,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate signal based on liquidity conditions."""
        
        liquidity_score = analysis["liquidity_score"]
        confidence = analysis["confidence"]
        imbalance = analysis["imbalance"]
        
        # Check confidence threshold
        if confidence < self.confidence_threshold:
            return None
        
        # Liquidity agent primarily provides execution guidance
        # but can also generate directional signals from order flow
        
        # Calculate score from imbalance and flow
        score = imbalance * 50  # -50 to +50 from imbalance
        
        # Adjust for liquidity conditions
        if liquidity_score < self.LOW_LIQUIDITY_THRESHOLD:
            score *= 0.5  # Reduce conviction in illiquid markets
        
        score = max(-100, min(100, score))
        
        # Determine direction from order flow imbalance
        if abs(imbalance) < 0.1:
            direction = SignalDirection.NEUTRAL
        elif imbalance > 0:
            direction = SignalDirection.LONG  # More bid depth = buying pressure
        else:
            direction = SignalDirection.SHORT  # More ask depth = selling pressure
        
        strength = self._score_to_strength(score)
        
        # Skip weak signals
        if strength == SignalStrength.WEAK:
            return None
        
        # Build reasoning
        reasoning_parts = []
        
        if liquidity_score >= self.HIGH_LIQUIDITY_THRESHOLD:
            reasoning_parts.append("High liquidity conditions")
        elif liquidity_score < self.LOW_LIQUIDITY_THRESHOLD:
            reasoning_parts.append("Low liquidity warning")
        
        if imbalance > 0.2:
            reasoning_parts.append("Strong bid-side imbalance (buying pressure)")
        elif imbalance < -0.2:
            reasoning_parts.append("Strong ask-side imbalance (selling pressure)")
        
        if analysis["spread_bps"] > 50:
            reasoning_parts.append("Wide spread - execution costs elevated")
        
        if analysis["impact_1pct"] > 1:
            reasoning_parts.append("High market impact expected")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Normal liquidity conditions"
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=score,
            reasoning=reasoning,
            factors={
                "liquidity_score": liquidity_score,
                "bid_depth_usd": str(analysis["bid_depth_usd"]),
                "ask_depth_usd": str(analysis["ask_depth_usd"]),
                "spread_bps": analysis["spread_bps"],
                "imbalance": imbalance,
                "impact_1pct": analysis["impact_1pct"],
                "execution_strategy": analysis["execution_strategy"],
                "recommended_venues": analysis["recommended_venues"],
            },
            timeframe="15m",
            ttl_minutes=30,
        )
    
    async def _fetch_orderbook(self, symbol: str) -> Dict[str, Any]:
        """Fetch order book data."""
        # In production, call market data service
        import random
        
        base_price = random.uniform(10, 1000)
        
        # Generate realistic order book
        bids = []
        asks = []
        
        for i in range(20):
            bid_price = base_price * (1 - 0.001 * (i + 1))
            ask_price = base_price * (1 + 0.001 * (i + 1))
            
            bid_size = random.uniform(1000, 50000) / (i + 1)
            ask_size = random.uniform(1000, 50000) / (i + 1)
            
            bids.append({"price": bid_price, "size": bid_size})
            asks.append({"price": ask_price, "size": ask_size})
        
        return {
            "bids": bids,
            "asks": asks,
            "mid_price": base_price,
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    def _calculate_depth(self, levels: List[Dict[str, float]]) -> float:
        """Calculate total depth in USD."""
        return sum(level["price"] * level["size"] for level in levels)
    
    def _calculate_spread(self, orderbook: Dict[str, Any]) -> float:
        """Calculate bid-ask spread in basis points."""
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])
        
        if not bids or not asks:
            return 0
        
        best_bid = bids[0]["price"]
        best_ask = asks[0]["price"]
        mid_price = (best_bid + best_ask) / 2
        
        spread_pct = (best_ask - best_bid) / mid_price
        return spread_pct * 10000  # Convert to basis points
    
    def _calculate_imbalance(self, bid_depth: float, ask_depth: float) -> float:
        """Calculate order book imbalance (-1 to +1)."""
        total = bid_depth + ask_depth
        if total == 0:
            return 0
        return (bid_depth - ask_depth) / total
    
    def _estimate_impact(self, orderbook: Dict[str, Any], size_pct: float) -> float:
        """Estimate market impact for a given trade size."""
        # Size as percentage of 24h volume
        mid_price = orderbook.get("mid_price", 0)
        
        # Simplified impact model
        # In production, use more sophisticated models
        import random
        base_impact = size_pct * 100 * random.uniform(0.5, 1.5)
        return min(base_impact, 10)  # Cap at 10%
    
    async def _get_venue_recommendations(self, symbol: str) -> List[str]:
        """Get recommended execution venues."""
        # In production, compare liquidity across venues
        base = symbol.split("/")[0].upper()
        
        if base in ["SOL", "RAY", "ORCA", "JUP"]:
            return ["Jupiter", "Raydium", "Orca"]
        elif base in ["BTC", "ETH"]:
            return ["Binance", "Coinbase", "OKX"]
        else:
            return ["Binance", "Coinbase"]
    
    def _recommend_execution_strategy(
        self,
        bid_depth: float,
        ask_depth: float,
        spread_bps: float,
        impact: float,
    ) -> str:
        """Recommend execution strategy based on conditions."""
        total_depth = bid_depth + ask_depth
        
        # High liquidity, tight spread -> Market order OK
        if total_depth > 1e6 and spread_bps < 10 and impact < 0.5:
            return "MARKET"
        
        # Good liquidity -> Limit order
        if total_depth > 5e5 and spread_bps < 30:
            return "LIMIT"
        
        # Moderate liquidity -> TWAP
        if total_depth > 1e5:
            return "TWAP"
        
        # Low liquidity -> VWAP or Iceberg
        if spread_bps > 50:
            return "ICEBERG"
        
        return "VWAP"
    
    def _calculate_optimal_size(
        self,
        orderbook: Dict[str, Any],
        spread_bps: float,
    ) -> float:
        """Calculate optimal order size to minimize impact."""
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])
        
        # Take top 3 levels
        top_bid_depth = sum(b["price"] * b["size"] for b in bids[:3])
        top_ask_depth = sum(a["price"] * a["size"] for a in asks[:3])
        
        # Optimal size is ~10% of top-of-book liquidity
        optimal = min(top_bid_depth, top_ask_depth) * 0.1
        
        # Adjust for spread
        if spread_bps > 50:
            optimal *= 0.5
        
        return max(optimal, self.min_depth_usd)
    
    def _calculate_liquidity_score(
        self,
        bid_depth: float,
        ask_depth: float,
        spread_bps: float,
        impact: float,
    ) -> float:
        """Calculate overall liquidity score (0-100)."""
        score = 50.0
        
        total_depth = bid_depth + ask_depth
        
        # Depth contribution
        if total_depth > 1e7:
            score += 20
        elif total_depth > 1e6:
            score += 15
        elif total_depth > 1e5:
            score += 5
        elif total_depth < 1e4:
            score -= 20
        
        # Spread contribution
        if spread_bps < 5:
            score += 15
        elif spread_bps < 15:
            score += 10
        elif spread_bps < 30:
            score += 5
        elif spread_bps > 100:
            score -= 20
        
        # Impact contribution
        if impact < 0.3:
            score += 10
        elif impact > 2:
            score -= 15
        
        # Balance contribution
        imbalance = abs(self._calculate_imbalance(bid_depth, ask_depth))
        if imbalance < 0.2:
            score += 5
        elif imbalance > 0.5:
            score -= 10
        
        return max(0, min(100, score))
    
    def _calculate_confidence(
        self,
        orderbook: Dict[str, Any],
        liquidity_score: float,
    ) -> float:
        """Calculate confidence level."""
        confidence = 0.5
        
        # More data = higher confidence
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])
        
        if len(bids) >= 20 and len(asks) >= 20:
            confidence += 0.2
        elif len(bids) >= 10 and len(asks) >= 10:
            confidence += 0.1
        
        # Higher liquidity = higher confidence in analysis
        if liquidity_score > 70:
            confidence += 0.15
        elif liquidity_score > 50:
            confidence += 0.1
        
        return min(1.0, confidence)
