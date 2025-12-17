"""
P&L Service

Business logic for Profit & Loss calculations.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID

import structlog
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import PositionModel, TransactionModel, PortfolioModel
from src.core.redis import PortfolioCache
from src.core.kafka import PortfolioEventPublisher
from src.models import (
    PnLBreakdown,
    PnLByAssetClass,
    PnLBySymbol,
    PnLReport,
)

logger = structlog.get_logger()


class PnLService:
    """Service for P&L calculations."""
    
    def __init__(
        self,
        session: AsyncSession,
        cache: Optional[PortfolioCache] = None,
        publisher: Optional[PortfolioEventPublisher] = None,
    ):
        self.session = session
        self.cache = cache or PortfolioCache()
        self.publisher = publisher or PortfolioEventPublisher()
    
    async def calculate_pnl(
        self,
        portfolio_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> PnLReport:
        """Calculate comprehensive P&L report."""
        # Try cache first
        cache_key = f"{portfolio_id}:{start_date}:{end_date}"
        cached = await self.cache.get_pnl(cache_key)
        if cached:
            return PnLReport(**cached)
        
        # Get portfolio
        portfolio_query = select(PortfolioModel).where(
            PortfolioModel.id == portfolio_id
        )
        portfolio_result = await self.session.execute(portfolio_query)
        portfolio = portfolio_result.scalar_one_or_none()
        
        if not portfolio:
            raise ValueError(f"Portfolio {portfolio_id} not found")
        
        # Default date range
        end_date = end_date or datetime.utcnow()
        start_date = start_date or (end_date - timedelta(days=30))
        
        # Get positions
        positions_query = select(PositionModel).where(
            PositionModel.portfolio_id == portfolio_id
        )
        positions_result = await self.session.execute(positions_query)
        positions = positions_result.scalars().all()
        
        # Calculate unrealized P&L from positions
        unrealized_pnl = sum(p.unrealized_pnl for p in positions)
        realized_from_positions = sum(p.realized_pnl for p in positions)
        
        # Get transactions for realized P&L breakdown
        tx_query = select(TransactionModel).where(
            and_(
                TransactionModel.portfolio_id == portfolio_id,
                TransactionModel.executed_at >= start_date,
                TransactionModel.executed_at <= end_date,
            )
        )
        tx_result = await self.session.execute(tx_query)
        transactions = tx_result.scalars().all()
        
        # Calculate P&L components
        trading_pnl = sum(
            t.realized_pnl for t in transactions
            if t.transaction_type in ["buy", "sell"]
        )
        
        fee_pnl = -sum(
            t.amount for t in transactions
            if t.transaction_type == "fee"
        )
        
        dividend_pnl = sum(
            t.amount for t in transactions
            if t.transaction_type == "dividend"
        )
        
        interest_pnl = sum(
            t.amount for t in transactions
            if t.transaction_type == "interest"
        )
        
        # Total fees
        trading_fees = sum(t.fee for t in transactions)
        management_fees = sum(
            t.amount for t in transactions
            if t.transaction_type == "fee" and 
            t.metadata.get("fee_type") == "management"
        )
        performance_fees = sum(
            t.amount for t in transactions
            if t.transaction_type == "fee" and 
            t.metadata.get("fee_type") == "performance"
        )
        
        total_fees_paid = trading_fees + management_fees + performance_fees
        
        # Total P&L
        realized_pnl = trading_pnl + dividend_pnl + interest_pnl + fee_pnl
        total_pnl = realized_pnl + unrealized_pnl
        
        # Calculate P&L percentage
        initial_capital = portfolio.initial_capital or Decimal("1")
        total_pnl_pct = (total_pnl / initial_capital * 100) if initial_capital > 0 else Decimal("0")
        
        # Breakdown
        breakdown = PnLBreakdown(
            total_pnl=total_pnl,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            trading_pnl=trading_pnl,
            fee_pnl=fee_pnl,
            dividend_pnl=dividend_pnl,
            interest_pnl=interest_pnl,
        )
        
        # P&L by asset class
        by_asset_class = await self._pnl_by_asset_class(
            positions, transactions
        )
        
        # P&L by symbol
        by_symbol = await self._pnl_by_symbol(
            positions, transactions
        )
        
        report = PnLReport(
            portfolio_id=portfolio_id,
            period_start=start_date,
            period_end=end_date,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            breakdown=breakdown,
            by_asset_class=by_asset_class,
            by_symbol=by_symbol,
            total_fees_paid=total_fees_paid,
            management_fees=management_fees,
            performance_fees=performance_fees,
            trading_fees=trading_fees,
            calculated_at=datetime.utcnow(),
        )
        
        # Cache result
        await self.cache.set_pnl(
            cache_key,
            report.model_dump(mode="json"),
        )
        
        # Publish event
        await self.publisher.publish_pnl_update(
            str(portfolio_id),
            {
                "total_pnl": float(total_pnl),
                "total_pnl_pct": float(total_pnl_pct),
                "realized_pnl": float(realized_pnl),
                "unrealized_pnl": float(unrealized_pnl),
                "period_start": start_date.isoformat(),
                "period_end": end_date.isoformat(),
            },
        )
        
        return report
    
    async def _pnl_by_asset_class(
        self,
        positions: List[PositionModel],
        transactions: List[TransactionModel],
    ) -> List[PnLByAssetClass]:
        """Calculate P&L grouped by asset class."""
        asset_class_pnl: Dict[str, Dict] = {}
        
        # Unrealized from positions
        for p in positions:
            asset_class = p.asset_class
            if asset_class not in asset_class_pnl:
                asset_class_pnl[asset_class] = {
                    "realized": Decimal("0"),
                    "unrealized": Decimal("0"),
                    "cost_basis": Decimal("0"),
                }
            
            asset_class_pnl[asset_class]["unrealized"] += p.unrealized_pnl
            asset_class_pnl[asset_class]["cost_basis"] += p.cost_basis
        
        # Realized from transactions
        for t in transactions:
            if t.transaction_type in ["buy", "sell"] and t.symbol:
                # Get asset class from transaction metadata or infer
                asset_class = t.metadata.get("asset_class", "crypto")
                
                if asset_class not in asset_class_pnl:
                    asset_class_pnl[asset_class] = {
                        "realized": Decimal("0"),
                        "unrealized": Decimal("0"),
                        "cost_basis": Decimal("0"),
                    }
                
                asset_class_pnl[asset_class]["realized"] += t.realized_pnl
        
        result = []
        for asset_class, data in asset_class_pnl.items():
            total = data["realized"] + data["unrealized"]
            pnl_pct = (
                (total / data["cost_basis"] * 100)
                if data["cost_basis"] > 0 else Decimal("0")
            )
            
            result.append(PnLByAssetClass(
                asset_class=asset_class,
                realized_pnl=data["realized"],
                unrealized_pnl=data["unrealized"],
                total_pnl=total,
                pnl_pct=pnl_pct,
            ))
        
        return sorted(result, key=lambda x: abs(x.total_pnl), reverse=True)
    
    async def _pnl_by_symbol(
        self,
        positions: List[PositionModel],
        transactions: List[TransactionModel],
    ) -> List[PnLBySymbol]:
        """Calculate P&L grouped by symbol."""
        symbol_pnl: Dict[str, Dict] = {}
        
        # From positions
        for p in positions:
            if p.symbol not in symbol_pnl:
                symbol_pnl[p.symbol] = {
                    "asset_class": p.asset_class,
                    "realized": Decimal("0"),
                    "unrealized": Decimal("0"),
                    "cost_basis": Decimal("0"),
                    "trades_count": 0,
                }
            
            symbol_pnl[p.symbol]["unrealized"] += p.unrealized_pnl
            symbol_pnl[p.symbol]["cost_basis"] += p.cost_basis
        
        # From transactions
        for t in transactions:
            if t.symbol and t.transaction_type in ["buy", "sell"]:
                if t.symbol not in symbol_pnl:
                    symbol_pnl[t.symbol] = {
                        "asset_class": t.metadata.get("asset_class", "crypto"),
                        "realized": Decimal("0"),
                        "unrealized": Decimal("0"),
                        "cost_basis": Decimal("0"),
                        "trades_count": 0,
                    }
                
                symbol_pnl[t.symbol]["realized"] += t.realized_pnl
                symbol_pnl[t.symbol]["trades_count"] += 1
        
        result = []
        for symbol, data in symbol_pnl.items():
            total = data["realized"] + data["unrealized"]
            pnl_pct = (
                (total / data["cost_basis"] * 100)
                if data["cost_basis"] > 0 else Decimal("0")
            )
            
            result.append(PnLBySymbol(
                symbol=symbol,
                asset_class=data["asset_class"],
                realized_pnl=data["realized"],
                unrealized_pnl=data["unrealized"],
                total_pnl=total,
                pnl_pct=pnl_pct,
                trades_count=data["trades_count"],
            ))
        
        return sorted(result, key=lambda x: abs(x.total_pnl), reverse=True)[:20]
    
    async def get_daily_pnl(
        self,
        portfolio_id: UUID,
        days: int = 30,
    ) -> List[Dict]:
        """Get daily P&L for the last N days."""
        from src.core.database import NAVHistoryModel
        
        start_date = datetime.utcnow() - timedelta(days=days)
        
        query = select(NAVHistoryModel).where(
            and_(
                NAVHistoryModel.portfolio_id == portfolio_id,
                NAVHistoryModel.recorded_at >= start_date,
            )
        ).order_by(NAVHistoryModel.recorded_at)
        
        result = await self.session.execute(query)
        records = result.scalars().all()
        
        daily_pnl = []
        for record in records:
            daily_pnl.append({
                "date": record.recorded_at.date().isoformat(),
                "pnl": float(record.daily_pnl),
                "pnl_pct": float(record.daily_pnl_pct),
                "nav": float(record.nav),
                "cumulative_pnl": float(record.cumulative_pnl),
                "cumulative_pnl_pct": float(record.cumulative_pnl_pct),
            })
        
        return daily_pnl
    
    async def get_realized_pnl_summary(
        self,
        portfolio_id: UUID,
        year: Optional[int] = None,
    ) -> Dict:
        """Get realized P&L summary for tax purposes."""
        # Default to current year
        if year is None:
            year = datetime.utcnow().year
        
        start_date = datetime(year, 1, 1)
        end_date = datetime(year, 12, 31, 23, 59, 59)
        
        # Get sell transactions
        query = select(TransactionModel).where(
            and_(
                TransactionModel.portfolio_id == portfolio_id,
                TransactionModel.transaction_type == "sell",
                TransactionModel.executed_at >= start_date,
                TransactionModel.executed_at <= end_date,
            )
        )
        
        result = await self.session.execute(query)
        transactions = result.scalars().all()
        
        total_realized = sum(t.realized_pnl for t in transactions)
        short_term = Decimal("0")  # Holdings < 1 year
        long_term = Decimal("0")   # Holdings >= 1 year
        
        # In production, would check tax lot holding periods
        # For now, classify all as short-term
        short_term = total_realized
        
        return {
            "year": year,
            "total_realized_pnl": float(total_realized),
            "short_term_gains": float(max(short_term, Decimal("0"))),
            "short_term_losses": float(min(short_term, Decimal("0"))),
            "long_term_gains": float(max(long_term, Decimal("0"))),
            "long_term_losses": float(min(long_term, Decimal("0"))),
            "total_transactions": len(transactions),
            "net_short_term": float(short_term),
            "net_long_term": float(long_term),
        }
