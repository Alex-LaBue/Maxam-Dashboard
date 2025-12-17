"""
Data aggregation service for periodic performance snapshots.
"""
import asyncio
import logging
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.redis import redis_client
from src.models import (
    PerformanceSnapshot,
    DailyPerformance,
    MonthlyPerformance,
    PortfolioSnapshot,
    AgentPerformance,
    TradeAnalytics,
    AggregationPeriod,
)
from src.services.performance_calculator import PerformanceCalculator, EquityPoint, Trade

logger = logging.getLogger(__name__)


class DataAggregator:
    """Aggregates performance data at various intervals."""
    
    def __init__(self):
        self.calculator = PerformanceCalculator()
        self.http_client: Optional[httpx.AsyncClient] = None
        self._running = False
        self._tasks: List[asyncio.Task] = []
    
    async def start(self):
        """Start aggregation background tasks."""
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self._running = True
        
        # Start background aggregation tasks
        self._tasks = [
            asyncio.create_task(self._snapshot_loop()),
            asyncio.create_task(self._daily_aggregation_loop()),
        ]
        
        logger.info("Data aggregator started")
    
    async def stop(self):
        """Stop aggregation tasks."""
        self._running = False
        
        for task in self._tasks:
            task.cancel()
        
        if self.http_client:
            await self.http_client.aclose()
        
        logger.info("Data aggregator stopped")
    
    async def _snapshot_loop(self):
        """Periodic snapshot creation loop."""
        while self._running:
            try:
                # Run every snapshot_interval_minutes
                await asyncio.sleep(settings.snapshot_interval_minutes * 60)
                
                logger.info("Running periodic snapshot aggregation")
                # In production, this would iterate through all active users
                # For now, just log
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Snapshot loop error: {e}")
                await asyncio.sleep(60)
    
    async def _daily_aggregation_loop(self):
        """Daily aggregation loop."""
        while self._running:
            try:
                now = datetime.utcnow()
                target_hour = settings.daily_aggregation_hour
                
                # Calculate time until next daily aggregation
                next_run = now.replace(hour=target_hour, minute=0, second=0, microsecond=0)
                if now.hour >= target_hour:
                    next_run += timedelta(days=1)
                
                sleep_seconds = (next_run - now).total_seconds()
                await asyncio.sleep(sleep_seconds)
                
                logger.info("Running daily aggregation")
                # Trigger daily aggregation for all users
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Daily aggregation loop error: {e}")
                await asyncio.sleep(3600)
    
    async def create_performance_snapshot(
        self,
        session: AsyncSession,
        user_id: UUID,
        portfolio_id: Optional[UUID] = None,
    ) -> PerformanceSnapshot:
        """Create a point-in-time performance snapshot."""
        
        # Fetch current portfolio data from portfolio service
        portfolio_data = await self._fetch_portfolio_data(user_id, portfolio_id)
        
        # Get historical snapshots for return calculations
        lookback_date = datetime.utcnow() - timedelta(days=30)
        stmt = select(PerformanceSnapshot).where(
            and_(
                PerformanceSnapshot.user_id == user_id,
                PerformanceSnapshot.timestamp >= lookback_date,
            )
        ).order_by(PerformanceSnapshot.timestamp)
        
        result = await session.execute(stmt)
        historical = result.scalars().all()
        
        # Calculate returns
        returns = self._calculate_period_returns(historical, portfolio_data)
        
        # Calculate risk metrics
        risk_metrics = self._calculate_snapshot_risk_metrics(historical)
        
        # Create snapshot
        snapshot = PerformanceSnapshot(
            user_id=user_id,
            portfolio_id=portfolio_id,
            timestamp=datetime.utcnow(),
            total_equity=portfolio_data.get("total_equity", 0),
            cash_balance=portfolio_data.get("cash", 0),
            positions_value=portfolio_data.get("positions_value", 0),
            unrealized_pnl=portfolio_data.get("unrealized_pnl", 0),
            realized_pnl_day=portfolio_data.get("realized_pnl_today", 0),
            return_1h=returns.get("1h", 0),
            return_24h=returns.get("24h", 0),
            return_7d=returns.get("7d", 0),
            return_30d=returns.get("30d", 0),
            return_ytd=returns.get("ytd", 0),
            volatility_30d=risk_metrics.get("volatility_30d"),
            sharpe_ratio_30d=risk_metrics.get("sharpe_30d"),
            sortino_ratio_30d=risk_metrics.get("sortino_30d"),
            max_drawdown_30d=risk_metrics.get("max_drawdown_30d"),
            current_drawdown=risk_metrics.get("current_drawdown"),
            var_95=risk_metrics.get("var_95"),
            trades_today=portfolio_data.get("trades_today", 0),
            win_rate_30d=risk_metrics.get("win_rate_30d"),
            num_positions=portfolio_data.get("num_positions", 0),
            largest_position_pct=portfolio_data.get("largest_position_pct"),
        )
        
        session.add(snapshot)
        await session.flush()
        
        # Update real-time cache
        await redis_client.update_realtime_stats(
            str(user_id),
            {
                "equity": float(snapshot.total_equity),
                "return_24h": snapshot.return_24h,
                "updated_at": datetime.utcnow().isoformat(),
            }
        )
        
        logger.info(f"Created performance snapshot for user {user_id}")
        return snapshot
    
    async def create_daily_performance(
        self,
        session: AsyncSession,
        user_id: UUID,
        target_date: date,
        portfolio_id: Optional[UUID] = None,
    ) -> DailyPerformance:
        """Create daily aggregated performance record."""
        
        # Get all snapshots for the day
        start_of_day = datetime.combine(target_date, datetime.min.time())
        end_of_day = datetime.combine(target_date, datetime.max.time())
        
        stmt = select(PerformanceSnapshot).where(
            and_(
                PerformanceSnapshot.user_id == user_id,
                PerformanceSnapshot.timestamp >= start_of_day,
                PerformanceSnapshot.timestamp <= end_of_day,
            )
        ).order_by(PerformanceSnapshot.timestamp)
        
        result = await session.execute(stmt)
        snapshots = result.scalars().all()
        
        if not snapshots:
            logger.warning(f"No snapshots found for {user_id} on {target_date}")
            return None
        
        # Get previous day's closing equity
        prev_day = target_date - timedelta(days=1)
        stmt = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date == prev_day,
            )
        )
        result = await session.execute(stmt)
        prev_daily = result.scalar_one_or_none()
        
        opening_equity = prev_daily.closing_equity if prev_daily else float(snapshots[0].total_equity)
        closing_equity = float(snapshots[-1].total_equity)
        
        equities = [float(s.total_equity) for s in snapshots]
        
        # Calculate daily return
        daily_return = closing_equity - opening_equity
        daily_return_pct = (daily_return / opening_equity * 100) if opening_equity > 0 else 0
        
        # Get trade data for the day
        trade_stats = await self._get_daily_trade_stats(session, user_id, target_date)
        
        # Calculate daily metrics
        returns = [(equities[i] / equities[i-1] - 1) for i in range(1, len(equities)) if equities[i-1] > 0]
        volatility = (sum(r**2 for r in returns) / len(returns)) ** 0.5 * 100 if returns else None
        
        # Calculate drawdown
        peak = opening_equity
        max_dd = 0
        for eq in equities:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)
        
        daily = DailyPerformance(
            user_id=user_id,
            portfolio_id=portfolio_id,
            date=target_date,
            opening_equity=opening_equity,
            closing_equity=closing_equity,
            high_equity=max(equities),
            low_equity=min(equities),
            daily_return=daily_return,
            daily_return_pct=daily_return_pct,
            realized_pnl=trade_stats.get("realized_pnl", 0),
            fees_paid=trade_stats.get("fees", 0),
            total_trades=trade_stats.get("total_trades", 0),
            winning_trades=trade_stats.get("winning_trades", 0),
            losing_trades=trade_stats.get("losing_trades", 0),
            volume_traded=trade_stats.get("volume", 0),
            max_drawdown=max_dd * 100,
            volatility=volatility,
        )
        
        session.add(daily)
        await session.flush()
        
        logger.info(f"Created daily performance for user {user_id} on {target_date}")
        return daily
    
    async def create_monthly_performance(
        self,
        session: AsyncSession,
        user_id: UUID,
        year: int,
        month: int,
        portfolio_id: Optional[UUID] = None,
    ) -> MonthlyPerformance:
        """Create monthly aggregated performance record."""
        
        # Get all daily records for the month
        start_date = date(year, month, 1)
        if month == 12:
            end_date = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            end_date = date(year, month + 1, 1) - timedelta(days=1)
        
        stmt = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date >= start_date,
                DailyPerformance.date <= end_date,
            )
        ).order_by(DailyPerformance.date)
        
        result = await session.execute(stmt)
        daily_records = result.scalars().all()
        
        if not daily_records:
            logger.warning(f"No daily records for {user_id} in {year}-{month}")
            return None
        
        # Aggregate metrics
        opening_equity = float(daily_records[0].opening_equity)
        closing_equity = float(daily_records[-1].closing_equity)
        
        monthly_return = closing_equity - opening_equity
        monthly_return_pct = (monthly_return / opening_equity * 100) if opening_equity > 0 else 0
        
        total_trades = sum(d.total_trades for d in daily_records)
        total_volume = sum(float(d.volume_traded or 0) for d in daily_records)
        total_pnl = sum(float(d.realized_pnl or 0) for d in daily_records)
        total_fees = sum(float(d.fees_paid or 0) for d in daily_records)
        
        winning = sum(d.winning_trades for d in daily_records)
        losing = sum(d.losing_trades for d in daily_records)
        win_rate = (winning / total_trades * 100) if total_trades > 0 else None
        
        # Calculate monthly Sharpe
        daily_returns = [d.daily_return_pct / 100 for d in daily_records]
        if daily_returns:
            import numpy as np
            sharpe = self.calculator._calculate_sharpe(daily_returns)
            sortino = self.calculator._calculate_sortino(daily_returns)
            volatility = np.std(daily_returns) * np.sqrt(settings.trading_days_per_year) * 100
        else:
            sharpe = None
            sortino = None
            volatility = None
        
        max_dd = max((d.max_drawdown or 0) for d in daily_records)
        
        monthly = MonthlyPerformance(
            user_id=user_id,
            portfolio_id=portfolio_id,
            year=year,
            month=month,
            opening_equity=opening_equity,
            closing_equity=closing_equity,
            high_equity=max(float(d.high_equity) for d in daily_records),
            low_equity=min(float(d.low_equity) for d in daily_records),
            monthly_return=monthly_return,
            monthly_return_pct=monthly_return_pct,
            total_realized_pnl=total_pnl,
            total_fees=total_fees,
            total_trades=total_trades,
            total_volume=total_volume,
            win_rate=win_rate,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            max_drawdown=max_dd,
            volatility=volatility,
        )
        
        session.add(monthly)
        await session.flush()
        
        logger.info(f"Created monthly performance for user {user_id} for {year}-{month}")
        return monthly
    
    async def create_portfolio_snapshot(
        self,
        session: AsyncSession,
        user_id: UUID,
        portfolio_id: Optional[UUID] = None,
    ) -> PortfolioSnapshot:
        """Create detailed portfolio composition snapshot."""
        
        portfolio_data = await self._fetch_portfolio_data(user_id, portfolio_id)
        positions = portfolio_data.get("positions", [])
        
        total_equity = portfolio_data.get("total_equity", 0)
        
        # Calculate allocations by asset class
        allocations = {
            "crypto": 0,
            "stocks": 0,
            "bonds": 0,
            "commodities": 0,
            "derivatives": 0,
            "cash": 0,
        }
        
        for pos in positions:
            value = pos.get("value", 0)
            asset_class = pos.get("asset_class", "crypto").lower()
            if asset_class in allocations:
                allocations[asset_class] += value
        
        cash = portfolio_data.get("cash", 0)
        allocations["cash"] = cash
        
        # Normalize to percentages
        if total_equity > 0:
            for key in allocations:
                allocations[key] = (allocations[key] / total_equity) * 100
        
        # Calculate concentration metrics
        position_values = [pos.get("value", 0) for pos in positions]
        position_values.sort(reverse=True)
        
        top_5_concentration = 0
        if position_values and total_equity > 0:
            top_5 = sum(position_values[:5])
            top_5_concentration = (top_5 / total_equity) * 100
        
        # Herfindahl index
        herfindahl = 0
        if total_equity > 0:
            weights = [v / total_equity for v in position_values]
            herfindahl = sum(w ** 2 for w in weights)
        
        snapshot = PortfolioSnapshot(
            user_id=user_id,
            portfolio_id=portfolio_id,
            timestamp=datetime.utcnow(),
            total_equity=total_equity,
            cash=cash,
            positions=positions,
            allocation_crypto=allocations["crypto"],
            allocation_stocks=allocations["stocks"],
            allocation_bonds=allocations["bonds"],
            allocation_commodities=allocations["commodities"],
            allocation_derivatives=allocations["derivatives"],
            allocation_cash=allocations["cash"],
            top_5_concentration=top_5_concentration,
            herfindahl_index=herfindahl,
        )
        
        session.add(snapshot)
        await session.flush()
        
        return snapshot
    
    async def aggregate_agent_performance(
        self,
        session: AsyncSession,
        user_id: UUID,
        period: AggregationPeriod,
        period_start: date,
        period_end: date,
    ) -> List[AgentPerformance]:
        """Aggregate AI agent performance for a period."""
        
        # Get trades with signal attribution
        stmt = select(TradeAnalytics).where(
            and_(
                TradeAnalytics.user_id == user_id,
                TradeAnalytics.entry_time >= datetime.combine(period_start, datetime.min.time()),
                TradeAnalytics.entry_time <= datetime.combine(period_end, datetime.max.time()),
                TradeAnalytics.signal_source.isnot(None),
            )
        )
        
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        # Group by agent
        agent_trades: Dict[str, List[TradeAnalytics]] = {}
        for trade in trades:
            agent = trade.signal_source
            if agent not in agent_trades:
                agent_trades[agent] = []
            agent_trades[agent].append(trade)
        
        # Calculate per-agent metrics
        agent_records = []
        
        for agent_name, agent_trade_list in agent_trades.items():
            total_signals = len(agent_trade_list)
            profitable = sum(1 for t in agent_trade_list if t.pnl and t.pnl > 0)
            unprofitable = sum(1 for t in agent_trade_list if t.pnl and t.pnl < 0)
            
            total_pnl = sum(float(t.pnl or 0) for t in agent_trade_list)
            avg_pnl = total_pnl / total_signals if total_signals > 0 else 0
            
            hit_rate = (profitable / total_signals * 100) if total_signals > 0 else 0
            
            record = AgentPerformance(
                user_id=user_id,
                agent_name=agent_name,
                agent_type=self._get_agent_type(agent_name),
                period=period,
                period_start=period_start,
                period_end=period_end,
                total_signals=total_signals,
                signals_followed=total_signals,  # Assuming all signals were followed
                signals_profitable=profitable,
                signals_unprofitable=unprofitable,
                hit_rate=hit_rate,
                avg_signal_pnl=avg_pnl,
                total_pnl_contribution=total_pnl,
            )
            
            session.add(record)
            agent_records.append(record)
        
        await session.flush()
        return agent_records
    
    async def _fetch_portfolio_data(
        self,
        user_id: UUID,
        portfolio_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """Fetch current portfolio data from portfolio service."""
        try:
            url = f"{settings.portfolio_service_url}/api/v1/portfolios"
            if portfolio_id:
                url += f"/{portfolio_id}"
            
            headers = {"X-User-ID": str(user_id)}
            response = await self.http_client.get(url, headers=headers)
            
            if response.status_code == 200:
                return response.json()
            
            logger.warning(f"Failed to fetch portfolio: {response.status_code}")
            return {}
            
        except Exception as e:
            logger.error(f"Error fetching portfolio data: {e}")
            return {}
    
    async def _get_daily_trade_stats(
        self,
        session: AsyncSession,
        user_id: UUID,
        target_date: date,
    ) -> Dict[str, Any]:
        """Get trade statistics for a specific day."""
        
        start_of_day = datetime.combine(target_date, datetime.min.time())
        end_of_day = datetime.combine(target_date, datetime.max.time())
        
        stmt = select(TradeAnalytics).where(
            and_(
                TradeAnalytics.user_id == user_id,
                TradeAnalytics.entry_time >= start_of_day,
                TradeAnalytics.entry_time <= end_of_day,
            )
        )
        
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        return {
            "total_trades": len(trades),
            "winning_trades": sum(1 for t in trades if t.pnl and t.pnl > 0),
            "losing_trades": sum(1 for t in trades if t.pnl and t.pnl < 0),
            "realized_pnl": sum(float(t.pnl or 0) for t in trades),
            "fees": sum(float(t.fees or 0) for t in trades),
            "volume": sum(float(t.pnl or 0) for t in trades),  # Simplified
        }
    
    def _calculate_period_returns(
        self,
        historical: List[PerformanceSnapshot],
        current: Dict[str, Any],
    ) -> Dict[str, float]:
        """Calculate returns for various periods."""
        returns = {}
        
        if not historical:
            return returns
        
        current_equity = current.get("total_equity", 0)
        if current_equity <= 0:
            return returns
        
        now = datetime.utcnow()
        
        for period, delta in [
            ("1h", timedelta(hours=1)),
            ("24h", timedelta(hours=24)),
            ("7d", timedelta(days=7)),
            ("30d", timedelta(days=30)),
        ]:
            target_time = now - delta
            closest = None
            min_diff = float('inf')
            
            for snap in historical:
                diff = abs((snap.timestamp - target_time).total_seconds())
                if diff < min_diff:
                    min_diff = diff
                    closest = snap
            
            if closest and closest.total_equity > 0:
                returns[period] = ((current_equity / float(closest.total_equity)) - 1) * 100
        
        return returns
    
    def _calculate_snapshot_risk_metrics(
        self,
        historical: List[PerformanceSnapshot],
    ) -> Dict[str, float]:
        """Calculate risk metrics from historical snapshots."""
        if not historical:
            return {}
        
        equities = [float(s.total_equity) for s in historical]
        equity_points = [
            EquityPoint(
                timestamp=s.timestamp,
                equity=float(s.total_equity),
                cash=float(s.cash_balance),
                positions_value=float(s.positions_value),
            )
            for s in historical
        ]
        
        metrics = self.calculator.calculate_all(
            equity_curve=equity_points,
            trades=[],
            initial_capital=equities[0] if equities else 0,
        )
        
        return {
            "volatility_30d": metrics.annualized_volatility,
            "sharpe_30d": metrics.sharpe_ratio,
            "sortino_30d": metrics.sortino_ratio,
            "max_drawdown_30d": metrics.max_drawdown_pct,
            "current_drawdown": metrics.current_drawdown,
            "var_95": metrics.var_95,
        }
    
    def _get_agent_type(self, agent_name: str) -> str:
        """Map agent name to type."""
        agent_types = {
            "sentiment": "analysis",
            "fundamental": "analysis",
            "technical": "analysis",
            "liquidity": "execution",
            "portfolio": "management",
            "risk": "management",
            "master": "integration",
        }
        
        for key, agent_type in agent_types.items():
            if key in agent_name.lower():
                return agent_type
        
        return "unknown"


# Global instance
data_aggregator = DataAggregator()
