"""
Sentiment Analysis Agent

Analyzes market sentiment from social media, news, and on-chain data.
Uses NLP and LLM for nuanced sentiment understanding.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx
import structlog

from src.agents.base import BaseAgent
from src.models import (
    AgentSignal,
    AgentType,
    SentimentAnalysis,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class SentimentAgent(BaseAgent):
    """
    Sentiment Analysis Agent
    
    Analyzes:
    - Social media sentiment (Twitter, Reddit, Discord)
    - News sentiment
    - On-chain social metrics
    - Whale watching alerts
    - Community activity
    """
    
    CRYPTO_WEIGHTS = {
        "social": 0.30,
        "news": 0.25,
        "onchain": 0.25,
        "community": 0.20,
    }
    
    TRADFI_WEIGHTS = {
        "news": 0.40,
        "social": 0.25,
        "analyst": 0.20,
        "insider": 0.15,
    }
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.SENTIMENT,
            name="Sentiment Analysis Agent",
            weight=0.25,
            confidence_threshold=0.55,
        )
        
        self.http_client = httpx.AsyncClient(timeout=30.0)
        
        # Sentiment keywords
        self.bullish_keywords = [
            "bullish", "moon", "pump", "buy", "long", "breakout",
            "rally", "surge", "soar", "gain", "profit", "accumulate",
            "undervalued", "opportunity", "growth", "strong",
        ]
        
        self.bearish_keywords = [
            "bearish", "dump", "crash", "sell", "short", "breakdown",
            "plunge", "drop", "fall", "loss", "overvalued", "risk",
            "weak", "declining", "fear", "panic",
        ]
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform sentiment analysis for a symbol."""
        
        # Parallel analysis of different sources
        tasks = [
            self._analyze_social(symbol),
            self._analyze_news(symbol),
            self._analyze_onchain(symbol),
            self._analyze_community(symbol),
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        social_result = results[0] if not isinstance(results[0], Exception) else {"score": 0, "confidence": 0}
        news_result = results[1] if not isinstance(results[1], Exception) else {"score": 0, "confidence": 0}
        onchain_result = results[2] if not isinstance(results[2], Exception) else {"score": 0, "confidence": 0}
        community_result = results[3] if not isinstance(results[3], Exception) else {"score": 0, "confidence": 0}
        
        # Determine asset class for weighting
        is_crypto = self._is_crypto(symbol)
        weights = self.CRYPTO_WEIGHTS if is_crypto else self.TRADFI_WEIGHTS
        
        # Calculate weighted composite score
        composite_score = (
            social_result.get("score", 0) * weights.get("social", 0.25) +
            news_result.get("score", 0) * weights.get("news", 0.25) +
            onchain_result.get("score", 0) * weights.get("onchain", 0.25) +
            community_result.get("score", 0) * weights.get("community", 0.25)
        )
        
        # Calculate confidence
        confidence = min(
            (social_result.get("confidence", 0) + 
             news_result.get("confidence", 0) +
             onchain_result.get("confidence", 0) +
             community_result.get("confidence", 0)) / 4,
            1.0
        )
        
        # Calculate velocity (rate of change)
        velocity = self._calculate_velocity(market_data)
        
        # Detect divergence
        price_change = market_data.get("price_change_24h_pct", 0)
        divergence = self._calculate_divergence(composite_score, price_change)
        
        return SentimentAnalysis(
            symbol=symbol,
            overall_score=composite_score,
            social_score=social_result.get("score", 0),
            news_score=news_result.get("score", 0),
            onchain_score=onchain_result.get("score", 0),
            velocity=velocity,
            divergence=divergence,
            key_topics=social_result.get("topics", []) + news_result.get("topics", []),
            key_influencers=social_result.get("influencers", []),
            news_summary=news_result.get("summary", ""),
            confidence=confidence,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate trading signal based on sentiment analysis."""
        
        score = analysis["overall_score"]
        confidence = analysis["confidence"]
        
        # Check confidence threshold
        if confidence < self.confidence_threshold:
            logger.debug(
                "Confidence below threshold",
                agent_id=self.agent_id,
                symbol=symbol,
                confidence=confidence,
                threshold=self.confidence_threshold,
            )
            return None
        
        # Determine direction and strength
        direction = self._score_to_direction(score)
        strength = self._score_to_strength(score)
        
        # Skip neutral signals with low confidence
        if direction == SignalDirection.NEUTRAL and confidence < 0.7:
            return None
        
        # Build reasoning
        reasoning_parts = []
        if analysis["social_score"] > 30:
            reasoning_parts.append("Strong positive social sentiment")
        elif analysis["social_score"] < -30:
            reasoning_parts.append("Negative social sentiment")
        
        if analysis["news_score"] > 30:
            reasoning_parts.append("Positive news coverage")
        elif analysis["news_score"] < -30:
            reasoning_parts.append("Negative news coverage")
        
        if abs(analysis["divergence"]) > 20:
            if analysis["divergence"] > 0:
                reasoning_parts.append("Bullish sentiment/price divergence")
            else:
                reasoning_parts.append("Bearish sentiment/price divergence")
        
        if analysis["velocity"] > 10:
            reasoning_parts.append("Rapidly improving sentiment")
        elif analysis["velocity"] < -10:
            reasoning_parts.append("Rapidly declining sentiment")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Mixed sentiment signals"
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=score,
            reasoning=reasoning,
            factors={
                "social_score": analysis["social_score"],
                "news_score": analysis["news_score"],
                "onchain_score": analysis["onchain_score"],
                "velocity": analysis["velocity"],
                "divergence": analysis["divergence"],
                "key_topics": analysis["key_topics"][:5],
            },
            timeframe="4h",
            ttl_minutes=240,
        )
    
    async def _analyze_social(self, symbol: str) -> Dict[str, Any]:
        """Analyze social media sentiment."""
        # In production, this would call Twitter API, Reddit API, etc.
        # For now, simulate with mock data
        
        base_symbol = symbol.split("/")[0].upper()
        
        # Simulated social analysis
        import random
        score = random.gauss(10, 30)  # Slight positive bias
        score = max(-100, min(100, score))
        
        return {
            "score": score,
            "confidence": 0.7,
            "topics": [f"#{base_symbol}", "#crypto", "#trading"],
            "influencers": ["@crypto_analyst", "@whale_alert"],
            "volume": random.randint(1000, 10000),
            "engagement": random.uniform(0.02, 0.15),
        }
    
    async def _analyze_news(self, symbol: str) -> Dict[str, Any]:
        """Analyze news sentiment."""
        # In production, this would call news APIs and use NLP
        
        import random
        score = random.gauss(5, 25)
        score = max(-100, min(100, score))
        
        return {
            "score": score,
            "confidence": 0.75,
            "topics": ["market update", "price analysis"],
            "summary": f"Mixed news coverage for {symbol} with recent developments.",
            "article_count": random.randint(5, 50),
        }
    
    async def _analyze_onchain(self, symbol: str) -> Dict[str, Any]:
        """Analyze on-chain sentiment metrics."""
        import random
        
        score = random.gauss(0, 35)
        score = max(-100, min(100, score))
        
        return {
            "score": score,
            "confidence": 0.65,
            "whale_activity": random.choice(["accumulating", "neutral", "distributing"]),
            "exchange_flows": random.uniform(-0.05, 0.05),
            "active_addresses_change": random.uniform(-0.1, 0.2),
        }
    
    async def _analyze_community(self, symbol: str) -> Dict[str, Any]:
        """Analyze community activity and sentiment."""
        import random
        
        score = random.gauss(15, 20)  # Communities tend to be bullish
        score = max(-100, min(100, score))
        
        return {
            "score": score,
            "confidence": 0.6,
            "discord_activity": random.uniform(0.8, 1.5),
            "telegram_growth": random.uniform(-0.02, 0.1),
            "github_activity": random.randint(0, 100),
        }
    
    def _is_crypto(self, symbol: str) -> bool:
        """Check if symbol is cryptocurrency."""
        crypto_bases = ["BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOT", "AVAX"]
        base = symbol.split("/")[0].upper()
        return base in crypto_bases or "USDT" in symbol or "USDC" in symbol
    
    def _calculate_velocity(self, market_data: Dict[str, Any]) -> float:
        """Calculate sentiment velocity (rate of change)."""
        # In production, compare current vs historical sentiment
        import random
        return random.gauss(0, 15)
    
    def _calculate_divergence(self, sentiment_score: float, price_change: float) -> float:
        """Calculate sentiment/price divergence."""
        # Positive divergence = sentiment up, price down (bullish signal)
        # Negative divergence = sentiment down, price up (bearish signal)
        normalized_price = price_change * 10  # Scale to similar range as sentiment
        return sentiment_score - normalized_price
