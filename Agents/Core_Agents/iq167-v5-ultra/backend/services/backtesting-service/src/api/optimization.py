"""
Strategy Optimization API endpoints.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database import get_session
from src.core.redis import redis_client
from src.models import OptimizationRun, BacktestStatus, StrategyType

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/optimize", tags=["Optimization"])


# Request/Response Models

class ParameterRange(BaseModel):
    """Parameter range for optimization."""
    name: str
    min_value: float
    max_value: float
    step: Optional[float] = None
    values: Optional[List[float]] = None  # Discrete values


class CreateOptimizationRequest(BaseModel):
    """Request to create optimization run."""
    strategy_type: StrategyType
    strategy_name: str = Field(..., max_length=100)
    base_config: Dict[str, Any]
    symbols: List[str] = Field(..., min_items=1)
    exchange: str = Field(default="binance")
    timeframe: str = Field(default="1h")
    start_date: datetime
    end_date: datetime
    initial_capital: float = Field(default=100000.0)
    optimization_metric: str = Field(default="sharpe_ratio")
    optimization_method: str = Field(default="grid")  # grid, random, bayesian
    parameter_space: List[ParameterRange]
    constraints: Optional[Dict[str, Any]] = None
    max_iterations: Optional[int] = None


class OptimizationResponse(BaseModel):
    """Optimization run response."""
    id: str
    user_id: str
    strategy_type: str
    strategy_name: str
    optimization_metric: str
    optimization_method: str
    status: str
    total_iterations: Optional[int]
    completed_iterations: int
    best_parameters: Optional[Dict[str, Any]]
    best_metric_value: Optional[float]
    created_at: str
    started_at: Optional[str]
    completed_at: Optional[str]


class OptimizationResultResponse(BaseModel):
    """Detailed optimization results."""
    best_parameters: Dict[str, Any]
    best_metric_value: float
    all_results: List[Dict[str, Any]]
    convergence_history: List[float]


# Optimization Engine

class OptimizationEngine:
    """Strategy parameter optimization engine."""
    
    def __init__(self):
        self.running_optimizations: Dict[str, asyncio.Task] = {}
    
    async def run_grid_search(
        self,
        optimization_id: str,
        config: Dict,
        session: AsyncSession,
    ):
        """Run grid search optimization."""
        from itertools import product
        from src.services.backtest_manager import backtest_manager
        from src.engine.backtest_engine import BacktestEngine
        from src.services.data_provider import data_provider
        from src.strategies import get_strategy_class
        
        try:
            # Update status
            await session.execute(
                update(OptimizationRun)
                .where(OptimizationRun.id == UUID(optimization_id))
                .values(status=BacktestStatus.RUNNING, started_at=datetime.utcnow())
            )
            await session.commit()
            
            # Generate parameter combinations
            param_names = []
            param_values = []
            
            for param in config["parameter_space"]:
                param_names.append(param["name"])
                if param.get("values"):
                    param_values.append(param["values"])
                elif param.get("step"):
                    import numpy as np
                    values = np.arange(
                        param["min_value"],
                        param["max_value"] + param["step"],
                        param["step"]
                    ).tolist()
                    param_values.append(values)
                else:
                    param_values.append([param["min_value"], param["max_value"]])
            
            combinations = list(product(*param_values))
            total_iterations = min(len(combinations), config.get("max_iterations", 1000))
            
            # Update total iterations
            await session.execute(
                update(OptimizationRun)
                .where(OptimizationRun.id == UUID(optimization_id))
                .values(total_iterations=total_iterations)
            )
            await session.commit()
            
            # Load data once
            engine = BacktestEngine(
                initial_capital=config["initial_capital"],
                commission_rate=0.001,
                slippage_rate=0.0005,
            )
            
            for symbol in config["symbols"]:
                data = await data_provider.get_historical_data(
                    symbol=symbol,
                    exchange=config["exchange"],
                    timeframe=config["timeframe"],
                    start_date=datetime.fromisoformat(config["start_date"]),
                    end_date=datetime.fromisoformat(config["end_date"]),
                )
                if not data.empty:
                    engine.set_data(symbol, data)
            
            # Run backtests
            results = []
            best_metric = float("-inf")
            best_params = None
            
            for i, combo in enumerate(combinations[:total_iterations]):
                # Build strategy config
                strategy_config = config["base_config"].copy()
                for j, param_name in enumerate(param_names):
                    strategy_config[param_name] = combo[j]
                
                # Reset engine
                engine.portfolio.cash = config["initial_capital"]
                engine.portfolio.positions = {}
                engine.trades = []
                engine.equity_curve = []
                engine.peak_equity = config["initial_capital"]
                
                # Get strategy
                strategy_class = get_strategy_class(
                    config["strategy_type"],
                    config["strategy_name"],
                )
                strategy = strategy_class(**strategy_config)
                
                # Run backtest
                try:
                    backtest_results = await engine.run(
                        strategy=strategy,
                        start_date=datetime.fromisoformat(config["start_date"]),
                        end_date=datetime.fromisoformat(config["end_date"]),
                    )
                    
                    metric_value = backtest_results.get(config["optimization_metric"], 0)
                    
                    results.append({
                        "parameters": dict(zip(param_names, combo)),
                        "metric_value": metric_value,
                        "total_return": backtest_results.get("total_return_pct", 0),
                        "sharpe_ratio": backtest_results.get("sharpe_ratio", 0),
                        "max_drawdown": backtest_results.get("max_drawdown_pct", 0),
                        "win_rate": backtest_results.get("win_rate", 0),
                    })
                    
                    if metric_value > best_metric:
                        best_metric = metric_value
                        best_params = dict(zip(param_names, combo))
                    
                except Exception as e:
                    logger.warning(f"Iteration {i} failed: {e}")
                
                # Update progress
                if (i + 1) % 10 == 0:
                    await session.execute(
                        update(OptimizationRun)
                        .where(OptimizationRun.id == UUID(optimization_id))
                        .values(
                            completed_iterations=i + 1,
                            best_parameters=best_params,
                            best_metric_value=best_metric,
                        )
                    )
                    await session.commit()
                    await redis_client.set_progress(
                        optimization_id,
                        (i + 1) / total_iterations,
                        "running",
                        f"Completed {i + 1}/{total_iterations} iterations",
                    )
                
                # Yield control
                if i % 100 == 0:
                    await asyncio.sleep(0)
            
            # Save final results
            await session.execute(
                update(OptimizationRun)
                .where(OptimizationRun.id == UUID(optimization_id))
                .values(
                    status=BacktestStatus.COMPLETED,
                    completed_at=datetime.utcnow(),
                    completed_iterations=len(results),
                    best_parameters=best_params,
                    best_metric_value=best_metric,
                    all_results=results[:100],  # Top 100 results
                )
            )
            await session.commit()
            
            await redis_client.set_progress(
                optimization_id, 1.0, "completed", "Optimization complete"
            )
            
        except asyncio.CancelledError:
            await session.execute(
                update(OptimizationRun)
                .where(OptimizationRun.id == UUID(optimization_id))
                .values(status=BacktestStatus.CANCELLED)
            )
            await session.commit()
            
        except Exception as e:
            logger.error(f"Optimization {optimization_id} failed: {e}")
            await session.execute(
                update(OptimizationRun)
                .where(OptimizationRun.id == UUID(optimization_id))
                .values(status=BacktestStatus.FAILED)
            )
            await session.commit()


optimization_engine = OptimizationEngine()


# Endpoints

@router.post("")
async def create_optimization(
    request: CreateOptimizationRequest,
    user_id: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Create and start a strategy optimization."""
    # Validate
    if request.start_date >= request.end_date:
        raise HTTPException(
            status_code=400,
            detail="End date must be after start date",
        )
    
    # Create optimization run
    optimization = OptimizationRun(
        id=uuid4(),
        user_id=UUID(user_id),
        strategy_type=request.strategy_type,
        strategy_name=request.strategy_name,
        optimization_metric=request.optimization_metric,
        optimization_method=request.optimization_method,
        parameter_space=[p.dict() for p in request.parameter_space],
        constraints=request.constraints,
        status=BacktestStatus.QUEUED,
    )
    
    session.add(optimization)
    await session.commit()
    await session.refresh(optimization)
    
    # Build config
    config = {
        "strategy_type": request.strategy_type.value,
        "strategy_name": request.strategy_name,
        "base_config": request.base_config,
        "symbols": request.symbols,
        "exchange": request.exchange,
        "timeframe": request.timeframe,
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
        "initial_capital": request.initial_capital,
        "optimization_metric": request.optimization_metric,
        "parameter_space": [p.dict() for p in request.parameter_space],
        "max_iterations": request.max_iterations or settings.max_optimization_iterations,
    }
    
    # Start optimization
    task = asyncio.create_task(
        optimization_engine.run_grid_search(
            str(optimization.id),
            config,
            session,
        )
    )
    optimization_engine.running_optimizations[str(optimization.id)] = task
    
    return OptimizationResponse(
        id=str(optimization.id),
        user_id=str(optimization.user_id),
        strategy_type=optimization.strategy_type.value,
        strategy_name=optimization.strategy_name,
        optimization_metric=optimization.optimization_metric,
        optimization_method=optimization.optimization_method,
        status=optimization.status.value,
        total_iterations=optimization.total_iterations,
        completed_iterations=optimization.completed_iterations,
        best_parameters=optimization.best_parameters,
        best_metric_value=optimization.best_metric_value,
        created_at=optimization.created_at.isoformat(),
        started_at=None,
        completed_at=None,
    )


@router.get("")
async def list_optimizations(
    user_id: str = Query(...),
    status: Optional[BacktestStatus] = None,
    limit: int = Query(default=20, le=50),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
):
    """List optimization runs for a user."""
    query = select(OptimizationRun).where(
        OptimizationRun.user_id == UUID(user_id)
    )
    
    if status:
        query = query.where(OptimizationRun.status == status)
    
    query = query.order_by(OptimizationRun.created_at.desc())
    query = query.limit(limit).offset(offset)
    
    result = await session.execute(query)
    optimizations = result.scalars().all()
    
    return {
        "optimizations": [
            OptimizationResponse(
                id=str(o.id),
                user_id=str(o.user_id),
                strategy_type=o.strategy_type.value,
                strategy_name=o.strategy_name,
                optimization_metric=o.optimization_metric,
                optimization_method=o.optimization_method,
                status=o.status.value,
                total_iterations=o.total_iterations,
                completed_iterations=o.completed_iterations,
                best_parameters=o.best_parameters,
                best_metric_value=o.best_metric_value,
                created_at=o.created_at.isoformat(),
                started_at=o.started_at.isoformat() if o.started_at else None,
                completed_at=o.completed_at.isoformat() if o.completed_at else None,
            )
            for o in optimizations
        ]
    }


@router.get("/{optimization_id}")
async def get_optimization(
    optimization_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get optimization details."""
    result = await session.execute(
        select(OptimizationRun).where(
            OptimizationRun.id == UUID(optimization_id)
        )
    )
    optimization = result.scalar_one_or_none()
    
    if not optimization:
        raise HTTPException(status_code=404, detail="Optimization not found")
    
    return OptimizationResponse(
        id=str(optimization.id),
        user_id=str(optimization.user_id),
        strategy_type=optimization.strategy_type.value,
        strategy_name=optimization.strategy_name,
        optimization_metric=optimization.optimization_metric,
        optimization_method=optimization.optimization_method,
        status=optimization.status.value,
        total_iterations=optimization.total_iterations,
        completed_iterations=optimization.completed_iterations,
        best_parameters=optimization.best_parameters,
        best_metric_value=optimization.best_metric_value,
        created_at=optimization.created_at.isoformat(),
        started_at=optimization.started_at.isoformat() if optimization.started_at else None,
        completed_at=optimization.completed_at.isoformat() if optimization.completed_at else None,
    )


@router.get("/{optimization_id}/progress")
async def get_optimization_progress(optimization_id: str):
    """Get real-time optimization progress."""
    progress = await redis_client.get_progress(optimization_id)
    
    if not progress:
        raise HTTPException(status_code=404, detail="Progress not found")
    
    return progress


@router.get("/{optimization_id}/results")
async def get_optimization_results(
    optimization_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get detailed optimization results."""
    result = await session.execute(
        select(OptimizationRun).where(
            OptimizationRun.id == UUID(optimization_id)
        )
    )
    optimization = result.scalar_one_or_none()
    
    if not optimization:
        raise HTTPException(status_code=404, detail="Optimization not found")
    
    if optimization.status != BacktestStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail="Optimization not complete",
        )
    
    return OptimizationResultResponse(
        best_parameters=optimization.best_parameters or {},
        best_metric_value=optimization.best_metric_value or 0,
        all_results=optimization.all_results or [],
        convergence_history=[],  # Could be populated from results
    )


@router.post("/{optimization_id}/cancel")
async def cancel_optimization(optimization_id: str):
    """Cancel a running optimization."""
    if optimization_id in optimization_engine.running_optimizations:
        optimization_engine.running_optimizations[optimization_id].cancel()
        del optimization_engine.running_optimizations[optimization_id]
        return {"success": True, "message": "Optimization cancelled"}
    
    raise HTTPException(
        status_code=400,
        detail="Optimization not running",
    )
