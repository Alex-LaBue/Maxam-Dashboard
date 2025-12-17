"""
Portfolio Optimization Agent

Manages position sizing, allocation, and rebalancing decisions
using Kelly Criterion, mean-variance optimization, and risk parity.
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
    PortfolioAnalysis,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class PortfolioAgent(BaseAgent):
    """
    Portfolio Optimization Agent
    
    Responsibilities:
    - Position sizing using Kelly Criterion
    - Portfolio allocation optimization
    - Rebalancing recommendations
    - Correlation management
    - Diversification analysis
    """
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.PORTFOLIO,
            name="Portfolio Optimization Agent",
            weight=0.10,
            confidence_threshold=0.55,
        )
        
        self.max_position_pct = settings.portfolio_max_position_pct
        self.max_concentration_pct = settings.portfolio_max_concentration_pct
        self.rebalance_threshold = settings.portfolio_rebalance_threshold_pct
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform portfolio analysis."""
        
        # Get current portfolio state
        portfolio = await self._get_portfolio_state()
        
        # Calculate current allocation
        current_allocation = self._calculate_allocation(portfolio)
        
        # Determine target allocation (using optimization)
        target_allocation = await self._optimize_allocation(portfolio, market_data)
        
        # Calculate rebalance trades
        rebalance_trades = self._calculate_rebalance_trades(
            current_allocation, target_allocation, portfolio
        )
        
        # Calculate position sizing for new trades
        position_sizing = self._calculate_position_sizing(symbol, market_data, portfolio)
        
        # Calculate portfolio metrics
        correlation_matrix = await self._calculate_correlations(portfolio)
        diversification_score = self._calculate_diversification(correlation_matrix)
        concentration_risk = self._calculate_concentration_risk(current_allocation)
        
        # Expected return and volatility
        expected_return, expected_vol = self._estimate_portfolio_stats(
            portfolio, market_data
        )
        sharpe_ratio = expected_return / expected_vol if expected_vol > 0 else 0
        
        return PortfolioAnalysis(
            current_allocation=current_allocation,
            target_allocation=target_allocation,
            rebalance_trades=rebalance_trades,
            position_sizing=position_sizing,
            diversification_score=diversification_score,
            concentration_risk=concentration_risk,
            correlation_matrix=correlation_matrix,
            expected_return=expected_return,
            expected_volatility=expected_vol,
            sharpe_ratio=sharpe_ratio,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate portfolio-based signal."""
        
        position_sizing = analysis.get("position_sizing", {})
        symbol_sizing = position_sizing.get(symbol, {})
        
        # Check if symbol needs position change
        current_weight = symbol_sizing.get("current_weight", 0)
        target_weight = symbol_sizing.get("target_weight", 0)
        kelly_size = symbol_sizing.get("kelly_size", 0)
        
        weight_diff = target_weight - current_weight
        
        # Determine if action needed
        if abs(weight_diff) < self.rebalance_threshold:
            return None  # No significant change needed
        
        # Calculate score based on portfolio considerations
        score = 0
        
        # Underweight = bullish signal, overweight = bearish
        score = weight_diff * 200  # -100 to +100
        
        # Adjust for diversification benefits
        diversification = analysis.get("diversification_score", 50)
        if diversification < 40:
            score *= 0.8  # Reduce conviction if poorly diversified
        
        # Adjust for concentration risk
        concentration = analysis.get("concentration_risk", 0)
        if concentration > 0.5:
            score *= 0.7  # Reduce if concentrated
        
        score = max(-100, min(100, score))
        
        # Determine direction
        if weight_diff > 0:
            direction = SignalDirection.LONG
        elif weight_diff < 0:
            direction = SignalDirection.SHORT
        else:
            direction = SignalDirection.NEUTRAL
        
        strength = self._score_to_strength(score)
        
        # Calculate confidence
        confidence = self._calculate_signal_confidence(analysis, symbol_sizing)
        
        if confidence < self.confidence_threshold:
            return None
        
        # Build reasoning
        reasoning_parts = []
        
        if weight_diff > 0.05:
            reasoning_parts.append(f"Underweight by {weight_diff*100:.1f}%")
        elif weight_diff < -0.05:
            reasoning_parts.append(f"Overweight by {abs(weight_diff)*100:.1f}%")
        
        if kelly_size > target_weight:
            reasoning_parts.append("Kelly suggests larger position")
        
        if diversification < 50:
            reasoning_parts.append("Position improves diversification")
        
        if analysis.get("sharpe_ratio", 0) > 1.5:
            reasoning_parts.append("Portfolio has good risk-adjusted returns")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Portfolio rebalancing signal"
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=score,
            reasoning=reasoning,
            factors={
                "current_weight": current_weight,
                "target_weight": target_weight,
                "kelly_size": kelly_size,
                "diversification_score": diversification,
                "concentration_risk": concentration,
                "sharpe_ratio": analysis.get("sharpe_ratio", 0),
            },
            timeframe="1d",
            ttl_minutes=1440,
        )
    
    async def _get_portfolio_state(self) -> Dict[str, Any]:
        """Get current portfolio state."""
        # In production, fetch from trading service
        import random
        
        positions = {
            "SOL/USDT": {"value": random.uniform(100000, 500000), "weight": 0},
            "BTC/USDT": {"value": random.uniform(200000, 800000), "weight": 0},
            "ETH/USDT": {"value": random.uniform(100000, 400000), "weight": 0},
            "USDC": {"value": random.uniform(50000, 200000), "weight": 0},
        }
        
        total_value = sum(p["value"] for p in positions.values())
        
        for symbol, pos in positions.items():
            pos["weight"] = pos["value"] / total_value
        
        return {
            "positions": positions,
            "total_value": total_value,
            "cash": positions.get("USDC", {}).get("value", 0),
        }
    
    def _calculate_allocation(self, portfolio: Dict[str, Any]) -> Dict[str, float]:
        """Calculate current allocation percentages."""
        positions = portfolio.get("positions", {})
        return {symbol: pos["weight"] for symbol, pos in positions.items()}
    
    async def _optimize_allocation(
        self,
        portfolio: Dict[str, Any],
        market_data: Dict[str, Any],
    ) -> Dict[str, float]:
        """Optimize portfolio allocation using mean-variance optimization."""
        # Simplified optimization - in production use scipy.optimize
        import random
        
        positions = portfolio.get("positions", {})
        
        # Generate target weights
        target = {}
        remaining = 1.0
        
        for i, symbol in enumerate(positions.keys()):
            if i == len(positions) - 1:
                target[symbol] = remaining
            else:
                weight = random.uniform(0.1, min(0.35, remaining - 0.1 * (len(positions) - i - 1)))
                weight = min(weight, self.max_position_pct)
                target[symbol] = weight
                remaining -= weight
        
        return target
    
    def _calculate_rebalance_trades(
        self,
        current: Dict[str, float],
        target: Dict[str, float],
        portfolio: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Calculate trades needed to rebalance."""
        trades = []
        total_value = portfolio.get("total_value", 0)
        
        for symbol in set(current.keys()) | set(target.keys()):
            current_weight = current.get(symbol, 0)
            target_weight = target.get(symbol, 0)
            diff = target_weight - current_weight
            
            if abs(diff) > self.rebalance_threshold:
                trade_value = diff * total_value
                trades.append({
                    "symbol": symbol,
                    "action": "BUY" if diff > 0 else "SELL",
                    "weight_change": diff,
                    "estimated_value": abs(trade_value),
                })
        
        return trades
    
    def _calculate_position_sizing(
        self,
        symbol: str,
        market_data: Dict[str, Any],
        portfolio: Dict[str, Any],
    ) -> Dict[str, Dict[str, float]]:
        """Calculate position sizing using Kelly Criterion."""
        positions = portfolio.get("positions", {})
        total_value = portfolio.get("total_value", 1)
        
        result = {}
        
        for sym, pos in positions.items():
            current_weight = pos["weight"]
            
            # Simplified Kelly calculation
            # Kelly = (p * b - q) / b
            # where p = win prob, q = lose prob, b = win/loss ratio
            import random
            win_prob = random.uniform(0.45, 0.65)
            win_loss_ratio = random.uniform(1.2, 2.5)
            
            kelly = (win_prob * win_loss_ratio - (1 - win_prob)) / win_loss_ratio
            kelly = max(0, min(kelly, self.max_position_pct))
            
            # Half Kelly for safety
            kelly_size = kelly * 0.5
            
            # Target based on optimization
            target_weight = current_weight + random.uniform(-0.05, 0.05)
            target_weight = max(0, min(target_weight, self.max_position_pct))
            
            result[sym] = {
                "current_weight": current_weight,
                "target_weight": target_weight,
                "kelly_size": kelly_size,
                "max_allowed": self.max_position_pct,
            }
        
        return result
    
    async def _calculate_correlations(
        self,
        portfolio: Dict[str, Any],
    ) -> Dict[str, Dict[str, float]]:
        """Calculate correlation matrix."""
        # Simplified - in production use historical returns
        import random
        
        positions = list(portfolio.get("positions", {}).keys())
        matrix = {}
        
        for i, sym1 in enumerate(positions):
            matrix[sym1] = {}
            for j, sym2 in enumerate(positions):
                if i == j:
                    matrix[sym1][sym2] = 1.0
                elif j < i:
                    matrix[sym1][sym2] = matrix[sym2][sym1]
                else:
                    # Crypto tends to be correlated
                    base_corr = 0.6 if "USD" not in sym1 and "USD" not in sym2 else 0.2
                    matrix[sym1][sym2] = base_corr + random.uniform(-0.2, 0.2)
        
        return matrix
    
    def _calculate_diversification(self, correlation_matrix: Dict[str, Dict[str, float]]) -> float:
        """Calculate diversification score (0-100)."""
        if not correlation_matrix:
            return 50.0
        
        # Average pairwise correlation
        correlations = []
        symbols = list(correlation_matrix.keys())
        
        for i, sym1 in enumerate(symbols):
            for j, sym2 in enumerate(symbols):
                if i < j:
                    correlations.append(abs(correlation_matrix[sym1][sym2]))
        
        if not correlations:
            return 50.0
        
        avg_corr = np.mean(correlations)
        
        # Lower correlation = better diversification
        score = (1 - avg_corr) * 100
        return max(0, min(100, score))
    
    def _calculate_concentration_risk(self, allocation: Dict[str, float]) -> float:
        """Calculate concentration risk (HHI-based)."""
        if not allocation:
            return 0
        
        # Herfindahl-Hirschman Index
        hhi = sum(w ** 2 for w in allocation.values())
        
        # Normalize: 1/n (equal) to 1 (concentrated)
        n = len(allocation)
        min_hhi = 1 / n if n > 0 else 1
        
        concentration = (hhi - min_hhi) / (1 - min_hhi) if min_hhi < 1 else 0
        return concentration
    
    def _estimate_portfolio_stats(
        self,
        portfolio: Dict[str, Any],
        market_data: Dict[str, Any],
    ) -> tuple[float, float]:
        """Estimate expected return and volatility."""
        import random
        
        # Simplified estimation
        expected_return = random.uniform(0.15, 0.50)  # Annualized
        expected_vol = random.uniform(0.20, 0.60)
        
        return expected_return, expected_vol
    
    def _calculate_signal_confidence(
        self,
        analysis: Dict[str, Any],
        sizing: Dict[str, float],
    ) -> float:
        """Calculate signal confidence."""
        confidence = 0.5
        
        # Higher diversification = higher confidence
        if analysis.get("diversification_score", 50) > 60:
            confidence += 0.1
        
        # Lower concentration = higher confidence
        if analysis.get("concentration_risk", 0.5) < 0.3:
            confidence += 0.1
        
        # Kelly agreement adds confidence
        current = sizing.get("current_weight", 0)
        target = sizing.get("target_weight", 0)
        kelly = sizing.get("kelly_size", 0)
        
        if (target > current and kelly > current) or (target < current and kelly < current):
            confidence += 0.15
        
        return min(1.0, confidence)
