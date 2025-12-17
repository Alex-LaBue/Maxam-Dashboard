"""
Risk Manager

Main orchestrator service for risk management operations.
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
import numpy as np
import structlog

from src.core.config import settings
from src.core.redis import RiskCache
from src.core.kafka import RiskEventPublisher
from src.models import (
    GreeksPosition,
    HedgeRecommendation,
    HedgePosition,
    LimitType,
    PortfolioGreeks,
    PortfolioRiskSummary,
    Position,
    PositionRisk,
    RiskAlert,
    RiskLevel,
    RiskLimits,
    StressScenario,
    StressTestSuite,
    VaRResult,
)
from src.services.var_calculator import VaRCalculator
from src.services.limits_manager import LimitsManager
from src.services.hedging_service import HedgingService
from src.services.stress_testing import StressTestingService

logger = structlog.get_logger(__name__)


class RiskManager:
    """
    Risk Manager.
    
    Orchestrates all risk management operations and provides
    a unified interface for risk analysis.
    """
    
    def __init__(self):
        self.var_calculator = VaRCalculator()
        self.limits_manager = LimitsManager()
        self.hedging_service = HedgingService()
        self.stress_testing = StressTestingService()
        
        self.cache = RiskCache()
        self.publisher = RiskEventPublisher()
        self.http_client = httpx.AsyncClient(timeout=30.0)
        
        # State
        self.last_calculation: Dict[str, datetime] = {}
        self.active_alerts: Dict[str, List[RiskAlert]] = {}
    
    async def calculate_portfolio_risk(
        self,
        portfolio_id: str,
        positions: Optional[List[Position]] = None,
        include_stress_tests: bool = True,
        include_greeks: bool = True,
    ) -> PortfolioRiskSummary:
        """
        Calculate comprehensive risk metrics for a portfolio.
        
        Args:
            portfolio_id: Portfolio identifier
            positions: Optional positions (fetched if not provided)
            include_stress_tests: Include stress test results
            include_greeks: Include Greeks for derivatives
        
        Returns:
            Complete portfolio risk summary
        """
        logger.info("Calculating portfolio risk", portfolio_id=portfolio_id)
        
        # Fetch positions if not provided
        if positions is None:
            positions = await self._fetch_positions(portfolio_id)
        
        if not positions:
            return self._empty_risk_summary(portfolio_id)
        
        # Fetch historical returns
        returns_data = await self._fetch_returns_data(positions)
        
        # Calculate VaR
        var_95 = await self.var_calculator.calculate_var(
            portfolio_id=portfolio_id,
            positions=positions,
            returns_data=returns_data,
            method="parametric",
            confidence_level=0.95,
        )
        
        var_99 = await self.var_calculator.calculate_var(
            portfolio_id=portfolio_id,
            positions=positions,
            returns_data=returns_data,
            method="parametric",
            confidence_level=0.99,
        )
        
        # Fetch performance metrics
        perf_metrics = await self._fetch_performance_metrics(portfolio_id)
        current_drawdown = perf_metrics.get("current_drawdown", 0.0)
        max_drawdown = perf_metrics.get("max_drawdown", 0.0)
        current_leverage = perf_metrics.get("leverage", 1.0)
        
        # Check limits
        risk_limits = await self.limits_manager.check_limits(
            portfolio_id=portfolio_id,
            positions=positions,
            var_result=var_95,
            current_drawdown=current_drawdown,
            current_leverage=current_leverage,
        )
        
        # Generate alerts
        alerts = await self.limits_manager.generate_alerts(
            portfolio_id=portfolio_id,
            risk_limits=risk_limits,
        )
        self.active_alerts[portfolio_id] = alerts
        
        # Generate hedging recommendations
        hedge_recommendations = await self.hedging_service.generate_recommendations(
            portfolio_id=portfolio_id,
            positions=positions,
            var_result=var_95,
        )
        
        # Run stress tests
        stress_results = None
        if include_stress_tests:
            stress_results = await self.stress_testing.run_stress_tests(
                portfolio_id=portfolio_id,
                positions=positions,
            )
        
        # Calculate Greeks for derivatives
        portfolio_greeks = None
        if include_greeks:
            derivative_positions = [
                p for p in positions if p.asset_class == "derivative"
            ]
            if derivative_positions:
                portfolio_greeks = await self._calculate_portfolio_greeks(
                    portfolio_id, derivative_positions
                )
        
        # Calculate risk score
        risk_score = self._calculate_risk_score(
            var_pct=var_95.var_pct,
            drawdown=current_drawdown,
            leverage=current_leverage,
            limits_status=risk_limits,
        )
        
        # Determine overall risk level
        overall_risk_level = self._determine_risk_level(
            risk_score=risk_score,
            limits_status=risk_limits,
            alerts=alerts,
        )
        
        # Calculate concentrations
        portfolio_value = sum(pos.market_value for pos in positions)
        largest_position = max(
            (float(pos.market_value / portfolio_value) for pos in positions),
            default=0.0,
        )
        
        # Build summary
        summary = PortfolioRiskSummary(
            portfolio_id=portfolio_id,
            portfolio_value=portfolio_value,
            var_1d_95=var_95.var_amount,
            var_1d_99=var_99.var_amount,
            cvar_1d_95=var_95.cvar_amount,
            current_drawdown_pct=current_drawdown,
            max_drawdown_pct=max_drawdown,
            current_leverage=current_leverage,
            sharpe_ratio=perf_metrics.get("sharpe_ratio", 0.0),
            sortino_ratio=perf_metrics.get("sortino_ratio", 0.0),
            overall_risk_level=overall_risk_level,
            risk_score=risk_score,
            largest_position_pct=largest_position,
            largest_sector_pct=risk_limits.max_sector_current,
            largest_counterparty_pct=risk_limits.max_counterparty_current,
            limits_status=risk_limits,
            active_alerts=alerts,
            hedge_recommendations=hedge_recommendations,
            active_hedges=[],  # Fetch from database in production
            portfolio_greeks=portfolio_greeks,
            stress_test_results=stress_results,
            positions_count=len(positions),
            asset_classes=list(set(p.asset_class for p in positions)),
            calculated_at=datetime.utcnow(),
        )
        
        # Cache and publish
        await self._cache_and_publish_results(portfolio_id, summary, var_95)
        
        self.last_calculation[portfolio_id] = datetime.utcnow()
        
        return summary
    
    async def get_var(
        self,
        portfolio_id: str,
        method: str = "parametric",
        confidence_level: float = 0.95,
        holding_period: int = 1,
    ) -> VaRResult:
        """
        Calculate VaR for a portfolio.
        
        Standalone VaR calculation without full risk summary.
        """
        # Check cache first
        cached = await self.cache.get_var(portfolio_id)
        if cached and cached.get("method") == method:
            # Return cached if recent enough
            cached_time = datetime.fromisoformat(cached.get("calculated_at", ""))
            if datetime.utcnow() - cached_time < timedelta(minutes=5):
                return VaRResult(**cached)
        
        # Calculate fresh
        positions = await self._fetch_positions(portfolio_id)
        returns_data = await self._fetch_returns_data(positions)
        
        return await self.var_calculator.calculate_var(
            portfolio_id=portfolio_id,
            positions=positions,
            returns_data=returns_data,
            method=method,
            confidence_level=confidence_level,
            holding_period=holding_period,
        )
    
    async def check_trade_risk(
        self,
        portfolio_id: str,
        symbol: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
    ) -> Dict[str, Any]:
        """
        Check risk impact of a proposed trade.
        
        Returns approval/rejection with reasoning.
        """
        positions = await self._fetch_positions(portfolio_id)
        portfolio_value = sum(pos.market_value for pos in positions)
        
        # Calculate trade value
        trade_value = quantity * price
        trade_pct = float(trade_value / portfolio_value) if portfolio_value > 0 else 1.0
        
        # Get current limits
        cached_limits = await self.cache.get_limits(portfolio_id)
        
        # Check position size limit
        if trade_pct > settings.max_single_position_pct:
            return {
                "approved": False,
                "reason": f"Trade exceeds maximum position size ({trade_pct:.1%} > {settings.max_single_position_pct:.1%})",
                "trade_risk": {
                    "position_size_pct": trade_pct,
                    "limit": settings.max_single_position_pct,
                },
            }
        
        # Simulate post-trade VaR
        # In production, would create simulated portfolio
        estimated_var_impact = trade_pct * 0.5  # Simplified
        
        if cached_limits:
            current_var = cached_limits.get("current_var_pct", 0.0)
            new_var = current_var + estimated_var_impact
            
            if new_var > settings.max_portfolio_var_pct:
                return {
                    "approved": False,
                    "reason": f"Trade would breach VaR limit ({new_var:.1%} > {settings.max_portfolio_var_pct:.1%})",
                    "trade_risk": {
                        "current_var": current_var,
                        "estimated_new_var": new_var,
                        "limit": settings.max_portfolio_var_pct,
                    },
                }
        
        return {
            "approved": True,
            "reason": "Trade within risk limits",
            "trade_risk": {
                "position_size_pct": trade_pct,
                "estimated_var_impact": estimated_var_impact,
            },
        }
    
    async def get_active_alerts(
        self,
        portfolio_id: str,
        severity: Optional[str] = None,
    ) -> List[RiskAlert]:
        """Get active alerts for a portfolio."""
        alerts = self.active_alerts.get(portfolio_id, [])
        
        if severity:
            alerts = [a for a in alerts if a.severity.value == severity]
        
        # Also fetch from cache
        cached_alerts = await self.cache.get_alerts(portfolio_id)
        for alert_data in cached_alerts:
            alert = RiskAlert(**alert_data)
            if alert not in alerts:
                alerts.append(alert)
        
        return alerts
    
    async def acknowledge_alert(
        self,
        alert_id: str,
        acknowledged_by: str,
        notes: Optional[str] = None,
    ) -> bool:
        """Acknowledge a risk alert."""
        # In production, update in database
        logger.info(
            "Alert acknowledged",
            alert_id=alert_id,
            acknowledged_by=acknowledged_by,
            notes=notes,
        )
        return True
    
    async def _fetch_positions(self, portfolio_id: str) -> List[Position]:
        """Fetch positions from portfolio service."""
        try:
            response = await self.http_client.get(
                f"{settings.portfolio_service_url}/api/v1/portfolios/{portfolio_id}/positions"
            )
            if response.status_code == 200:
                data = response.json()
                return [Position(**p) for p in data.get("positions", [])]
        except Exception as e:
            logger.warning("Failed to fetch positions", error=str(e))
        
        # Return mock positions for development
        return self._mock_positions(portfolio_id)
    
    async def _fetch_returns_data(
        self,
        positions: List[Position],
    ) -> Dict[str, np.ndarray]:
        """Fetch historical returns for positions."""
        returns_data = {}
        
        for pos in positions:
            try:
                response = await self.http_client.get(
                    f"{settings.market_data_service_url}/api/v1/prices/{pos.symbol}/history",
                    params={"days": settings.var_lookback_days},
                )
                if response.status_code == 200:
                    data = response.json()
                    prices = [float(p["close"]) for p in data.get("prices", [])]
                    if len(prices) > 1:
                        returns = np.diff(np.log(prices))
                        returns_data[pos.symbol] = returns
            except Exception as e:
                logger.warning(f"Failed to fetch returns for {pos.symbol}", error=str(e))
        
        # Generate synthetic returns if no data
        if not returns_data:
            for pos in positions:
                returns_data[pos.symbol] = np.random.normal(0.001, 0.02, 252)
        
        return returns_data
    
    async def _fetch_performance_metrics(
        self,
        portfolio_id: str,
    ) -> Dict[str, float]:
        """Fetch performance metrics from portfolio service."""
        try:
            response = await self.http_client.get(
                f"{settings.portfolio_service_url}/api/v1/portfolios/{portfolio_id}/metrics"
            )
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            logger.warning("Failed to fetch metrics", error=str(e))
        
        # Return mock metrics
        return {
            "current_drawdown": 0.05,
            "max_drawdown": 0.12,
            "leverage": 1.5,
            "sharpe_ratio": 1.8,
            "sortino_ratio": 2.2,
        }
    
    async def _calculate_portfolio_greeks(
        self,
        portfolio_id: str,
        positions: List[Position],
    ) -> PortfolioGreeks:
        """Calculate portfolio Greeks for derivative positions."""
        position_greeks = []
        total_delta = 0.0
        total_gamma = 0.0
        total_vega = 0.0
        total_theta = 0.0
        total_rho = 0.0
        
        for pos in positions:
            # In production, calculate actual Greeks
            # Using simplified estimates here
            delta = float(pos.quantity) * 0.5
            gamma = float(pos.quantity) * 0.02
            vega = float(pos.quantity) * 10
            theta = -float(pos.quantity) * 0.5
            rho = float(pos.quantity) * 0.1
            
            position_greeks.append(GreeksPosition(
                symbol=pos.symbol,
                position_id=pos.id,
                delta=delta,
                gamma=gamma,
                vega=vega,
                theta=theta,
                rho=rho,
                notional=pos.market_value,
            ))
            
            total_delta += delta
            total_gamma += gamma
            total_vega += vega
            total_theta += theta
            total_rho += rho
        
        return PortfolioGreeks(
            portfolio_id=portfolio_id,
            total_delta=total_delta,
            total_gamma=total_gamma,
            total_vega=total_vega,
            total_theta=total_theta,
            total_rho=total_rho,
            delta_equivalent_usd=Decimal(str(total_delta * 100)),
            gamma_pnl_1pct_move=Decimal(str(total_gamma * 100)),
            vega_pnl_1vol_point=Decimal(str(total_vega)),
            theta_daily_decay=Decimal(str(total_theta)),
            position_greeks=position_greeks,
            calculated_at=datetime.utcnow(),
        )
    
    def _calculate_risk_score(
        self,
        var_pct: float,
        drawdown: float,
        leverage: float,
        limits_status: RiskLimits,
    ) -> float:
        """Calculate composite risk score (0-100)."""
        score = 0.0
        
        # VaR contribution (0-30)
        var_util = limits_status.var_utilization
        score += min(30, var_util * 30)
        
        # Drawdown contribution (0-25)
        dd_util = limits_status.drawdown_utilization
        score += min(25, dd_util * 25)
        
        # Leverage contribution (0-20)
        lev_util = limits_status.leverage_utilization
        score += min(20, lev_util * 20)
        
        # Concentration contribution (0-15)
        conc_util = max(
            limits_status.max_position_current / limits_status.max_position_pct,
            limits_status.max_sector_current / limits_status.max_sector_pct,
        )
        score += min(15, conc_util * 15)
        
        # Breach penalty (0-10)
        if limits_status.breaches:
            score += min(10, len(limits_status.breaches) * 3)
        
        return min(100, score)
    
    def _determine_risk_level(
        self,
        risk_score: float,
        limits_status: RiskLimits,
        alerts: List[RiskAlert],
    ) -> RiskLevel:
        """Determine overall risk level."""
        if limits_status.breaches or risk_score > 80:
            return RiskLevel.CRITICAL
        if limits_status.warnings or risk_score > 60:
            return RiskLevel.HIGH
        if risk_score > 40:
            return RiskLevel.MEDIUM
        return RiskLevel.LOW
    
    async def _cache_and_publish_results(
        self,
        portfolio_id: str,
        summary: PortfolioRiskSummary,
        var_result: VaRResult,
    ) -> None:
        """Cache results and publish events."""
        # Cache VaR
        await self.cache.set_var(
            portfolio_id,
            var_result.model_dump(mode="json"),
        )
        
        # Cache limits
        await self.cache.set_limits(
            portfolio_id,
            summary.limits_status.model_dump(mode="json"),
        )
        
        # Publish VaR update
        await self.publisher.publish_var_update(
            portfolio_id,
            {
                "var_1d_95": float(var_result.var_amount),
                "var_pct": var_result.var_pct,
                "risk_level": summary.overall_risk_level.value,
                "risk_score": summary.risk_score,
            },
        )
    
    def _mock_positions(self, portfolio_id: str) -> List[Position]:
        """Generate mock positions for development."""
        return [
            Position(
                portfolio_id=portfolio_id,
                symbol="SOL/USDT",
                asset_class="crypto",
                quantity=Decimal("1000"),
                entry_price=Decimal("140"),
                current_price=Decimal("150"),
                market_value=Decimal("150000"),
                unrealized_pnl=Decimal("10000"),
                weight_pct=0.30,
                sector="l1",
                exchange="binance",
            ),
            Position(
                portfolio_id=portfolio_id,
                symbol="BTC/USDT",
                asset_class="crypto",
                quantity=Decimal("2"),
                entry_price=Decimal("45000"),
                current_price=Decimal("50000"),
                market_value=Decimal("100000"),
                unrealized_pnl=Decimal("10000"),
                weight_pct=0.20,
                sector="store_of_value",
                exchange="coinbase",
            ),
            Position(
                portfolio_id=portfolio_id,
                symbol="ETH/USDT",
                asset_class="crypto",
                quantity=Decimal("30"),
                entry_price=Decimal("2800"),
                current_price=Decimal("3000"),
                market_value=Decimal("90000"),
                unrealized_pnl=Decimal("6000"),
                weight_pct=0.18,
                sector="smart_contract",
                exchange="binance",
            ),
        ]
    
    def _empty_risk_summary(self, portfolio_id: str) -> PortfolioRiskSummary:
        """Return empty risk summary."""
        return PortfolioRiskSummary(
            portfolio_id=portfolio_id,
            portfolio_value=Decimal("0"),
            var_1d_95=Decimal("0"),
            var_1d_99=Decimal("0"),
            cvar_1d_95=Decimal("0"),
            current_drawdown_pct=0.0,
            max_drawdown_pct=0.0,
            current_leverage=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            overall_risk_level=RiskLevel.LOW,
            risk_score=0.0,
            largest_position_pct=0.0,
            largest_sector_pct=0.0,
            largest_counterparty_pct=0.0,
            limits_status=RiskLimits(
                portfolio_id=portfolio_id,
                max_var_pct=settings.max_portfolio_var_pct,
                current_var_pct=0.0,
                var_utilization=0.0,
                max_cvar_pct=settings.max_portfolio_cvar_pct,
                current_cvar_pct=0.0,
                cvar_utilization=0.0,
                max_drawdown_pct=settings.max_drawdown_pct,
                current_drawdown_pct=0.0,
                drawdown_utilization=0.0,
                max_leverage=settings.max_leverage,
                current_leverage=0.0,
                leverage_utilization=0.0,
                max_position_pct=settings.max_single_position_pct,
                max_position_current=0.0,
                max_sector_pct=settings.max_sector_concentration_pct,
                max_sector_current=0.0,
                max_counterparty_pct=settings.max_counterparty_exposure_pct,
                max_counterparty_current=0.0,
                overall_status=RiskLevel.LOW,
            ),
            positions_count=0,
            asset_classes=[],
            calculated_at=datetime.utcnow(),
        )
    
    async def close(self) -> None:
        """Close resources."""
        await self.http_client.aclose()
