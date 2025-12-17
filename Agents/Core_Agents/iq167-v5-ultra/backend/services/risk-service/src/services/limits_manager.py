"""
Risk Limits Manager

Manages risk limits, monitors utilization, and generates alerts.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

import structlog

from src.core.config import settings
from src.core.redis import RiskCache
from src.core.kafka import RiskEventPublisher
from src.models import (
    AlertSeverity,
    AlertType,
    LimitType,
    Position,
    RiskAlert,
    RiskLevel,
    RiskLimit,
    RiskLimits,
    VaRResult,
)

logger = structlog.get_logger(__name__)


class LimitsManager:
    """
    Risk Limits Manager.
    
    Monitors risk limits, calculates utilization,
    and generates alerts on breaches.
    """
    
    def __init__(self):
        self.cache = RiskCache()
        self.publisher = RiskEventPublisher()
        
        # Default limits from config
        self.default_limits = {
            LimitType.VAR: settings.max_portfolio_var_pct,
            LimitType.CVAR: settings.max_portfolio_cvar_pct,
            LimitType.DRAWDOWN: settings.max_drawdown_pct,
            LimitType.LEVERAGE: settings.max_leverage,
            LimitType.POSITION_SIZE: settings.max_single_position_pct,
            LimitType.SECTOR_CONCENTRATION: settings.max_sector_concentration_pct,
            LimitType.COUNTERPARTY: settings.max_counterparty_exposure_pct,
        }
        
        # Alert thresholds
        self.warning_threshold = 0.80  # 80% utilization = warning
        self.breach_threshold = 1.00  # 100% = breach
    
    async def check_limits(
        self,
        portfolio_id: str,
        positions: List[Position],
        var_result: Optional[VaRResult] = None,
        current_drawdown: float = 0.0,
        current_leverage: float = 1.0,
        custom_limits: Optional[Dict[LimitType, float]] = None,
    ) -> RiskLimits:
        """
        Check all risk limits for a portfolio.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: Current positions
            var_result: VaR calculation result
            current_drawdown: Current drawdown percentage
            current_leverage: Current leverage ratio
            custom_limits: Override default limits
        
        Returns:
            RiskLimits with status of all limits
        """
        limits = custom_limits or self.default_limits.copy()
        portfolio_value = sum(pos.market_value for pos in positions)
        
        # Calculate current values
        current_var = var_result.var_pct if var_result else 0.0
        current_cvar = var_result.cvar_pct if var_result else 0.0
        
        # Calculate concentrations
        max_position_pct = self._calculate_max_position(positions, portfolio_value)
        sector_concentrations = self._calculate_sector_concentration(positions, portfolio_value)
        counterparty_concentrations = self._calculate_counterparty_concentration(positions, portfolio_value)
        
        max_sector_pct = max(sector_concentrations.values()) if sector_concentrations else 0.0
        max_counterparty_pct = max(counterparty_concentrations.values()) if counterparty_concentrations else 0.0
        
        # Build limit objects
        limit_objects = []
        breaches = []
        warnings = []
        
        # VaR Limit
        var_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.VAR,
            limit_value=limits[LimitType.VAR],
            current_value=current_var,
            description="Portfolio Value at Risk limit",
        )
        limit_objects.append(var_limit)
        if var_limit.is_breached:
            breaches.append("VaR limit breached")
        elif var_limit.is_warning:
            warnings.append("VaR approaching limit")
        
        # CVaR Limit
        cvar_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.CVAR,
            limit_value=limits[LimitType.CVAR],
            current_value=current_cvar,
            description="Portfolio Conditional VaR limit",
        )
        limit_objects.append(cvar_limit)
        if cvar_limit.is_breached:
            breaches.append("CVaR limit breached")
        elif cvar_limit.is_warning:
            warnings.append("CVaR approaching limit")
        
        # Drawdown Limit
        dd_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.DRAWDOWN,
            limit_value=limits[LimitType.DRAWDOWN],
            current_value=current_drawdown,
            description="Maximum drawdown limit",
        )
        limit_objects.append(dd_limit)
        if dd_limit.is_breached:
            breaches.append("Drawdown limit breached")
        elif dd_limit.is_warning:
            warnings.append("Drawdown approaching limit")
        
        # Leverage Limit
        lev_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.LEVERAGE,
            limit_value=limits[LimitType.LEVERAGE],
            current_value=current_leverage,
            description="Maximum leverage limit",
        )
        limit_objects.append(lev_limit)
        if lev_limit.is_breached:
            breaches.append("Leverage limit breached")
        elif lev_limit.is_warning:
            warnings.append("Leverage approaching limit")
        
        # Position Size Limit
        pos_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.POSITION_SIZE,
            limit_value=limits[LimitType.POSITION_SIZE],
            current_value=max_position_pct,
            description="Maximum single position size limit",
        )
        limit_objects.append(pos_limit)
        if pos_limit.is_breached:
            breaches.append("Position concentration limit breached")
        elif pos_limit.is_warning:
            warnings.append("Position concentration approaching limit")
        
        # Sector Concentration Limit
        sector_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.SECTOR_CONCENTRATION,
            limit_value=limits[LimitType.SECTOR_CONCENTRATION],
            current_value=max_sector_pct,
            description="Maximum sector concentration limit",
        )
        limit_objects.append(sector_limit)
        if sector_limit.is_breached:
            breaches.append("Sector concentration limit breached")
        elif sector_limit.is_warning:
            warnings.append("Sector concentration approaching limit")
        
        # Counterparty Limit
        cp_limit = self._create_limit(
            portfolio_id=portfolio_id,
            limit_type=LimitType.COUNTERPARTY,
            limit_value=limits[LimitType.COUNTERPARTY],
            current_value=max_counterparty_pct,
            description="Maximum counterparty exposure limit",
        )
        limit_objects.append(cp_limit)
        if cp_limit.is_breached:
            breaches.append("Counterparty exposure limit breached")
        elif cp_limit.is_warning:
            warnings.append("Counterparty exposure approaching limit")
        
        # Determine overall status
        if breaches:
            overall_status = RiskLevel.CRITICAL
        elif warnings:
            overall_status = RiskLevel.HIGH
        elif any(l.utilization_pct > 0.5 for l in limit_objects):
            overall_status = RiskLevel.MEDIUM
        else:
            overall_status = RiskLevel.LOW
        
        risk_limits = RiskLimits(
            portfolio_id=portfolio_id,
            max_var_pct=limits[LimitType.VAR],
            current_var_pct=current_var,
            var_utilization=var_limit.utilization_pct,
            max_cvar_pct=limits[LimitType.CVAR],
            current_cvar_pct=current_cvar,
            cvar_utilization=cvar_limit.utilization_pct,
            max_drawdown_pct=limits[LimitType.DRAWDOWN],
            current_drawdown_pct=current_drawdown,
            drawdown_utilization=dd_limit.utilization_pct,
            max_leverage=limits[LimitType.LEVERAGE],
            current_leverage=current_leverage,
            leverage_utilization=lev_limit.utilization_pct,
            max_position_pct=limits[LimitType.POSITION_SIZE],
            max_position_current=max_position_pct,
            max_sector_pct=limits[LimitType.SECTOR_CONCENTRATION],
            max_sector_current=max_sector_pct,
            max_counterparty_pct=limits[LimitType.COUNTERPARTY],
            max_counterparty_current=max_counterparty_pct,
            limits=limit_objects,
            breaches=breaches,
            warnings=warnings,
            overall_status=overall_status,
            updated_at=datetime.utcnow(),
        )
        
        # Cache limits
        await self.cache.set_limits(portfolio_id, risk_limits.model_dump(mode="json"))
        
        return risk_limits
    
    def _create_limit(
        self,
        portfolio_id: str,
        limit_type: LimitType,
        limit_value: float,
        current_value: float,
        description: str,
    ) -> RiskLimit:
        """Create a risk limit object."""
        utilization = current_value / limit_value if limit_value > 0 else 0.0
        is_breached = utilization >= self.breach_threshold
        is_warning = not is_breached and utilization >= self.warning_threshold
        
        return RiskLimit(
            id=uuid4(),
            portfolio_id=portfolio_id,
            limit_type=limit_type,
            limit_value=limit_value,
            current_value=current_value,
            utilization_pct=utilization,
            breach_threshold_pct=self.warning_threshold,
            is_breached=is_breached,
            is_warning=is_warning,
            description=description,
            updated_at=datetime.utcnow(),
        )
    
    def _calculate_max_position(
        self,
        positions: List[Position],
        portfolio_value: Decimal,
    ) -> float:
        """Calculate maximum position as percentage of portfolio."""
        if not positions or portfolio_value == 0:
            return 0.0
        
        max_value = max(pos.market_value for pos in positions)
        return float(max_value / portfolio_value)
    
    def _calculate_sector_concentration(
        self,
        positions: List[Position],
        portfolio_value: Decimal,
    ) -> Dict[str, float]:
        """Calculate sector concentrations."""
        if not positions or portfolio_value == 0:
            return {}
        
        sector_values: Dict[str, Decimal] = {}
        for pos in positions:
            sector = pos.sector or "unknown"
            if sector not in sector_values:
                sector_values[sector] = Decimal("0")
            sector_values[sector] += pos.market_value
        
        return {
            sector: float(value / portfolio_value)
            for sector, value in sector_values.items()
        }
    
    def _calculate_counterparty_concentration(
        self,
        positions: List[Position],
        portfolio_value: Decimal,
    ) -> Dict[str, float]:
        """Calculate counterparty (exchange/custodian) concentrations."""
        if not positions or portfolio_value == 0:
            return {}
        
        counterparty_values: Dict[str, Decimal] = {}
        for pos in positions:
            counterparty = pos.exchange or pos.custodian or "unknown"
            if counterparty not in counterparty_values:
                counterparty_values[counterparty] = Decimal("0")
            counterparty_values[counterparty] += pos.market_value
        
        return {
            cp: float(value / portfolio_value)
            for cp, value in counterparty_values.items()
        }
    
    async def generate_alerts(
        self,
        portfolio_id: str,
        risk_limits: RiskLimits,
    ) -> List[RiskAlert]:
        """Generate alerts for limit breaches and warnings."""
        alerts = []
        
        for limit in risk_limits.limits:
            if limit.is_breached:
                alert = self._create_alert(
                    portfolio_id=portfolio_id,
                    limit=limit,
                    severity=AlertSeverity.CRITICAL,
                )
                alerts.append(alert)
                
                # Publish alert
                await self.publisher.publish_alert(alert.model_dump(mode="json"))
                await self.publisher.publish_limit_breach(
                    portfolio_id,
                    {
                        "limit_type": limit.limit_type.value,
                        "current_value": limit.current_value,
                        "limit_value": limit.limit_value,
                        "utilization": limit.utilization_pct,
                    }
                )
                
            elif limit.is_warning:
                alert = self._create_alert(
                    portfolio_id=portfolio_id,
                    limit=limit,
                    severity=AlertSeverity.WARNING,
                )
                alerts.append(alert)
                
                # Publish warning
                await self.publisher.publish_alert(alert.model_dump(mode="json"))
        
        # Cache alerts
        for alert in alerts:
            await self.cache.add_alert(portfolio_id, alert.model_dump(mode="json"))
        
        return alerts
    
    def _create_alert(
        self,
        portfolio_id: str,
        limit: RiskLimit,
        severity: AlertSeverity,
    ) -> RiskAlert:
        """Create a risk alert."""
        alert_type_map = {
            LimitType.VAR: AlertType.VAR_BREACH,
            LimitType.CVAR: AlertType.CVAR_BREACH,
            LimitType.DRAWDOWN: AlertType.DRAWDOWN_BREACH,
            LimitType.LEVERAGE: AlertType.LEVERAGE_BREACH,
            LimitType.POSITION_SIZE: AlertType.CONCENTRATION_BREACH,
            LimitType.SECTOR_CONCENTRATION: AlertType.CONCENTRATION_BREACH,
            LimitType.COUNTERPARTY: AlertType.COUNTERPARTY_BREACH,
        }
        
        is_breach = severity == AlertSeverity.CRITICAL
        
        return RiskAlert(
            id=uuid4(),
            portfolio_id=portfolio_id,
            alert_type=alert_type_map.get(limit.limit_type, AlertType.VAR_BREACH),
            severity=severity,
            title=f"{limit.limit_type.value.upper()} {'Breach' if is_breach else 'Warning'}",
            message=f"{limit.description}: {limit.current_value:.2%} vs limit {limit.limit_value:.2%}",
            current_value=limit.current_value,
            threshold_value=limit.limit_value,
            utilization_pct=limit.utilization_pct,
            recommended_action=self._get_recommended_action(limit),
            metadata={
                "limit_type": limit.limit_type.value,
                "is_breach": is_breach,
            },
            created_at=datetime.utcnow(),
        )
    
    def _get_recommended_action(self, limit: RiskLimit) -> str:
        """Get recommended action for limit breach/warning."""
        actions = {
            LimitType.VAR: "Consider reducing position sizes or adding hedges",
            LimitType.CVAR: "Review tail risk exposure and consider protective puts",
            LimitType.DRAWDOWN: "Reduce risk exposure immediately",
            LimitType.LEVERAGE: "Reduce margin positions or add collateral",
            LimitType.POSITION_SIZE: "Trim largest position to comply with limits",
            LimitType.SECTOR_CONCENTRATION: "Diversify across sectors",
            LimitType.COUNTERPARTY: "Distribute holdings across multiple venues",
        }
        return actions.get(limit.limit_type, "Review risk exposure")
    
    async def update_limit(
        self,
        portfolio_id: str,
        limit_type: LimitType,
        new_value: float,
        reason: str,
    ) -> RiskLimit:
        """Update a risk limit value."""
        logger.info(
            "Updating risk limit",
            portfolio_id=portfolio_id,
            limit_type=limit_type.value,
            new_value=new_value,
            reason=reason,
        )
        
        # In production, persist to database
        self.default_limits[limit_type] = new_value
        
        return RiskLimit(
            id=uuid4(),
            portfolio_id=portfolio_id,
            limit_type=limit_type,
            limit_value=new_value,
            current_value=0.0,
            utilization_pct=0.0,
            description=f"Updated: {reason}",
            updated_at=datetime.utcnow(),
        )
