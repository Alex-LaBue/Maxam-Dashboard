"""
Technical Analysis Agent

Performs multi-timeframe technical analysis using indicators,
pattern recognition, and ML models.
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import structlog

from src.agents.base import BaseAgent
from src.models import (
    AgentSignal,
    AgentType,
    SignalDirection,
    SignalStrength,
    TechnicalAnalysis,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class TechnicalAgent(BaseAgent):
    """
    Technical Analysis Agent
    
    Analyzes:
    - Trend indicators (SMA, EMA, VWAP)
    - Momentum indicators (RSI, MACD, Stochastic)
    - Volatility indicators (Bollinger, ATR)
    - Volume indicators (OBV, MFI)
    - Chart patterns (ML-based detection)
    - Multi-timeframe confluence
    """
    
    # Indicator weights by market condition
    TRENDING_WEIGHTS = {
        "trend": 0.35,
        "momentum": 0.30,
        "volume": 0.20,
        "patterns": 0.15,
    }
    
    RANGING_WEIGHTS = {
        "trend": 0.20,
        "momentum": 0.35,
        "volume": 0.25,
        "patterns": 0.20,
    }
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.TECHNICAL,
            name="Technical Analysis Agent",
            weight=0.30,
            confidence_threshold=0.55,
        )
        
        self.timeframes = settings.technical_timeframes
        self.lookback = settings.technical_lookback_periods
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform technical analysis for a symbol."""
        
        # Get OHLCV data for multiple timeframes
        ohlcv_data = await self._fetch_ohlcv(symbol)
        
        # Calculate indicators
        indicators = await self._calculate_indicators(ohlcv_data)
        
        # Detect patterns
        patterns = await self._detect_patterns(ohlcv_data)
        
        # Determine trend
        trend, trend_strength = self._determine_trend(indicators)
        
        # Calculate support/resistance levels
        support_levels, resistance_levels = self._calculate_sr_levels(ohlcv_data)
        
        # ML prediction (placeholder)
        ml_prediction, ml_confidence = await self._ml_predict(ohlcv_data, indicators)
        
        # Calculate composite momentum score
        momentum_score = self._calculate_momentum_score(indicators)
        
        # Calculate confidence
        confidence = self._calculate_confidence(indicators, patterns)
        
        return TechnicalAnalysis(
            symbol=symbol,
            timeframe="1h",  # Primary timeframe
            trend=trend,
            trend_strength=trend_strength,
            support_levels=[Decimal(str(s)) for s in support_levels],
            resistance_levels=[Decimal(str(r)) for r in resistance_levels],
            indicators=indicators,
            patterns=patterns,
            ml_prediction=ml_prediction,
            ml_confidence=ml_confidence,
            key_levels={
                "pivot": Decimal(str(indicators.get("pivot", 0))),
                "r1": Decimal(str(indicators.get("r1", 0))),
                "s1": Decimal(str(indicators.get("s1", 0))),
            },
            momentum_score=momentum_score,
            confidence=confidence,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate trading signal based on technical analysis."""
        
        momentum_score = analysis["momentum_score"]
        confidence = analysis["confidence"]
        trend = analysis["trend"]
        
        # Check confidence threshold
        if confidence < self.confidence_threshold:
            return None
        
        # Calculate composite score
        indicators = analysis["indicators"]
        
        # Determine if market is trending or ranging
        adx = indicators.get("adx", 25)
        is_trending = adx > 25
        
        weights = self.TRENDING_WEIGHTS if is_trending else self.RANGING_WEIGHTS
        
        # Calculate weighted score
        trend_score = self._trend_to_score(trend, analysis["trend_strength"])
        momentum_contribution = momentum_score * weights["momentum"]
        trend_contribution = trend_score * weights["trend"]
        volume_score = indicators.get("volume_score", 0) * weights["volume"]
        pattern_score = self._patterns_to_score(analysis["patterns"]) * weights["patterns"]
        
        composite_score = trend_contribution + momentum_contribution + volume_score + pattern_score
        composite_score = max(-100, min(100, composite_score))
        
        # Determine direction
        direction = self._score_to_direction(composite_score)
        strength = self._score_to_strength(composite_score)
        
        # Skip weak signals in ranging markets
        if not is_trending and strength == SignalStrength.WEAK:
            return None
        
        # Build reasoning
        reasoning_parts = []
        
        if trend == "BULLISH":
            reasoning_parts.append(f"Bullish trend (strength: {analysis['trend_strength']:.0f}%)")
        elif trend == "BEARISH":
            reasoning_parts.append(f"Bearish trend (strength: {analysis['trend_strength']:.0f}%)")
        
        rsi = indicators.get("rsi_14", 50)
        if rsi > 70:
            reasoning_parts.append("RSI overbought")
        elif rsi < 30:
            reasoning_parts.append("RSI oversold")
        
        macd_hist = indicators.get("macd_histogram", 0)
        if macd_hist > 0:
            reasoning_parts.append("MACD bullish")
        elif macd_hist < 0:
            reasoning_parts.append("MACD bearish")
        
        if analysis["patterns"]:
            reasoning_parts.append(f"Patterns: {', '.join(analysis['patterns'][:2])}")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Technical signals mixed"
        
        # Calculate price targets
        current_price = float(indicators.get("close", 0))
        support = float(analysis["support_levels"][0]) if analysis["support_levels"] else current_price * 0.95
        resistance = float(analysis["resistance_levels"][0]) if analysis["resistance_levels"] else current_price * 1.05
        
        if direction == SignalDirection.LONG:
            stop_loss = support
            take_profit = resistance
        elif direction == SignalDirection.SHORT:
            stop_loss = resistance
            take_profit = support
        else:
            stop_loss = None
            take_profit = None
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=composite_score,
            reasoning=reasoning,
            factors={
                "trend": trend,
                "trend_strength": analysis["trend_strength"],
                "rsi": rsi,
                "macd_histogram": macd_hist,
                "adx": adx,
                "patterns": analysis["patterns"],
                "support": str(support),
                "resistance": str(resistance),
            },
            stop_loss=stop_loss,
            take_profit=take_profit,
            timeframe="1h",
            ttl_minutes=120,
        )
    
    async def _fetch_ohlcv(self, symbol: str) -> Dict[str, np.ndarray]:
        """Fetch OHLCV data for analysis."""
        # In production, call market data service
        import random
        
        n = self.lookback
        base_price = random.uniform(10, 1000)
        
        # Generate realistic OHLCV data
        closes = [base_price]
        for _ in range(n - 1):
            change = random.gauss(0, 0.02)
            closes.append(closes[-1] * (1 + change))
        
        closes = np.array(closes)
        highs = closes * (1 + np.abs(np.random.normal(0, 0.01, n)))
        lows = closes * (1 - np.abs(np.random.normal(0, 0.01, n)))
        opens = lows + (highs - lows) * np.random.random(n)
        volumes = np.random.uniform(1e6, 1e8, n)
        
        return {
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volumes,
        }
    
    async def _calculate_indicators(self, ohlcv: Dict[str, np.ndarray]) -> Dict[str, Any]:
        """Calculate technical indicators."""
        close = ohlcv["close"]
        high = ohlcv["high"]
        low = ohlcv["low"]
        volume = ohlcv["volume"]
        
        # Simple Moving Averages
        sma_20 = np.mean(close[-20:])
        sma_50 = np.mean(close[-50:]) if len(close) >= 50 else sma_20
        sma_200 = np.mean(close[-200:]) if len(close) >= 200 else sma_50
        
        # Exponential Moving Averages
        ema_9 = self._ema(close, 9)
        ema_21 = self._ema(close, 21)
        ema_55 = self._ema(close, 55)
        
        # RSI
        rsi_14 = self._rsi(close, 14)
        
        # MACD
        macd_line, signal_line, histogram = self._macd(close)
        
        # Bollinger Bands
        bb_upper, bb_middle, bb_lower = self._bollinger(close, 20, 2)
        
        # ATR
        atr = self._atr(high, low, close, 14)
        
        # ADX
        adx = self._adx(high, low, close, 14)
        
        # Volume analysis
        volume_sma = np.mean(volume[-20:])
        volume_ratio = volume[-1] / volume_sma if volume_sma > 0 else 1
        
        # Pivot points
        pivot = (high[-1] + low[-1] + close[-1]) / 3
        r1 = 2 * pivot - low[-1]
        s1 = 2 * pivot - high[-1]
        
        return {
            "close": float(close[-1]),
            "sma_20": float(sma_20),
            "sma_50": float(sma_50),
            "sma_200": float(sma_200),
            "ema_9": float(ema_9),
            "ema_21": float(ema_21),
            "ema_55": float(ema_55),
            "rsi_14": float(rsi_14),
            "macd_line": float(macd_line),
            "macd_signal": float(signal_line),
            "macd_histogram": float(histogram),
            "bb_upper": float(bb_upper),
            "bb_middle": float(bb_middle),
            "bb_lower": float(bb_lower),
            "atr_14": float(atr),
            "adx": float(adx),
            "volume_ratio": float(volume_ratio),
            "pivot": float(pivot),
            "r1": float(r1),
            "s1": float(s1),
            "volume_score": self._calculate_volume_score(volume_ratio),
        }
    
    async def _detect_patterns(self, ohlcv: Dict[str, np.ndarray]) -> List[str]:
        """Detect chart patterns using pattern recognition."""
        patterns = []
        
        close = ohlcv["close"]
        high = ohlcv["high"]
        low = ohlcv["low"]
        
        # Simple pattern detection (placeholder for ML-based detection)
        # Double bottom
        if len(close) >= 20:
            recent_lows = low[-20:]
            min_idx = np.argmin(recent_lows)
            if min_idx > 5 and min_idx < 15:
                # Check for potential double bottom
                left_low = np.min(recent_lows[:min_idx])
                right_low = np.min(recent_lows[min_idx:])
                if abs(left_low - right_low) / left_low < 0.02:
                    patterns.append("double_bottom")
        
        # Bullish engulfing
        if len(close) >= 2:
            if close[-1] > close[-2] and ohlcv["open"][-1] < close[-2]:
                if close[-1] > ohlcv["open"][-2]:
                    patterns.append("bullish_engulfing")
        
        # Hammer
        body = abs(close[-1] - ohlcv["open"][-1])
        lower_shadow = min(close[-1], ohlcv["open"][-1]) - low[-1]
        upper_shadow = high[-1] - max(close[-1], ohlcv["open"][-1])
        
        if lower_shadow > 2 * body and upper_shadow < body:
            patterns.append("hammer")
        
        return patterns
    
    async def _ml_predict(
        self,
        ohlcv: Dict[str, np.ndarray],
        indicators: Dict[str, Any],
    ) -> Tuple[Optional[float], Optional[float]]:
        """ML-based price prediction (placeholder)."""
        # In production, use trained model
        import random
        
        prediction = random.gauss(0, 0.03)  # Predicted % change
        confidence = random.uniform(0.5, 0.8)
        
        return prediction, confidence
    
    def _determine_trend(self, indicators: Dict[str, Any]) -> Tuple[str, float]:
        """Determine overall trend and strength."""
        close = indicators["close"]
        sma_20 = indicators["sma_20"]
        sma_50 = indicators["sma_50"]
        sma_200 = indicators["sma_200"]
        ema_9 = indicators["ema_9"]
        ema_21 = indicators["ema_21"]
        
        bullish_signals = 0
        total_signals = 5
        
        if close > sma_20:
            bullish_signals += 1
        if close > sma_50:
            bullish_signals += 1
        if sma_20 > sma_50:
            bullish_signals += 1
        if ema_9 > ema_21:
            bullish_signals += 1
        if close > sma_200:
            bullish_signals += 1
        
        strength = abs(bullish_signals / total_signals - 0.5) * 200
        
        if bullish_signals >= 4:
            return "BULLISH", strength
        elif bullish_signals <= 1:
            return "BEARISH", strength
        else:
            return "SIDEWAYS", strength
    
    def _calculate_sr_levels(
        self,
        ohlcv: Dict[str, np.ndarray],
    ) -> Tuple[List[float], List[float]]:
        """Calculate support and resistance levels."""
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]
        
        # Simple pivot-based S/R
        pivot = (high[-1] + low[-1] + close[-1]) / 3
        
        r1 = 2 * pivot - low[-1]
        r2 = pivot + (high[-1] - low[-1])
        s1 = 2 * pivot - high[-1]
        s2 = pivot - (high[-1] - low[-1])
        
        return [s1, s2], [r1, r2]
    
    def _calculate_momentum_score(self, indicators: Dict[str, Any]) -> float:
        """Calculate composite momentum score (-100 to +100)."""
        score = 0
        
        # RSI contribution
        rsi = indicators["rsi_14"]
        if rsi > 70:
            score -= 20
        elif rsi < 30:
            score += 20
        else:
            score += (rsi - 50) * 0.4
        
        # MACD contribution
        macd_hist = indicators["macd_histogram"]
        score += np.clip(macd_hist * 10, -30, 30)
        
        # Trend contribution
        close = indicators["close"]
        sma_20 = indicators["sma_20"]
        trend_pct = (close - sma_20) / sma_20 * 100
        score += np.clip(trend_pct * 5, -30, 30)
        
        return float(np.clip(score, -100, 100))
    
    def _calculate_confidence(
        self,
        indicators: Dict[str, Any],
        patterns: List[str],
    ) -> float:
        """Calculate confidence level."""
        confidence = 0.5
        
        # ADX adds confidence in trending markets
        adx = indicators.get("adx", 20)
        if adx > 30:
            confidence += 0.15
        elif adx > 25:
            confidence += 0.1
        
        # Volume adds confidence
        volume_ratio = indicators.get("volume_ratio", 1)
        if volume_ratio > 1.5:
            confidence += 0.1
        
        # Pattern detection adds confidence
        if patterns:
            confidence += 0.1 * min(len(patterns), 2)
        
        return min(1.0, confidence)
    
    def _trend_to_score(self, trend: str, strength: float) -> float:
        """Convert trend to score."""
        if trend == "BULLISH":
            return strength * 0.8
        elif trend == "BEARISH":
            return -strength * 0.8
        return 0
    
    def _patterns_to_score(self, patterns: List[str]) -> float:
        """Convert patterns to score."""
        score = 0
        bullish_patterns = ["double_bottom", "bullish_engulfing", "hammer", "morning_star"]
        bearish_patterns = ["double_top", "bearish_engulfing", "shooting_star", "evening_star"]
        
        for p in patterns:
            if p in bullish_patterns:
                score += 30
            elif p in bearish_patterns:
                score -= 30
        
        return np.clip(score, -100, 100)
    
    def _calculate_volume_score(self, volume_ratio: float) -> float:
        """Calculate volume score."""
        if volume_ratio > 2:
            return 20
        elif volume_ratio > 1.5:
            return 10
        elif volume_ratio < 0.5:
            return -10
        return 0
    
    # Technical indicator calculations
    def _ema(self, data: np.ndarray, period: int) -> float:
        """Calculate EMA."""
        if len(data) < period:
            return float(np.mean(data))
        
        multiplier = 2 / (period + 1)
        ema = np.mean(data[:period])
        
        for price in data[period:]:
            ema = (price - ema) * multiplier + ema
        
        return float(ema)
    
    def _rsi(self, data: np.ndarray, period: int = 14) -> float:
        """Calculate RSI."""
        if len(data) < period + 1:
            return 50.0
        
        deltas = np.diff(data)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return float(rsi)
    
    def _macd(
        self,
        data: np.ndarray,
        fast: int = 12,
        slow: int = 26,
        signal: int = 9,
    ) -> Tuple[float, float, float]:
        """Calculate MACD."""
        ema_fast = self._ema(data, fast)
        ema_slow = self._ema(data, slow)
        macd_line = ema_fast - ema_slow
        
        # Simplified signal line calculation
        signal_line = macd_line * 0.8  # Approximation
        histogram = macd_line - signal_line
        
        return macd_line, signal_line, histogram
    
    def _bollinger(
        self,
        data: np.ndarray,
        period: int = 20,
        std_dev: float = 2,
    ) -> Tuple[float, float, float]:
        """Calculate Bollinger Bands."""
        if len(data) < period:
            mean = float(np.mean(data))
            return mean * 1.02, mean, mean * 0.98
        
        sma = np.mean(data[-period:])
        std = np.std(data[-period:])
        
        upper = sma + std_dev * std
        lower = sma - std_dev * std
        
        return float(upper), float(sma), float(lower)
    
    def _atr(
        self,
        high: np.ndarray,
        low: np.ndarray,
        close: np.ndarray,
        period: int = 14,
    ) -> float:
        """Calculate ATR."""
        if len(close) < 2:
            return float(high[-1] - low[-1])
        
        tr = np.maximum(
            high[-period:] - low[-period:],
            np.abs(high[-period:] - np.roll(close, 1)[-period:]),
            np.abs(low[-period:] - np.roll(close, 1)[-period:]),
        )
        
        return float(np.mean(tr))
    
    def _adx(
        self,
        high: np.ndarray,
        low: np.ndarray,
        close: np.ndarray,
        period: int = 14,
    ) -> float:
        """Calculate ADX (simplified)."""
        if len(close) < period + 1:
            return 25.0  # Neutral value
        
        # Simplified ADX calculation
        tr = self._atr(high, low, close, period)
        
        plus_dm = np.maximum(np.diff(high[-period-1:]), 0)
        minus_dm = np.maximum(-np.diff(low[-period-1:]), 0)
        
        plus_di = np.mean(plus_dm) / tr * 100 if tr > 0 else 0
        minus_di = np.mean(minus_dm) / tr * 100 if tr > 0 else 0
        
        dx = abs(plus_di - minus_di) / (plus_di + minus_di) * 100 if (plus_di + minus_di) > 0 else 0
        
        return float(dx)
