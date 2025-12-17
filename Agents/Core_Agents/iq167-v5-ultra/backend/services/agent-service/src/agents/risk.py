"""
Risk Management Agent

Monitors portfolio risk, enforces limits, and provides hedging recommendations.
Has VETO power over trading decisions.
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
    RiskAnalysis,
    RiskLevel,
    SignalDirection,
    SignalStrength,
)
from src.core.config import settings

logger = structlog.get_logger(__name__)


class RiskAgent(BaseAgent):
    """
    Risk Management Agent
    
    Responsibilities:
    - Real-time risk monitoring (VaR, CVaR)
    - Position limit enforcement
    - Drawdown monitoring
    - Smart contract risk assessment
    - Counterparty risk management
    - Hedging recommendations
    - VETO power on risky trades
    """
    
    def __init__(self):
        super().__init__(
            agent_type=AgentType.RISK,
            name="Risk Management Agent",
            weight=0.10,  # Lower weight but has veto power
            confidence_threshold=0.50,
        )
        
        self.max_var_pct = settings.risk_max_var_pct
        self.max_drawdown_pct = settings.risk_max_drawdown_pct
        self.max_leverage = settings.risk_max_leverage
    
    async def analyze(self, symbol: str, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Perform comprehensive risk analysis."""
        
        # Get portfolio state
        portfolio = await self._get_portfolio_state()
        
        # Calculate VaR and CVaR
        var_1d = await self._calculate_var(portfolio, confidence=0.95)
        cvar_1d = await self._calculate_cvar(portfolio, confidence=0.95)
        
        # Calculate current drawdown
        max_drawdown = await self._calculate_drawdown(portfolio)
        
        # Calculate leverage
        current_leverage = self._calculate_leverage(portfolio)
        margin_utilization = self._calculate_margin_utilization(portfolio)
        
        # Assess position-level risks
        position_risks = await self._assess_position_risks(portfolio)
        
        # Assess smart contract risks
        sc_risks = await self._assess_smart_contract_risks(portfolio)
        
        # Assess counterparty risks
        cp_risks = await self._assess_counterparty_risks(portfolio)
        
        # Determine overall risk level
        overall_risk = self._determine_risk_level(
            var_1d, cvar_1d, max_drawdown, current_leverage
        )
        
        # Generate risk alerts
        alerts = self._generate_alerts(
            var_1d, cvar_1d, max_drawdown, current_leverage, margin_utilization
        )
        
        # Generate hedging recommendations
        hedging = await self._generate_hedging_recommendations(portfolio, position_risks)
        
        # Check if trading should be allowed
        approved, breached_limits = self._check_trading_approval(
            var_1d, max_drawdown, current_leverage
        )
        
        return RiskAnalysis(
            portfolio_var_1d=Decimal(str(var_1d)),
            portfolio_cvar_1d=Decimal(str(cvar_1d)),
            max_drawdown=max_drawdown,
            current_leverage=current_leverage,
            margin_utilization=margin_utilization,
            position_risks=position_risks,
            smart_contract_risks=sc_risks,
            counterparty_risks=cp_risks,
            overall_risk_level=overall_risk,
            risk_alerts=alerts,
            hedging_recommendations=hedging,
            approved_for_trading=approved,
            risk_limits_breached=breached_limits,
        ).model_dump()
    
    async def generate_signal(
        self,
        symbol: str,
        analysis: Dict[str, Any],
    ) -> Optional[AgentSignal]:
        """Generate risk-based signal (primarily defensive)."""
        
        overall_risk = RiskLevel(analysis["overall_risk_level"])
        approved = analysis["approved_for_trading"]
        alerts = analysis["risk_alerts"]
        
        # Risk agent generates signals to reduce risk, not to initiate positions
        position_risk = analysis["position_risks"].get(symbol, {})
        
        # Calculate risk score (negative = reduce position)
        score = 0
        
        # VaR contribution
        var_pct = float(analysis["portfolio_var_1d"]) / 100  # Assuming % format
        if var_pct > self.max_var_pct:
            score -= 30
        
        # Drawdown contribution
        drawdown = analysis["max_drawdown"]
        if drawdown > self.max_drawdown_pct:
            score -= 40
        
        # Leverage contribution
        leverage = analysis["current_leverage"]
        if leverage > self.max_leverage:
            score -= 30
        elif leverage > self.max_leverage * 0.8:
            score -= 15
        
        # Position-specific risk
        pos_var = position_risk.get("var_contribution", 0)
        if pos_var > 0.02:  # >2% VaR contribution
            score -= 20
        
        # Smart contract risk
        sc_risk = analysis["smart_contract_risks"].get(symbol, 0)
        if sc_risk > 0.5:
            score -= 25
        
        # Normalize score
        score = max(-100, min(100, score))
        
        # Determine direction
        if score < -30:
            direction = SignalDirection.CLOSE  # Reduce/close position
        elif score < 0:
            direction = SignalDirection.SHORT  # Hedge or reduce
        else:
            direction = SignalDirection.NEUTRAL
        
        strength = self._score_to_strength(score)
        
        # Calculate confidence based on data quality
        confidence = self._calculate_confidence(analysis)
        
        # Risk agent should always generate signal if limits breached
        if not approved:
            confidence = 1.0
            score = -100
            direction = SignalDirection.CLOSE
            strength = SignalStrength.STRONG
        
        if confidence < self.confidence_threshold and direction == SignalDirection.NEUTRAL:
            return None
        
        # Build reasoning
        reasoning_parts = []
        
        if not approved:
            reasoning_parts.append(f"RISK LIMITS BREACHED: {', '.join(analysis['risk_limits_breached'])}")
        
        if overall_risk == RiskLevel.CRITICAL:
            reasoning_parts.append("Critical risk level - immediate action required")
        elif overall_risk == RiskLevel.HIGH:
            reasoning_parts.append("High risk level - consider reducing exposure")
        
        if alerts:
            reasoning_parts.append(f"Alerts: {alerts[0]}")
        
        if analysis["hedging_recommendations"]:
            reasoning_parts.append("Hedging recommended")
        
        reasoning = ". ".join(reasoning_parts) if reasoning_parts else "Risk within acceptable limits"
        
        return self._create_signal(
            symbol=symbol,
            direction=direction,
            strength=strength,
            confidence=confidence,
            score=score,
            reasoning=reasoning,
            factors={
                "overall_risk_level": overall_risk.value,
                "var_1d": str(analysis["portfolio_var_1d"]),
                "cvar_1d": str(analysis["portfolio_cvar_1d"]),
                "max_drawdown": analysis["max_drawdown"],
                "current_leverage": analysis["current_leverage"],
                "approved_for_trading": approved,
                "risk_alerts": alerts[:3],
                "limits_breached": analysis["risk_limits_breached"],
            },
            timeframe="1h",
            ttl_minutes=60,
        )
    
    async def _get_portfolio_state(self) -> Dict[str, Any]:
        """Get current portfolio state for risk calculations."""
        import random
        
        return {
            "total_value": random.uniform(1e6, 1e7),
            "initial_value": random.uniform(1e6, 1.2e7),
            "positions": {
                "SOL/USDT": {"value": random.uniform(1e5, 5e5), "leverage": 1},
                "BTC/USDT": {"value": random.uniform(2e5, 8e5), "leverage": 1},
                "ETH/USDT": {"value": random.uniform(1e5, 4e5), "leverage": 1},
            },
            "margin_used": random.uniform(1e5, 5e5),
            "margin_available": random.uniform(5e5, 2e6),
            "unrealized_pnl": random.uniform(-5e4, 5e4),
        }
    
    async def _calculate_var(
        self,
        portfolio: Dict[str, Any],
        confidence: float = 0.95,
        horizon_days: int = 1,
    ) -> float:
        """Calculate Value at Risk."""
        import random
        
        # Simplified VaR calculation
        # In production, use historical simulation or Monte Carlo
        total_value = portfolio.get("total_value", 1e6)
        
        # Assume portfolio volatility
        daily_vol = random.uniform(0.02, 0.05)
        
        # Parametric VaR
        z_score = 1.645 if confidence == 0.95 else 2.326  # 95% or 99%
        var_pct = daily_vol * z_score * np.sqrt(horizon_days)
        
        return total_value * var_pct
    
    async def _calculate_cvar(
        self,
        portfolio: Dict[str, Any],
        confidence: float = 0.95,
    ) -> float:
        """Calculate Conditional VaR (Expected Shortfall)."""
        var = await self._calculate_var(portfolio, confidence)
        
        # CVaR is typically 20-30% higher than VaR
        return var * 1.25
    
    async def _calculate_drawdown(self, portfolio: Dict[str, Any]) -> float:
        """Calculate current drawdown from peak."""
        current = portfolio.get("total_value", 1e6)
        peak = portfolio.get("initial_value", current)  # Simplified
        
        if peak <= 0:
            return 0
        
        drawdown = (peak - current) / peak
        return max(0, drawdown)
    
    def _calculate_leverage(self, portfolio: Dict[str, Any]) -> float:
        """Calculate current leverage."""
        total_value = portfolio.get("total_value", 1)
        positions = portfolio.get("positions", {})
        
        gross_exposure = sum(
            pos.get("value", 0) * pos.get("leverage", 1)
            for pos in positions.values()
        )
        
        return gross_exposure / total_value if total_value > 0 else 0
    
    def _calculate_margin_utilization(self, portfolio: Dict[str, Any]) -> float:
        """Calculate margin utilization."""
        margin_used = portfolio.get("margin_used", 0)
        margin_total = margin_used + portfolio.get("margin_available", 1)
        
        return margin_used / margin_total if margin_total > 0 else 0
    
    async def _assess_position_risks(
        self,
        portfolio: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        """Assess risk for each position."""
        import random
        
        positions = portfolio.get("positions", {})
        total_value = portfolio.get("total_value", 1)
        
        result = {}
        for symbol, pos in positions.items():
            weight = pos.get("value", 0) / total_value
            
            result[symbol] = {
                "weight": weight,
                "var_contribution": weight * random.uniform(0.01, 0.03),
                "beta": random.uniform(0.8, 1.5),
                "volatility": random.uniform(0.3, 0.8),
                "correlation_to_portfolio": random.uniform(0.5, 0.95),
                "liquidity_risk": random.uniform(0, 1),
            }
        
        return result
    
    async def _assess_smart_contract_risks(
        self,
        portfolio: Dict[str, Any],
    ) -> Dict[str, float]:
        """Assess smart contract risks for DeFi positions."""
        import random
        
        positions = portfolio.get("positions", {})
        
        # Risk score 0-1 (higher = more risk)
        return {
            symbol: random.uniform(0.1, 0.4)
            for symbol in positions.keys()
        }
    
    async def _assess_counterparty_risks(
        self,
        portfolio: Dict[str, Any],
    ) -> Dict[str, float]:
        """Assess counterparty/exchange risks."""
        import random
        
        # Risk by venue
        return {
            "Binance": random.uniform(0.05, 0.15),
            "Coinbase": random.uniform(0.05, 0.10),
            "Jupiter": random.uniform(0.10, 0.25),
            "Raydium": random.uniform(0.15, 0.30),
        }
    
    def _determine_risk_level(
        self,
        var_1d: float,
        cvar_1d: float,
        max_drawdown: float,
        leverage: float,
    ) -> RiskLevel:
        """Determine overall risk level."""
        risk_score = 0
        
        # VaR contribution
        var_pct = var_1d / 1e6  # Normalize
        if var_pct > self.max_var_pct * 1.5:
            risk_score += 3
        elif var_pct > self.max_var_pct:
            risk_score += 2
        elif var_pct > self.max_var_pct * 0.7:
            risk_score += 1
        
        # Drawdown contribution
        if max_drawdown > self.max_drawdown_pct:
            risk_score += 3
        elif max_drawdown > self.max_drawdown_pct * 0.7:
            risk_score += 2
        elif max_drawdown > self.max_drawdown_pct * 0.5:
            risk_score += 1
        
        # Leverage contribution
        if leverage > self.max_leverage:
            risk_score += 3
        elif leverage > self.max_leverage * 0.8:
            risk_score += 2
        elif leverage > self.max_leverage * 0.6:
            risk_score += 1
        
        if risk_score >= 7:
            return RiskLevel.CRITICAL
        elif risk_score >= 5:
            return RiskLevel.HIGH
        elif risk_score >= 3:
            return RiskLevel.MEDIUM
        return RiskLevel.LOW
    
    def _generate_alerts(
        self,
        var_1d: float,
        cvar_1d: float,
        max_drawdown: float,
        leverage: float,
        margin_util: float,
    ) -> List[str]:
        """Generate risk alerts."""
        alerts = []
        
        var_pct = var_1d / 1e6
        if var_pct > self.max_var_pct:
            alerts.append(f"VaR exceeds limit: {var_pct*100:.1f}% > {self.max_var_pct*100:.1f}%")
        
        if max_drawdown > self.max_drawdown_pct:
            alerts.append(f"Drawdown exceeds limit: {max_drawdown*100:.1f}% > {self.max_drawdown_pct*100:.1f}%")
        
        if leverage > self.max_leverage:
            alerts.append(f"Leverage exceeds limit: {leverage:.2f}x > {self.max_leverage:.1f}x")
        
        if margin_util > 0.8:
            alerts.append(f"High margin utilization: {margin_util*100:.1f}%")
        
        return alerts
    
    async def _generate_hedging_recommendations(
        self,
        portfolio: Dict[str, Any],
        position_risks: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Generate hedging recommendations."""
        recommendations = []
        
        for symbol, risk in position_risks.items():
            if risk.get("var_contribution", 0) > 0.02:
                recommendations.append({
                    "symbol": symbol,
                    "action": "HEDGE",
                    "instrument": f"{symbol.split('/')[0]}-PERP",
                    "size_pct": 0.3,
                    "reason": "High VaR contribution",
                })
        
        return recommendations
    
    def _check_trading_approval(
        self,
        var_1d: float,
        max_drawdown: float,
        leverage: float,
    ) -> tuple[bool, List[str]]:
        """Check if trading should be approved."""
        breached = []
        
        var_pct = var_1d / 1e6
        if var_pct > self.max_var_pct * 1.2:
            breached.append("VaR_LIMIT")
        
        if max_drawdown > self.max_drawdown_pct:
            breached.append("DRAWDOWN_LIMIT")
        
        if leverage > self.max_leverage * 1.1:
            breached.append("LEVERAGE_LIMIT")
        
        return len(breached) == 0, breached
    
    def _calculate_confidence(self, analysis: Dict[str, Any]) -> float:
        """Calculate confidence in risk assessment."""
        confidence = 0.7  # Base confidence
        
        # More data = higher confidence
        if analysis.get("position_risks"):
            confidence += 0.1
        
        if analysis.get("smart_contract_risks"):
            confidence += 0.05
        
        # Critical situations = higher confidence
        if RiskLevel(analysis["overall_risk_level"]) in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            confidence += 0.1
        
        return min(1.0, confidence)
