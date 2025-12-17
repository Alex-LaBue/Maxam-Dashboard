"""
Hedging Service

Generates hedging recommendations and manages hedge positions.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

import numpy as np
import structlog

from src.core.config import settings
from src.core.kafka import RiskEventPublisher
from src.models import (
    HedgePosition,
    HedgeRecommendation,
    HedgeType,
    Position,
    PositionRisk,
    VaRResult,
)

logger = structlog.get_logger(__name__)


class HedgingService:
    """
    Hedging Service.
    
    Analyzes portfolio risk and generates hedging recommendations.
    """
    
    def __init__(self):
        self.publisher = RiskEventPublisher()
        self.enabled = settings.hedging_enabled
        self.var_threshold = settings.hedging_threshold_var_pct
        self.target_var = settings.hedging_target_var_pct
        
        # Hedge instrument mappings
        self.hedge_instruments = {
            "BTC": ["BTC-PERP", "BTC-PUT", "BITO-PUT"],
            "ETH": ["ETH-PERP", "ETH-PUT"],
            "SOL": ["SOL-PERP", "SOL-PUT"],
            "EQUITY": ["SPY-PUT", "VIX-CALL", "SH"],
            "CRYPTO": ["BTC-PERP", "USDT", "USDC"],
        }
    
    async def generate_recommendations(
        self,
        portfolio_id: str,
        positions: List[Position],
        var_result: VaRResult,
        max_hedge_cost_pct: float = 0.02,
    ) -> List[HedgeRecommendation]:
        """
        Generate hedging recommendations.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: Current positions
            var_result: VaR calculation result
            max_hedge_cost_pct: Maximum acceptable hedge cost
        
        Returns:
            List of hedging recommendations
        """
        if not self.enabled:
            return []
        
        recommendations = []
        
        # Check if VaR exceeds threshold
        if var_result.var_pct < self.var_threshold:
            logger.debug(
                "VaR below hedging threshold",
                current_var=var_result.var_pct,
                threshold=self.var_threshold,
            )
            return recommendations
        
        # Calculate required VaR reduction
        required_reduction = var_result.var_pct - self.target_var
        portfolio_value = var_result.portfolio_value
        
        # Strategy 1: Delta hedging for largest contributors
        delta_hedges = await self._generate_delta_hedges(
            portfolio_id=portfolio_id,
            positions=positions,
            contributions=var_result.position_contributions,
            portfolio_value=portfolio_value,
            target_reduction=required_reduction * 0.5,
            max_cost=max_hedge_cost_pct * 0.4,
        )
        recommendations.extend(delta_hedges)
        
        # Strategy 2: Portfolio insurance
        if required_reduction > 0.02:  # Only for significant risk
            insurance = await self._generate_portfolio_insurance(
                portfolio_id=portfolio_id,
                portfolio_value=portfolio_value,
                current_var=var_result.var_pct,
                target_var=self.target_var,
                max_cost=max_hedge_cost_pct * 0.4,
            )
            if insurance:
                recommendations.append(insurance)
        
        # Strategy 3: Diversification recommendations
        diversification = await self._generate_diversification_recs(
            portfolio_id=portfolio_id,
            positions=positions,
            contributions=var_result.position_contributions,
        )
        recommendations.extend(diversification)
        
        # Publish recommendations
        for rec in recommendations:
            await self.publisher.publish_hedge_recommendation(
                portfolio_id,
                rec.model_dump(mode="json"),
            )
        
        return recommendations
    
    async def _generate_delta_hedges(
        self,
        portfolio_id: str,
        positions: List[Position],
        contributions: List[PositionRisk],
        portfolio_value: Decimal,
        target_reduction: float,
        max_cost: float,
    ) -> List[HedgeRecommendation]:
        """Generate delta hedging recommendations for large risk contributors."""
        recommendations = []
        
        # Sort by VaR contribution
        sorted_contributions = sorted(
            contributions,
            key=lambda x: x.var_contribution_pct,
            reverse=True,
        )
        
        remaining_reduction = target_reduction
        
        for contrib in sorted_contributions[:3]:  # Top 3 contributors
            if remaining_reduction <= 0:
                break
            
            position = next(
                (p for p in positions if p.id == contrib.position_id),
                None
            )
            if not position:
                continue
            
            # Calculate hedge parameters
            hedge_ratio = min(0.5, remaining_reduction / contrib.var_contribution_pct)
            hedge_notional = position.market_value * Decimal(str(hedge_ratio))
            
            # Find appropriate hedge instrument
            hedge_instrument = self._find_hedge_instrument(position.symbol)
            
            # Estimate hedge effectiveness and cost
            effectiveness = 0.85  # Typical hedge effectiveness
            estimated_cost = float(hedge_notional) * 0.005  # 0.5% estimated cost
            
            if estimated_cost / float(portfolio_value) > max_cost:
                continue
            
            recommendations.append(HedgeRecommendation(
                id=uuid4(),
                portfolio_id=portfolio_id,
                hedge_type=HedgeType.DELTA_HEDGE,
                target_exposure=f"{position.symbol} long exposure",
                hedge_instrument=hedge_instrument,
                hedge_quantity=Decimal(str(float(position.quantity) * hedge_ratio)),
                hedge_notional=hedge_notional,
                expected_var_reduction=contrib.var_contribution_pct * hedge_ratio * effectiveness,
                expected_cost_pct=estimated_cost / float(portfolio_value) * 100,
                effectiveness=effectiveness,
                rationale=f"Reduce {position.symbol} risk contribution from {contrib.var_contribution_pct:.1f}% of portfolio VaR",
                urgency="high" if contrib.var_contribution_pct > 0.3 else "medium",
                created_at=datetime.utcnow(),
                valid_until=datetime.utcnow() + timedelta(hours=4),
            ))
            
            remaining_reduction -= contrib.var_contribution_pct * hedge_ratio * effectiveness
        
        return recommendations
    
    async def _generate_portfolio_insurance(
        self,
        portfolio_id: str,
        portfolio_value: Decimal,
        current_var: float,
        target_var: float,
        max_cost: float,
    ) -> Optional[HedgeRecommendation]:
        """Generate portfolio insurance recommendation (put options)."""
        # Calculate insurance parameters
        protection_level = current_var - target_var
        notional = portfolio_value * Decimal(str(protection_level))
        
        # Estimate put option cost (simplified)
        implied_vol = 0.30  # 30% assumed volatility
        time_to_expiry = 30 / 365  # 30 days
        option_cost_pct = implied_vol * np.sqrt(time_to_expiry) * 0.4
        
        if option_cost_pct > max_cost:
            # Too expensive, suggest alternative
            return HedgeRecommendation(
                id=uuid4(),
                portfolio_id=portfolio_id,
                hedge_type=HedgeType.PORTFOLIO_INSURANCE,
                target_exposure="Portfolio tail risk",
                hedge_instrument="Reduce positions instead - options too expensive",
                hedge_quantity=Decimal("0"),
                hedge_notional=Decimal("0"),
                expected_var_reduction=0.0,
                expected_cost_pct=option_cost_pct * 100,
                effectiveness=0.0,
                rationale="Put options too expensive at current volatility levels",
                urgency="low",
                created_at=datetime.utcnow(),
                valid_until=datetime.utcnow() + timedelta(hours=1),
            )
        
        return HedgeRecommendation(
            id=uuid4(),
            portfolio_id=portfolio_id,
            hedge_type=HedgeType.PORTFOLIO_INSURANCE,
            target_exposure="Portfolio downside risk",
            hedge_instrument="SPY PUT 5% OTM or BTC PUT 10% OTM",
            hedge_quantity=Decimal(str(float(notional) / 100)),  # Contracts
            hedge_notional=notional,
            expected_var_reduction=protection_level * 0.9,
            expected_cost_pct=option_cost_pct * 100,
            effectiveness=0.90,
            rationale=f"Protect against tail risk; current VaR {current_var:.1%} exceeds target {target_var:.1%}",
            urgency="medium",
            created_at=datetime.utcnow(),
            valid_until=datetime.utcnow() + timedelta(hours=8),
        )
    
    async def _generate_diversification_recs(
        self,
        portfolio_id: str,
        positions: List[Position],
        contributions: List[PositionRisk],
    ) -> List[HedgeRecommendation]:
        """Generate diversification-based risk reduction recommendations."""
        recommendations = []
        
        # Check for correlation clustering
        high_corr_positions = [
            c for c in contributions
            if c.correlation_to_portfolio > 0.8
        ]
        
        if len(high_corr_positions) > len(positions) * 0.5:
            # Most positions are highly correlated
            recommendations.append(HedgeRecommendation(
                id=uuid4(),
                portfolio_id=portfolio_id,
                hedge_type=HedgeType.DIVERSIFICATION,
                target_exposure="Portfolio correlation concentration",
                hedge_instrument="Add uncorrelated assets: Gold, Bonds, or stablecoins",
                hedge_quantity=Decimal("0"),
                hedge_notional=Decimal("0"),
                expected_var_reduction=0.10,  # 10% potential reduction
                expected_cost_pct=0.0,
                effectiveness=0.70,
                rationale="Portfolio lacks diversification - most positions highly correlated",
                urgency="low",
                created_at=datetime.utcnow(),
                valid_until=datetime.utcnow() + timedelta(days=1),
            ))
        
        return recommendations
    
    def _find_hedge_instrument(self, symbol: str) -> str:
        """Find appropriate hedge instrument for a symbol."""
        # Extract base asset
        base = symbol.split("/")[0] if "/" in symbol else symbol.split("-")[0]
        
        # Look up hedge instrument
        if base in self.hedge_instruments:
            return self.hedge_instruments[base][0]
        
        # Default to crypto hedge
        return self.hedge_instruments.get("CRYPTO", ["BTC-PERP"])[0]
    
    async def create_hedge_position(
        self,
        recommendation: HedgeRecommendation,
        execution_price: Decimal,
    ) -> HedgePosition:
        """
        Create a hedge position from a recommendation.
        
        In production, this would execute the hedge trade.
        """
        return HedgePosition(
            id=uuid4(),
            portfolio_id=recommendation.portfolio_id,
            hedge_type=recommendation.hedge_type,
            instrument=recommendation.hedge_instrument,
            quantity=recommendation.hedge_quantity,
            notional=recommendation.hedge_notional,
            entry_price=execution_price,
            current_price=execution_price,
            unrealized_pnl=Decimal("0"),
            hedged_exposure=recommendation.target_exposure,
            effectiveness=recommendation.effectiveness,
            opened_at=datetime.utcnow(),
            expires_at=recommendation.valid_until,
        )
    
    async def evaluate_hedge_effectiveness(
        self,
        hedge: HedgePosition,
        current_price: Decimal,
        hedged_asset_return: float,
    ) -> Dict[str, Any]:
        """
        Evaluate the effectiveness of an existing hedge.
        
        Returns metrics on how well the hedge is performing.
        """
        # Calculate hedge return
        hedge_return = float(
            (current_price - hedge.entry_price) / hedge.entry_price
        )
        
        # Calculate effectiveness (perfect hedge would have -1 correlation)
        # Simplified: effectiveness = -correlation of returns
        effectiveness = -np.corrcoef(
            [hedge_return],
            [hedged_asset_return]
        )[0, 1] if hedged_asset_return != 0 else 0
        
        # Update hedge
        hedge.current_price = current_price
        hedge.unrealized_pnl = (current_price - hedge.entry_price) * hedge.quantity
        hedge.effectiveness = effectiveness if not np.isnan(effectiveness) else 0.0
        
        return {
            "hedge_id": str(hedge.id),
            "instrument": hedge.instrument,
            "hedge_return": hedge_return,
            "hedged_asset_return": hedged_asset_return,
            "effectiveness": hedge.effectiveness,
            "unrealized_pnl": float(hedge.unrealized_pnl),
            "recommendation": self._get_hedge_recommendation(hedge),
        }
    
    def _get_hedge_recommendation(self, hedge: HedgePosition) -> str:
        """Get recommendation for hedge position."""
        if hedge.effectiveness < 0.5:
            return "Consider closing hedge - low effectiveness"
        if hedge.effectiveness > 0.9:
            return "Hedge performing well - maintain position"
        return "Monitor hedge performance"
