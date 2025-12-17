"""
Dashboard data service for frontend aggregation.
"""
import logging
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.redis import redis_client
from src.models import (
    PerformanceSnapshot,
    DailyPerformance,
    MonthlyPerformance,
    TradeAnalytics,
    PortfolioSnapshot,
    AgentPerformance,
    AggregationPeriod,
)
from src.services.performance_calculator import PerformanceCalculator

logger = logging.getLogger(__name__)


class DashboardService:
    """Provides aggregated data for frontend dashboards."""
    
    def __init__(self):
        self.calculator = PerformanceCalculator()
    
    async def get_overview_dashboard(
        self,
        session: AsyncSession,
        user_id: UUID,
    ) -> Dict[str, Any]:
        """Get main overview dashboard data."""
        
        # Check cache
        cached = await redis_client.get_dashboard(str(user_id), "overview")
        if cached:
            return cached
        
        # Get latest snapshot
        stmt = select(PerformanceSnapshot).where(
            PerformanceSnapshot.user_id == user_id
        ).order_by(desc(PerformanceSnapshot.timestamp)).limit(1)
        
        result = await session.execute(stmt)
        latest = result.scalar_one_or_none()
        
        if not latest:
            return {"error": "No performance data available"}
        
        # Get today's performance
        today = date.today()
        stmt = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date == today,
            )
        )
        result = await session.execute(stmt)
        today_perf = result.scalar_one_or_none()
        
        # Get recent daily performance for chart
        week_ago = today - timedelta(days=7)
        stmt = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date >= week_ago,
            )
        ).order_by(DailyPerformance.date)
        
        result = await session.execute(stmt)
        recent_daily = result.scalars().all()
        
        # Build dashboard data
        dashboard = {
            "timestamp": datetime.utcnow().isoformat(),
            "portfolio": {
                "total_equity": float(latest.total_equity),
                "cash": float(latest.cash_balance),
                "positions_value": float(latest.positions_value),
                "unrealized_pnl": float(latest.unrealized_pnl or 0),
                "num_positions": latest.num_positions,
            },
            "returns": {
                "today": today_perf.daily_return_pct if today_perf else 0,
                "1h": latest.return_1h,
                "24h": latest.return_24h,
                "7d": latest.return_7d,
                "30d": latest.return_30d,
                "ytd": latest.return_ytd,
                "all_time": latest.return_all_time,
            },
            "risk": {
                "volatility_30d": latest.volatility_30d,
                "sharpe_ratio": latest.sharpe_ratio_30d,
                "sortino_ratio": latest.sortino_ratio_30d,
                "max_drawdown_30d": latest.max_drawdown_30d,
                "current_drawdown": latest.current_drawdown,
                "var_95": latest.var_95,
            },
            "trading": {
                "trades_today": latest.trades_today,
                "win_rate_30d": latest.win_rate_30d,
                "profit_factor_30d": latest.profit_factor_30d,
            },
            "equity_chart": [
                {
                    "date": d.date.isoformat(),
                    "equity": float(d.closing_equity),
                    "return": d.daily_return_pct,
                }
                for d in recent_daily
            ],
        }
        
        # Cache
        await redis_client.cache_dashboard(str(user_id), "overview", dashboard)
        
        return dashboard
    
    async def get_performance_dashboard(
        self,
        session: AsyncSession,
        user_id: UUID,
        period: str = "30d",
    ) -> Dict[str, Any]:
        """Get detailed performance dashboard."""
        
        cache_key = f"performance_{period}"
        cached = await redis_client.get_dashboard(str(user_id), cache_key)
        if cached:
            return cached
        
        # Calculate date range
        end_date = date.today()
        if period == "7d":
            start_date = end_date - timedelta(days=7)
        elif period == "30d":
            start_date = end_date - timedelta(days=30)
        elif period == "90d":
            start_date = end_date - timedelta(days=90)
        elif period == "ytd":
            start_date = date(end_date.year, 1, 1)
        elif period == "1y":
            start_date = end_date - timedelta(days=365)
        else:
            start_date = end_date - timedelta(days=30)
        
        # Get daily performance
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
            return {"error": "No performance data for period"}
        
        # Calculate period metrics
        returns = [d.daily_return_pct / 100 for d in daily_records]
        
        total_return = (
            float(daily_records[-1].closing_equity) / 
            float(daily_records[0].opening_equity) - 1
        ) * 100 if daily_records[0].opening_equity > 0 else 0
        
        winning_days = sum(1 for d in daily_records if d.daily_return_pct > 0)
        losing_days = sum(1 for d in daily_records if d.daily_return_pct < 0)
        
        import numpy as np
        
        dashboard = {
            "period": period,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "summary": {
                "total_return": total_return,
                "starting_equity": float(daily_records[0].opening_equity),
                "ending_equity": float(daily_records[-1].closing_equity),
                "total_trades": sum(d.total_trades for d in daily_records),
                "total_volume": sum(float(d.volume_traded or 0) for d in daily_records),
                "total_fees": sum(float(d.fees_paid or 0) for d in daily_records),
            },
            "daily_stats": {
                "trading_days": len(daily_records),
                "winning_days": winning_days,
                "losing_days": losing_days,
                "win_rate": winning_days / len(daily_records) * 100 if daily_records else 0,
                "best_day": max(d.daily_return_pct for d in daily_records),
                "worst_day": min(d.daily_return_pct for d in daily_records),
                "avg_daily_return": np.mean(returns) * 100 if returns else 0,
            },
            "risk_metrics": {
                "volatility": np.std(returns) * np.sqrt(365) * 100 if returns else 0,
                "sharpe_ratio": self.calculator._calculate_sharpe(returns) if returns else 0,
                "sortino_ratio": self.calculator._calculate_sortino(returns) if returns else 0,
                "max_drawdown": max((d.max_drawdown or 0) for d in daily_records),
            },
            "equity_curve": [
                {
                    "date": d.date.isoformat(),
                    "equity": float(d.closing_equity),
                    "return_pct": d.daily_return_pct,
                    "cumulative_return": (
                        float(d.closing_equity) / float(daily_records[0].opening_equity) - 1
                    ) * 100,
                }
                for d in daily_records
            ],
            "daily_returns": [
                {
                    "date": d.date.isoformat(),
                    "return": d.daily_return_pct,
                }
                for d in daily_records
            ],
        }
        
        await redis_client.cache_dashboard(str(user_id), cache_key, dashboard)
        return dashboard
    
    async def get_trading_dashboard(
        self,
        session: AsyncSession,
        user_id: UUID,
        period: str = "30d",
    ) -> Dict[str, Any]:
        """Get trading activity dashboard."""
        
        # Calculate date range
        end_date = datetime.utcnow()
        if period == "7d":
            start_date = end_date - timedelta(days=7)
        elif period == "30d":
            start_date = end_date - timedelta(days=30)
        else:
            start_date = end_date - timedelta(days=30)
        
        # Get trades
        stmt = select(TradeAnalytics).where(
            and_(
                TradeAnalytics.user_id == user_id,
                TradeAnalytics.entry_time >= start_date,
            )
        ).order_by(desc(TradeAnalytics.entry_time))
        
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        if not trades:
            return {
                "period": period,
                "summary": {"total_trades": 0},
                "by_symbol": [],
                "by_agent": [],
                "recent_trades": [],
            }
        
        # Calculate statistics
        pnls = [float(t.pnl or 0) for t in trades]
        winners = [p for p in pnls if p > 0]
        losers = [p for p in pnls if p < 0]
        
        # Group by symbol
        by_symbol: Dict[str, Dict] = {}
        for t in trades:
            if t.symbol not in by_symbol:
                by_symbol[t.symbol] = {"trades": 0, "pnl": 0, "winners": 0}
            by_symbol[t.symbol]["trades"] += 1
            by_symbol[t.symbol]["pnl"] += float(t.pnl or 0)
            if t.pnl and t.pnl > 0:
                by_symbol[t.symbol]["winners"] += 1
        
        symbol_stats = [
            {
                "symbol": sym,
                "trades": stats["trades"],
                "total_pnl": stats["pnl"],
                "win_rate": stats["winners"] / stats["trades"] * 100,
            }
            for sym, stats in sorted(by_symbol.items(), key=lambda x: x[1]["pnl"], reverse=True)
        ]
        
        # Group by agent
        by_agent: Dict[str, Dict] = {}
        for t in trades:
            agent = t.signal_source or "manual"
            if agent not in by_agent:
                by_agent[agent] = {"trades": 0, "pnl": 0, "winners": 0}
            by_agent[agent]["trades"] += 1
            by_agent[agent]["pnl"] += float(t.pnl or 0)
            if t.pnl and t.pnl > 0:
                by_agent[agent]["winners"] += 1
        
        agent_stats = [
            {
                "agent": agent,
                "trades": stats["trades"],
                "total_pnl": stats["pnl"],
                "win_rate": stats["winners"] / stats["trades"] * 100,
            }
            for agent, stats in sorted(by_agent.items(), key=lambda x: x[1]["pnl"], reverse=True)
        ]
        
        # Recent trades
        recent = trades[:20]
        
        return {
            "period": period,
            "summary": {
                "total_trades": len(trades),
                "winning_trades": len(winners),
                "losing_trades": len(losers),
                "win_rate": len(winners) / len(trades) * 100 if trades else 0,
                "total_pnl": sum(pnls),
                "gross_profit": sum(winners),
                "gross_loss": abs(sum(losers)),
                "profit_factor": sum(winners) / abs(sum(losers)) if losers else float('inf'),
                "avg_trade": sum(pnls) / len(pnls) if pnls else 0,
                "avg_winner": sum(winners) / len(winners) if winners else 0,
                "avg_loser": sum(losers) / len(losers) if losers else 0,
                "largest_win": max(winners) if winners else 0,
                "largest_loss": min(losers) if losers else 0,
            },
            "by_symbol": symbol_stats[:10],  # Top 10
            "by_agent": agent_stats,
            "recent_trades": [
                {
                    "id": str(t.id),
                    "symbol": t.symbol,
                    "side": t.side,
                    "entry_time": t.entry_time.isoformat() if t.entry_time else None,
                    "exit_time": t.exit_time.isoformat() if t.exit_time else None,
                    "pnl": float(t.pnl) if t.pnl else 0,
                    "pnl_pct": t.pnl_pct,
                    "signal_source": t.signal_source,
                }
                for t in recent
            ],
        }
    
    async def get_risk_dashboard(
        self,
        session: AsyncSession,
        user_id: UUID,
    ) -> Dict[str, Any]:
        """Get risk metrics dashboard."""
        
        cached = await redis_client.get_dashboard(str(user_id), "risk")
        if cached:
            return cached
        
        # Get snapshots for last 30 days
        start_time = datetime.utcnow() - timedelta(days=30)
        
        stmt = select(PerformanceSnapshot).where(
            and_(
                PerformanceSnapshot.user_id == user_id,
                PerformanceSnapshot.timestamp >= start_time,
            )
        ).order_by(PerformanceSnapshot.timestamp)
        
        result = await session.execute(stmt)
        snapshots = result.scalars().all()
        
        if not snapshots:
            return {"error": "Insufficient data for risk analysis"}
        
        # Get latest portfolio snapshot
        stmt = select(PortfolioSnapshot).where(
            PortfolioSnapshot.user_id == user_id
        ).order_by(desc(PortfolioSnapshot.timestamp)).limit(1)
        
        result = await session.execute(stmt)
        portfolio = result.scalar_one_or_none()
        
        # Calculate metrics
        equities = [float(s.total_equity) for s in snapshots]
        returns = []
        for i in range(1, len(equities)):
            if equities[i-1] > 0:
                returns.append(equities[i] / equities[i-1] - 1)
        
        import numpy as np
        
        # Drawdown calculation
        peak = equities[0]
        drawdowns = []
        for eq in equities:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100 if peak > 0 else 0
            drawdowns.append(dd)
        
        dashboard = {
            "timestamp": datetime.utcnow().isoformat(),
            "current_metrics": {
                "total_equity": float(snapshots[-1].total_equity),
                "current_drawdown": drawdowns[-1] if drawdowns else 0,
                "var_95": snapshots[-1].var_95,
            },
            "volatility": {
                "daily": np.std(returns) * 100 if returns else 0,
                "annualized": np.std(returns) * np.sqrt(365) * 100 if returns else 0,
            },
            "var_metrics": {
                "var_95": abs(np.percentile(returns, 5)) * 100 if returns else 0,
                "var_99": abs(np.percentile(returns, 1)) * 100 if returns else 0,
                "cvar_95": abs(np.mean([r for r in returns if r <= np.percentile(returns, 5)])) * 100 if returns else 0,
            },
            "drawdown": {
                "current": drawdowns[-1] if drawdowns else 0,
                "max_30d": max(drawdowns) if drawdowns else 0,
                "avg": np.mean(drawdowns) if drawdowns else 0,
            },
            "risk_ratios": {
                "sharpe": self.calculator._calculate_sharpe(returns) if returns else 0,
                "sortino": self.calculator._calculate_sortino(returns) if returns else 0,
            },
            "concentration": {
                "top_5_pct": portfolio.top_5_concentration if portfolio else 0,
                "herfindahl": portfolio.herfindahl_index if portfolio else 0,
            } if portfolio else {},
            "allocation": {
                "crypto": portfolio.allocation_crypto if portfolio else 0,
                "stocks": portfolio.allocation_stocks if portfolio else 0,
                "bonds": portfolio.allocation_bonds if portfolio else 0,
                "commodities": portfolio.allocation_commodities if portfolio else 0,
                "derivatives": portfolio.allocation_derivatives if portfolio else 0,
                "cash": portfolio.allocation_cash if portfolio else 0,
            } if portfolio else {},
            "drawdown_chart": [
                {
                    "timestamp": snapshots[i].timestamp.isoformat(),
                    "drawdown": drawdowns[i],
                }
                for i in range(len(drawdowns))
            ],
        }
        
        await redis_client.cache_dashboard(str(user_id), "risk", dashboard)
        return dashboard
    
    async def get_agent_dashboard(
        self,
        session: AsyncSession,
        user_id: UUID,
        period: str = "30d",
    ) -> Dict[str, Any]:
        """Get AI agent performance dashboard."""
        
        # Calculate date range
        end_date = date.today()
        if period == "7d":
            start_date = end_date - timedelta(days=7)
        elif period == "30d":
            start_date = end_date - timedelta(days=30)
        else:
            start_date = end_date - timedelta(days=30)
        
        # Get agent performance records
        stmt = select(AgentPerformance).where(
            and_(
                AgentPerformance.user_id == user_id,
                AgentPerformance.period_start >= start_date,
            )
        ).order_by(AgentPerformance.agent_name)
        
        result = await session.execute(stmt)
        agent_records = result.scalars().all()
        
        # Group by agent
        agents: Dict[str, Dict] = {}
        for r in agent_records:
            if r.agent_name not in agents:
                agents[r.agent_name] = {
                    "type": r.agent_type,
                    "total_signals": 0,
                    "profitable": 0,
                    "unprofitable": 0,
                    "total_pnl": 0,
                }
            agents[r.agent_name]["total_signals"] += r.total_signals
            agents[r.agent_name]["profitable"] += r.signals_profitable or 0
            agents[r.agent_name]["unprofitable"] += r.signals_unprofitable or 0
            agents[r.agent_name]["total_pnl"] += float(r.total_pnl_contribution or 0)
        
        agent_stats = []
        for name, stats in agents.items():
            hit_rate = (
                stats["profitable"] / stats["total_signals"] * 100
                if stats["total_signals"] > 0 else 0
            )
            agent_stats.append({
                "name": name,
                "type": stats["type"],
                "total_signals": stats["total_signals"],
                "hit_rate": hit_rate,
                "total_pnl": stats["total_pnl"],
            })
        
        # Sort by PnL contribution
        agent_stats.sort(key=lambda x: x["total_pnl"], reverse=True)
        
        return {
            "period": period,
            "agents": agent_stats,
            "summary": {
                "total_agents": len(agents),
                "total_signals": sum(a["total_signals"] for a in agent_stats),
                "total_pnl": sum(a["total_pnl"] for a in agent_stats),
                "best_agent": agent_stats[0]["name"] if agent_stats else None,
            },
        }
    
    async def get_monthly_returns_grid(
        self,
        session: AsyncSession,
        user_id: UUID,
        years: int = 3,
    ) -> Dict[str, Any]:
        """Get monthly returns grid for heat map."""
        
        current_year = date.today().year
        start_year = current_year - years + 1
        
        stmt = select(MonthlyPerformance).where(
            and_(
                MonthlyPerformance.user_id == user_id,
                MonthlyPerformance.year >= start_year,
            )
        ).order_by(MonthlyPerformance.year, MonthlyPerformance.month)
        
        result = await session.execute(stmt)
        records = result.scalars().all()
        
        # Build grid
        grid: Dict[int, Dict[int, float]] = {}
        for r in records:
            if r.year not in grid:
                grid[r.year] = {}
            grid[r.year][r.month] = r.monthly_return_pct
        
        # Convert to list format
        return {
            "years": sorted(grid.keys()),
            "data": [
                {
                    "year": year,
                    "months": [grid[year].get(m, None) for m in range(1, 13)],
                    "ytd": sum(grid[year].get(m, 0) for m in range(1, 13)),
                }
                for year in sorted(grid.keys())
            ],
        }
    
    async def get_leaderboard(
        self,
        period: str = "30d",
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Get performance leaderboard."""
        
        # Get from cache
        leaderboard = await redis_client.get_leaderboard(period, limit)
        return leaderboard


# Global instance
dashboard_service = DashboardService()
