"""
Report generation service for various report types.
"""
import asyncio
import csv
import io
import json
import logging
import os
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.redis import redis_client
from src.models import (
    Report,
    ReportType,
    ReportStatus,
    ReportFormat,
    DailyPerformance,
    MonthlyPerformance,
    TradeAnalytics,
    PerformanceSnapshot,
    PortfolioSnapshot,
    AgentPerformance,
)
from src.services.performance_calculator import PerformanceCalculator

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates various report types."""
    
    def __init__(self):
        self.calculator = PerformanceCalculator()
        self.output_dir = Path(settings.report_output_dir)
        self._running = False
        self._worker_task: Optional[asyncio.Task] = None
    
    async def start(self):
        """Start report generation worker."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._running = True
        self._worker_task = asyncio.create_task(self._worker_loop())
        logger.info("Report generator started")
    
    async def stop(self):
        """Stop report generation worker."""
        self._running = False
        if self._worker_task:
            self._worker_task.cancel()
        logger.info("Report generator stopped")
    
    async def _worker_loop(self):
        """Background worker for report generation."""
        while self._running:
            try:
                report_id = await redis_client.dequeue_report()
                if report_id:
                    await self._process_report(report_id)
                else:
                    await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Report worker error: {e}")
                await asyncio.sleep(5)
    
    async def _process_report(self, report_id: str):
        """Process a single report from the queue."""
        from src.core.database import async_session_factory
        
        async with async_session_factory() as session:
            try:
                # Get report config
                config = await redis_client.get_json(f"report:{report_id}")
                if not config:
                    logger.error(f"Report config not found: {report_id}")
                    return
                
                # Update status
                stmt = select(Report).where(Report.id == report_id)
                result = await session.execute(stmt)
                report = result.scalar_one_or_none()
                
                if not report:
                    logger.error(f"Report not found: {report_id}")
                    return
                
                report.status = ReportStatus.GENERATING
                report.started_at = datetime.utcnow()
                await session.commit()
                
                # Generate report
                output_path = await self._generate_report(
                    session,
                    report.user_id,
                    report.report_type,
                    report.format,
                    config,
                )
                
                # Update completion
                report.status = ReportStatus.COMPLETED
                report.completed_at = datetime.utcnow()
                report.file_path = str(output_path)
                report.file_size_bytes = output_path.stat().st_size
                report.download_url = f"/api/v1/reports/{report_id}/download"
                report.expires_at = datetime.utcnow() + timedelta(days=7)
                
                await session.commit()
                logger.info(f"Report generated: {report_id}")
                
            except Exception as e:
                logger.error(f"Report generation failed: {e}")
                report.status = ReportStatus.FAILED
                report.error_message = str(e)
                await session.commit()
    
    async def queue_report(
        self,
        session: AsyncSession,
        user_id: UUID,
        name: str,
        report_type: ReportType,
        report_format: ReportFormat,
        config: Dict[str, Any],
        period_start: Optional[date] = None,
        period_end: Optional[date] = None,
    ) -> Report:
        """Queue a report for generation."""
        
        report = Report(
            user_id=user_id,
            name=name,
            report_type=report_type,
            format=report_format,
            config=config,
            period_start=period_start,
            period_end=period_end,
            status=ReportStatus.PENDING,
        )
        
        session.add(report)
        await session.flush()
        
        # Queue for processing
        await redis_client.queue_report(str(report.id), config)
        
        logger.info(f"Queued report {report.id} for generation")
        return report
    
    async def _generate_report(
        self,
        session: AsyncSession,
        user_id: UUID,
        report_type: ReportType,
        report_format: ReportFormat,
        config: Dict[str, Any],
    ) -> Path:
        """Generate the actual report content."""
        
        # Gather data based on report type
        if report_type == ReportType.PERFORMANCE:
            data = await self._gather_performance_data(session, user_id, config)
        elif report_type == ReportType.TRADE_ANALYSIS:
            data = await self._gather_trade_data(session, user_id, config)
        elif report_type == ReportType.RISK:
            data = await self._gather_risk_data(session, user_id, config)
        elif report_type == ReportType.PORTFOLIO:
            data = await self._gather_portfolio_data(session, user_id, config)
        elif report_type == ReportType.TAX:
            data = await self._gather_tax_data(session, user_id, config)
        elif report_type == ReportType.REGULATORY:
            data = await self._gather_regulatory_data(session, user_id, config)
        else:
            data = await self._gather_custom_data(session, user_id, config)
        
        # Format output
        filename = f"{report_type.value}_{user_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        
        if report_format == ReportFormat.JSON:
            return await self._write_json(data, filename)
        elif report_format == ReportFormat.CSV:
            return await self._write_csv(data, filename)
        elif report_format == ReportFormat.PDF:
            return await self._write_pdf(data, filename, report_type)
        elif report_format == ReportFormat.XLSX:
            return await self._write_xlsx(data, filename)
        else:
            return await self._write_json(data, filename)
    
    async def _gather_performance_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather performance report data."""
        
        start_date = config.get("start_date")
        end_date = config.get("end_date")
        
        if start_date:
            start_date = datetime.fromisoformat(start_date).date()
        else:
            start_date = date.today() - timedelta(days=30)
        
        if end_date:
            end_date = datetime.fromisoformat(end_date).date()
        else:
            end_date = date.today()
        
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
        
        # Get monthly performance
        stmt = select(MonthlyPerformance).where(
            and_(
                MonthlyPerformance.user_id == user_id,
                MonthlyPerformance.year >= start_date.year,
                MonthlyPerformance.year <= end_date.year,
            )
        ).order_by(MonthlyPerformance.year, MonthlyPerformance.month)
        
        result = await session.execute(stmt)
        monthly_records = result.scalars().all()
        
        # Calculate summary metrics
        if daily_records:
            total_return = (
                float(daily_records[-1].closing_equity) - 
                float(daily_records[0].opening_equity)
            )
            total_return_pct = (
                total_return / float(daily_records[0].opening_equity) * 100
                if daily_records[0].opening_equity > 0 else 0
            )
            total_trades = sum(d.total_trades for d in daily_records)
            total_fees = sum(float(d.fees_paid or 0) for d in daily_records)
        else:
            total_return = 0
            total_return_pct = 0
            total_trades = 0
            total_fees = 0
        
        return {
            "report_type": "performance",
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
            },
            "summary": {
                "total_return": total_return,
                "total_return_pct": total_return_pct,
                "total_trades": total_trades,
                "total_fees": total_fees,
                "starting_equity": float(daily_records[0].opening_equity) if daily_records else 0,
                "ending_equity": float(daily_records[-1].closing_equity) if daily_records else 0,
            },
            "daily_performance": [
                {
                    "date": d.date.isoformat(),
                    "opening_equity": float(d.opening_equity),
                    "closing_equity": float(d.closing_equity),
                    "daily_return": d.daily_return_pct,
                    "trades": d.total_trades,
                    "max_drawdown": d.max_drawdown,
                }
                for d in daily_records
            ],
            "monthly_performance": [
                {
                    "year": m.year,
                    "month": m.month,
                    "return_pct": m.monthly_return_pct,
                    "sharpe_ratio": m.sharpe_ratio,
                    "max_drawdown": m.max_drawdown,
                }
                for m in monthly_records
            ],
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_trade_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather trade analysis report data."""
        
        start_date = config.get("start_date")
        end_date = config.get("end_date")
        symbol_filter = config.get("symbol")
        
        conditions = [TradeAnalytics.user_id == user_id]
        
        if start_date:
            conditions.append(
                TradeAnalytics.entry_time >= datetime.fromisoformat(start_date)
            )
        if end_date:
            conditions.append(
                TradeAnalytics.entry_time <= datetime.fromisoformat(end_date)
            )
        if symbol_filter:
            conditions.append(TradeAnalytics.symbol == symbol_filter)
        
        stmt = select(TradeAnalytics).where(and_(*conditions)).order_by(TradeAnalytics.entry_time)
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        # Calculate trade statistics
        pnls = [float(t.pnl or 0) for t in trades]
        winners = [p for p in pnls if p > 0]
        losers = [p for p in pnls if p < 0]
        
        # Group by symbol
        by_symbol: Dict[str, List] = {}
        for t in trades:
            if t.symbol not in by_symbol:
                by_symbol[t.symbol] = []
            by_symbol[t.symbol].append(float(t.pnl or 0))
        
        symbol_performance = [
            {
                "symbol": sym,
                "trades": len(pnl_list),
                "total_pnl": sum(pnl_list),
                "win_rate": len([p for p in pnl_list if p > 0]) / len(pnl_list) * 100 if pnl_list else 0,
            }
            for sym, pnl_list in by_symbol.items()
        ]
        
        # Group by agent
        by_agent: Dict[str, List] = {}
        for t in trades:
            agent = t.signal_source or "manual"
            if agent not in by_agent:
                by_agent[agent] = []
            by_agent[agent].append(float(t.pnl or 0))
        
        agent_performance = [
            {
                "agent": agent,
                "trades": len(pnl_list),
                "total_pnl": sum(pnl_list),
                "win_rate": len([p for p in pnl_list if p > 0]) / len(pnl_list) * 100 if pnl_list else 0,
            }
            for agent, pnl_list in by_agent.items()
        ]
        
        return {
            "report_type": "trade_analysis",
            "period": {
                "start": start_date,
                "end": end_date,
            },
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
                "largest_win": max(winners) if winners else 0,
                "largest_loss": min(losers) if losers else 0,
            },
            "by_symbol": symbol_performance,
            "by_agent": agent_performance,
            "trades": [
                {
                    "id": str(t.id),
                    "symbol": t.symbol,
                    "side": t.side,
                    "entry_time": t.entry_time.isoformat() if t.entry_time else None,
                    "exit_time": t.exit_time.isoformat() if t.exit_time else None,
                    "pnl": float(t.pnl) if t.pnl else 0,
                    "pnl_pct": t.pnl_pct,
                    "fees": float(t.fees) if t.fees else 0,
                    "signal_source": t.signal_source,
                }
                for t in trades
            ],
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_risk_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather risk report data."""
        
        # Get recent snapshots for risk analysis
        lookback_days = config.get("lookback_days", 30)
        start_time = datetime.utcnow() - timedelta(days=lookback_days)
        
        stmt = select(PerformanceSnapshot).where(
            and_(
                PerformanceSnapshot.user_id == user_id,
                PerformanceSnapshot.timestamp >= start_time,
            )
        ).order_by(PerformanceSnapshot.timestamp)
        
        result = await session.execute(stmt)
        snapshots = result.scalars().all()
        
        if not snapshots:
            return {
                "report_type": "risk",
                "error": "Insufficient data for risk analysis",
            }
        
        # Extract equity curve
        equities = [float(s.total_equity) for s in snapshots]
        
        # Calculate returns
        returns = []
        for i in range(1, len(equities)):
            if equities[i-1] > 0:
                returns.append(equities[i] / equities[i-1] - 1)
        
        # Calculate risk metrics
        import numpy as np
        from scipy import stats as scipy_stats
        
        if returns:
            volatility = np.std(returns) * np.sqrt(365) * 100
            var_95 = np.percentile(returns, 5) * 100
            var_99 = np.percentile(returns, 1) * 100
            cvar_95 = np.mean([r for r in returns if r <= np.percentile(returns, 5)]) * 100
            skewness = scipy_stats.skew(returns)
            kurtosis = scipy_stats.kurtosis(returns)
        else:
            volatility = var_95 = var_99 = cvar_95 = skewness = kurtosis = 0
        
        # Drawdown analysis
        peak = equities[0]
        drawdowns = []
        for eq in equities:
            if eq > peak:
                peak = eq
            dd = (peak - eq) / peak * 100 if peak > 0 else 0
            drawdowns.append(dd)
        
        max_drawdown = max(drawdowns) if drawdowns else 0
        
        # Get latest portfolio snapshot for concentration risk
        stmt = select(PortfolioSnapshot).where(
            PortfolioSnapshot.user_id == user_id
        ).order_by(PortfolioSnapshot.timestamp.desc()).limit(1)
        
        result = await session.execute(stmt)
        portfolio = result.scalar_one_or_none()
        
        concentration_risk = {}
        if portfolio:
            concentration_risk = {
                "top_5_concentration": portfolio.top_5_concentration,
                "herfindahl_index": portfolio.herfindahl_index,
                "allocation": {
                    "crypto": portfolio.allocation_crypto,
                    "stocks": portfolio.allocation_stocks,
                    "bonds": portfolio.allocation_bonds,
                    "commodities": portfolio.allocation_commodities,
                    "derivatives": portfolio.allocation_derivatives,
                    "cash": portfolio.allocation_cash,
                },
            }
        
        return {
            "report_type": "risk",
            "period": {
                "lookback_days": lookback_days,
                "data_points": len(snapshots),
            },
            "volatility_metrics": {
                "annualized_volatility": volatility,
                "var_95": var_95,
                "var_99": var_99,
                "cvar_95": cvar_95,
            },
            "distribution": {
                "skewness": skewness,
                "kurtosis": kurtosis,
            },
            "drawdown": {
                "max_drawdown": max_drawdown,
                "current_drawdown": drawdowns[-1] if drawdowns else 0,
                "avg_drawdown": np.mean(drawdowns) if drawdowns else 0,
            },
            "concentration_risk": concentration_risk,
            "stress_scenarios": await self._calculate_stress_scenarios(returns),
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_portfolio_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather portfolio composition report data."""
        
        # Get latest portfolio snapshot
        stmt = select(PortfolioSnapshot).where(
            PortfolioSnapshot.user_id == user_id
        ).order_by(PortfolioSnapshot.timestamp.desc()).limit(1)
        
        result = await session.execute(stmt)
        latest = result.scalar_one_or_none()
        
        if not latest:
            return {
                "report_type": "portfolio",
                "error": "No portfolio data available",
            }
        
        # Get historical snapshots for analysis
        lookback = config.get("lookback_days", 30)
        start_time = datetime.utcnow() - timedelta(days=lookback)
        
        stmt = select(PortfolioSnapshot).where(
            and_(
                PortfolioSnapshot.user_id == user_id,
                PortfolioSnapshot.timestamp >= start_time,
            )
        ).order_by(PortfolioSnapshot.timestamp)
        
        result = await session.execute(stmt)
        history = result.scalars().all()
        
        # Calculate allocation drift
        initial = history[0] if history else latest
        allocation_drift = {
            "crypto": latest.allocation_crypto - initial.allocation_crypto,
            "stocks": latest.allocation_stocks - initial.allocation_stocks,
            "bonds": latest.allocation_bonds - initial.allocation_bonds,
            "commodities": latest.allocation_commodities - initial.allocation_commodities,
            "derivatives": latest.allocation_derivatives - initial.allocation_derivatives,
            "cash": latest.allocation_cash - initial.allocation_cash,
        }
        
        return {
            "report_type": "portfolio",
            "timestamp": latest.timestamp.isoformat(),
            "summary": {
                "total_equity": float(latest.total_equity),
                "cash": float(latest.cash),
                "positions_count": len(latest.positions) if latest.positions else 0,
            },
            "allocation": {
                "crypto": latest.allocation_crypto,
                "stocks": latest.allocation_stocks,
                "bonds": latest.allocation_bonds,
                "commodities": latest.allocation_commodities,
                "derivatives": latest.allocation_derivatives,
                "cash": latest.allocation_cash,
            },
            "concentration": {
                "top_5_pct": latest.top_5_concentration,
                "herfindahl_index": latest.herfindahl_index,
            },
            "allocation_drift": allocation_drift,
            "positions": latest.positions or [],
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_tax_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather tax report data (for informational purposes only)."""
        
        tax_year = config.get("tax_year", date.today().year)
        start_date = date(tax_year, 1, 1)
        end_date = date(tax_year, 12, 31)
        
        # Get all trades for the year
        stmt = select(TradeAnalytics).where(
            and_(
                TradeAnalytics.user_id == user_id,
                TradeAnalytics.exit_time >= datetime.combine(start_date, datetime.min.time()),
                TradeAnalytics.exit_time <= datetime.combine(end_date, datetime.max.time()),
            )
        ).order_by(TradeAnalytics.exit_time)
        
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        # Calculate realized gains/losses
        short_term = []  # < 1 year holding
        long_term = []   # >= 1 year holding
        
        for t in trades:
            if not t.exit_time or not t.entry_time:
                continue
            
            holding_days = (t.exit_time - t.entry_time).days
            pnl = float(t.pnl or 0)
            
            if holding_days < 365:
                short_term.append(pnl)
            else:
                long_term.append(pnl)
        
        total_fees = sum(float(t.fees or 0) for t in trades)
        
        return {
            "report_type": "tax",
            "disclaimer": "This report is for informational purposes only. Consult a tax professional for actual tax advice.",
            "tax_year": tax_year,
            "summary": {
                "total_trades": len(trades),
                "short_term_transactions": len(short_term),
                "long_term_transactions": len(long_term),
                "total_short_term_gain_loss": sum(short_term),
                "total_long_term_gain_loss": sum(long_term),
                "net_gain_loss": sum(short_term) + sum(long_term),
                "total_fees": total_fees,
            },
            "transactions": [
                {
                    "trade_id": str(t.trade_id),
                    "symbol": t.symbol,
                    "entry_date": t.entry_time.date().isoformat() if t.entry_time else None,
                    "exit_date": t.exit_time.date().isoformat() if t.exit_time else None,
                    "proceeds": float(t.pnl or 0),  # Simplified
                    "fees": float(t.fees or 0),
                    "gain_loss": float(t.pnl or 0),
                    "holding_period": "short_term" if t.exit_time and t.entry_time and (t.exit_time - t.entry_time).days < 365 else "long_term",
                }
                for t in trades
            ],
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_regulatory_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather regulatory compliance report data."""
        
        period_start = config.get("period_start")
        period_end = config.get("period_end")
        
        if not period_start:
            period_start = (date.today() - timedelta(days=30)).isoformat()
        if not period_end:
            period_end = date.today().isoformat()
        
        # Get daily records
        stmt = select(DailyPerformance).where(
            and_(
                DailyPerformance.user_id == user_id,
                DailyPerformance.date >= date.fromisoformat(period_start),
                DailyPerformance.date <= date.fromisoformat(period_end),
            )
        ).order_by(DailyPerformance.date)
        
        result = await session.execute(stmt)
        daily_records = result.scalars().all()
        
        # Get trade data
        stmt = select(TradeAnalytics).where(
            and_(
                TradeAnalytics.user_id == user_id,
                TradeAnalytics.entry_time >= datetime.fromisoformat(period_start),
                TradeAnalytics.entry_time <= datetime.fromisoformat(period_end),
            )
        )
        
        result = await session.execute(stmt)
        trades = result.scalars().all()
        
        # Calculate compliance metrics
        total_volume = sum(float(d.volume_traded or 0) for d in daily_records)
        max_drawdown = max((d.max_drawdown or 0) for d in daily_records) if daily_records else 0
        
        return {
            "report_type": "regulatory",
            "period": {
                "start": period_start,
                "end": period_end,
            },
            "summary": {
                "total_trading_days": len(daily_records),
                "total_trades": len(trades),
                "total_volume": total_volume,
                "max_drawdown": max_drawdown,
            },
            "risk_metrics": {
                "max_daily_loss": min((d.daily_return or 0) for d in daily_records) if daily_records else 0,
                "max_daily_gain": max((d.daily_return or 0) for d in daily_records) if daily_records else 0,
                "avg_daily_return": sum((d.daily_return_pct or 0) for d in daily_records) / len(daily_records) if daily_records else 0,
            },
            "compliance_flags": [],  # Would check against regulatory thresholds
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _gather_custom_data(
        self,
        session: AsyncSession,
        user_id: UUID,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Gather custom report data based on config."""
        
        # Custom reports would be defined by the config
        return {
            "report_type": "custom",
            "config": config,
            "generated_at": datetime.utcnow().isoformat(),
        }
    
    async def _calculate_stress_scenarios(
        self,
        returns: List[float],
    ) -> Dict[str, Any]:
        """Calculate stress test scenarios."""
        
        if not returns:
            return {}
        
        import numpy as np
        
        # Historical worst case
        worst_day = min(returns) * 100 if returns else 0
        worst_week = min(sum(returns[i:i+5]) for i in range(len(returns)-4)) * 100 if len(returns) >= 5 else worst_day
        worst_month = min(sum(returns[i:i+21]) for i in range(len(returns)-20)) * 100 if len(returns) >= 21 else worst_week
        
        return {
            "historical_worst_day": worst_day,
            "historical_worst_week": worst_week,
            "historical_worst_month": worst_month,
            "scenarios": {
                "market_crash_20pct": -20,  # Impact if market drops 20%
                "flash_crash_10pct": -10,   # Impact of flash crash
                "high_vol_spike": -15,      # Impact of volatility spike
            },
        }
    
    async def _write_json(self, data: Dict, filename: str) -> Path:
        """Write data as JSON file."""
        output_path = self.output_dir / f"{filename}.json"
        
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        
        return output_path
    
    async def _write_csv(self, data: Dict, filename: str) -> Path:
        """Write data as CSV file."""
        output_path = self.output_dir / f"{filename}.csv"
        
        # Flatten data for CSV
        rows = []
        
        if "trades" in data:
            rows = data["trades"]
        elif "daily_performance" in data:
            rows = data["daily_performance"]
        elif "transactions" in data:
            rows = data["transactions"]
        else:
            # Convert summary to single row
            rows = [data.get("summary", data)]
        
        if rows:
            with open(output_path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        else:
            with open(output_path, "w") as f:
                json.dump(data, f)
        
        return output_path
    
    async def _write_pdf(
        self,
        data: Dict,
        filename: str,
        report_type: ReportType,
    ) -> Path:
        """Write data as PDF file."""
        # PDF generation would require additional library like reportlab
        # For now, write as JSON with .pdf extension marker
        output_path = self.output_dir / f"{filename}.json"
        
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        
        logger.warning("PDF generation not fully implemented, wrote JSON instead")
        return output_path
    
    async def _write_xlsx(self, data: Dict, filename: str) -> Path:
        """Write data as Excel file."""
        # Excel generation would require openpyxl
        # For now, write as JSON
        output_path = self.output_dir / f"{filename}.json"
        
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        
        logger.warning("XLSX generation not fully implemented, wrote JSON instead")
        return output_path


# Global instance
report_generator = ReportGenerator()
