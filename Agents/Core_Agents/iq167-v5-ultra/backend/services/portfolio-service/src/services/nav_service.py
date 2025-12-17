"""
NAV Service

Business logic for Net Asset Value calculations.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import structlog
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import NAVHistoryModel, PortfolioModel, PositionModel
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import NAVSnapshot, NAVHistory

logger = structlog.get_logger()


class NAVService:
    """Service for NAV calculations."""
    
    def __init__(
        self,
        session: AsyncSession,
        cache: Optional[PortfolioCache] = None,
        publisher: Optional[PortfolioEventPublisher] = None,
    ):
        self.session = session
        self.cache = cache or PortfolioCache()
        self.publisher = publisher or PortfolioEventPublisher()
    
    async def calculate_nav(
        self,
        portfolio_id: UUID,
        cash_balance: Decimal = Decimal("0"),
    ) -> NAVSnapshot:
        """Calculate current NAV for a portfolio."""
        # Try cache first
        cached = await self.cache.get_nav(str(portfolio_id))
        if cached:
            return NAVSnapshot(**cached)
        
        # Get open positions
        query = select(PositionModel).where(
            and_(
                PositionModel.portfolio_id == portfolio_id,
                PositionModel.is_open == True,
            )
        )
        
        result = await self.session.execute(query)
        positions = result.scalars().all()
        
        # Calculate positions value
        positions_value = sum(p.market_value for p in positions)
        positions_count = len(positions)
        
        # Get portfolio for initial capital
        portfolio_query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        )
        portfolio_result = await self.session.execute(portfolio_query)
        portfolio = portfolio_result.scalar_one_or_none()
        
        if not portfolio:
            raise ValueError(f"Portfolio {portfolio_id} not found")
        
        # Calculate total NAV
        total_value = positions_value + cash_balance
        nav = total_value  # NAV equals total value for simple case
        
        # Calculate P&L
        initial_capital = portfolio.initial_capital or Decimal("0")
        cumulative_pnl = total_value - initial_capital
        cumulative_pnl_pct = (
            (cumulative_pnl / initial_capital * 100)
            if initial_capital > 0 else Decimal("0")
        )
        
        # Get previous day NAV for daily P&L
        yesterday = datetime.utcnow() - timedelta(days=1)
        prev_nav_query = select(NAVHistoryModel).where(
            and_(
                NAVHistoryModel.portfolio_id == portfolio_id,
                NAVHistoryModel.recorded_at >= yesterday,
            )
        ).order_by(NAVHistoryModel.recorded_at.desc()).limit(1)
        
        prev_result = await self.session.execute(prev_nav_query)
        prev_nav_record = prev_result.scalar_one_or_none()
        
        if prev_nav_record:
            daily_pnl = nav - prev_nav_record.nav
            daily_pnl_pct = (
                (daily_pnl / prev_nav_record.nav * 100)
                if prev_nav_record.nav > 0 else Decimal("0")
            )
        else:
            daily_pnl = Decimal("0")
            daily_pnl_pct = Decimal("0")
        
        snapshot = NAVSnapshot(
            portfolio_id=portfolio_id,
            nav=nav,
            total_value=total_value,
            positions_value=positions_value,
            cash_balance=cash_balance,
            positions_count=positions_count,
            daily_pnl=daily_pnl,
            daily_pnl_pct=daily_pnl_pct,
            cumulative_pnl=cumulative_pnl,
            cumulative_pnl_pct=cumulative_pnl_pct,
            recorded_at=datetime.utcnow(),
        )
        
        # Cache result
        await self.cache.set_nav(
            str(portfolio_id),
            snapshot.model_dump(mode="json"),
        )
        
        return snapshot
    
    async def record_nav(
        self,
        portfolio_id: UUID,
        cash_balance: Decimal = Decimal("0"),
    ) -> NAVSnapshot:
        """Record NAV snapshot to history."""
        snapshot = await self.calculate_nav(portfolio_id, cash_balance)
        
        # Save to database
        nav_record = NAVHistoryModel(
            id=uuid4(),
            portfolio_id=portfolio_id,
            nav=snapshot.nav,
            total_value=snapshot.total_value,
            cash_balance=snapshot.cash_balance,
            positions_value=snapshot.positions_value,
            daily_pnl=snapshot.daily_pnl,
            daily_pnl_pct=snapshot.daily_pnl_pct,
            cumulative_pnl=snapshot.cumulative_pnl,
            cumulative_pnl_pct=snapshot.cumulative_pnl_pct,
            positions_count=snapshot.positions_count,
            recorded_at=snapshot.recorded_at,
        )
        
        self.session.add(nav_record)
        await self.session.flush()
        
        # Update portfolio current NAV
        portfolio_query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        ).with_for_update()
        
        portfolio_result = await self.session.execute(portfolio_query)
        portfolio = portfolio_result.scalar_one()
        
        portfolio.current_nav = snapshot.nav
        
        # Update high water mark if new NAV is higher
        if snapshot.nav > portfolio.high_water_mark:
            portfolio.high_water_mark = snapshot.nav
        
        portfolio.updated_at = datetime.utcnow()
        await self.session.flush()
        
        # Publish event
        await self.publisher.publish_nav_update(
            str(portfolio_id),
            snapshot.model_dump(mode="json"),
        )
        
        logger.info(
            "NAV recorded",
            portfolio_id=str(portfolio_id),
            nav=float(snapshot.nav),
            daily_pnl_pct=float(snapshot.daily_pnl_pct),
        )
        
        return snapshot
    
    async def get_nav_history(
        self,
        portfolio_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 365,
    ) -> NAVHistory:
        """Get NAV history."""
        query = select(NAVHistoryModel).where(
            NAVHistoryModel.portfolio_id == portfolio_id
        )
        
        if start_date:
            query = query.where(NAVHistoryModel.recorded_at >= start_date)
        if end_date:
            query = query.where(NAVHistoryModel.recorded_at <= end_date)
        
        query = query.order_by(NAVHistoryModel.recorded_at.desc()).limit(limit)
        
        result = await self.session.execute(query)
        records = result.scalars().all()
        
        snapshots = [
            NAVSnapshot(
                portfolio_id=r.portfolio_id,
                nav=r.nav,
                total_value=r.total_value,
                positions_value=r.positions_value,
                cash_balance=r.cash_balance,
                positions_count=r.positions_count,
                daily_pnl=r.daily_pnl,
                daily_pnl_pct=r.daily_pnl_pct,
                cumulative_pnl=r.cumulative_pnl,
                cumulative_pnl_pct=r.cumulative_pnl_pct,
                recorded_at=r.recorded_at,
            )
            for r in reversed(records)  # Return chronological order
        ]
        
        return NAVHistory(
            portfolio_id=portfolio_id,
            snapshots=snapshots,
            period_start=snapshots[0].recorded_at if snapshots else datetime.utcnow(),
            period_end=snapshots[-1].recorded_at if snapshots else datetime.utcnow(),
            total_records=len(snapshots),
        )
    
    async def get_latest_nav(
        self,
        portfolio_id: UUID,
    ) -> Optional[NAVSnapshot]:
        """Get the latest NAV snapshot."""
        query = select(NAVHistoryModel).where(
            NAVHistoryModel.portfolio_id == portfolio_id
        ).order_by(NAVHistoryModel.recorded_at.desc()).limit(1)
        
        result = await self.session.execute(query)
        record = result.scalar_one_or_none()
        
        if not record:
            return None
        
        return NAVSnapshot(
            portfolio_id=record.portfolio_id,
            nav=record.nav,
            total_value=record.total_value,
            positions_value=record.positions_value,
            cash_balance=record.cash_balance,
            positions_count=record.positions_count,
            daily_pnl=record.daily_pnl,
            daily_pnl_pct=record.daily_pnl_pct,
            cumulative_pnl=record.cumulative_pnl,
            cumulative_pnl_pct=record.cumulative_pnl_pct,
            recorded_at=record.recorded_at,
        )
    
    async def calculate_drawdown(
        self,
        portfolio_id: UUID,
    ) -> Dict[str, Decimal]:
        """Calculate current and maximum drawdown."""
        # Get portfolio for high water mark
        portfolio_query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        )
        portfolio_result = await self.session.execute(portfolio_query)
        portfolio = portfolio_result.scalar_one_or_none()
        
        if not portfolio:
            return {
                "current_drawdown_pct": Decimal("0"),
                "max_drawdown_pct": Decimal("0"),
                "high_water_mark": Decimal("0"),
            }
        
        high_water_mark = portfolio.high_water_mark
        current_nav = portfolio.current_nav
        
        # Current drawdown from high water mark
        current_drawdown = (
            ((high_water_mark - current_nav) / high_water_mark * 100)
            if high_water_mark > 0 else Decimal("0")
        )
        
        # Calculate max drawdown from history
        history = await self.get_nav_history(portfolio_id, limit=365)
        
        max_drawdown = Decimal("0")
        running_max = Decimal("0")
        
        for snapshot in history.snapshots:
            running_max = max(running_max, snapshot.nav)
            if running_max > 0:
                drawdown = (running_max - snapshot.nav) / running_max * 100
                max_drawdown = max(max_drawdown, drawdown)
        
        return {
            "current_drawdown_pct": current_drawdown,
            "max_drawdown_pct": max_drawdown,
            "high_water_mark": high_water_mark,
            "current_nav": current_nav,
        }
    
    async def get_return_series(
        self,
        portfolio_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, List]:
        """Get return time series."""
        history = await self.get_nav_history(
            portfolio_id, start_date, end_date
        )
        
        if not history.snapshots:
            return {
                "dates": [],
                "nav": [],
                "daily_returns": [],
                "cumulative_returns": [],
            }
        
        dates = []
        nav_values = []
        daily_returns = []
        cumulative_returns = []
        
        initial_nav = history.snapshots[0].nav if history.snapshots else Decimal("1")
        
        for i, snapshot in enumerate(history.snapshots):
            dates.append(snapshot.recorded_at)
            nav_values.append(float(snapshot.nav))
            
            # Daily return
            if i > 0:
                prev_nav = history.snapshots[i - 1].nav
                daily_return = (
                    ((snapshot.nav - prev_nav) / prev_nav * 100)
                    if prev_nav > 0 else Decimal("0")
                )
            else:
                daily_return = Decimal("0")
            
            daily_returns.append(float(daily_return))
            
            # Cumulative return
            cum_return = (
                ((snapshot.nav - initial_nav) / initial_nav * 100)
                if initial_nav > 0 else Decimal("0")
            )
            cumulative_returns.append(float(cum_return))
        
        return {
            "dates": dates,
            "nav": nav_values,
            "daily_returns": daily_returns,
            "cumulative_returns": cumulative_returns,
        }
