"""
Performance Service

Business logic for performance metrics calculation.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import numpy as np
import structlog
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import NAVHistoryModel, PerformanceMetricsModel, PortfolioModel
from src.models import PerformanceMetrics, PeriodType

logger = structlog.get_logger()


class PerformanceService:
    """Service for performance metrics calculation."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def calculate_metrics(
        self,
        portfolio_id: UUID,
        period_type: PeriodType = PeriodType.MONTHLY,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        risk_free_rate: float = 0.05,
    ) -> PerformanceMetrics:
        """Calculate comprehensive performance metrics."""
        # Determine date range
        end_date = end_date or datetime.utcnow()
        
        if start_date is None:
            if period_type == PeriodType.DAILY:
                start_date = end_date - timedelta(days=1)
            elif period_type == PeriodType.WEEKLY:
                start_date = end_date - timedelta(days=7)
            elif period_type == PeriodType.MONTHLY:
                start_date = end_date - timedelta(days=30)
            elif period_type == PeriodType.QUARTERLY:
                start_date = end_date - timedelta(days=90)
            elif period_type == PeriodType.YEARLY:
                start_date = end_date - timedelta(days=365)
            else:  # all_time
                # Get portfolio creation date
                portfolio_query = select(PortfolioModel).where(
                    PortfolioModel.id == portfolio_id
                )
                result = await self.session.execute(portfolio_query)
                portfolio = result.scalar_one_or_none()
                start_date = portfolio.created_at if portfolio else end_date - timedelta(days=365)
        
        # Get NAV history
        nav_query = select(NAVHistoryModel).where(
            and_(
                NAVHistoryModel.portfolio_id == portfolio_id,
                NAVHistoryModel.recorded_at >= start_date,
                NAVHistoryModel.recorded_at <= end_date,
            )
        ).order_by(NAVHistoryModel.recorded_at)
        
        result = await self.session.execute(nav_query)
        nav_records = result.scalars().all()
        
        if len(nav_records) < 2:
            return self._empty_metrics(portfolio_id, period_type, start_date, end_date)
        
        # Extract NAV values
        nav_values = [float(r.nav) for r in nav_records]
        
        # Calculate returns
        returns = []
        for i in range(1, len(nav_values)):
            if nav_values[i - 1] > 0:
                ret = (nav_values[i] - nav_values[i - 1]) / nav_values[i - 1]
                returns.append(ret)
        
        if not returns:
            return self._empty_metrics(portfolio_id, period_type, start_date, end_date)
        
        returns_array = np.array(returns)
        
        # Total return
        total_return = (nav_values[-1] - nav_values[0]) / nav_values[0] if nav_values[0] > 0 else 0
        
        # Annualized return
        days = (end_date - start_date).days
        if days > 0:
            annualized_return = (1 + total_return) ** (365 / days) - 1
        else:
            annualized_return = 0
        
        # Volatility (annualized)
        if len(returns_array) > 1:
            daily_vol = np.std(returns_array)
            volatility = daily_vol * np.sqrt(252)
        else:
            volatility = 0
        
        # Sharpe Ratio
        daily_rf = risk_free_rate / 252
        excess_returns = returns_array - daily_rf
        if volatility > 0:
            sharpe_ratio = (np.mean(excess_returns) * 252) / volatility
        else:
            sharpe_ratio = 0
        
        # Sortino Ratio
        negative_returns = returns_array[returns_array < 0]
        if len(negative_returns) > 0:
            downside_vol = np.std(negative_returns) * np.sqrt(252)
            sortino_ratio = (np.mean(excess_returns) * 252) / downside_vol if downside_vol > 0 else 0
        else:
            sortino_ratio = float('inf') if np.mean(excess_returns) > 0 else 0
        
        # Max Drawdown
        running_max = nav_values[0]
        max_drawdown = 0
        current_drawdown = 0
        
        for nav in nav_values:
            running_max = max(running_max, nav)
            if running_max > 0:
                drawdown = (running_max - nav) / running_max
                max_drawdown = max(max_drawdown, drawdown)
                current_drawdown = drawdown
        
        # Win/Loss stats
        winning_days = len([r for r in returns_array if r > 0])
        losing_days = len([r for r in returns_array if r < 0])
        total_days = winning_days + losing_days
        
        win_rate = winning_days / total_days if total_days > 0 else 0
        
        avg_win = np.mean(returns_array[returns_array > 0]) if winning_days > 0 else 0
        avg_loss = abs(np.mean(returns_array[returns_array < 0])) if losing_days > 0 else 0
        
        # Profit Factor
        total_gains = sum(r for r in returns_array if r > 0)
        total_losses = abs(sum(r for r in returns_array if r < 0))
        profit_factor = total_gains / total_losses if total_losses > 0 else float('inf') if total_gains > 0 else 0
        
        metrics = PerformanceMetrics(
            portfolio_id=portfolio_id,
            period_type=period_type.value,
            period_start=start_date,
            period_end=end_date,
            total_return_pct=Decimal(str(round(total_return * 100, 4))),
            annualized_return_pct=Decimal(str(round(annualized_return * 100, 4))),
            volatility=Decimal(str(round(volatility * 100, 4))),
            sharpe_ratio=Decimal(str(round(sharpe_ratio, 4))),
            sortino_ratio=Decimal(str(round(min(sortino_ratio, 999), 4))),
            max_drawdown_pct=Decimal(str(round(max_drawdown * 100, 4))),
            current_drawdown_pct=Decimal(str(round(current_drawdown * 100, 4))),
            win_rate=Decimal(str(round(win_rate * 100, 2))),
            profit_factor=Decimal(str(round(min(profit_factor, 999), 4))),
            average_win=Decimal(str(round(avg_win * 100, 4))),
            average_loss=Decimal(str(round(avg_loss * 100, 4))),
            total_trades=total_days,
            winning_trades=winning_days,
            losing_trades=losing_days,
            calculated_at=datetime.utcnow(),
        )
        
        # Save to database
        await self._save_metrics(metrics)
        
        return metrics
    
    async def get_metrics_history(
        self,
        portfolio_id: UUID,
        period_type: PeriodType = PeriodType.MONTHLY,
        limit: int = 12,
    ) -> List[PerformanceMetrics]:
        """Get historical performance metrics."""
        query = select(PerformanceMetricsModel).where(
            and_(
                PerformanceMetricsModel.portfolio_id == portfolio_id,
                PerformanceMetricsModel.period_type == period_type.value,
            )
        ).order_by(PerformanceMetricsModel.period_end.desc()).limit(limit)
        
        result = await self.session.execute(query)
        records = result.scalars().all()
        
        return [
            PerformanceMetrics(
                portfolio_id=r.portfolio_id,
                period_type=r.period_type,
                period_start=r.period_start,
                period_end=r.period_end,
                total_return_pct=r.total_return_pct,
                annualized_return_pct=r.annualized_return_pct,
                volatility=r.volatility,
                sharpe_ratio=r.sharpe_ratio,
                sortino_ratio=r.sortino_ratio,
                max_drawdown_pct=r.max_drawdown_pct,
                current_drawdown_pct=Decimal("0"),
                win_rate=r.win_rate,
                profit_factor=r.profit_factor,
                average_win=Decimal("0"),
                average_loss=Decimal("0"),
                total_trades=r.total_trades,
                winning_trades=r.winning_trades,
                losing_trades=r.losing_trades,
                calculated_at=r.calculated_at,
            )
            for r in records
        ]
    
    async def _save_metrics(self, metrics: PerformanceMetrics) -> None:
        """Save performance metrics to database."""
        model = PerformanceMetricsModel(
            id=uuid4(),
            portfolio_id=metrics.portfolio_id,
            period_type=metrics.period_type,
            period_start=metrics.period_start,
            period_end=metrics.period_end,
            total_return_pct=metrics.total_return_pct,
            annualized_return_pct=metrics.annualized_return_pct,
            volatility=metrics.volatility,
            sharpe_ratio=metrics.sharpe_ratio,
            sortino_ratio=metrics.sortino_ratio,
            max_drawdown_pct=metrics.max_drawdown_pct,
            win_rate=metrics.win_rate,
            profit_factor=metrics.profit_factor,
            total_trades=metrics.total_trades,
            winning_trades=metrics.winning_trades,
            losing_trades=metrics.losing_trades,
            calculated_at=metrics.calculated_at,
        )
        
        self.session.add(model)
        await self.session.flush()
    
    def _empty_metrics(
        self,
        portfolio_id: UUID,
        period_type: PeriodType,
        start_date: datetime,
        end_date: datetime,
    ) -> PerformanceMetrics:
        """Return empty metrics when insufficient data."""
        return PerformanceMetrics(
            portfolio_id=portfolio_id,
            period_type=period_type.value,
            period_start=start_date,
            period_end=end_date,
            total_return_pct=Decimal("0"),
            annualized_return_pct=Decimal("0"),
            volatility=Decimal("0"),
            sharpe_ratio=Decimal("0"),
            sortino_ratio=Decimal("0"),
            max_drawdown_pct=Decimal("0"),
            current_drawdown_pct=Decimal("0"),
            win_rate=Decimal("0"),
            profit_factor=Decimal("0"),
            average_win=Decimal("0"),
            average_loss=Decimal("0"),
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            calculated_at=datetime.utcnow(),
        )
