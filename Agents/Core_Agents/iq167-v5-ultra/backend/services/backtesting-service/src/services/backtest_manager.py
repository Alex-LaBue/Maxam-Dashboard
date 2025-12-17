"""
Backtest Manager Service
Orchestrates running and managing backtests.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import select, delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_db_session
from src.core.redis import redis_client
from src.models import (
    Backtest,
    BacktestResult,
    BacktestTrade,
    BacktestPosition,
    EquityCurvePoint,
    BacktestStatus,
    StrategyType,
    OrderSide,
    OrderType,
)
from src.engine.backtest_engine import BacktestEngine, BaseStrategy, Signal
from src.services.data_provider import data_provider
from src.services.metrics_calculator import MetricsCalculator
from src.strategies import get_strategy_class

logger = logging.getLogger(__name__)


class BacktestManager:
    """
    Manages backtest execution lifecycle.
    
    Features:
    - Queue management
    - Concurrent execution
    - Progress tracking
    - Results persistence
    """
    
    def __init__(self):
        self.running_backtests: Dict[str, asyncio.Task] = {}
        self.max_concurrent = settings.max_concurrent_backtests
        self._worker_task: Optional[asyncio.Task] = None
        self._running = False
    
    async def start(self):
        """Start the backtest manager."""
        self._running = True
        self._worker_task = asyncio.create_task(self._worker_loop())
        logger.info("Backtest manager started")
    
    async def stop(self):
        """Stop the backtest manager."""
        self._running = False
        
        # Cancel all running backtests
        for task in self.running_backtests.values():
            task.cancel()
        
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Backtest manager stopped")
    
    async def _worker_loop(self):
        """Background worker to process backtest queue."""
        while self._running:
            try:
                # Check capacity
                running_count = await redis_client.get_running_count()
                
                if running_count < self.max_concurrent:
                    # Get next backtest from queue
                    backtest_id = await redis_client.dequeue_backtest()
                    
                    if backtest_id:
                        # Start execution
                        task = asyncio.create_task(
                            self._execute_backtest(backtest_id)
                        )
                        self.running_backtests[backtest_id] = task
                
                await asyncio.sleep(1)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker loop error: {e}")
                await asyncio.sleep(5)
    
    async def submit_backtest(
        self,
        user_id: UUID,
        name: str,
        strategy_type: StrategyType,
        strategy_name: str,
        strategy_config: Dict,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        exchange: str = "binance",
        timeframe: str = "1h",
        initial_capital: float = 100000.0,
        commission_rate: float = 0.001,
        slippage_rate: float = 0.0005,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        strategy_code: Optional[str] = None,
        max_position_size: Optional[float] = None,
        stop_loss_pct: Optional[float] = None,
        take_profit_pct: Optional[float] = None,
    ) -> Backtest:
        """
        Submit a new backtest for execution.
        
        Returns the created Backtest model.
        """
        session = await get_db_session()
        
        try:
            # Create backtest record
            backtest = Backtest(
                id=uuid4(),
                user_id=user_id,
                name=name,
                description=description,
                strategy_type=strategy_type,
                strategy_name=strategy_name,
                strategy_config=strategy_config,
                strategy_code=strategy_code,
                start_date=start_date,
                end_date=end_date,
                symbols=symbols,
                exchange=exchange,
                timeframe=timeframe,
                initial_capital=initial_capital,
                commission_rate=commission_rate,
                slippage_rate=slippage_rate,
                max_position_size=max_position_size,
                stop_loss_pct=stop_loss_pct,
                take_profit_pct=take_profit_pct,
                tags=tags,
                status=BacktestStatus.QUEUED,
            )
            
            session.add(backtest)
            await session.commit()
            await session.refresh(backtest)
            
            # Add to queue
            config = {
                "backtest_id": str(backtest.id),
                "user_id": str(user_id),
                "strategy_type": strategy_type.value,
                "strategy_name": strategy_name,
                "strategy_config": strategy_config,
                "symbols": symbols,
                "exchange": exchange,
                "timeframe": timeframe,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "initial_capital": initial_capital,
                "commission_rate": commission_rate,
                "slippage_rate": slippage_rate,
            }
            
            await redis_client.enqueue_backtest(str(backtest.id), config)
            
            logger.info(f"Backtest {backtest.id} submitted to queue")
            
            return backtest
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Error submitting backtest: {e}")
            raise
        finally:
            await session.close()
    
    async def _execute_backtest(self, backtest_id: str):
        """Execute a single backtest."""
        session = await get_db_session()
        
        try:
            await redis_client.add_running_backtest(backtest_id)
            
            # Get backtest config
            config = await redis_client.get_backtest_config(backtest_id)
            if not config:
                logger.error(f"No config found for backtest {backtest_id}")
                return
            
            # Update status
            await self._update_status(session, backtest_id, BacktestStatus.RUNNING)
            await redis_client.set_progress(backtest_id, 0.0, "running", "Starting backtest")
            
            # Initialize engine
            engine = BacktestEngine(
                initial_capital=config["initial_capital"],
                commission_rate=config["commission_rate"],
                slippage_rate=config["slippage_rate"],
            )
            
            # Load data for each symbol
            for symbol in config["symbols"]:
                await redis_client.set_progress(
                    backtest_id, 0.05, "running", f"Loading data for {symbol}"
                )
                
                data = await data_provider.get_historical_data(
                    symbol=symbol,
                    exchange=config["exchange"],
                    timeframe=config["timeframe"],
                    start_date=datetime.fromisoformat(config["start_date"]),
                    end_date=datetime.fromisoformat(config["end_date"]),
                )
                
                if data.empty:
                    raise ValueError(f"No data available for {symbol}")
                
                engine.set_data(symbol, data)
            
            # Get strategy
            strategy_class = get_strategy_class(
                config["strategy_type"],
                config["strategy_name"],
            )
            strategy = strategy_class(**config["strategy_config"])
            
            # Progress callback
            async def progress_callback(progress: float, message: str):
                await redis_client.set_progress(
                    backtest_id,
                    0.1 + progress * 0.8,  # 10-90% for execution
                    "running",
                    message,
                )
            
            # Run backtest
            await redis_client.set_progress(backtest_id, 0.1, "running", "Executing strategy")
            
            results = await engine.run(
                strategy=strategy,
                start_date=datetime.fromisoformat(config["start_date"]),
                end_date=datetime.fromisoformat(config["end_date"]),
                progress_callback=progress_callback,
            )
            
            # Save results
            await redis_client.set_progress(backtest_id, 0.9, "running", "Saving results")
            await self._save_results(session, backtest_id, engine, results)
            
            # Update status
            await self._update_status(
                session,
                backtest_id,
                BacktestStatus.COMPLETED,
                progress=1.0,
            )
            
            await redis_client.set_progress(backtest_id, 1.0, "completed", "Backtest complete")
            
            logger.info(f"Backtest {backtest_id} completed successfully")
            
        except asyncio.CancelledError:
            await self._update_status(
                session, backtest_id, BacktestStatus.CANCELLED
            )
            await redis_client.set_progress(backtest_id, 0.0, "cancelled", "Backtest cancelled")
            logger.info(f"Backtest {backtest_id} cancelled")
            
        except Exception as e:
            logger.error(f"Backtest {backtest_id} failed: {e}")
            await self._update_status(
                session,
                backtest_id,
                BacktestStatus.FAILED,
                error_message=str(e),
            )
            await redis_client.set_progress(backtest_id, 0.0, "failed", str(e))
            
        finally:
            await redis_client.remove_running_backtest(backtest_id)
            if backtest_id in self.running_backtests:
                del self.running_backtests[backtest_id]
            await session.close()
    
    async def _update_status(
        self,
        session: AsyncSession,
        backtest_id: str,
        status: BacktestStatus,
        progress: float = None,
        error_message: str = None,
    ):
        """Update backtest status in database."""
        updates = {
            "status": status,
            "updated_at": datetime.utcnow(),
        }
        
        if status == BacktestStatus.RUNNING:
            updates["started_at"] = datetime.utcnow()
        elif status in [BacktestStatus.COMPLETED, BacktestStatus.FAILED, BacktestStatus.CANCELLED]:
            updates["completed_at"] = datetime.utcnow()
        
        if progress is not None:
            updates["progress"] = progress
        
        if error_message:
            updates["error_message"] = error_message
        
        await session.execute(
            update(Backtest)
            .where(Backtest.id == UUID(backtest_id))
            .values(**updates)
        )
        await session.commit()
    
    async def _save_results(
        self,
        session: AsyncSession,
        backtest_id: str,
        engine: BacktestEngine,
        results: Dict,
    ):
        """Save backtest results to database."""
        bt_uuid = UUID(backtest_id)
        
        # Save main results
        result = BacktestResult(
            id=uuid4(),
            backtest_id=bt_uuid,
            initial_capital=results["initial_capital"],
            final_capital=results["final_capital"],
            total_return=results["total_return"],
            total_return_pct=results["total_return_pct"],
            cagr=results.get("cagr"),
            annualized_return=results.get("annualized_return"),
            annualized_volatility=results.get("annualized_volatility"),
            sharpe_ratio=results.get("sharpe_ratio"),
            sortino_ratio=results.get("sortino_ratio"),
            calmar_ratio=results.get("calmar_ratio"),
            max_drawdown=results.get("max_drawdown"),
            max_drawdown_pct=results.get("max_drawdown_pct"),
            max_drawdown_duration_days=results.get("max_drawdown_duration_days"),
            avg_drawdown=results.get("avg_drawdown"),
            var_95=results.get("var_95"),
            var_99=results.get("var_99"),
            cvar_95=results.get("cvar_95"),
            total_trades=results.get("total_trades", 0),
            winning_trades=results.get("winning_trades", 0),
            losing_trades=results.get("losing_trades", 0),
            win_rate=results.get("win_rate"),
            gross_profit=results.get("gross_profit", 0),
            gross_loss=results.get("gross_loss", 0),
            net_profit=results.get("net_profit", 0),
            profit_factor=results.get("profit_factor"),
            avg_trade_return=results.get("avg_trade_return"),
            avg_winning_trade=results.get("avg_winning_trade"),
            avg_losing_trade=results.get("avg_losing_trade"),
            largest_winning_trade=results.get("largest_winning_trade"),
            largest_losing_trade=results.get("largest_losing_trade"),
            max_consecutive_wins=results.get("max_consecutive_wins"),
            max_consecutive_losses=results.get("max_consecutive_losses"),
            avg_trade_duration_hours=results.get("avg_trade_duration_hours"),
            avg_exposure=results.get("avg_exposure"),
            max_exposure=results.get("max_exposure"),
            total_commission=results.get("total_commission", 0),
            total_slippage=results.get("total_slippage", 0),
            alpha=results.get("alpha"),
            beta=results.get("beta"),
        )
        session.add(result)
        
        # Save trades
        for i, trade in enumerate(engine.trades):
            trade_record = BacktestTrade(
                id=uuid4(),
                backtest_id=bt_uuid,
                trade_number=i + 1,
                symbol=trade.symbol,
                side=OrderSide.BUY if trade.side == "long" else OrderSide.SELL,
                order_type=OrderType.MARKET,
                entry_time=trade.entry_time,
                entry_price=trade.entry_price,
                quantity=trade.quantity,
                entry_value=trade.entry_price * trade.quantity,
                exit_time=trade.exit_time,
                exit_price=trade.exit_price,
                exit_value=trade.exit_price * trade.quantity if trade.exit_price else None,
                exit_reason=trade.exit_reason,
                pnl=trade.pnl,
                pnl_pct=trade.pnl_pct * 100,
                commission=trade.commission,
                slippage=trade.slippage,
                net_pnl=trade.pnl - trade.commission - trade.slippage,
                metadata=trade.metadata,
            )
            session.add(trade_record)
        
        # Save equity curve (sample if too large)
        equity_points = engine.equity_curve
        if len(equity_points) > 5000:
            # Sample to ~5000 points
            step = len(equity_points) // 5000
            equity_points = equity_points[::step]
        
        for point in equity_points:
            eq_record = EquityCurvePoint(
                id=uuid4(),
                backtest_id=bt_uuid,
                timestamp=point["timestamp"],
                bar_index=point["bar_index"],
                equity=point["equity"],
                cash=point["cash"],
                positions_value=point["positions_value"],
                returns=point["returns"],
                cumulative_returns=point["cumulative_returns"],
                peak_equity=point["peak_equity"],
                drawdown=point["drawdown"],
                drawdown_pct=point["drawdown_pct"],
            )
            session.add(eq_record)
        
        await session.commit()
        
        # Cache results
        await redis_client.cache_results(backtest_id, results)
    
    async def get_backtest(self, backtest_id: UUID) -> Optional[Backtest]:
        """Get backtest by ID."""
        session = await get_db_session()
        try:
            result = await session.execute(
                select(Backtest).where(Backtest.id == backtest_id)
            )
            return result.scalar_one_or_none()
        finally:
            await session.close()
    
    async def get_user_backtests(
        self,
        user_id: UUID,
        status: Optional[BacktestStatus] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Backtest]:
        """Get backtests for a user."""
        session = await get_db_session()
        try:
            query = select(Backtest).where(Backtest.user_id == user_id)
            
            if status:
                query = query.where(Backtest.status == status)
            
            query = query.order_by(Backtest.created_at.desc())
            query = query.limit(limit).offset(offset)
            
            result = await session.execute(query)
            return list(result.scalars().all())
        finally:
            await session.close()
    
    async def cancel_backtest(self, backtest_id: str) -> bool:
        """Cancel a running or queued backtest."""
        if backtest_id in self.running_backtests:
            self.running_backtests[backtest_id].cancel()
            return True
        
        # Check if queued
        session = await get_db_session()
        try:
            backtest = await session.get(Backtest, UUID(backtest_id))
            if backtest and backtest.status == BacktestStatus.QUEUED:
                backtest.status = BacktestStatus.CANCELLED
                await session.commit()
                return True
        finally:
            await session.close()
        
        return False
    
    async def delete_backtest(self, backtest_id: UUID) -> bool:
        """Delete a backtest and all associated data."""
        session = await get_db_session()
        try:
            result = await session.execute(
                delete(Backtest).where(Backtest.id == backtest_id)
            )
            await session.commit()
            return result.rowcount > 0
        finally:
            await session.close()
    
    async def get_progress(self, backtest_id: str) -> Optional[Dict]:
        """Get backtest progress."""
        return await redis_client.get_progress(backtest_id)


# Global instance
backtest_manager = BacktestManager()
